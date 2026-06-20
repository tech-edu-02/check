from aiogram import Bot
from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.bale import create_bale_bot
from src.config import settings
from src.enums import PorslineFormType, Role, TicketType
from src.database.connection import get_session
from src.database.models import User, V2Volunteer
from src.schemas import PorslineWebhookPayload, StudentRegistrationPayload, TicketCreate
from src.services.academic_years import current_jalali_date, get_system_active_year
from src.services.porsline import documents_url
from src.services.registration import RegistrationService, upsert_registration
from src.services.tickets import create_ticket, users_for_role

router = APIRouter(prefix="/webhook", tags=["porsline"])


@router.post("/porsline")
async def porsline_webhook(
    payload: PorslineWebhookPayload,
    session: AsyncSession = Depends(get_session),
    x_webhook_secret: str | None = Header(default=None),
) -> dict[str, str | int]:
    expected_secret = settings.porsline_webhook_secret or settings.webhook_secret
    if x_webhook_secret != expected_secret:
        raise HTTPException(status_code=401, detail="Invalid webhook secret")
    normalized = normalize_payload(payload)
    academic_year_id = normalized.academic_year_id or await get_system_active_year(session) or settings.default_academic_year
    bot = create_bale_bot()
    try:
        created_id = await process_payload(normalized, academic_year_id, session, bot)
    finally:
        await bot.session.close()
    return {"status": "ok", "created_id": created_id}


def normalize_payload(payload: PorslineWebhookPayload) -> PorslineWebhookPayload:
    if not payload.hidden_fields and not payload.answers:
        return payload
    hidden = payload.hidden_fields or {}
    answers = payload.answers or {}
    form_type = payload.form_type
    if payload.form_id == settings.porsline_form_1_id:
        form_type = PorslineFormType.REGISTRATION.value
    elif payload.form_id == settings.porsline_form_2_id:
        form_type = "documents"
    return payload.model_copy(update={
        "form_type": form_type,
        "academic_year_id": hidden.get("academic_year_id") or payload.academic_year_id,
        "parent_bale_id": _int_or_none(hidden.get("bale_id") or hidden.get("parent_bale_id") or payload.parent_bale_id),
        "user_id": _int_or_none(hidden.get("user_id") or payload.user_id),
        "student_id": _int_or_none(hidden.get("student_id") or payload.student_id),
        "msg_id": _int_or_none(hidden.get("msg_id") or payload.msg_id),
        "student_type": hidden.get("student_type") or payload.student_type,
        "student_full_name": answers.get("q_student_name") or payload.student_full_name,
        "father_name": answers.get("q_father_name") or payload.father_name,
        "national_id": answers.get("q_national_id") or payload.national_id,
        "birth_date_jalali": answers.get("q_birth_date") or payload.birth_date_jalali,
        "target_grade": _int_or_none(answers.get("q_target_grade") or payload.target_grade),
        "previous_school": answers.get("q_previous_school") or payload.previous_school,
        "is_target_school_verified": answers.get("q_is_target", payload.is_target_school_verified),
        "request_body": answers.get("q_parent_name") or payload.request_body,
    })


async def process_payload(payload: PorslineWebhookPayload, academic_year_id: str, session: AsyncSession, bot: Bot) -> int:
    if payload.form_type in {PorslineFormType.REGISTRATION.value, PorslineFormType.ADDRESS_VERIFICATION.value}:
        return await process_registration(payload, academic_year_id, session, bot)
    if payload.form_type == "documents":
        return await process_documents(payload, academic_year_id, session, bot)
    if payload.form_type == PorslineFormType.COMMISSION_REQUEST.value:
        return await process_commission(payload, academic_year_id, session, bot)
    if payload.form_type == PorslineFormType.VOLUNTEER_SKILLS.value:
        return await process_volunteer(payload, academic_year_id, session, bot)
    raise HTTPException(status_code=422, detail="Unknown form_type")


async def process_registration(payload: PorslineWebhookPayload, academic_year_id: str, session: AsyncSession, bot: Bot) -> int:
    if not all([payload.student_full_name, payload.father_name, payload.national_id, payload.birth_date_jalali, payload.target_grade]):
        raise HTTPException(status_code=422, detail="Registration payload is incomplete")
    if payload.parent_bale_id is None:
        raise HTTPException(status_code=422, detail="Missing parent Bale id")
    registration = StudentRegistrationPayload(
        academic_year_id=academic_year_id,
        parent_bale_id=payload.parent_bale_id,
        student_full_name=payload.student_full_name,
        father_name=payload.father_name,
        national_id=payload.national_id,
        birth_date_jalali=payload.birth_date_jalali,
        target_grade=payload.target_grade,
        registration_date_jalali=payload.registration_date_jalali or current_jalali_date(),
        is_transfer=payload.is_transfer,
        has_skipped_grade=payload.has_skipped_grade,
        late_permit_number=payload.late_permit_number,
        commission_vote_number=payload.commission_vote_number,
        address=payload.address,
        previous_school=payload.previous_school,
        student_type=payload.student_type,
        is_target_school_verified=_as_bool(payload.is_target_school_verified),
        porsline_response_id=payload.response_id,
    )
    student, eligibility, ticket = await upsert_registration(session, registration)
    if payload.msg_id is not None:
        try:
            await bot.edit_message_text(chat_id=payload.parent_bale_id, message_id=payload.msg_id, text=f"🔒 گام اول قفل شد.\nاطلاعات اولیه دانش‌آموز گرامی «{student.full_name}» با موفقیت ثبت شد.")
        except Exception:
            pass
    if student.registration_status == "PENDING_CAPACITY":
        await bot.send_message(payload.parent_bale_id, "📋 اطلاعات فرزند شما در لیست انتظار ثبت شد. پس از اول شهریورماه در صورت وجود ظرفیت و تأیید مدیریت اطلاع‌رسانی می‌شود.")
    else:
        form_2_url = documents_url(academic_year_id, payload.parent_bale_id, payload.user_id, student.id, student.student_type)
        await bot.send_message(payload.parent_bale_id, f"🎉 گام اول تکمیل شد.\nلطفاً مدارک دانش‌آموز «{student.full_name}» را از لینک زیر بارگذاری کنید:\n{form_2_url}")
    await notify_staff(session, bot, Role.EXECUTIVE, f"ثبت‌نام/آدرس جدید: {student.full_name}\nوضعیت: {student.registration_status} / {eligibility.status.value}")
    return student.id


async def process_documents(payload: PorslineWebhookPayload, academic_year_id: str, session: AsyncSession, bot: Bot) -> int:
    if payload.student_id is None:
        raise HTTPException(status_code=422, detail="Missing student_id mapping")
    student = await RegistrationService.process_form_2_logic(session, payload.student_id, payload.parent_bale_id)
    if payload.parent_bale_id is not None and payload.msg_id is not None:
        try:
            await bot.edit_message_text(chat_id=payload.parent_bale_id, message_id=payload.msg_id, text="🔒 گام دوم قفل شد.\nمدارک تصویری با موفقیت دریافت و به پرونده الصاق شد.")
        except Exception:
            pass
    if payload.parent_bale_id is not None:
        if student.registration_status == "AWAITING_MEDU_CODE":
            await bot.send_message(payload.parent_bale_id, "🛑 اقدام قانونی الزامی\nلطفاً کد پیگیری my.medu.ir را به صورت عدد انگلیسی برای همین ربات ارسال کنید.")
        else:
            await bot.send_message(payload.parent_bale_id, f"✅ پایان فرآیند آنلاین ثبت‌نام\nمدارک و اطلاعات دانش‌آموز «{student.full_name}» دریافت شد و به کارتابل معاون اجرایی ارجاع گردید. پس از تایید ستاد، پرونده برای امضای نهایی مدیر ارسال می‌شود.")
    await notify_staff(session, bot, Role.EXECUTIVE, f"مدارک جدید برای {student.full_name}\nوضعیت: {student.registration_status}")
    return student.id


async def process_commission(payload: PorslineWebhookPayload, academic_year_id: str, session: AsyncSession, bot: Bot) -> int:
    parent = await find_parent(session, payload)
    ticket = await create_ticket(session, TicketCreate(
        academic_year_id=academic_year_id,
        ticket_type=TicketType.COMMISSION,
        title=payload.request_title or "درخواست کمیسیون",
        body=payload.request_body or "درخواست کمیسیون از پرسلاین دریافت شد.",
        parent_user_id=parent.id if parent is not None else payload.user_id,
        student_id=payload.student_id,
        attachment_url=payload.attachment_url,
        porsline_response_id=payload.response_id,
        assigned_role=Role.EXECUTIVE,
    ))
    if payload.parent_bale_id is not None:
        await bot.send_message(payload.parent_bale_id, f"درخواست کمیسیون #{ticket.id} دریافت شد و در صف بررسی قرار گرفت.")
    await notify_staff(session, bot, Role.EXECUTIVE, f"درخواست کمیسیون جدید #{ticket.id}\n{ticket.title}")
    return ticket.id


async def process_volunteer(payload: PorslineWebhookPayload, academic_year_id: str, session: AsyncSession, bot: Bot) -> int:
    parent = await find_parent(session, payload)
    ticket = await create_ticket(session, TicketCreate(
        academic_year_id=academic_year_id,
        ticket_type=TicketType.VOLUNTEER_SKILLS,
        title="مهارت داوطلبانه خانواده",
        body=payload.skills or payload.request_body or "مهارت داوطلبانه خانواده ثبت شد.",
        parent_user_id=parent.id if parent is not None else payload.user_id,
        student_id=payload.student_id,
        porsline_response_id=payload.response_id,
        assigned_role=Role.EXECUTIVE,
    ))
    if payload.parent_bale_id is not None:
        session.add(V2Volunteer(
            user_id=payload.parent_bale_id,
            skills_category="INTERVIEW",
            description=payload.skills or payload.request_body,
        ))
        await session.commit()
    if payload.parent_bale_id is not None:
        await bot.send_message(payload.parent_bale_id, "مهارت‌های داوطلبانه شما دریافت شد. سپاسگزاریم.")
    await notify_staff(session, bot, Role.EXECUTIVE, f"مهارت داوطلبانه جدید #{ticket.id}")
    return ticket.id


async def find_parent(session: AsyncSession, payload: PorslineWebhookPayload) -> User | None:
    if payload.user_id is not None:
        user = await session.get(User, payload.user_id)
        if user is not None:
            return user
    if payload.parent_bale_id is not None:
        return (await session.execute(select(User).where(User.bale_id == payload.parent_bale_id))).scalar_one_or_none()
    return None


async def notify_staff(session: AsyncSession, bot: Bot, role: Role, text: str) -> None:
    for bale_id in settings.support_ids():
        await bot.send_message(bale_id, text)
    for user in await users_for_role(session, role):
        await bot.send_message(user.bale_id, text)


def _int_or_none(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "بله", "بلی"}
    return bool(value)

from datetime import datetime, timedelta

import jdatetime
from aiogram import Bot
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import (
    Student,
    User,
    V2IndicatorLetter,
    V2MandateAssignment,
    V2OfficialMandate,
    V2RegistrationGate,
    V2Volunteer,
)

FINAL_PENDING = "PENDING_FINAL_ADMIN_APPROVAL"
FULLY_REGISTERED = "FULLY_REGISTERED"
DEFECTIVE_DOCUMENTS = "DEFECTIVE_DOCUMENTS"


async def pending_final_approval_count(session: AsyncSession, academic_year_id: str) -> int:
    return int(await session.scalar(
        select(func.count(Student.id)).where(
            Student.academic_year_id == academic_year_id,
            Student.registration_status == FINAL_PENDING,
        )
    ) or 0)


async def list_final_approval_students(session: AsyncSession, academic_year_id: str) -> list[Student]:
    rows = await session.execute(
        select(Student)
        .where(Student.academic_year_id == academic_year_id, Student.registration_status == FINAL_PENDING)
        .order_by(Student.created_at.asc(), Student.id.asc())
    )
    return list(rows.scalars().all())


async def executive_approve_student(session: AsyncSession, student_id: int) -> Student | None:
    student = await session.get(Student, student_id)
    if student is None or student.registration_status != "PENDING_OFFICER_REVIEW":
        return None
    student.registration_status = FINAL_PENDING
    await session.commit()
    return student


async def finalize_student_registration(session: AsyncSession, bot: Bot, student: Student) -> bool:
    if student.registration_status == FULLY_REGISTERED:
        return False
    gate = await get_or_create_gate(session, student.academic_year_id)
    if not gate.is_open or await grade_cap_reached(session, student.academic_year_id, student.target_grade, gate):
        student.registration_status = "WAITING_LIST"
        await session.commit()
        return False
    student.registration_status = FULLY_REGISTERED
    await session.flush()
    parent = await session.get(User, student.parent_user_id) if student.parent_user_id is not None else None
    await session.commit()
    if parent is not None:
        await bot.send_message(
            parent.bale_id,
            f"🎉 ثبت‌نام فرزند شما «{student.full_name}» نهایی شد. دسترسی به کلاس، کارت حضور و کارنامه آموزشی فعال گردید.",
        )
    return True


async def bulk_finalize_students(session: AsyncSession, bot: Bot, academic_year_id: str) -> int:
    students = await list_final_approval_students(session, academic_year_id)
    count = 0
    for student in students:
        if await finalize_student_registration(session, bot, student):
            count += 1
    return count


async def get_or_create_gate(session: AsyncSession, academic_year_id: str) -> V2RegistrationGate:
    gate = await session.get(V2RegistrationGate, academic_year_id)
    if gate is None:
        gate = V2RegistrationGate(academic_year_id=academic_year_id)
        session.add(gate)
        await session.flush()
    return gate


async def toggle_registration_gate(session: AsyncSession, academic_year_id: str) -> V2RegistrationGate:
    gate = await get_or_create_gate(session, academic_year_id)
    gate.is_open = not gate.is_open
    await session.commit()
    return gate


async def grade_cap_reached(session: AsyncSession, academic_year_id: str, grade: int, gate: V2RegistrationGate) -> bool:
    cap = {7: gate.grade_7_cap, 8: gate.grade_8_cap, 9: gate.grade_9_cap}.get(grade, 0)
    if cap <= 0:
        return False
    current = int(await session.scalar(
        select(func.count(Student.id)).where(
            Student.academic_year_id == academic_year_id,
            Student.target_grade == grade,
            Student.registration_status == FULLY_REGISTERED,
        )
    ) or 0)
    return current >= cap


def render_final_student_card(student: Student, current: int, total: int) -> str:
    return (
        "🟢 **تایید نهایی ثبت‌نام**\n"
        f"_پرونده {current} از {total}_\n\n"
        "---\n"
        f"👤 **نام دانش‌آموز:** {student.full_name}\n"
        f"🆔 **کد ملی:** {student.national_id}\n"
        f"🏫 **پایه:** {student.target_grade}\n"
        f"📑 **وضعیت فعلی:** {student.registration_status}\n"
        f"👨‍👩‍👦 **شناسه والد:** {student.parent_user_id or 'نامشخص'}\n"
        "💬 **یادداشت:** پرونده توسط ستاد اجرایی فیلتر و آماده امضای مدیر شده است.\n"
        "---"
    )


def _jalali_year(academic_year_id: str) -> str:
    return academic_year_id.split("-")[0]


async def next_indicator_number(session: AsyncSession, academic_year_id: str, letter_type: str = "OUT") -> str:
    year = _jalali_year(academic_year_id)
    prefix = f"{year}-{letter_type}-"
    existing = int(await session.scalar(
        select(func.count(V2IndicatorLetter.id)).where(V2IndicatorLetter.indicator_number.like(f"{prefix}%"))
    ) or 0)
    return f"{prefix}{1024 + existing + 1}"


async def create_mandate_with_indicator(
    session: AsyncSession,
    academic_year_id: str,
    mandate_type: str,
    title: str,
    description: str,
    start_date_jalali: str,
    end_date_jalali: str,
    user_ids: list[int],
) -> V2OfficialMandate:
    indicator = V2IndicatorLetter(
        academic_year_id=academic_year_id,
        indicator_number=await next_indicator_number(session, academic_year_id, "OUT"),
        letter_type="OUTGOING",
        origin_destination="داخلی - سامانه ERP مدرسه",
        subject=title,
        letter_date_jalali=start_date_jalali,
    )
    session.add(indicator)
    await session.flush()
    mandate = V2OfficialMandate(
        academic_year_id=academic_year_id,
        mandate_type=mandate_type,
        title=title,
        description=description,
        start_date_jalali=start_date_jalali,
        end_date_jalali=end_date_jalali,
        indicator_letter_id=indicator.id,
    )
    session.add(mandate)
    await session.flush()
    for user_id in user_ids:
        session.add(V2MandateAssignment(mandate_id=mandate.id, user_id=user_id))
    await session.commit()
    return mandate


async def list_active_mandates(session: AsyncSession, academic_year_id: str) -> list[V2OfficialMandate]:
    rows = await session.execute(
        select(V2OfficialMandate)
        .where(V2OfficialMandate.academic_year_id == academic_year_id)
        .order_by(V2OfficialMandate.created_at.desc(), V2OfficialMandate.id.desc())
    )
    return list(rows.scalars().all())


def render_mandate_card(mandate: V2OfficialMandate, recipients: str = "ثبت‌شده در سامانه") -> str:
    return (
        "📜 **مدیریت ابلاغیه‌های صادر شده**\n\n"
        "---\n"
        f"📋 **عنوان:** {mandate.title}\n"
        f"🔗 **شماره اندیکاتور رسمی:** {mandate.indicator_letter_id or 'در انتظار'} 📄\n"
        f"👥 **دریافت‌کنندگان:** {recipients}\n"
        f"📅 **بازه اعتبار:** از {mandate.start_date_jalali} تا {mandate.end_date_jalali} (**{mandate.status}**)\n"
        "---"
    )


async def revoke_mandate(session: AsyncSession, mandate_id: int) -> V2OfficialMandate | None:
    mandate = await session.get(V2OfficialMandate, mandate_id)
    if mandate is None:
        return None
    mandate.status = "REVOKED"
    await session.commit()
    return mandate


async def approve_volunteer(session: AsyncSession, volunteer_id: int, temporary_role: str, expires_at: datetime) -> V2Volunteer | None:
    volunteer = await session.get(V2Volunteer, volunteer_id)
    if volunteer is None:
        return None
    volunteer.status = "APPROVED"
    volunteer.temporary_role = temporary_role
    volunteer.access_expires_at = expires_at
    await session.commit()
    return volunteer


async def kill_volunteer_access(session: AsyncSession, volunteer_id: int) -> V2Volunteer | None:
    volunteer = await session.get(V2Volunteer, volunteer_id)
    if volunteer is None:
        return None
    volunteer.status = "REJECTED"
    volunteer.temporary_role = None
    volunteer.access_expires_at = None
    await session.commit()
    return volunteer


async def list_pending_volunteers(session: AsyncSession) -> list[V2Volunteer]:
    rows = await session.execute(select(V2Volunteer).where(V2Volunteer.status.in_(["PENDING", "APPROVED"])).order_by(V2Volunteer.created_at.asc()))
    return list(rows.scalars().all())


async def expire_old_volunteers(session: AsyncSession, bot: Bot | None = None) -> int:
    now = datetime.utcnow()
    rows = list((await session.execute(
        select(V2Volunteer).where(V2Volunteer.status == "APPROVED", V2Volunteer.access_expires_at.is_not(None), V2Volunteer.access_expires_at <= now)
    )).scalars().all())
    for volunteer in rows:
        volunteer.status = "EXPIRED"
        volunteer.temporary_role = None
        if bot is not None:
            await bot.send_message(volunteer.user_id, "🔒 دسترسی موقت داوطلبانه شما منقضی شد و پنل به حالت عادی برگشت.")
    await session.commit()
    return len(rows)


async def expire_old_mandates(session: AsyncSession) -> int:
    today = jdatetime.date.today()
    today_key = f"{today.year:04d}/{today.month:02d}/{today.day:02d}"
    rows = list((await session.execute(select(V2OfficialMandate).where(V2OfficialMandate.status == "ACTIVE"))).scalars().all())
    count = 0
    for mandate in rows:
        if mandate.end_date_jalali < today_key:
            mandate.status = "EXPIRED"
            count += 1
    await session.commit()
    return count


def expiry_for_selector(selector: str) -> datetime:
    if selector == "today":
        now = datetime.utcnow()
        return now.replace(hour=23, minute=59, second=59, microsecond=0)
    if selector == "48h":
        return datetime.utcnow() + timedelta(hours=48)
    return datetime.utcnow() + timedelta(days=7)


async def targeted_parent_bale_ids(session: AsyncSession, academic_year_id: str, grade: int | None = None, status: str | None = None) -> list[int]:
    query = select(User.bale_id).join(Student, Student.parent_user_id == User.id).where(Student.academic_year_id == academic_year_id)
    if grade is not None:
        query = query.where(Student.target_grade == grade)
    if status is not None:
        query = query.where(Student.registration_status == status)
    rows = await session.execute(query.distinct())
    return [int(row[0]) for row in rows.all()]

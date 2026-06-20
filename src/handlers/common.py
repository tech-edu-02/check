from aiogram import Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from src.config import settings
from src.enums import Role
from src.database.connection import SessionLocal
from src.keyboards import NO_YEAR_MESSAGE, ROLE_MENUS, admin_menu, executive_menu, guest_links, inline_hourly_slots, inline_visit_days, parent_form_links, student_context_menu, volunteer_interviewer_menu
from src.database.models import AppointmentSlot, Student, User
from src.services.academic_years import active_year_for_user, get_system_active_year
from src.services.registration import RegistrationService
from src.services.registration_room import count_pending_registration
from src.services.management import pending_final_approval_count
from src.services.tasks import count_active_tasks_for_user
from src.services.volunteers import active_temporary_role

router = Router()


async def menu_for_user(user: User, year_id: str):
    async with SessionLocal() as session:
        temporary_role = await active_temporary_role(session, user.bale_id)
        if temporary_role == "Role.VOLUNTEER_INTERVIEWER":
            return volunteer_interviewer_menu()
        if user.role == Role.ADMIN.value:
            return admin_menu(await pending_final_approval_count(session, year_id))
        if user.role == Role.EXECUTIVE.value:
            pending_count = await count_pending_registration(session, year_id)
            active_tasks_count = await count_active_tasks_for_user(session, user.bale_id, year_id)
            return executive_menu(pending_count, active_tasks_count)
    return ROLE_MENUS.get(user.role, ROLE_MENUS[Role.GUEST.value])


async def get_or_create_user(message: Message) -> User:
    full_name = " ".join(part for part in [message.from_user.first_name, message.from_user.last_name] if part) or "کاربر بله"
    bale_id = message.from_user.id
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == bale_id))).scalar_one_or_none()
        if user is None:
            role = Role.ADMIN.value if bale_id in settings.admin_ids() else Role.GUEST.value
            user = User(bale_id=bale_id, full_name=full_name, role=role)
            session.add(user)
            await session.commit()
            await session.refresh(user)
        return user


@router.message(CommandStart())
async def start(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        year_id = await get_system_active_year(session)
    if year_id is None:
        await message.answer(NO_YEAR_MESSAGE)
        return
    await message.answer("سامانه ERP مدرسه در بله فعال است.", reply_markup=await menu_for_user(user, year_id))


@router.message(lambda message: message.text in {"منو", "بازگشت"})
async def menu(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        year_id = await get_system_active_year(session)
    if year_id is None:
        await message.answer(NO_YEAR_MESSAGE)
        return
    await message.answer("گزینه مورد نظر را انتخاب کنید.", reply_markup=await menu_for_user(user, year_id))


@router.message(lambda message: message.text in {"📝 فرم ثبت‌نام", "📝 پیش‌ثبت‌نام"})
async def registration_links(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        db_user = await session.get(User, user.id)
        year_id = await active_year_for_user(session, db_user)
    if year_id is None:
        await message.answer(NO_YEAR_MESSAGE)
        return
    sent = await message.answer("لینک‌های پرسلاین با متغیرهای مخفی حساب شما آماده شد.")
    await message.answer("برای ثبت فرزند جدید یا تکمیل پرونده از لینک زیر استفاده کنید.", reply_markup=parent_form_links(year_id, user.bale_id, user.id, msg_id=sent.message_id))


@router.message(lambda message: message.text in {"📎 فرم کمیسیون", "🤝 مهارت داوطلبانه"})
async def contextual_porsline_links(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        db_user = await session.get(User, user.id)
        year_id = await active_year_for_user(session, db_user)
        students = list((await session.execute(select(Student).where(Student.parent_user_id == user.id, Student.academic_year_id == year_id))).scalars().all()) if year_id is not None else []
    if year_id is None:
        await message.answer(NO_YEAR_MESSAGE)
        return
    if message.text == "🤝 مهارت داوطلبانه" or not students:
        await message.answer("لینک پرسلاین آماده شد.", reply_markup=parent_form_links(year_id, user.bale_id, user.id))
        return
    await message.answer("لطفاً فرزند مربوط به این درخواست را انتخاب کنید.", reply_markup=student_context_menu(students, "forms"))


@router.message(lambda message: message.text in {"👤 پرونده فرزند", "⭐ امتیازها", "📅 نوبت حضور"})
async def profile(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        db_user = await session.get(User, user.id)
        year_id = await active_year_for_user(session, db_user)
        students = list((await session.execute(select(Student).where(Student.parent_user_id == user.id, Student.academic_year_id == year_id))).scalars().all()) if year_id is not None else []
    if not students:
        await message.answer("هنوز دانش‌آموزی برای حساب شما ثبت نشده است.")
        return
    if message.text == "📅 نوبت حضور":
        await message.answer("لطفاً فرزند مورد نظر برای ثبت حضور را انتخاب کنید.", reply_markup=student_context_menu(students, "schedule"))
        return
    await message.answer("\n".join([f"{student.full_name} | پایه {student.target_grade} | امتیاز مثبت: {student.positive_points_balance} | {student.eligibility_status} | {student.registration_status}" for student in students]))


@router.message(lambda message: message.text == "ℹ️ معرفی مدرسه")
async def school_info(message: Message) -> None:
    await message.answer(f"{settings.school_name}\nسامانه ERP مدرسه روی محیط محلی، VPS یا کانتینر ابری و پیام‌رسان بله اجرا می‌شود.")


@router.message(lambda message: message.text == "🎁 کمک به مدرسه")
async def donation(message: Message) -> None:
    await message.answer("لینک کمک داوطلبانه مدرسه:", reply_markup=guest_links())


@router.callback_query(lambda callback: callback.data and callback.data.startswith("student:forms:"))
async def student_forms_callback(callback: CallbackQuery) -> None:
    student_id = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == callback.from_user.id))).scalar_one_or_none()
        if user is None:
            await callback.answer("حساب کاربری یافت نشد.", show_alert=True)
            return
        year_id = await active_year_for_user(session, user)
        student = (await session.execute(select(Student).where(Student.id == student_id, Student.parent_user_id == user.id))).scalar_one_or_none()
    if year_id is None or student is None:
        await callback.answer("پرونده یافت نشد.", show_alert=True)
        return
    await callback.answer("انتخاب شد.")
    if callback.message is not None:
        await callback.message.edit_text(f"فرم‌های مربوط به «{student.full_name}» آماده شد.", reply_markup=parent_form_links(year_id, user.bale_id, user.id, student.id, student.student_type))


@router.message(lambda message: message.text and message.text.strip().isdigit())
async def medu_tracking_code(message: Message) -> None:
    user = await get_or_create_user(message)
    if user.role not in {Role.GUEST.value, Role.PARENT.value}:
        return
    async with SessionLocal() as session:
        student = await RegistrationService.save_medu_tracking_code(session, user.bale_id, message.text.strip())
    if student is None:
        return
    await message.answer(f"✅ کد پیگیری وزارت آموزش‌وپرورش برای دانش‌آموز «{student.full_name}» ثبت شد و پرونده جهت بررسی نهایی به معاون اجرایی ارجاع گردید.")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("student:schedule:"))
async def student_schedule_callback(callback: CallbackQuery) -> None:
    student_id = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == callback.from_user.id))).scalar_one_or_none()
        if user is None:
            await callback.answer("حساب کاربری یافت نشد.", show_alert=True)
            return
        year_id = await active_year_for_user(session, user)
        student = (await session.execute(select(Student).where(Student.id == student_id, Student.parent_user_id == user.id))).scalar_one_or_none()
        if year_id is None or student is None:
            await callback.answer("پرونده یافت نشد.", show_alert=True)
            return
        if student.student_type == "returning":
            days = settings.visit_days()
            markup = inline_visit_days(days, student.id)
            text = f"روز حضور فیزیکی برای «{student.full_name}» را انتخاب کنید."
        else:
            slots = list((await session.execute(
                select(AppointmentSlot)
                .where(AppointmentSlot.academic_year_id == year_id, AppointmentSlot.remaining_capacity > 0)
                .order_by(AppointmentSlot.date_jalali, AppointmentSlot.time_slot)
                .limit(30)
            )).scalars().all())
            if not slots:
                await callback.answer("در حال حاضر نوبت خالی موجود نیست.", show_alert=True)
                return
            markup = inline_hourly_slots(slots, student.id)
            text = f"نوبت حضور ساعتی برای «{student.full_name}» را انتخاب کنید."
    await callback.answer("انتخاب شد.")
    if callback.message is not None:
        await callback.message.edit_text(text, reply_markup=markup)


@router.message(lambda message: message.text in {"🧩 پنل مصاحبه داوطلب", "📥 پرونده‌های مصاحبه"})
async def volunteer_interview_panel(message: Message) -> None:
    user = await get_or_create_user(message)
    async with SessionLocal() as session:
        temporary_role = await active_temporary_role(session, user.bale_id)
    if temporary_role != "Role.VOLUNTEER_INTERVIEWER":
        await message.answer("دسترسی موقت داوطلبانه فعال نیست.")
        return
    await message.answer("🧩 پنل مصاحبه داوطلب فعال است. پرونده‌های مجاز ثبت‌نام از مسیر ستاد برای شما ارجاع می‌شود.")

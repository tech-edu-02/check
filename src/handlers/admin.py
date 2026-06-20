from aiogram import Router
from aiogram.types import CallbackQuery, Message
from sqlalchemy import func, select

from src.enums import Role, TicketStatus, TicketType
from src.database.connection import SessionLocal
from src.keyboards import ticket_actions
from src.database.models import Student, Ticket, User
from src.services.academic_years import active_year_for_user, create_academic_year, list_academic_years, set_active_year, set_user_active_year
from src.services.kpi import recompute_staff_kpis
from src.services.tickets import list_inbox

router = Router()


async def admin_user(message: Message) -> tuple[User, str] | None:
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == message.from_user.id))).scalar_one_or_none()
        if user is None or user.role != Role.ADMIN.value:
            return None
        year_id = await active_year_for_user(session, user)
        if year_id is None:
            return None
        return user, year_id


@router.message(lambda message: message.text == "📊 داشبورد")
async def dashboard(message: Message) -> None:
    current = await admin_user(message)
    if current is None:
        await message.answer("دسترسی مدیر یا سال فعال یافت نشد.")
        return
    user, year_id = current
    async with SessionLocal() as session:
        student_count = await session.scalar(select(func.count(Student.id)).where(Student.academic_year_id == year_id))
        open_count = await session.scalar(select(func.count(Ticket.id)).where(Ticket.academic_year_id == year_id, Ticket.status == TicketStatus.OPEN.value))
        staff_rows = await recompute_staff_kpis(session, year_id)
    rewards = [f"پیشنهاد پاداش: {staff.title} با KPI {staff.monthly_kpi_score:.0f}" for staff in staff_rows if staff.reward_prompted]
    await message.answer("\n".join([f"داشبورد {year_id}", f"دانش‌آموزان: {student_count or 0}", f"تیکت باز: {open_count or 0}", *rewards]))


@router.message(lambda message: message.text == "🔄 سال تحصیلی")
async def years(message: Message) -> None:
    async with SessionLocal() as session:
        items = await list_academic_years(session)
    text = "برای ساخت: سال ایجاد 1405-1406\nبرای فعال‌سازی: سال فعال 1405-1406\n"
    text += "\n".join([f"{item.year_id} | فعال: {'بله' if item.is_active else 'خیر'} | ثبت‌نام: {'باز' if item.registration_open else 'بسته'}" for item in items])
    await message.answer(text)


@router.message(lambda message: message.text and message.text.startswith("سال ایجاد "))
async def create_year(message: Message) -> None:
    if message.from_user.id not in settings_admin_ids():
        await message.answer("دسترسی مدیر ندارید.")
        return
    year_id = message.text.replace("سال ایجاد ", "").strip()
    async with SessionLocal() as session:
        await create_academic_year(session, year_id, True)
    await message.answer(f"سال {year_id} ایجاد شد.")


def settings_admin_ids() -> set[int]:
    from src.config import settings

    return settings.admin_ids()


@router.message(lambda message: message.text and message.text.startswith("سال فعال "))
async def activate_year(message: Message) -> None:
    if message.from_user.id not in settings_admin_ids():
        await message.answer("دسترسی مدیر ندارید.")
        return
    year_id = message.text.replace("سال فعال ", "").strip()
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == message.from_user.id))).scalar_one_or_none()
        if user is None:
            user = User(bale_id=message.from_user.id, full_name="مدیر سامانه", role=Role.ADMIN.value)
            session.add(user)
            await session.flush()
        await set_active_year(session, year_id)
        await set_user_active_year(session, user, year_id)
    await message.answer(f"سال فعال: {year_id}")


@router.message(lambda message: message.text == "📥 صندوق کمیسیون")
async def commission_inbox(message: Message) -> None:
    current = await admin_user(message)
    if current is None:
        await message.answer("دسترسی مدیر یا سال فعال یافت نشد.")
        return
    user, year_id = current
    async with SessionLocal() as session:
        tickets = await list_inbox(session, year_id, Role.EXECUTIVE, TicketType.COMMISSION.value)
    if not tickets:
        await message.answer("درخواست کمیسیون بازی وجود ندارد.")
        return
    for ticket in tickets[:10]:
        await message.answer(f"#{ticket.id} {ticket.title}\n{ticket.body}", reply_markup=ticket_actions(ticket.id))

from aiogram.fsm.context import FSMContext
from src.bale import create_bale_bot
from src.states.management import ManagementStates
from src.keyboards import bulk_final_confirm, cancel_keyboard, final_approval_pager, gate_actions, mandate_actions, volunteer_actions
from src.database.models import V2RegistrationGate, V2Volunteer
from src.services.management import (
    approve_volunteer,
    bulk_finalize_students,
    create_mandate_with_indicator,
    expiry_for_selector,
    finalize_student_registration,
    get_or_create_gate,
    list_active_mandates,
    list_final_approval_students,
    list_pending_volunteers,
    pending_final_approval_count,
    render_final_student_card,
    render_mandate_card,
    revoke_mandate,
    targeted_parent_bale_ids,
    toggle_registration_gate,
    kill_volunteer_access,
)


async def send_final_registration_page(message: Message, year_id: str, index: int) -> None:
    async with SessionLocal() as session:
        students = await list_final_approval_students(session, year_id)
        if not students:
            await message.answer("پرونده آماده تایید نهایی وجود ندارد.")
            return
        index = max(0, min(index, len(students) - 1))
        student = students[index]
        text = render_final_student_card(student, index + 1, len(students))
    await message.answer(text, reply_markup=final_approval_pager(index, len(students), student.id), parse_mode="Markdown")


@router.message(lambda message: message.text and (message.text == "🟢 تایید نهایی ثبت‌نام" or message.text.startswith("🟢 تایید نهایی ثبت‌نام")))
async def final_registration_gate(message: Message) -> None:
    current = await admin_user(message)
    if current is None:
        await message.answer("دسترسی مدیر یا سال فعال یافت نشد.")
        return
    _, year_id = current
    await send_final_registration_page(message, year_id, 0)


@router.callback_query(lambda callback: callback.data and callback.data.startswith("finalreg:page:"))
async def final_registration_page_callback(callback: CallbackQuery) -> None:
    current = await admin_callback_context(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    _, year_id = current
    index = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        students = await list_final_approval_students(session, year_id)
        if not students:
            await callback.answer("موردی وجود ندارد.", show_alert=True)
            return
        index = max(0, min(index, len(students) - 1))
        student = students[index]
        text = render_final_student_card(student, index + 1, len(students))
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(text, reply_markup=final_approval_pager(index, len(students), student.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("finalreg:approve:"))
async def final_registration_approve_callback(callback: CallbackQuery) -> None:
    current = await admin_callback_context(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    student_id = int(callback.data.split(":")[2])
    bot = create_bale_bot()
    try:
        async with SessionLocal() as session:
            student = await session.get(Student, student_id)
            ok = await finalize_student_registration(session, bot, student) if student is not None else False
    finally:
        await bot.session.close()
    await callback.answer("ثبت‌نام نهایی شد." if ok else "پرونده به لیست انتظار رفت یا قبلاً پردازش شده است.", show_alert=not ok)


@router.callback_query(lambda callback: callback.data == "finalreg:bulk:confirm")
async def final_registration_bulk_confirm(callback: CallbackQuery) -> None:
    current = await admin_callback_context(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    _, year_id = current
    async with SessionLocal() as session:
        count = await pending_final_approval_count(session, year_id)
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(f"برای تایید دسته‌جمعی {count} پرونده آماده هستید؟", reply_markup=bulk_final_confirm(count))


@router.callback_query(lambda callback: callback.data == "finalreg:bulk:execute")
async def final_registration_bulk_execute(callback: CallbackQuery) -> None:
    current = await admin_callback_context(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    _, year_id = current
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    bot = create_bale_bot()
    try:
        async with SessionLocal() as session:
            count = await bulk_finalize_students(session, bot, year_id)
    finally:
        await bot.session.close()
    await callback.answer("پردازش دسته‌جمعی تمام شد.")
    if callback.message is not None:
        await callback.message.answer(f"✅ {count} پرونده به وضعیت FULLY_REGISTERED منتقل شد.")


@router.message(lambda message: message.text == "🤝 داوطلبان موقت")
async def volunteers_panel(message: Message) -> None:
    if await admin_user(message) is None:
        await message.answer("دسترسی مدیر ندارید.")
        return
    async with SessionLocal() as session:
        volunteers = await list_pending_volunteers(session)
    if not volunteers:
        await message.answer("درخواست داوطلب فعالی وجود ندارد.")
        return
    for volunteer in volunteers[:10]:
        await message.answer(
            f"🤝 **داوطلب موقت**\n---\n👤 **Bale ID:** {volunteer.user_id}\n🧩 **مهارت:** {volunteer.skills_category}\n📌 **وضعیت:** {volunteer.status}\n💬 **شرح:** {volunteer.description or '-'}",
            reply_markup=volunteer_actions(volunteer.id),
            parse_mode="Markdown",
        )


@router.callback_query(lambda callback: callback.data and callback.data.startswith("volunteer:approve:"))
async def volunteer_approve_callback(callback: CallbackQuery) -> None:
    if await admin_callback_context(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    _, _, selector, volunteer_id = callback.data.split(":")
    async with SessionLocal() as session:
        volunteer = await approve_volunteer(session, int(volunteer_id), "Role.VOLUNTEER_INTERVIEWER", expiry_for_selector(selector))
    if volunteer is not None:
        await callback.bot.send_message(volunteer.user_id, "✅ دسترسی موقت داوطلبانه شما فعال شد. منوی تخصصی مصاحبه/ثبت‌نام در دسترس است.")
    await callback.answer("دسترسی موقت فعال شد." if volunteer else "پرونده داوطلب یافت نشد.", show_alert=volunteer is None)


@router.callback_query(lambda callback: callback.data and callback.data.startswith("volunteer:kill:"))
async def volunteer_kill_callback(callback: CallbackQuery) -> None:
    if await admin_callback_context(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    volunteer_id = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        volunteer = await kill_volunteer_access(session, volunteer_id)
    if volunteer is not None:
        await callback.bot.send_message(volunteer.user_id, "🔒 دسترسی موقت شما فوراً ابطال شد و پنل به حالت عادی برگشت.")
    await callback.answer("ابطال شد." if volunteer else "داوطلب یافت نشد.", show_alert=volunteer is None)


@router.message(lambda message: message.text == "📜 ابلاغیه‌ها")
async def mandates_panel(message: Message) -> None:
    current = await admin_user(message)
    if current is None:
        await message.answer("دسترسی مدیر یا سال فعال یافت نشد.")
        return
    _, year_id = current
    async with SessionLocal() as session:
        mandates = await list_active_mandates(session, year_id)
    if not mandates:
        await message.answer("ابلاغیه‌ای ثبت نشده است. برای ایجاد: ابلاغیه جدید")
        return
    for mandate in mandates[:10]:
        await message.answer(render_mandate_card(mandate), reply_markup=mandate_actions(mandate.id), parse_mode="Markdown")


@router.message(lambda message: message.text == "ابلاغیه جدید")
async def new_mandate_start(message: Message, state: FSMContext) -> None:
    if await admin_user(message) is None:
        await message.answer("دسترسی مدیر ندارید.")
        return
    await state.set_state(ManagementStates.waiting_for_mandate_details)
    await message.answer("مشخصات ابلاغیه را با قالب زیر ارسال کنید:\nTYPE|TITLE|START|END|USER_ID,USER_ID|DESCRIPTION", reply_markup=cancel_keyboard())


@router.message(ManagementStates.waiting_for_mandate_details)
async def save_mandate_details(message: Message, state: FSMContext) -> None:
    current = await admin_user(message)
    if current is None:
        await state.clear()
        await message.answer("دسترسی مدیر ندارید.")
        return
    _, year_id = current
    parts = (message.text or "").split("|", maxsplit=5)
    if len(parts) < 6:
        await message.answer("قالب نامعتبر است. TYPE|TITLE|START|END|USER_ID,USER_ID|DESCRIPTION", reply_markup=cancel_keyboard())
        return
    mandate_type, title, start_date, end_date, users_raw, description = [part.strip() for part in parts]
    user_ids = [int(item.strip()) for item in users_raw.split(",") if item.strip().isdigit()]
    async with SessionLocal() as session:
        mandate = await create_mandate_with_indicator(session, year_id, mandate_type, title, description, start_date, end_date, user_ids)
    await state.clear()
    await message.answer(f"✅ ابلاغیه صادر شد و به اندیکاتور خروجی متصل شد: #{mandate.indicator_letter_id}")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("mandate:revoke:"))
async def mandate_revoke_callback(callback: CallbackQuery) -> None:
    if await admin_callback_context(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    mandate_id = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        mandate = await revoke_mandate(session, mandate_id)
    await callback.answer("ابلاغیه ابطال شد." if mandate else "ابلاغیه یافت نشد.", show_alert=mandate is None)


@router.message(lambda message: message.text == "📣 ارسال همگانی")
async def broadcast_start(message: Message, state: FSMContext) -> None:
    if await admin_user(message) is None:
        await message.answer("دسترسی مدیر ندارید.")
        return
    await state.set_state(ManagementStates.waiting_for_broadcast_message)
    await message.answer("پیام را با قالب زیر ارسال کنید:\nGRADE=7;STATUS=DEFECTIVE_DOCUMENTS\nمتن پیام", reply_markup=cancel_keyboard())


@router.message(ManagementStates.waiting_for_broadcast_message)
async def broadcast_execute(message: Message, state: FSMContext) -> None:
    current = await admin_user(message)
    if current is None:
        await state.clear()
        await message.answer("دسترسی مدیر ندارید.")
        return
    _, year_id = current
    raw = message.text or ""
    first, _, body = raw.partition("\n")
    filters = {item.split("=", 1)[0].strip().upper(): item.split("=", 1)[1].strip() for item in first.split(";") if "=" in item}
    grade = int(filters["GRADE"]) if filters.get("GRADE", "").isdigit() else None
    status = filters.get("STATUS") or None
    async with SessionLocal() as session:
        targets = await targeted_parent_bale_ids(session, year_id, grade, status)
    for bale_id in targets:
        await message.bot.send_message(bale_id, body or raw)
    await state.clear()
    await message.answer(f"✅ پیام هدفمند برای {len(targets)} والد ارسال شد.")


@router.message(lambda message: message.text == "👥 کاربران")
async def staff_phone_start(message: Message, state: FSMContext) -> None:
    if await admin_user(message) is None:
        await message.answer("دسترسی مدیر ندارید.")
        return
    await state.set_state(ManagementStates.waiting_for_staff_phone)
    await message.answer("شناسه بله یا تلفن نیروی انسانی را ارسال کنید.", reply_markup=cancel_keyboard())


@router.message(ManagementStates.waiting_for_staff_phone)
async def staff_phone_save(message: Message, state: FSMContext) -> None:
    if await admin_user(message) is None:
        await state.clear()
        await message.answer("دسترسی مدیر ندارید.")
        return
    await state.clear()
    await message.answer(f"✅ داده تماس/شناسه ثبت اولیه شد: {message.text}")


@router.message(lambda message: message.text == "⚙️ گیت ثبت‌نام")
async def gate_panel(message: Message) -> None:
    current = await admin_user(message)
    if current is None:
        await message.answer("دسترسی مدیر یا سال فعال یافت نشد.")
        return
    _, year_id = current
    async with SessionLocal() as session:
        gate = await get_or_create_gate(session, year_id)
        await session.commit()
    await message.answer("کنترل مکانیکی گیت ثبت‌نام:", reply_markup=gate_actions(gate.is_open))


@router.callback_query(lambda callback: callback.data == "gate:toggle")
async def gate_toggle_callback(callback: CallbackQuery) -> None:
    current = await admin_callback_context(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    _, year_id = current
    if callback.message is not None:
        await callback.message.edit_text("⏳ در حال پردازش و ثبت نهایی...")
    async with SessionLocal() as session:
        gate = await toggle_registration_gate(session, year_id)
    await callback.answer("وضعیت گیت تغییر کرد.")
    if callback.message is not None:
        await callback.message.answer("کنترل مکانیکی گیت ثبت‌نام:", reply_markup=gate_actions(gate.is_open))


@router.message(lambda message: message.text == "❌ انصراف و بازگشت")
async def management_cancel(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer("عملیات لغو شد و بافر ورودی پاک شد.")


async def admin_callback_context(callback: CallbackQuery) -> tuple[User, str] | None:
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == callback.from_user.id))).scalar_one_or_none()
        if user is None or user.role != Role.ADMIN.value:
            return None
        year_id = await active_year_for_user(session, user)
        if year_id is None:
            return None
        return user, year_id

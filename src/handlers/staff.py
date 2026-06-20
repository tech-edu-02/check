from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import select

from src.enums import Role, TicketStatus
from src.states.management import StaffStates
from src.database.connection import SessionLocal
from src.keyboards import letter_pager, registration_pager, task_pager, ticket_actions
from src.database.models import Student, Ticket, User, V2IndicatorLetter
from src.schemas import TicketAction
from src.services.academic_years import active_year_for_user
from src.services.discipline import deprive_incentive_points, grant_periodic_points
from src.services.management import executive_approve_student
from src.services.registration import RegistrationService
from src.services.registration_room import list_registration_room, render_registration_page
from src.services.staff_access import resolve_staff_context
from src.services.tasks import list_assigned_tasks, list_letters, mark_task_read, render_letter_page, render_task_page, save_task_report
from src.services.tickets import apply_ticket_action, list_inbox

router = Router()


async def current_user(message: Message, roles: set[str]) -> tuple[User, str] | None:
    async with SessionLocal() as session:
        user = (await session.execute(select(User).where(User.bale_id == message.from_user.id))).scalar_one_or_none()
        if user is None or user.role not in roles:
            return None
        year_id = await active_year_for_user(session, user)
        if year_id is None:
            return None
        return user, year_id


@router.message(lambda message: message.text and (message.text in {"📥 صندوق کارها", "✅ تأیید ثبت‌نام", "📝 نیازمند مجوز", "📥 اتاق ستاد ثبت‌نام"} or message.text.startswith("📥 اتاق ستاد ثبت‌نام")))
async def inbox(message: Message) -> None:
    current = await current_user(message, {Role.EXECUTIVE.value, Role.ADMIN.value})
    if current is None:
        await message.answer("دسترسی یا سال فعال یافت نشد.")
        return
    user, year_id = current
    if message.text and message.text.startswith("📥 اتاق ستاد ثبت‌نام"):
        await send_registration_room_page(message, year_id, 0)
        return
    async with SessionLocal() as session:
        tickets = await list_inbox(session, year_id, Role.EXECUTIVE)
    if not tickets:
        await message.answer("تیکت بازی وجود ندارد.")
        return
    for ticket in tickets[:10]:
        await message.answer(f"#{ticket.id} {ticket.title}\n{ticket.body}", reply_markup=ticket_actions(ticket.id))


@router.message(lambda message: message.text == "👨‍🎓 دانش‌آموزان")
async def students(message: Message) -> None:
    current = await current_user(message, {Role.EXECUTIVE.value, Role.ADMIN.value, Role.COUNSELOR.value})
    if current is None:
        await message.answer("دسترسی یا سال فعال یافت نشد.")
        return
    user, year_id = current
    async with SessionLocal() as session:
        rows = list((await session.execute(select(Student).where(Student.academic_year_id == year_id).order_by(Student.target_grade, Student.full_name).limit(50))).scalars().all())
    await message.answer("\n".join([f"{student.id} | {student.full_name} | پایه {student.target_grade} | {student.eligibility_status}" for student in rows]) or "دانش‌آموزی ثبت نشده است.")


@router.message(lambda message: message.text == "⭐ امتیاز تربیتی")
async def points_help(message: Message) -> None:
    await message.answer("برای کسر پاداش دوره‌ای: کسر پاداش 45 3 دلیل\nبرای شارژ دوره‌ای: پاداش دوره‌ای 10 دلیل")


@router.message(lambda message: message.text and message.text.startswith("کسر پاداش "))
async def deprive_points(message: Message) -> None:
    current = await current_user(message, {Role.TEACHER.value, Role.ADMIN.value})
    if current is None:
        await message.answer("دسترسی ثبت امتیاز فقط برای پنل معلم فعال است.")
        return
    user, year_id = current
    parts = message.text.split(maxsplit=4)
    student_id = int(parts[2])
    points = int(parts[3])
    reason = parts[4]
    async with SessionLocal() as session:
        student = await deprive_incentive_points(session, year_id, student_id, user.id, points, reason)
    await message.answer(f"کسر پاداش ثبت شد. {student.full_name}: {student.positive_points_balance}")


@router.message(lambda message: message.text and message.text.startswith("پاداش دوره‌ای "))
async def periodic_points(message: Message) -> None:
    current = await current_user(message, {Role.TEACHER.value, Role.ADMIN.value})
    if current is None:
        await message.answer("دسترسی ثبت امتیاز فقط برای پنل معلم فعال است.")
        return
    user, year_id = current
    parts = message.text.split(maxsplit=2)
    points = int(parts[1])
    reason = parts[2]
    async with SessionLocal() as session:
        count = await grant_periodic_points(session, year_id, user.id, points, reason)
    await message.answer(f"پاداش دوره‌ای برای {count} دانش‌آموز ثبت شد.")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("ticket:"))
async def ticket_callback(callback: CallbackQuery) -> None:
    parts = callback.data.split(":")
    action_name = parts[1]
    ticket_id = int(parts[2])
    async with SessionLocal() as session:
        actor = (await session.execute(select(User).where(User.bale_id == callback.from_user.id))).scalar_one_or_none()
        if actor is None or actor.role not in {Role.ADMIN.value, Role.EXECUTIVE.value, Role.COUNSELOR.value}:
            await callback.answer("دسترسی ندارید.", show_alert=True)
            return
        if action_name == "approve":
            action = TicketAction(ticket_id=ticket_id, actor_user_id=actor.id, action="APPROVE", new_status=TicketStatus.APPROVED, note="تأیید در بله")
        elif action_name == "reject":
            action = TicketAction(ticket_id=ticket_id, actor_user_id=actor.id, action="REJECT", new_status=TicketStatus.REJECTED, note="رد در بله")
        elif action_name == "admin":
            action = TicketAction(ticket_id=ticket_id, actor_user_id=actor.id, action="REROUTE", new_status=TicketStatus.REROUTED, assigned_role=Role.ADMIN, note="ارجاع به مدیر")
        else:
            action = TicketAction(ticket_id=ticket_id, actor_user_id=actor.id, action="REROUTE", new_status=TicketStatus.REROUTED, assigned_role=Role.COUNSELOR, note="ارجاع به مشاور")
        ticket = await apply_ticket_action(session, action)
        if action_name == "approve" and ticket.student_id is not None:
            await executive_approve_student(session, ticket.student_id)
        parent = await session.get(User, ticket.parent_user_id) if ticket.parent_user_id is not None else None
    if parent is not None:
        await callback.bot.send_message(parent.bale_id, f"وضعیت درخواست #{ticket.id}: {ticket.status}")
    await callback.answer("ثبت شد.")
    if callback.message is not None:
        await callback.message.edit_reply_markup(reply_markup=None)


@router.callback_query(lambda callback: callback.data and callback.data.startswith("book_slot:"))
async def book_slot_callback(callback: CallbackQuery) -> None:
    _, slot_id, student_id = callback.data.split(":")
    async with SessionLocal() as session:
        ok = await RegistrationService.book_hourly_slot(session, int(slot_id), int(student_id), callback.from_user.id)
    if not ok:
        await callback.answer("ظرفیت این نوبت تکمیل شده یا قبلاً نوبت ثبت شده است.", show_alert=True)
        return
    await callback.answer("نوبت ثبت شد.")
    if callback.message is not None:
        await callback.message.edit_text("✅ نوبت حضور ساعتی با موفقیت برای فرزند شما رزرو شد.")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("save_day:"))
async def save_day_callback(callback: CallbackQuery) -> None:
    _, day_str, student_id = callback.data.split(":", 2)
    async with SessionLocal() as session:
        ok = await RegistrationService.save_returning_visit_date(session, day_str, int(student_id), callback.from_user.id)
    if not ok:
        await callback.answer("ثبت روز حضور ممکن نشد.", show_alert=True)
        return
    await callback.answer("روز حضور ثبت شد.")
    if callback.message is not None:
        await callback.message.edit_text("✅ روز حضور فیزیکی شما ثبت گردید.")


async def executive_context_from_message(message: Message) -> tuple[User, str, str] | None:
    async with SessionLocal() as session:
        return await resolve_staff_context(session, message.from_user.id, {Role.EXECUTIVE.value})


async def executive_context_from_callback(callback: CallbackQuery) -> tuple[User, str, str] | None:
    async with SessionLocal() as session:
        return await resolve_staff_context(session, callback.from_user.id, {Role.EXECUTIVE.value})


async def send_registration_room_page(message: Message, year_id: str, index: int) -> None:
    async with SessionLocal() as session:
        students = await list_registration_room(session, year_id)
        if not students:
            await message.answer("پرونده‌ای در اتاق ستاد ثبت‌نام وجود ندارد.")
            return
        index = max(0, min(index, len(students) - 1))
        student = students[index]
        text = await render_registration_page(session, student, index + 1, len(students))
    await message.answer(text, reply_markup=registration_pager(index, len(students), student.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("regroom:page:"))
async def registration_room_page_callback(callback: CallbackQuery) -> None:
    current = await executive_context_from_callback(callback)
    if current is None:
        await callback.answer("دسترسی اتاق ستاد ثبت‌نام ندارید.", show_alert=True)
        return
    _, year_id, _ = current
    index = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        students = await list_registration_room(session, year_id)
        if not students:
            await callback.answer("پرونده‌ای موجود نیست.", show_alert=True)
            return
        index = max(0, min(index, len(students) - 1))
        student = students[index]
        text = await render_registration_page(session, student, index + 1, len(students))
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(text, reply_markup=registration_pager(index, len(students), student.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("regroom:defect:"))
async def defect_reason_callback(callback: CallbackQuery, state: FSMContext) -> None:
    if await executive_context_from_callback(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    student_id = int(callback.data.split(":")[2])
    await state.set_state(StaffStates.waiting_for_defect_reason)
    await state.update_data(student_id=student_id)
    await callback.answer("علت نقص را ارسال کنید.")
    if callback.message is not None:
        await callback.message.answer("🧾 لطفاً علت نقص پرونده را به صورت متن ارسال کنید.")


@router.message(lambda message: message.text == "🧾 ثبت نقص پرونده")
async def defect_help(message: Message) -> None:
    if await executive_context_from_message(message) is None:
        await message.answer("دسترسی ندارید.")
        return
    await message.answer("برای ثبت نقص، وارد اتاق ستاد ثبت‌نام شوید و روی دکمه «ثبت نقص پرونده» همان پرونده بزنید.")


@router.message(StaffStates.waiting_for_defect_reason)
async def save_defect_reason(message: Message, state: FSMContext) -> None:
    current = await executive_context_from_message(message)
    if current is None:
        await state.clear()
        await message.answer("دسترسی ندارید.")
        return
    data = await state.get_data()
    student_id = data.get("student_id")
    async with SessionLocal() as session:
        student = await session.get(Student, student_id)
        if student is not None:
            student.registration_status = "DEFECT_REGISTERED"
            ticket = Ticket(academic_year_id=student.academic_year_id, student_id=student.id, parent_user_id=student.parent_user_id, title=f"نقص پرونده {student.full_name}", body=message.text or "نقص پرونده", assigned_role=Role.EXECUTIVE.value)
            session.add(ticket)
            await session.commit()
    await state.clear()
    await message.answer("✅ نقص پرونده ثبت شد و در سوابق ستاد قرار گرفت.")


@router.message(lambda message: message.text and (message.text == "📝 امور ارجاعی مأموریت‌ها" or message.text.startswith("📝 امور ارجاعی مأموریت‌ها")))
async def assigned_tasks(message: Message) -> None:
    current = await executive_context_from_message(message)
    if current is None:
        await message.answer("دسترسی امور ارجاعی ندارید.")
        return
    user, year_id, _ = current
    await send_task_page(message, user.bale_id, year_id, 0)


async def send_task_page(message: Message, bale_id: int, year_id: str, index: int) -> None:
    async with SessionLocal() as session:
        rows = await list_assigned_tasks(session, bale_id, year_id)
        if not rows:
            await message.answer("مأموریت فعالی برای حساب شما ثبت نشده است.")
            return
        index = max(0, min(index, len(rows) - 1))
        task, assignment = rows[index]
        text = render_task_page(task, assignment, index + 1, len(rows))
    await message.answer(text, reply_markup=task_pager(index, len(rows), task.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("tasks:page:"))
async def task_page_callback(callback: CallbackQuery) -> None:
    current = await executive_context_from_callback(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    user, year_id, _ = current
    index = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        rows = await list_assigned_tasks(session, user.bale_id, year_id)
        if not rows:
            await callback.answer("موردی وجود ندارد.", show_alert=True)
            return
        index = max(0, min(index, len(rows) - 1))
        task, assignment = rows[index]
        text = render_task_page(task, assignment, index + 1, len(rows))
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(text, reply_markup=task_pager(index, len(rows), task.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("tasks:read:"))
async def task_read_callback(callback: CallbackQuery) -> None:
    current = await executive_context_from_callback(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    user, _, _ = current
    task_id = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        assignment = await mark_task_read(session, task_id, user.bale_id)
    await callback.answer("خوانده شد." if assignment else "مأموریت یافت نشد.", show_alert=assignment is None)


@router.callback_query(lambda callback: callback.data and callback.data.startswith("tasks:report:"))
async def task_report_callback(callback: CallbackQuery, state: FSMContext) -> None:
    if await executive_context_from_callback(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    task_id = int(callback.data.split(":")[2])
    await state.set_state(StaffStates.waiting_for_task_report)
    await state.update_data(task_id=task_id)
    await callback.answer("گزارش را ارسال کنید.")
    if callback.message is not None:
        await callback.message.answer("📝 لطفاً گزارش پیشرفت یا اتمام مأموریت را ارسال کنید.")


@router.message(StaffStates.waiting_for_task_report)
async def save_task_report_message(message: Message, state: FSMContext) -> None:
    current = await executive_context_from_message(message)
    if current is None:
        await state.clear()
        await message.answer("دسترسی ندارید.")
        return
    user, _, _ = current
    data = await state.get_data()
    async with SessionLocal() as session:
        assignment = await save_task_report(session, int(data["task_id"]), user.bale_id, message.text or "گزارش بدون متن")
    await state.clear()
    await message.answer("✅ گزارش مأموریت ثبت شد." if assignment else "مأموریت یافت نشد.")


@router.message(lambda message: message.text == "📨 دفتر اندیکاتور")
async def indicator_letters(message: Message) -> None:
    current = await executive_context_from_message(message)
    if current is None:
        await message.answer("دسترسی دفتر اندیکاتور ندارید.")
        return
    _, year_id, _ = current
    await send_letter_page(message, year_id, 0)


async def send_letter_page(message: Message, year_id: str, index: int) -> None:
    async with SessionLocal() as session:
        letters = await list_letters(session, year_id)
        if not letters:
            await message.answer("نامه‌ای در دفتر اندیکاتور ثبت نشده است.")
            return
        index = max(0, min(index, len(letters) - 1))
        letter = letters[index]
        text = render_letter_page(letter, index + 1, len(letters))
    await message.answer(text, reply_markup=letter_pager(index, len(letters), letter.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("letters:page:"))
async def letter_page_callback(callback: CallbackQuery) -> None:
    current = await executive_context_from_callback(callback)
    if current is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    _, year_id, _ = current
    index = int(callback.data.split(":")[2])
    async with SessionLocal() as session:
        letters = await list_letters(session, year_id)
        if not letters:
            await callback.answer("نامه‌ای وجود ندارد.", show_alert=True)
            return
        index = max(0, min(index, len(letters) - 1))
        letter = letters[index]
        text = render_letter_page(letter, index + 1, len(letters))
    await callback.answer()
    if callback.message is not None:
        await callback.message.edit_text(text, reply_markup=letter_pager(index, len(letters), letter.id), parse_mode="Markdown")


@router.callback_query(lambda callback: callback.data and callback.data.startswith("letters:reply:"))
async def letter_reply_callback(callback: CallbackQuery, state: FSMContext) -> None:
    if await executive_context_from_callback(callback) is None:
        await callback.answer("دسترسی ندارید.", show_alert=True)
        return
    letter_id = int(callback.data.split(":")[2])
    await state.set_state(StaffStates.waiting_for_letter_reply)
    await state.update_data(letter_id=letter_id)
    await callback.answer("پاسخ را ارسال کنید.")
    if callback.message is not None:
        await callback.message.answer("↩️ لطفاً متن پاسخ رسمی به نامه را ارسال کنید.")


@router.message(StaffStates.waiting_for_letter_reply)
async def save_letter_reply_message(message: Message, state: FSMContext) -> None:
    current = await executive_context_from_message(message)
    if current is None:
        await state.clear()
        await message.answer("دسترسی ندارید.")
        return
    user, year_id, _ = current
    data = await state.get_data()
    async with SessionLocal() as session:
        letter = await session.get(V2IndicatorLetter, int(data["letter_id"]))
        if letter is not None:
            task = Ticket(academic_year_id=year_id, title=f"پاسخ نامه {letter.indicator_number}", body=message.text or "پاسخ رسمی", assigned_role=Role.EXECUTIVE.value)
            session.add(task)
            await session.commit()
    await state.clear()
    await message.answer("✅ پاسخ رسمی ثبت شد و به سوابق مکاتبات متصل گردید.")


@router.callback_query(lambda callback: callback.data == "noop")
async def noop_callback(callback: CallbackQuery) -> None:
    await callback.answer()

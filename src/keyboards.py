from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton, ReplyKeyboardMarkup

from src.config import settings
from src.enums import Role
from src.database.models import AppointmentSlot, Student
from src.services import porsline


def reply_keyboard(rows: list[list[str]]) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=item) for item in row] for row in rows], resize_keyboard=True)


ROLE_MENUS = {
    Role.ADMIN.value: reply_keyboard([["📊 داشبورد", "🟢 تایید نهایی ثبت‌نام"], ["📜 ابلاغیه‌ها", "🤝 داوطلبان موقت"], ["📣 ارسال همگانی", "🔄 سال تحصیلی"], ["👥 کاربران", "⚙️ گیت ثبت‌نام"]]),
    Role.EXECUTIVE.value: reply_keyboard([["📥 اتاق ستاد ثبت‌نام", "📝 امور ارجاعی مأموریت‌ها"], ["📨 دفتر اندیکاتور", "🧾 ثبت نقص پرونده"]]),
    Role.TEACHER.value: reply_keyboard([["🏫 کلاس‌های من", "🧠 حضور هوشمند"], ["👥 مدیریت گروه", "⭐ امتیاز تربیتی"]]),
    Role.AMIN_CLERIC.value: reply_keyboard([["🕌 ثبت فعالیت ۶۰ ساعته"], ["❓ پاسخ پرسش شرعی", "📥 صندوق پرسش‌ها"]]),
    Role.COUNSELOR.value: reply_keyboard([["🎯 هدایت تحصیلی پایه نهم"], ["🔔 یادآورهای ناقص"]]),
    Role.PARENT.value: reply_keyboard([["👤 پرونده فرزند", "⭐ امتیازها"], ["📝 فرم ثبت‌نام", "📎 فرم کمیسیون"], ["📅 نوبت حضور", "🤝 مهارت داوطلبانه"], ["💳 پرداخت"]]),
    Role.GUEST.value: reply_keyboard([["ℹ️ معرفی مدرسه"], ["🎁 کمک به مدرسه", "📝 پیش‌ثبت‌نام"]]),
}


NO_YEAR_MESSAGE = "سال تحصیلی تعریف نشده است. به مدیر پشتیبان مراجعه کنید."


def ticket_actions(ticket_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ تأیید", callback_data=f"ticket:approve:{ticket_id}"), InlineKeyboardButton(text="❌ رد", callback_data=f"ticket:reject:{ticket_id}")],
        [InlineKeyboardButton(text="↪️ مدیر", callback_data=f"ticket:admin:{ticket_id}"), InlineKeyboardButton(text="↪️ مشاور", callback_data=f"ticket:counselor:{ticket_id}")],
    ])


def parent_form_links(
    academic_year_id: str,
    bale_id: int,
    user_id: int | None,
    student_id: int | None = None,
    student_type: str = "new",
    msg_id: int | None = None,
) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📝 گام ۱: فرم اطلاعات فردی و آدرس", url=porsline.registration_url(academic_year_id, bale_id, user_id, student_id, student_type, msg_id))],
        [InlineKeyboardButton(text="📎 گام ۲: بارگذاری مدارک هویتی", url=porsline.documents_url(academic_year_id, bale_id, user_id, student_id, student_type, msg_id))],
        [InlineKeyboardButton(text="فرم مهارت داوطلبانه", url=porsline.volunteer_url(academic_year_id, bale_id, user_id))],
        [InlineKeyboardButton(text="درگاه پرداخت", url=settings.payment_gateway_url)],
    ])


def student_context_menu(students: list[Student], action: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{student.full_name} | پایه {student.target_grade}", callback_data=f"student:{action}:{student.id}")]
        for student in students
    ])


def inline_hourly_slots(slots: list[AppointmentSlot], student_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{slot.date_jalali} | {slot.time_slot} | ظرفیت {slot.remaining_capacity}", callback_data=f"book_slot:{slot.id}:{student_id}")]
        for slot in slots
    ])


def inline_visit_days(days: list[str], student_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=day, callback_data=f"save_day:{day}:{student_id}")]
        for day in days
    ])


def guest_links() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="کمک به مدرسه", url=settings.donation_url)]])


def executive_menu(pending_count: int = 0, active_tasks_count: int = 0) -> ReplyKeyboardMarkup:
    return reply_keyboard([
        [f"📥 اتاق ستاد ثبت‌نام ({pending_count} مورد جدید)", f"📝 امور ارجاعی مأموریت‌ها ({active_tasks_count} باز)"],
        ["📨 دفتر اندیکاتور", "🧾 ثبت نقص پرونده"],
    ])


def teacher_menu() -> ReplyKeyboardMarkup:
    return ROLE_MENUS[Role.TEACHER.value]


def pager_keyboard(prefix: str, current_index: int, total: int, entity_id: int | None = None) -> InlineKeyboardMarkup:
    if total <= 0:
        return InlineKeyboardMarkup(inline_keyboard=[])
    previous_index = max(current_index - 1, 0)
    next_index = min(current_index + 1, total - 1)
    token = f":{entity_id}" if entity_id is not None else ""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ بعدی", callback_data=f"{prefix}:page:{next_index}"),
            InlineKeyboardButton(text=f"پرونده {current_index + 1} از {total}", callback_data="noop"),
            InlineKeyboardButton(text="◀️ قبلی", callback_data=f"{prefix}:page:{previous_index}"),
        ],
        [InlineKeyboardButton(text="📝 ثبت گزارش/پاسخ", callback_data=f"{prefix}:report:{entity_id if entity_id is not None else current_index}")],
    ])


def registration_pager(current_index: int, total: int, student_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ بعدی", callback_data=f"regroom:page:{min(current_index + 1, total - 1)}"),
            InlineKeyboardButton(text=f"پرونده {current_index + 1} از {total}", callback_data="noop"),
            InlineKeyboardButton(text="◀️ قبلی", callback_data=f"regroom:page:{max(current_index - 1, 0)}"),
        ],
        [InlineKeyboardButton(text="🧾 ثبت نقص پرونده", callback_data=f"regroom:defect:{student_id}")],
    ])


def task_pager(current_index: int, total: int, task_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ بعدی", callback_data=f"tasks:page:{min(current_index + 1, total - 1)}"),
            InlineKeyboardButton(text=f"پرونده {current_index + 1} از {total}", callback_data="noop"),
            InlineKeyboardButton(text="◀️ قبلی", callback_data=f"tasks:page:{max(current_index - 1, 0)}"),
        ],
        [InlineKeyboardButton(text="✅ پذیرش/خوانده شد", callback_data=f"tasks:read:{task_id}"), InlineKeyboardButton(text="📝 ثبت گزارش", callback_data=f"tasks:report:{task_id}")],
    ])


def letter_pager(current_index: int, total: int, letter_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ بعدی", callback_data=f"letters:page:{min(current_index + 1, total - 1)}"),
            InlineKeyboardButton(text=f"پرونده {current_index + 1} از {total}", callback_data="noop"),
            InlineKeyboardButton(text="◀️ قبلی", callback_data=f"letters:page:{max(current_index - 1, 0)}"),
        ],
        [InlineKeyboardButton(text="↩️ ثبت پاسخ رسمی", callback_data=f"letters:reply:{letter_id}")],
    ])


def admin_menu(pending_approval_count: int = 0) -> ReplyKeyboardMarkup:
    return reply_keyboard([
        ["📊 داشبورد", f"🟢 تایید نهایی ثبت‌نام ({pending_approval_count})"],
        ["📜 ابلاغیه‌ها", "🤝 داوطلبان موقت"],
        ["📣 ارسال همگانی", "🔄 سال تحصیلی"],
        ["👥 کاربران", "⚙️ گیت ثبت‌نام"],
    ])


def cancel_keyboard() -> ReplyKeyboardMarkup:
    return reply_keyboard([["❌ انصراف و بازگشت"]])


def final_approval_pager(current_index: int, total: int, student_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="▶️ بعدی", callback_data=f"finalreg:page:{min(current_index + 1, total - 1)}"),
            InlineKeyboardButton(text=f"پرونده {current_index + 1} از {total}", callback_data="noop"),
            InlineKeyboardButton(text="◀️ قبلی", callback_data=f"finalreg:page:{max(current_index - 1, 0)}"),
        ],
        [InlineKeyboardButton(text="🟢 امضا و تایید قطعی", callback_data=f"finalreg:approve:{student_id}")],
        [InlineKeyboardButton(text="✅ تایید دسته‌جمعی و صدور سند", callback_data="finalreg:bulk:confirm")],
    ])


def bulk_final_confirm(count: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"✅ بله، تایید دسته‌جمعی و صدور سند ({count})", callback_data="finalreg:bulk:execute")],
        [InlineKeyboardButton(text="❌ لغو", callback_data="noop")],
    ])


def volunteer_actions(volunteer_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⏳ تا پایان امروز", callback_data=f"volunteer:approve:today:{volunteer_id}"), InlineKeyboardButton(text="⏳ تا ۴۸ ساعت آینده", callback_data=f"volunteer:approve:48h:{volunteer_id}")],
        [InlineKeyboardButton(text="🔒 ابطال فوری و اخراج از سیستم", callback_data=f"volunteer:kill:{volunteer_id}")],
    ])


def mandate_actions(mandate_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🔍 مشاهده متن و سند اندیکاتور", callback_data=f"mandate:view:{mandate_id}")],
        [InlineKeyboardButton(text="⏳ تمدید تاریخ", callback_data=f"mandate:extend:{mandate_id}"), InlineKeyboardButton(text="❌ لغو و ابطال فوری", callback_data=f"mandate:revoke:{mandate_id}")],
    ])


def gate_actions(is_open: bool) -> InlineKeyboardMarkup:
    label = "🟢 وضعیت سیستم: باز" if is_open else "🔴 وضعیت سیستم: مسدود و اتمام ظرفیت"
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=label, callback_data="gate:toggle")]])


def volunteer_interviewer_menu() -> ReplyKeyboardMarkup:
    return reply_keyboard([["🧩 پنل مصاحبه داوطلب", "📥 پرونده‌های مصاحبه"], ["منو"]])

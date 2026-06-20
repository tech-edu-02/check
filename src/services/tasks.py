from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import V2IndicatorLetter, V2Task, V2TaskAssignment


async def count_active_tasks_for_user(session: AsyncSession, bale_id: int, academic_year_id: str) -> int:
    return int(await session.scalar(
        select(func.count(V2Task.id))
        .join(V2TaskAssignment, V2TaskAssignment.task_id == V2Task.id)
        .where(
            V2Task.academic_year_id == academic_year_id,
            V2Task.status.in_(["OPEN", "IN_PROGRESS"]),
            V2TaskAssignment.user_id == bale_id,
            V2TaskAssignment.staff_status.in_(["AWAITING", "ACCEPTED"]),
        )
    ) or 0)


async def list_assigned_tasks(session: AsyncSession, bale_id: int, academic_year_id: str) -> list[tuple[V2Task, V2TaskAssignment]]:
    rows = await session.execute(
        select(V2Task, V2TaskAssignment)
        .join(V2TaskAssignment, V2TaskAssignment.task_id == V2Task.id)
        .where(V2Task.academic_year_id == academic_year_id, V2TaskAssignment.user_id == bale_id)
        .order_by(V2Task.deadline_jalali.asc(), V2Task.id.asc())
    )
    return list(rows.all())


def render_task_page(task: V2Task, assignment: V2TaskAssignment, current: int, total: int) -> str:
    letter = f"\n📨 **نامه اندیکاتور:** #{task.indicator_letter_id}" if task.indicator_letter_id else ""
    return (
        "📝 **امور ارجاعی مأموریت‌ها**\n"
        f"_پرونده {current} از {total}_\n\n"
        "---\n"
        f"📌 **عنوان:** {task.title}\n"
        f"📅 **مهلت:** {task.deadline_jalali}\n"
        f"📊 **وضعیت کل:** {task.status}\n"
        f"👤 **وضعیت شما:** {assignment.staff_status}"
        f"{letter}\n\n"
        f"💬 **شرح:** {task.description}\n"
        "---"
    )


async def mark_task_read(session: AsyncSession, task_id: int, bale_id: int) -> V2TaskAssignment | None:
    assignment = await session.get(V2TaskAssignment, {"task_id": task_id, "user_id": bale_id})
    if assignment is None:
        return None
    if assignment.read_at is None:
        assignment.read_at = datetime.utcnow()
    if assignment.staff_status == "AWAITING":
        assignment.staff_status = "ACCEPTED"
    await session.commit()
    return assignment


async def save_task_report(session: AsyncSession, task_id: int, bale_id: int, report: str, done: bool = True) -> V2TaskAssignment | None:
    assignment = await session.get(V2TaskAssignment, {"task_id": task_id, "user_id": bale_id})
    if assignment is None:
        return None
    assignment.staff_report = report
    assignment.staff_status = "DONE" if done else "ACCEPTED"
    if done:
        remaining = int(await session.scalar(
            select(func.count(V2TaskAssignment.user_id)).where(
                V2TaskAssignment.task_id == task_id,
                V2TaskAssignment.staff_status != "DONE",
            )
        ) or 0)
        task = await session.get(V2Task, task_id)
        if task is not None and remaining == 0:
            task.status = "COMPLETED"
    await session.commit()
    return assignment


async def list_letters(session: AsyncSession, academic_year_id: str, letter_type: str | None = None) -> list[V2IndicatorLetter]:
    query = select(V2IndicatorLetter).where(V2IndicatorLetter.academic_year_id == academic_year_id)
    if letter_type is not None:
        query = query.where(V2IndicatorLetter.letter_type == letter_type)
    rows = await session.execute(query.order_by(V2IndicatorLetter.letter_date_jalali.desc(), V2IndicatorLetter.id.desc()))
    return list(rows.scalars().all())


def render_letter_page(letter: V2IndicatorLetter, current: int, total: int) -> str:
    file_text = letter.bale_file_id or "بدون فایل"
    return (
        "📨 **دفتر اندیکاتور و مکاتبات**\n"
        f"_پرونده {current} از {total}_\n\n"
        "---\n"
        f"🔢 **شماره اندیکاتور:** {letter.indicator_number}\n"
        f"📂 **نوع نامه:** {letter.letter_type}\n"
        f"🏢 **مبدأ/مقصد:** {letter.origin_destination}\n"
        f"📌 **موضوع:** {letter.subject}\n"
        f"📅 **تاریخ:** {letter.letter_date_jalali}\n"
        f"📎 **فایل بله:** {file_text}\n"
        "---"
    )

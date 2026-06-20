from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import Student, Ticket, User

PENDING_REGISTRATION_STATUSES = ["AWAITING_DOCUMENTS", "PENDING_OFFICER_REVIEW", "AWAITING_MEDU_CODE", "PENDING_CAPACITY"]


async def count_pending_registration(session: AsyncSession, academic_year_id: str) -> int:
    return int(await session.scalar(
        select(func.count(Student.id)).where(
            Student.academic_year_id == academic_year_id,
            Student.registration_status.in_(PENDING_REGISTRATION_STATUSES),
        )
    ) or 0)


async def list_registration_room(session: AsyncSession, academic_year_id: str) -> list[Student]:
    rows = await session.execute(
        select(Student)
        .where(Student.academic_year_id == academic_year_id, Student.registration_status.in_(PENDING_REGISTRATION_STATUSES))
        .order_by(Student.created_at.asc(), Student.id.asc())
    )
    return list(rows.scalars().all())


async def twin_note(session: AsyncSession, student: Student) -> str:
    siblings = list((await session.execute(
        select(Student).where(
            Student.id != student.id,
            Student.parent_user_id == student.parent_user_id,
            Student.academic_year_id == student.academic_year_id,
            Student.target_grade == student.target_grade,
        )
    )).scalars().all()) if student.parent_user_id is not None else []
    if siblings:
        return f"این دانش‌آموز دارای {len(siblings)} پرونده هم‌خانواده در همین پایه است."
    return "مورد خاصی ثبت نشده است."


async def render_registration_page(session: AsyncSession, student: Student, current: int, total: int) -> str:
    note = await twin_note(session, student)
    student_type = "جدیدالورود" if student.student_type == "new" else "میان‌پایه/بازگشتی"
    return (
        "👥 **صفحه بررسی مدارک متقاضیان (ثبت‌نام)**\n"
        f"_پرونده {current} از {total}_\n\n"
        "---\n"
        f"👤 **نام دانش‌آموز:** {student.full_name}\n"
        f"🆔 **کد ملی:** {student.national_id}\n"
        f"🏫 **پایه تحصیلی:** {student.target_grade} ({student_type})\n"
        f"📑 **وضعیت مدرک:** {student.registration_status}\n"
        f"🎯 **وضعیت فیلتر:** {student.eligibility_status}\n\n"
        f"💬 **یادداشت سیستم:** {note}\n"
        "---"
    )

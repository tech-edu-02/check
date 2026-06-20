from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import DisciplinePoint, Student


async def grant_periodic_points(session: AsyncSession, academic_year_id: str, staff_user_id: int, points: int, reason: str) -> int:
    students = list((await session.execute(select(Student).where(Student.academic_year_id == academic_year_id))).scalars().all())
    for student in students:
        student.positive_points_balance += points
        session.add(DisciplinePoint(
            academic_year_id=academic_year_id,
            student_id=student.id,
            staff_user_id=staff_user_id,
            points_delta=points,
            reason=reason,
            is_incentive_deprivation=False,
        ))
    await session.commit()
    return len(students)


async def deprive_incentive_points(session: AsyncSession, academic_year_id: str, student_id: int, staff_user_id: int, points: int, reason: str) -> Student:
    student = await session.get(Student, student_id)
    if student is None or student.academic_year_id != academic_year_id:
        raise ValueError("دانش‌آموز در سال تحصیلی فعال پیدا نشد.")
    delta = -abs(points)
    student.positive_points_balance = max(0, student.positive_points_balance + delta)
    session.add(DisciplinePoint(
        academic_year_id=academic_year_id,
        student_id=student.id,
        staff_user_id=staff_user_id,
        points_delta=delta,
        reason=reason,
        is_incentive_deprivation=True,
    ))
    await session.commit()
    return student

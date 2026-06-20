import asyncio
from aiogram import Bot
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.enums import Role
from src.database.models import BroadcastJob, Student, User
from src.schemas import BroadcastRequest


def render_template(template: str, student: Student | None, user: User) -> str:
    return template.replace("{student_name}", student.full_name if student is not None else user.full_name).replace(
        "{father_name}", student.father_name if student is not None else ""
    )


async def run_broadcast(session: AsyncSession, bot: Bot, request: BroadcastRequest) -> BroadcastJob:
    job = BroadcastJob(**request.model_dump(mode="json"))
    session.add(job)
    await session.flush()
    if request.target_role == Role.PARENT:
        recipients = list((await session.execute(select(User, Student).join(Student, Student.parent_user_id == User.id).where(Student.academic_year_id == request.academic_year_id))).all())
    else:
        users = list((await session.execute(select(User).where(User.role == request.target_role.value))).scalars().all())
        recipients = [(user, None) for user in users]
    job.total_count = len(recipients)
    await session.commit()

    for user, student in recipients:
        try:
            await bot.send_message(chat_id=user.bale_id, text=render_template(request.text_template, student, user))
            job.sent_count += 1
        except Exception:
            job.failed_count += 1
        await session.commit()
        await asyncio.sleep(settings.broadcast_sleep_seconds)
    return job

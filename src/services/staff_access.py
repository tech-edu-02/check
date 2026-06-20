from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.enums import Role
from src.database.models import Staff, User
from src.services.academic_years import active_year_for_user


async def resolve_staff_context(session: AsyncSession, bale_id: int, allowed_roles: set[str]) -> tuple[User, str, str] | None:
    user = (await session.execute(select(User).where(User.bale_id == bale_id))).scalar_one_or_none()
    if user is None:
        return None
    year_id = await active_year_for_user(session, user)
    if year_id is None:
        return None
    if user.role in allowed_roles or user.role == Role.ADMIN.value:
        return user, year_id, user.role
    staff = (await session.execute(
        select(Staff).where(Staff.user_id == user.id, Staff.academic_year_id == year_id, Staff.role.in_(allowed_roles))
    )).scalar_one_or_none()
    if staff is None:
        return None
    return user, year_id, staff.role

import jdatetime
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import AcademicYear, User

_active_year_cache: dict[int, str] = {}


def make_year_dates(year_id: str) -> tuple[str, str]:
    start_year, end_year = year_id.split("-")
    return f"{start_year}/07/01", f"{end_year}/06/31"


def current_jalali_date() -> str:
    today = jdatetime.date.today()
    return f"{today.year:04d}/{today.month:02d}/{today.day:02d}"


async def create_academic_year(session: AsyncSession, year_id: str, registration_open: bool) -> AcademicYear:
    starts_on, ends_on = make_year_dates(year_id)
    existing = await session.get(AcademicYear, year_id)
    if existing is not None:
        existing.registration_open = registration_open
        await session.commit()
        return existing
    year = AcademicYear(year_id=year_id, is_active=False, registration_open=registration_open, starts_on_jalali=starts_on, ends_on_jalali=ends_on)
    session.add(year)
    await session.commit()
    return year


async def set_active_year(session: AsyncSession, year_id: str) -> AcademicYear:
    year = await session.get(AcademicYear, year_id)
    if year is None:
        starts_on, ends_on = make_year_dates(year_id)
        year = AcademicYear(year_id=year_id, is_active=True, registration_open=False, starts_on_jalali=starts_on, ends_on_jalali=ends_on)
        session.add(year)
    await session.execute(update(AcademicYear).values(is_active=False))
    year.is_active = True
    await session.commit()
    return year


async def get_system_active_year(session: AsyncSession) -> str | None:
    result = await session.execute(select(AcademicYear).where(AcademicYear.is_active.is_(True)).limit(1))
    year = result.scalar_one_or_none()
    return year.year_id if year is not None else None


async def list_academic_years(session: AsyncSession) -> list[AcademicYear]:
    result = await session.execute(select(AcademicYear).order_by(AcademicYear.year_id.desc()))
    return list(result.scalars().all())


async def active_year_for_user(session: AsyncSession, user: User) -> str | None:
    if user.id in _active_year_cache:
        return _active_year_cache[user.id]
    if user.active_academic_year_id is not None:
        _active_year_cache[user.id] = user.active_academic_year_id
        return user.active_academic_year_id
    active = await get_system_active_year(session)
    if active is not None:
        _active_year_cache[user.id] = active
    return active


async def set_user_active_year(session: AsyncSession, user: User, year_id: str) -> None:
    user.active_academic_year_id = year_id
    _active_year_cache[user.id] = year_id
    await session.commit()

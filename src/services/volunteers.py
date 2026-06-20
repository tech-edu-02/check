from datetime import datetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.database.models import V2Volunteer


async def active_temporary_role(session: AsyncSession, bale_id: int) -> str | None:
    volunteer = (await session.execute(
        select(V2Volunteer)
        .where(
            V2Volunteer.user_id == bale_id,
            V2Volunteer.status == "APPROVED",
            V2Volunteer.temporary_role.is_not(None),
            V2Volunteer.access_expires_at.is_not(None),
            V2Volunteer.access_expires_at > datetime.utcnow(),
        )
        .order_by(V2Volunteer.access_expires_at.desc())
        .limit(1)
    )).scalar_one_or_none()
    return volunteer.temporary_role if volunteer is not None else None

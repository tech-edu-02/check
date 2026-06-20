from datetime import datetime, timedelta, timezone
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.enums import Role, TicketStatus
from src.database.models import Staff, Ticket, TicketLog


async def recompute_staff_kpis(session: AsyncSession, academic_year_id: str) -> list[Staff]:
    staff_rows = list((await session.execute(select(Staff).where(Staff.academic_year_id == academic_year_id))).scalars().all())
    since = datetime.now(timezone.utc) - timedelta(days=30)
    for staff in staff_rows:
        handled = await session.scalar(select(func.count(TicketLog.id)).where(TicketLog.actor_user_id == staff.user_id, TicketLog.created_at >= since))
        open_assigned = await session.scalar(select(func.count(Ticket.id)).where(Ticket.academic_year_id == academic_year_id, Ticket.assigned_role == staff.role, Ticket.status == TicketStatus.OPEN.value))
        response_score = min(60, int(handled or 0) * 6)
        backlog_score = max(0, 25 - int(open_assigned or 0) * 2)
        completion_score = 15 if staff.role in {Role.TEACHER.value, Role.EXECUTIVE.value} else 10
        staff.monthly_kpi_score = response_score + backlog_score + completion_score
        staff.reward_prompted = staff.monthly_kpi_score >= 80
    await session.commit()
    return staff_rows

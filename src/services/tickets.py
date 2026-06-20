from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.enums import Role, TicketStatus
from src.database.models import Student, Ticket, TicketLog, User
from src.schemas import TicketAction, TicketCreate


async def create_ticket(session: AsyncSession, payload: TicketCreate) -> Ticket:
    if payload.student_id is not None and payload.parent_user_id is not None:
        student = await session.get(Student, payload.student_id)
        if student is None or student.parent_user_id != payload.parent_user_id:
            raise ValueError("دانش‌آموز انتخاب‌شده به این حساب والد تعلق ندارد.")
    ticket = Ticket(**payload.model_dump(mode="json"))
    session.add(ticket)
    await session.flush()
    session.add(TicketLog(ticket_id=ticket.id, actor_user_id=payload.parent_user_id, action="CREATE", note=payload.body))
    await session.commit()
    return ticket


async def list_inbox(session: AsyncSession, academic_year_id: str, role: Role, ticket_type: str | None = None) -> list[Ticket]:
    query = select(Ticket).where(Ticket.academic_year_id == academic_year_id, Ticket.assigned_role == role.value)
    query = query.where(Ticket.status.in_([TicketStatus.OPEN.value, TicketStatus.REROUTED.value, TicketStatus.NEEDS_PERMIT.value]))
    if ticket_type is not None:
        query = query.where(Ticket.ticket_type == ticket_type)
    rows = await session.execute(query.order_by(Ticket.created_at.asc()))
    return list(rows.scalars().all())


async def apply_ticket_action(session: AsyncSession, action: TicketAction) -> Ticket:
    ticket = await session.get(Ticket, action.ticket_id)
    if ticket is None:
        raise ValueError("تیکت پیدا نشد.")
    ticket.status = action.new_status.value
    if action.assigned_role is not None:
        ticket.assigned_role = action.assigned_role.value
    if action.commission_vote_number is not None:
        ticket.commission_vote_number = action.commission_vote_number
    session.add(TicketLog(ticket_id=ticket.id, actor_user_id=action.actor_user_id, action=action.action, note=action.note or action.new_status.value))
    await session.commit()
    return ticket


async def users_for_role(session: AsyncSession, role: Role) -> list[User]:
    rows = await session.execute(select(User).where(User.role == role.value))
    return list(rows.scalars().all())

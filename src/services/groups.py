from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.enums import GroupStatus
from src.database.models import Group, GroupMember
from src.schemas import GroupCreate


async def initiate_group(session: AsyncSession, payload: GroupCreate) -> Group:
    group = Group(**payload.model_dump(mode="json"), status=GroupStatus.INITIATED.value)
    session.add(group)
    await session.flush()
    session.add(GroupMember(group_id=group.id, student_id=payload.leader_student_id, added_by_user_id=payload.teacher_user_id))
    await session.commit()
    return group


async def open_group_for_leader(session: AsyncSession, group_id: int) -> Group:
    group = await session.get(Group, group_id)
    if group is None:
        raise ValueError("گروه پیدا نشد.")
    if group.status == GroupStatus.LOCKED.value:
        raise ValueError("گروه قفل است.")
    group.status = GroupStatus.EDITING.value
    await session.commit()
    return group


async def add_group_member(session: AsyncSession, group_id: int, student_id: int, added_by_user_id: int) -> GroupMember:
    group = await session.get(Group, group_id)
    if group is None:
        raise ValueError("گروه پیدا نشد.")
    if group.status != GroupStatus.EDITING.value:
        raise ValueError("افزودن عضو فقط در وضعیت ویرایش مجاز است.")
    existing = (await session.execute(select(GroupMember).where(GroupMember.group_id == group_id, GroupMember.student_id == student_id))).scalar_one_or_none()
    if existing is not None:
        return existing
    member = GroupMember(group_id=group_id, student_id=student_id, added_by_user_id=added_by_user_id)
    session.add(member)
    await session.commit()
    return member


async def lock_group(session: AsyncSession, group_id: int, teacher_user_id: int) -> Group:
    group = await session.get(Group, group_id)
    if group is None:
        raise ValueError("گروه پیدا نشد.")
    if group.teacher_user_id != teacher_user_id:
        raise PermissionError("فقط دبیر همان گروه مجاز است.")
    group.status = GroupStatus.LOCKED.value
    await session.commit()
    return group


async def reset_term2_group(session: AsyncSession, group_id: int, teacher_user_id: int, keep_locked: bool) -> Group:
    group = await session.get(Group, group_id)
    if group is None:
        raise ValueError("گروه پیدا نشد.")
    if group.teacher_user_id != teacher_user_id:
        raise PermissionError("فقط دبیر همان گروه مجاز است.")
    group.term = 2
    if keep_locked:
        group.status = GroupStatus.LOCKED.value
    else:
        await session.execute(delete(GroupMember).where(GroupMember.group_id == group.id, GroupMember.student_id != group.leader_student_id))
        group.status = GroupStatus.EDITING.value
    await session.commit()
    return group

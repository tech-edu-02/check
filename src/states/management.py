from aiogram.fsm.state import State, StatesGroup


class StaffStates(StatesGroup):
    waiting_for_defect_reason = State()
    waiting_for_task_report = State()
    waiting_for_letter_reply = State()


class ManagementStates(StatesGroup):
    waiting_for_volunteer_expiry = State()
    waiting_for_mandate_details = State()
    waiting_for_broadcast_message = State()
    waiting_for_staff_phone = State()

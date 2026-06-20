from pydantic import BaseModel, Field

from src.enums import EligibilityStatus, GroupStatus, Role, TicketStatus, TicketType


class AcademicYearCreate(BaseModel):
    year_id: str = Field(pattern=r"^\d{4}-\d{4}$")
    registration_open: bool = False


class StudentRegistrationPayload(BaseModel):
    academic_year_id: str
    parent_bale_id: int | None = None
    student_full_name: str
    father_name: str
    national_id: str
    birth_date_jalali: str = Field(pattern=r"^\d{4}/\d{2}/\d{2}$")
    target_grade: int = Field(ge=7, le=9)
    registration_date_jalali: str = Field(pattern=r"^\d{4}/\d{2}/\d{2}$")
    is_transfer: bool = False
    has_skipped_grade: bool = False
    late_permit_number: str | None = None
    commission_vote_number: str | None = None
    address: str | None = None
    previous_school: str | None = None
    student_type: str = "new"
    is_target_school_verified: bool = True
    porsline_response_id: str | None = None


class EligibilityResult(BaseModel):
    status: EligibilityStatus
    age_years: int
    anchor_date_jalali: str
    requires_late_permit: bool
    requires_commission_vote: bool
    reasons: list[str]


class TicketCreate(BaseModel):
    academic_year_id: str
    ticket_type: TicketType
    title: str
    body: str
    parent_user_id: int | None = None
    student_id: int | None = None
    attachment_url: str | None = None
    porsline_response_id: str | None = None
    assigned_role: Role = Role.EXECUTIVE


class TicketAction(BaseModel):
    ticket_id: int
    actor_user_id: int
    action: str
    note: str = ""
    new_status: TicketStatus
    assigned_role: Role | None = None
    commission_vote_number: str | None = None


class GroupCreate(BaseModel):
    academic_year_id: str
    teacher_user_id: int
    class_name: str
    subject: str
    term: int = Field(default=1, ge=1, le=2)
    leader_student_id: int


class GroupRead(BaseModel):
    id: int
    status: GroupStatus
    class_name: str
    subject: str
    term: int


class PorslineWebhookPayload(BaseModel):
    form_id: int | None = None
    form_title: str | None = None
    answers: dict | None = None
    hidden_fields: dict | None = None
    form_type: str | None = None
    response_id: str | None = None
    academic_year_id: str | None = None
    parent_bale_id: int | None = None
    user_id: int | None = None
    student_id: int | None = None
    student_full_name: str | None = None
    father_name: str | None = None
    national_id: str | None = None
    birth_date_jalali: str | None = None
    target_grade: int | None = None
    registration_date_jalali: str | None = None
    is_transfer: bool = False
    has_skipped_grade: bool = False
    late_permit_number: str | None = None
    commission_vote_number: str | None = None
    address: str | None = None
    request_title: str | None = None
    request_body: str | None = None
    attachment_url: str | None = None
    skills: str | None = None
    msg_id: int | None = None
    student_type: str = "new"
    previous_school: str | None = None
    is_target_school_verified: bool = True


class BroadcastRequest(BaseModel):
    academic_year_id: str
    creator_user_id: int
    text_template: str
    target_role: Role = Role.PARENT

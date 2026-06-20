from datetime import datetime
from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.enums import EligibilityStatus, GroupStatus, Role, TicketStatus, TicketType
from src.database.connection import Base


class AcademicYear(Base):
    __tablename__ = "v2_academic_years"

    year_id: Mapped[str] = mapped_column(String(9), primary_key=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    registration_open: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    starts_on_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    ends_on_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class User(Base):
    __tablename__ = "v2_users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    bale_id: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default=Role.GUEST.value, nullable=False)
    phone: Mapped[str | None] = mapped_column(String(32))
    active_academic_year_id: Mapped[str | None] = mapped_column(ForeignKey("v2_academic_years.year_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    students: Mapped[list["Student"]] = relationship(back_populates="parent", cascade="all, delete-orphan")


class AppointmentSlot(Base):
    __tablename__ = "v2_appointment_slots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), nullable=False)
    date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    time_slot: Mapped[str] = mapped_column(String(20), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    remaining_capacity: Mapped[int] = mapped_column(Integer, nullable=False)

    students: Mapped[list["Student"]] = relationship(back_populates="appointment_slot")


class Staff(Base):
    __tablename__ = "v2_staff"
    __table_args__ = (UniqueConstraint("academic_year_id", "user_id", name="v2_uq_staff_year_user"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    monthly_kpi_score: Mapped[float] = mapped_column(Float, default=0, nullable=False)
    reward_prompted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Student(Base):
    __tablename__ = "v2_students"
    __table_args__ = (UniqueConstraint("academic_year_id", "national_id", name="v2_uq_student_year_national"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    parent_user_id: Mapped[int | None] = mapped_column(ForeignKey("v2_users.id", ondelete="CASCADE"))
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    father_name: Mapped[str] = mapped_column(String(120), nullable=False)
    national_id: Mapped[str] = mapped_column(String(20), nullable=False)
    birth_date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    target_grade: Mapped[int] = mapped_column(Integer, nullable=False)
    is_transfer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    has_skipped_grade: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    late_permit_number: Mapped[str | None] = mapped_column(String(80))
    commission_vote_number: Mapped[str | None] = mapped_column(String(80))
    eligibility_status: Mapped[str] = mapped_column(String(40), default=EligibilityStatus.NORMAL.value, nullable=False)
    address: Mapped[str | None] = mapped_column(Text)
    hedayat_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    positive_points_balance: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    student_type: Mapped[str] = mapped_column(String(20), default="new", nullable=False)
    registration_status: Mapped[str] = mapped_column(String(50), default="AWAITING_FORM_1", nullable=False)
    previous_school: Mapped[str | None] = mapped_column(String(160))
    medu_tracking_code: Mapped[str | None] = mapped_column(String(50))
    visit_date: Mapped[str | None] = mapped_column(String(10))
    appointment_slot_id: Mapped[int | None] = mapped_column(ForeignKey("v2_appointment_slots.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    parent: Mapped[User | None] = relationship(back_populates="students")
    appointment_slot: Mapped[AppointmentSlot | None] = relationship(back_populates="students")


class Ticket(Base):
    __tablename__ = "v2_tickets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    student_id: Mapped[int | None] = mapped_column(ForeignKey("v2_students.id"))
    parent_user_id: Mapped[int | None] = mapped_column(ForeignKey("v2_users.id", ondelete="CASCADE"))
    assigned_role: Mapped[str] = mapped_column(String(32), default=Role.EXECUTIVE.value, nullable=False)
    ticket_type: Mapped[str] = mapped_column(String(40), default=TicketType.REGISTRATION.value, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=TicketStatus.OPEN.value, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    attachment_url: Mapped[str | None] = mapped_column(Text)
    porsline_response_id: Mapped[str | None] = mapped_column(String(120), index=True)
    commission_vote_number: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    logs: Mapped[list["TicketLog"]] = relationship(back_populates="ticket")


class TicketLog(Base):
    __tablename__ = "v2_ticket_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("v2_tickets.id"), index=True, nullable=False)
    actor_user_id: Mapped[int | None] = mapped_column(ForeignKey("v2_users.id"))
    action: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    ticket: Mapped[Ticket] = relationship(back_populates="logs")


class Group(Base):
    __tablename__ = "v2_groups"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    teacher_user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)
    class_name: Mapped[str] = mapped_column(String(80), nullable=False)
    subject: Mapped[str] = mapped_column(String(80), nullable=False)
    term: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default=GroupStatus.INITIATED.value, nullable=False)
    leader_student_id: Mapped[int] = mapped_column(ForeignKey("v2_students.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class GroupMember(Base):
    __tablename__ = "v2_group_members"
    __table_args__ = (UniqueConstraint("group_id", "student_id", name="v2_uq_group_member"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("v2_groups.id"), index=True, nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("v2_students.id"), nullable=False)
    added_by_user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)


class DisciplinePoint(Base):
    __tablename__ = "v2_discipline_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    student_id: Mapped[int] = mapped_column(ForeignKey("v2_students.id"), nullable=False)
    staff_user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)
    points_delta: Mapped[int] = mapped_column(Integer, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    is_incentive_deprivation: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ClericActivity(Base):
    __tablename__ = "v2_cleric_activities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    cleric_user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)
    activity_date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    hours: Mapped[float] = mapped_column(Float, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class BroadcastJob(Base):
    __tablename__ = "v2_broadcast_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), nullable=False)
    creator_user_id: Mapped[int] = mapped_column(ForeignKey("v2_users.id"), nullable=False)
    text_template: Mapped[str] = mapped_column(Text, nullable=False)
    target_role: Mapped[str] = mapped_column(String(32), default=Role.PARENT.value, nullable=False)
    total_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    sent_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    failed_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class V2IndicatorLetter(Base):
    __tablename__ = "v2_indicator_letters"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    indicator_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    letter_type: Mapped[str] = mapped_column(String(20), nullable=False)
    origin_destination: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    letter_date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    bale_file_id: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    tasks: Mapped[list["V2Task"]] = relationship(back_populates="indicator_letter")


class V2Task(Base):
    __tablename__ = "v2_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    deadline_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="OPEN", nullable=False)
    indicator_letter_id: Mapped[int | None] = mapped_column(ForeignKey("v2_indicator_letters.id"))
    reminder_days_before: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    indicator_letter: Mapped[V2IndicatorLetter | None] = relationship(back_populates="tasks")
    assignments: Mapped[list["V2TaskAssignment"]] = relationship(back_populates="task", cascade="all, delete-orphan")


class V2TaskAssignment(Base):
    __tablename__ = "v2_task_assignments"

    task_id: Mapped[int] = mapped_column(ForeignKey("v2_tasks.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    staff_status: Mapped[str] = mapped_column(String(20), default="AWAITING", nullable=False)
    staff_report: Mapped[str | None] = mapped_column(Text)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    task: Mapped[V2Task] = relationship(back_populates="assignments")


class V2Volunteer(Base):
    __tablename__ = "v2_volunteers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(BigInteger, index=True, nullable=False)
    skills_category: Mapped[str] = mapped_column(String(50), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="PENDING", nullable=False)
    temporary_role: Mapped[str | None] = mapped_column(String(50))
    access_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class V2OfficialMandate(Base):
    __tablename__ = "v2_official_mandates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), index=True, nullable=False)
    mandate_type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    start_date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    end_date_jalali: Mapped[str] = mapped_column(String(10), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", nullable=False)
    indicator_letter_id: Mapped[int | None] = mapped_column(ForeignKey("v2_indicator_letters.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    indicator_letter: Mapped[V2IndicatorLetter | None] = relationship()
    assignments: Mapped[list["V2MandateAssignment"]] = relationship(back_populates="mandate", cascade="all, delete-orphan")


class V2MandateAssignment(Base):
    __tablename__ = "v2_mandate_assignments"

    mandate_id: Mapped[int] = mapped_column(ForeignKey("v2_official_mandates.id"), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=datetime.utcnow, nullable=False)

    mandate: Mapped[V2OfficialMandate] = relationship(back_populates="assignments")


class V2RegistrationGate(Base):
    __tablename__ = "v2_registration_gate"

    academic_year_id: Mapped[str] = mapped_column(ForeignKey("v2_academic_years.year_id"), primary_key=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    grade_7_cap: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    grade_8_cap: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    grade_9_cap: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

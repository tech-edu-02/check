import jdatetime
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.enums import EligibilityStatus, Role, TicketType
from src.database.models import AppointmentSlot, Student, Ticket, User
from src.schemas import EligibilityResult, StudentRegistrationPayload

_MIN_MAX_BY_GRADE = {7: (12, 14), 8: (13, 15), 9: (14, 16)}


def _parse_jalali(value: str) -> jdatetime.date:
    year, month, day = [int(part) for part in value.split("/")]
    return jdatetime.date(year, month, day)


def _age_on_anchor(birth_date: jdatetime.date, anchor: jdatetime.date) -> int:
    years = anchor.year - birth_date.year
    if (anchor.month, anchor.day) < (birth_date.month, birth_date.day):
        years -= 1
    return years


def evaluate_student_eligibility(payload: StudentRegistrationPayload) -> EligibilityResult:
    start_year = int(payload.academic_year_id.split("-")[0])
    anchor = jdatetime.date(start_year, 7, 1)
    birth_date = _parse_jalali(payload.birth_date_jalali)
    registration_date = _parse_jalali(payload.registration_date_jalali)
    min_age, max_age = _MIN_MAX_BY_GRADE[payload.target_grade]
    age_years = _age_on_anchor(birth_date, anchor)
    reasons: list[str] = []
    requires_late_permit = False
    requires_commission_vote = False
    status = EligibilityStatus.NORMAL

    mehr_30 = jdatetime.date(registration_date.year, 7, 30)
    if registration_date > mehr_30 and not payload.is_transfer and not payload.late_permit_number:
        requires_late_permit = True
        status = EligibilityStatus.LATE_PERMIT_REQUIRED
        reasons.append("ثبت‌نام پس از ۳۰ مهر بدون شماره مجوز تأخیر ثبت شده است.")

    if age_years > max_age:
        status = EligibilityStatus.COMMISSION_REQUIRED
        requires_commission_vote = True
        reasons.append("سن دانش‌آموز بالاتر از سقف مجاز پایه است و رأی کمیسیون کبر سن لازم است.")
    elif age_years < min_age:
        age_gap = min_age - age_years
        if age_gap == 1 and payload.has_skipped_grade:
            reasons.append("صغر سن یک‌ساله با جهشی معتبر قابل پذیرش است.")
        else:
            status = EligibilityStatus.COMMISSION_REQUIRED
            requires_commission_vote = True
            if age_gap == 1:
                reasons.append("صغر سن یک‌ساله بدون جهشی نیازمند رأی کمیسیون است.")
            elif payload.has_skipped_grade:
                reasons.append("صغر سن بیش از یک‌سال با جهشی نیازمند رأی کمیسیون قبلی است.")
            else:
                reasons.append("صغر سن بیش از یک‌سال نیازمند رأی کمیسیون است.")

    if requires_commission_vote and not payload.commission_vote_number:
        reasons.append("برای تأیید نهایی باید شماره رأی کمیسیون ثبت شود.")
    if not reasons:
        reasons.append("شرایط سنی و زمانی ثبت‌نام عادی است.")

    return EligibilityResult(
        status=status,
        age_years=age_years,
        anchor_date_jalali=f"{anchor.year:04d}/{anchor.month:02d}/{anchor.day:02d}",
        requires_late_permit=requires_late_permit,
        requires_commission_vote=requires_commission_vote,
        reasons=reasons,
    )


async def upsert_registration(session: AsyncSession, payload: StudentRegistrationPayload) -> tuple[Student, EligibilityResult, Ticket | None]:
    eligibility = evaluate_student_eligibility(payload)
    parent_user = None
    if payload.parent_bale_id is not None:
        parent_user = (await session.execute(select(User).where(User.bale_id == payload.parent_bale_id))).scalar_one_or_none()
        if parent_user is None:
            parent_user = User(bale_id=payload.parent_bale_id, full_name=f"ولی {payload.student_full_name}", role=Role.PARENT.value)
            session.add(parent_user)
            await session.flush()

    student = (await session.execute(select(Student).where(Student.academic_year_id == payload.academic_year_id, Student.national_id == payload.national_id))).scalar_one_or_none()
    if student is None:
        student = Student(
            academic_year_id=payload.academic_year_id,
            parent_user_id=parent_user.id if parent_user is not None else None,
            full_name=payload.student_full_name,
            father_name=payload.father_name,
            national_id=payload.national_id,
            birth_date_jalali=payload.birth_date_jalali,
            target_grade=payload.target_grade,
            previous_school=payload.previous_school,
            student_type=payload.student_type,
        )
        session.add(student)
    student.parent_user_id = parent_user.id if parent_user is not None else student.parent_user_id
    student.father_name = payload.father_name
    student.birth_date_jalali = payload.birth_date_jalali
    student.target_grade = payload.target_grade
    student.previous_school = payload.previous_school
    student.student_type = payload.student_type
    student.is_transfer = payload.is_transfer
    student.has_skipped_grade = payload.has_skipped_grade
    student.late_permit_number = payload.late_permit_number
    student.commission_vote_number = payload.commission_vote_number
    student.eligibility_status = eligibility.status.value
    student.address = payload.address
    if payload.student_type == "returning":
        student.registration_status = "AWAITING_DOCUMENTS"
    elif student.target_grade == 7 and not payload.is_target_school_verified and jdatetime.datetime.now().month < 6:
        student.registration_status = "PENDING_CAPACITY"
    else:
        student.registration_status = "AWAITING_DOCUMENTS"
    await session.flush()

    ticket = None
    if eligibility.status != EligibilityStatus.NORMAL:
        ticket = Ticket(
            academic_year_id=payload.academic_year_id,
            student_id=student.id,
            parent_user_id=student.parent_user_id,
            ticket_type=TicketType.COMMISSION.value if eligibility.requires_commission_vote else TicketType.REGISTRATION.value,
            assigned_role=Role.EXECUTIVE.value,
            title=f"بررسی ثبت‌نام {student.full_name}",
            body="\n".join(eligibility.reasons),
            porsline_response_id=payload.porsline_response_id,
        )
        session.add(ticket)
    await session.commit()
    return student, eligibility, ticket


class RegistrationService:
    @staticmethod
    async def process_form_1_logic(db: AsyncSession, academic_year_id: str, bale_id: int, data: dict, student_type: str) -> Student:
        parent = (await db.execute(select(User).where(User.bale_id == bale_id))).scalar_one_or_none()
        if parent is None:
            parent = User(
                bale_id=bale_id,
                full_name=data.get("parent_name") or f"ولی {data['student_name']}",
                role=Role.GUEST.value,
                active_academic_year_id=academic_year_id,
            )
            db.add(parent)
            await db.flush()

        payload = StudentRegistrationPayload(
            academic_year_id=academic_year_id,
            parent_bale_id=bale_id,
            student_full_name=data["student_name"],
            father_name=data["father_name"],
            national_id=data["national_id"],
            birth_date_jalali=data["birth_date_jalali"],
            target_grade=int(data["target_grade"]),
            registration_date_jalali=data.get("registration_date_jalali") or _today_jalali(),
            previous_school=data.get("previous_school"),
            student_type=student_type,
            is_target_school_verified=_as_bool(data.get("is_target_school_verified", True)),
        )
        student, _, _ = await upsert_registration(db, payload)
        return student

    @staticmethod
    async def process_form_2_logic(db: AsyncSession, student_id: int, parent_bale_id: int | None = None) -> Student:
        student_query = select(Student).where(Student.id == student_id)
        if parent_bale_id is not None:
            student_query = student_query.join(User, Student.parent_user_id == User.id).where(User.bale_id == parent_bale_id)
        student = (await db.execute(student_query)).scalar_one_or_none()
        if student is None:
            raise ValueError("Student record not found.")

        if student.student_type == "returning" or student.target_grade in [8, 9]:
            student.registration_status = "PENDING_OFFICER_REVIEW"
        else:
            student.registration_status = "AWAITING_MEDU_CODE"

        await db.commit()
        return student

    @staticmethod
    async def book_hourly_slot(db: AsyncSession, slot_id: int, student_id: int, parent_bale_id: int | None = None) -> bool:
        slot = (await db.execute(select(AppointmentSlot).where(AppointmentSlot.id == slot_id).with_for_update())).scalar_one_or_none()
        student_query = select(Student).where(Student.id == student_id)
        if parent_bale_id is not None:
            student_query = student_query.join(User, Student.parent_user_id == User.id).where(User.bale_id == parent_bale_id)
        student = (await db.execute(student_query)).scalar_one_or_none()

        if slot is None or slot.remaining_capacity <= 0 or student is None or student.appointment_slot_id is not None:
            return False

        slot.remaining_capacity -= 1
        student.appointment_slot_id = slot.id
        student.registration_status = "APPOINTMENT_BOOKED"
        await db.commit()
        return True

    @staticmethod
    async def save_returning_visit_date(db: AsyncSession, date_str: str, student_id: int, parent_bale_id: int | None = None) -> bool:
        student_query = select(Student).where(Student.id == student_id)
        if parent_bale_id is not None:
            student_query = student_query.join(User, Student.parent_user_id == User.id).where(User.bale_id == parent_bale_id)
        student = (await db.execute(student_query)).scalar_one_or_none()
        if student is None:
            return False

        student.visit_date = date_str
        student.registration_status = "VISIT_DATE_SET"
        await db.commit()
        return True

    @staticmethod
    async def save_medu_tracking_code(db: AsyncSession, parent_bale_id: int, code: str) -> Student | None:
        student = (await db.execute(
            select(Student)
            .join(User, Student.parent_user_id == User.id)
            .where(User.bale_id == parent_bale_id, Student.registration_status == "AWAITING_MEDU_CODE")
            .order_by(Student.created_at.asc())
            .limit(1)
        )).scalar_one_or_none()
        if student is None:
            return None
        student.medu_tracking_code = code
        student.registration_status = "PENDING_OFFICER_REVIEW"
        await db.commit()
        return student


def _today_jalali() -> str:
    now = jdatetime.date.today()
    return f"{now.year:04d}/{now.month:02d}/{now.day:02d}"


def _as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "y", "بله", "بلی"}
    return bool(value)

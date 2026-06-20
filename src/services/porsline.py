from urllib.parse import urlencode

from src.config import settings


def build_prefilled_url(base_url: str, hidden_variables: dict[str, str | int | None]) -> str:
    query = {key: str(value) for key, value in hidden_variables.items() if value is not None and str(value) != ""}
    separator = "&" if "?" in base_url else "?"
    return f"{base_url}{separator}{urlencode(query)}" if query else base_url


def registration_url(
    academic_year_id: str,
    parent_bale_id: int,
    user_id: int | None = None,
    student_id: int | None = None,
    student_type: str = "new",
    msg_id: int | None = None,
) -> str:
    return build_prefilled_url(settings.porsline_registration_url, {
        "academic_year_id": academic_year_id,
        "bale_id": parent_bale_id,
        "parent_bale_id": parent_bale_id,
        "user_id": user_id,
        "student_id": student_id,
        "student_type": student_type,
        "msg_id": msg_id,
        "source": "bale",
    })


def documents_url(
    academic_year_id: str,
    parent_bale_id: int,
    user_id: int | None = None,
    student_id: int | None = None,
    student_type: str = "new",
    msg_id: int | None = None,
) -> str:
    return build_prefilled_url(settings.porsline_documents_url, {
        "academic_year_id": academic_year_id,
        "bale_id": parent_bale_id,
        "parent_bale_id": parent_bale_id,
        "user_id": user_id,
        "student_id": student_id,
        "student_type": student_type,
        "msg_id": msg_id,
        "source": "bale",
    })


def commission_url(academic_year_id: str, parent_bale_id: int, user_id: int | None = None, student_id: int | None = None) -> str:
    return build_prefilled_url(settings.porsline_commission_url, {
        "academic_year_id": academic_year_id,
        "bale_id": parent_bale_id,
        "parent_bale_id": parent_bale_id,
        "user_id": user_id,
        "student_id": student_id,
        "student_type": "commission",
        "source": "bale",
    })


def volunteer_url(academic_year_id: str, parent_bale_id: int, user_id: int | None = None) -> str:
    return build_prefilled_url(settings.porsline_volunteer_url, {
        "academic_year_id": academic_year_id,
        "bale_id": parent_bale_id,
        "parent_bale_id": parent_bale_id,
        "user_id": user_id,
        "source": "bale",
    })

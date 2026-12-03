from typing import Optional, Tuple, Any
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.models.models import RoleEnum

ROLE_ALIASES = {
    "ADMINISTRATOR": RoleEnum.ADMIN.value,
    "HEAD OF DEPARTMENT": RoleEnum.HOD.value,
    "HEAD OF DEPARTMENT (HOD)": RoleEnum.HOD.value,
    "HOD/ADMIN": RoleEnum.HOD.value,
    "FACULTY / STAFF": RoleEnum.FACULTY.value,
    "FACULTY/STAFF": RoleEnum.FACULTY.value,
    "FACULTY / STAFF (TEACHER)": RoleEnum.FACULTY.value,
    "STUDENT / MEMBER": RoleEnum.STUDENT.value,
    "STUDENT/MEMBER": RoleEnum.STUDENT.value,
}

ACCOUNT_TYPE_ALIASES = {
    "ADMIN": "ADMIN",
    "ADMINISTRATOR": "ADMIN",
    "HOD": "HOD",
    "HEAD OF DEPARTMENT": "HOD",
    "HEAD OF DEPARTMENT (HOD)": "HOD",
    "HOD/ADMIN": "HOD",
    "FACULTY": "FACULTY",
    "FACULTY / STAFF": "FACULTY",
    "FACULTY/STAFF": "FACULTY",
    "FACULTY / STAFF (TEACHER)": "FACULTY",
    "STAFF": "FACULTY",
    "TEACHER": "TEACHER",
    "STUDENT": "STUDENT",
    "STUDENT / MEMBER": "STUDENT",
    "STUDENT/MEMBER": "STUDENT",
}

ROLE_MAPPING = {
    "ADMIN": [RoleEnum.ADMIN.value, RoleEnum.PRINCIPAL.value],
    "HOD": [RoleEnum.HOD.value],
    "FACULTY": [
        RoleEnum.FACULTY.value,
        RoleEnum.TEACHER.value,
        RoleEnum.TA.value,
        RoleEnum.STAFF.value,
        RoleEnum.LAB_ASSISTANT.value,
    ],
    "TEACHER": [
        RoleEnum.FACULTY.value,
        RoleEnum.TEACHER.value,
        RoleEnum.TA.value,
        RoleEnum.STAFF.value,
        RoleEnum.LAB_ASSISTANT.value,
    ],
    "STUDENT": [RoleEnum.STUDENT.value, RoleEnum.STUDENT_REP.value],
}


def normalize_email(email: Optional[str]) -> str:
    return (email or "").strip().lower()


def normalize_role(raw_role: Optional[Any]) -> str:
    if raw_role is None:
        return ""
    val = raw_role.value if hasattr(raw_role, "value") else str(raw_role)
    cleaned = " ".join(val.strip().upper().split())
    return ROLE_ALIASES.get(cleaned, cleaned)


def normalize_account_type(raw_account_type: Optional[str]) -> str:
    cleaned = " ".join((raw_account_type or "").strip().upper().split())
    return ACCOUNT_TYPE_ALIASES.get(cleaned, cleaned)


def find_user_by_email(db: Client, raw_email: Optional[str]) -> Tuple[Optional[Any], Optional[dict]]:
    norm_email = normalize_email(raw_email)
    if not norm_email:
        return None, None

    users_ref = db.collection("users")
    docs = list(users_ref.where(filter=FieldFilter("email", "==", norm_email)).limit(1).stream())
    if docs:
        return docs[0], docs[0].to_dict()

    trimmed = (raw_email or "").strip()
    if trimmed and trimmed != norm_email:
        docs = list(users_ref.where(filter=FieldFilter("email", "==", trimmed)).limit(1).stream())
        if docs:
            return docs[0], docs[0].to_dict()

    # Fallback for legacy user records stored with mixed-case or un-trimmed emails
    for doc in users_ref.stream():
        doc_dict = doc.to_dict()
        if normalize_email(doc_dict.get("email")) == norm_email:
            return doc, doc_dict

    return None, None

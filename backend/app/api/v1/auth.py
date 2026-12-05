from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from app.database.session import get_db
from app.schemas.schemas import (
    UserCreate, UserResponse, LoginRequest, LoginResponse,
    EmployeeResponse, EmployeeCreate, EmployeeUpdate, ForgotPasswordRequest
)
from app.models.models import User, RoleEnum
from app.auth.password import get_password_hash, verify_password
from app.auth.jwt import create_access_token
from app.auth.permissions import get_current_active_user, get_current_user, check_role
from app.auth.helpers import (
    normalize_email,
    normalize_role,
    normalize_account_type,
    find_user_by_email,
    ROLE_MAPPING,
)
from app.config.settings import settings
from app.services.email_service import EmailService
from firebase_admin import auth as firebase_auth
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from google.api_core.exceptions import GoogleAPICallError, ResourceExhausted
from app.utils.cache import user_cache
from app.utils.logging import logger

router = APIRouter()


def _verify_firebase_password_fallback(email: str, password: str) -> bool:
    """Verify password against Firebase Auth REST API when configured, e.g. after Firebase password reset."""
    api_key = (settings.FIREBASE_WEB_API_KEY or "").strip()
    if not api_key:
        return False
    try:
        import requests
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={api_key}"
        resp = requests.post(
            url,
            json={"email": email, "password": password, "returnSecureToken": False},
            timeout=10,
        )
        return resp.status_code == 200
    except Exception as e:
        logger.warning(f"Firebase Auth fallback check failed: {type(e).__name__}")
        return False


@router.post("/register", response_model=UserResponse)
def register(user_in: UserCreate, db: Client = Depends(get_db)):
    email = normalize_email(user_in.email)
    users_ref = db.collection("users")

    try:
        existing_snap, _ = find_user_by_email(db, email)
    except (ResourceExhausted, GoogleAPICallError, ConnectionError, TimeoutError, OSError) as e:
        logger.warning(f"Firestore error during registration lookup: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Registration service temporarily unavailable. Please try again shortly.",
        )

    if existing_snap is not None:
        raise HTTPException(status_code=400, detail="Email already registered")

    try:
        hashed_password = get_password_hash(user_in.password)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        fb_user = firebase_auth.create_user(
            email=email,
            password=user_in.password,
            display_name=user_in.name,
        )
    except Exception as e:
        err_msg = str(e)
        if "EMAIL_EXISTS" in err_msg or "already exists" in err_msg.lower():
            raise HTTPException(status_code=400, detail="Email already registered")
        raise HTTPException(status_code=400, detail="Unable to register account with the provided details.")

    user_role = normalize_role(user_in.role)
    user_status = "ACTIVE" if user_role in ["HOD", "ADMIN"] else "PENDING"

    user_data = {
        "id": fb_user.uid,
        "name": user_in.name,
        "email": email,
        "hashed_password": hashed_password,
        "role": user_role,
        "department_id": user_in.department_id,
        "designation": user_in.designation or "Assistant Professor",
        "area_of_interest": user_in.area_of_interest,
        "joining_date": user_in.joining_date or "Not Available",
        "association": user_in.association or "Regular",
        "avatar_url": user_in.avatar_url,
        "status": user_status,
        "email_verified": False,
        "email_verification_sent": False,
    }

    users_ref.document(fb_user.uid).set(user_data)

    # Attempt verification email delivery without falsely marking email_verified=True on failure
    email_sent = False
    try:
        verify_link = firebase_auth.generate_email_verification_link(email)
        delivery = EmailService.send_verification_email(email, verify_link)
        email_sent = bool(delivery and delivery.get("sent"))
    except Exception as e:
        logger.warning(f"Could not generate/send verification email for {email}: {type(e).__name__}")
        email_sent = False

    if email_sent:
        user_data["email_verification_sent"] = True
        try:
            users_ref.document(fb_user.uid).update({"email_verification_sent": True})
        except Exception as e:
            logger.warning(f"Failed to update email_verification_sent for {fb_user.uid}: {e}")
        user_data["message"] = "Registration successful! A verification email has been sent to your college email address."
    else:
        user_data["message"] = (
            "Account created, but we could not send the verification email. "
            "Your email remains unverified until verification is completed."
        )

    return user_data


@router.post("/login", response_model=LoginResponse)
def login(login_in: LoginRequest, db: Client = Depends(get_db)):
    account_type = normalize_account_type(login_in.account_type)
    if not account_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select your account type before signing in.",
        )

    if account_type not in ROLE_MAPPING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid account type selected.",
        )

    norm_email = normalize_email(login_in.email)

    # 1. Fetch user document with limit(1) to avoid excessive Firestore reads
    try:
        user_snap, user_doc = find_user_by_email(db, login_in.email)
    except (ResourceExhausted, GoogleAPICallError, ConnectionError, TimeoutError, OSError) as e:
        logger.warning(f"Database error during login attempt: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again shortly.",
        )

    if not user_snap or not user_doc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = user_doc.get("id", user_snap.id)
    users_ref = db.collection("users")

    # 2. Verify password BEFORE exposing account status/role details
    password_valid = verify_password(login_in.password, user_doc.get("hashed_password"))
    if not password_valid and _verify_firebase_password_fallback(norm_email, login_in.password):
        password_valid = True
        try:
            new_hash = get_password_hash(login_in.password)
            users_ref.document(user_id).update({"hashed_password": new_hash})
            user_doc["hashed_password"] = new_hash
        except Exception as e:
            logger.warning(f"Could not sync Firestore password hash for {user_id}: {e}")

    if not password_valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # 3. Check account status (inactive/deleted)
    account_status = (user_doc.get("status") or "ACTIVE").strip().upper()
    if account_status in ["DELETED", "INACTIVE"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is inactive or has been deactivated. Please contact your institution administrator.",
        )

    # 4. Check email verification requirement when enabled
    verification_required = bool(settings.REQUIRE_EMAIL_VERIFICATION or user_doc.get("email_verification_required"))
    if verification_required:
        is_verified = bool(user_doc.get("email_verified"))
        if not is_verified:
            try:
                fb_user = firebase_auth.get_user(user_id)
                if getattr(fb_user, "email_verified", False):
                    is_verified = True
                    user_doc["email_verified"] = True
                    users_ref.document(user_id).update({"email_verified": True})
            except Exception:
                pass
        if not is_verified:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Email verification required. Please verify your college email address before signing in.",
            )

    # 5. Validate selected account type against actual role
    actual_user_role = normalize_role(user_doc.get("role"))
    allowed_roles = ROLE_MAPPING[account_type]

    if actual_user_role not in allowed_roles:
        role_labels = {
            "ADMIN": "Administrator",
            "PRINCIPAL": "Administrator",
            "HOD": "Head of Department (HOD)",
            "FACULTY": "Faculty / Staff",
            "TEACHER": "Faculty / Staff",
            "TA": "Faculty / Staff",
            "STAFF": "Faculty / Staff",
            "LAB_ASSISTANT": "Faculty / Staff",
            "STUDENT": "Student / Member",
            "STUDENT_REP": "Student / Member",
        }
        actual_label = role_labels.get(actual_user_role, actual_user_role or "Unknown")
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"This account is registered as {actual_label}. Please select the matching account type.",
        )

    # 6. Auto-sync PENDING users whose join request was already approved
    if account_status == "PENDING":
        try:
            requests_ref = db.collection("join_requests")
            req_query = (
                requests_ref.where(filter=FieldFilter("faculty_id", "==", user_id))
                .where(filter=FieldFilter("status", "==", "Approved"))
                .limit(1)
                .stream()
            )
            approved_reqs = list(req_query)
            if approved_reqs:
                req_data = approved_reqs[0].to_dict()
                dept_id = req_data.get("department_id")
                account_status = "ACTIVE"
                user_doc["status"] = "ACTIVE"
                if dept_id:
                    user_doc["department_id"] = dept_id
                users_ref.document(user_id).update({
                    "status": "ACTIVE",
                    "department_id": user_doc.get("department_id"),
                })
        except Exception as e:
            logger.warning(f"Login auto-sync error: {e}")

    user_doc["id"] = user_id
    user_doc["email"] = norm_email
    user_doc["role"] = actual_user_role
    user_doc["status"] = account_status

    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": norm_email}, expires_delta=access_token_expires
    )

    # Prime user cache so subsequent post-login requests do not re-query Firestore
    user_cache.set(norm_email, User(**user_doc), ttl=60)

    user_response = UserResponse(
        id=user_id,
        name=user_doc.get("name", ""),
        email=norm_email,
        role=actual_user_role or RoleEnum.FACULTY,
        department_id=user_doc.get("department_id"),
        designation=user_doc.get("designation", "Assistant Professor"),
        area_of_interest=user_doc.get("area_of_interest"),
        joining_date=user_doc.get("joining_date", "Not Available"),
        association=user_doc.get("association", "Regular"),
        avatar_url=user_doc.get("avatar_url"),
        classroom=user_doc.get("classroom"),
        section=user_doc.get("section"),
        semester=user_doc.get("semester"),
        status=account_status,
        email_verified=user_doc.get("email_verified"),
        email_verification_sent=user_doc.get("email_verification_sent"),
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_response,
    }


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest):
    api_key = (settings.FIREBASE_WEB_API_KEY or "").strip()
    email = normalize_email(req.email)

    if api_key:
        try:
            import requests
            url = f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={api_key}"
            resp = requests.post(url, json={"requestType": "PASSWORD_RESET", "email": email}, timeout=10)

            if resp.status_code != 200:
                error_data = resp.json().get("error", {})
                error_msg = error_data.get("message", "Failed to send password reset email.")
                if "EMAIL_NOT_FOUND" in error_msg:
                    # Do not reveal account existence to unauthenticated callers
                    return {
                        "message": "If an account exists for this email address, a password reset link has been sent."
                    }
                raise HTTPException(status_code=400, detail=error_msg)

            return {
                "message": "If an account exists for this email address, a password reset link has been sent."
            }
        except HTTPException:
            raise
        except Exception as e:
            logger.warning(f"Password reset error: {type(e).__name__}")
            raise HTTPException(status_code=503, detail="Password reset service temporarily unavailable.")

    try:
        reset_link = firebase_auth.generate_password_reset_link(email)
        delivery = EmailService.send_password_reset_email(email, reset_link)
        if not delivery.get("sent"):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Password reset email could not be delivered. Please contact your administrator.",
            )
    except HTTPException:
        raise
    except Exception:
        # Avoid user enumeration when email does not exist
        pass

    return {
        "message": "If an account exists for this email address, a password reset link has been sent."
    }


# Employee / Faculty Management Endpoints
@router.get("/employees", response_model=List[EmployeeResponse])
def list_employees(
    search: Optional[str] = Query(None, alias="q"),
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    users_ref = db.collection("users")
    docs = users_ref.stream()
    employees = []
    for doc in docs:
        data = doc.to_dict()
        # Exclude deleted or inactive members from active directories & assignment dropdowns
        if (data.get("status") or "").upper() in ["DELETED", "INACTIVE"]:
            continue
        if data.get("role"):
            data["role"] = normalize_role(data.get("role"))
        if search:
            q = search.lower()
            name_match = q in data.get("name", "").lower()
            area_match = q in data.get("area_of_interest", "").lower() if data.get("area_of_interest") else False
            desig_match = q in data.get("designation", "").lower() if data.get("designation") else False
            if not (name_match or area_match or desig_match):
                continue
        employees.append(data)
    return employees


@router.get("/employees/{employee_id}", response_model=EmployeeResponse)
def get_employee(
    employee_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    doc_ref = db.collection("users").document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")
    data = doc.to_dict()
    if data.get("role"):
        data["role"] = normalize_role(data.get("role"))
    return data


@router.post("/employees", response_model=EmployeeResponse)
def create_employee(
    employee_in: EmployeeCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD])),
):
    email = normalize_email(employee_in.email)
    existing_snap, _ = find_user_by_email(db, email)
    if existing_snap is not None:
        raise HTTPException(status_code=400, detail="Email already exists")

    pwd = employee_in.password or "Sbjit@123"
    try:
        hashed_password = get_password_hash(pwd)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    try:
        fb_user = firebase_auth.create_user(
            email=email,
            password=pwd,
            display_name=employee_in.name,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    role_val = normalize_role(employee_in.role)
    data = {
        "id": fb_user.uid,
        "name": employee_in.name,
        "email": email,
        "hashed_password": hashed_password,
        "role": role_val,
        "department_id": employee_in.department_id,
        "designation": employee_in.designation or "Assistant Professor",
        "area_of_interest": employee_in.area_of_interest,
        "joining_date": employee_in.joining_date or "Not Available",
        "association": employee_in.association or "Regular",
        "avatar_url": employee_in.avatar_url,
        "status": "ACTIVE",
        "email_verified": False,
    }
    db.collection("users").document(fb_user.uid).set(data)

    # If new employee is an HOD and department_id is assigned, update department's hod_id
    if data["role"] == "HOD" and data.get("department_id"):
        try:
            db.collection("departments").document(data["department_id"]).update({"hod_id": fb_user.uid})
        except Exception as e:
            logger.warning(f"Failed to set hod_id on department {data['department_id']}: {e}")

    # Send welcome email with password
    try:
        EmailService.send_welcome_employee_email(email, employee_in.name, pwd)
    except Exception as e:
        logger.warning(f"Could not send welcome email: {e}")

    return data


@router.put("/employees/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: str,
    employee_update: EmployeeUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD])),
):
    from app.services.employee_lifecycle import sync_employee_name_across_records

    doc_ref = db.collection("users").document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")

    existing_data = doc.to_dict()
    existing_role = normalize_role(existing_data.get("role"))
    existing_dept = existing_data.get("department_id")
    actor_role = (current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)).upper()

    update_data = {k: v for k, v in employee_update.dict(exclude_unset=True).items() if v is not None}
    if "role" in update_data:
        update_data["role"] = normalize_role(update_data["role"])

    # Enforce strict HOD governance: departmental non-admin/non-HOD scope only
    if actor_role == "HOD":
        if existing_role in ("ADMIN", "HOD") and employee_id != current_user.id:
            raise HTTPException(status_code=403, detail="HODs cannot edit Admin or another HOD account.")
        if existing_dept and current_user.department_id and existing_dept != current_user.department_id:
            raise HTTPException(status_code=403, detail="HODs can only edit members within their own department.")
        if "role" in update_data and update_data["role"] in ("ADMIN", "HOD") and update_data["role"] != existing_role:
            raise HTTPException(status_code=403, detail="HODs cannot promote members to HOD or Admin.")
        if "department_id" in update_data and update_data["department_id"] != existing_dept:
            raise HTTPException(status_code=403, detail="HODs cannot transfer members to another department.")

    # Allow Admin/HOD to reset or update employee password (within role bounds above)
    if "password" in update_data and update_data["password"]:
        new_pwd = update_data.pop("password")
        try:
            update_data["hashed_password"] = get_password_hash(new_pwd)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))
        try:
            firebase_auth.update_user(employee_id, password=new_pwd)
        except Exception as e:
            logger.warning(f"Could not update password in Firebase Auth for user {employee_id}: {e}")

    # Synchronize departments.hod_id if role or department changed
    new_role = update_data.get("role", existing_role)
    new_dept_id = update_data.get("department_id", existing_dept)
    if "role" in update_data:
        update_data["is_hod"] = (new_role == "HOD")

    if existing_role == "HOD" and existing_dept and (new_role != "HOD" or new_dept_id != existing_dept):
        try:
            old_dept_doc = db.collection("departments").document(existing_dept).get()
            if old_dept_doc.exists and old_dept_doc.to_dict().get("hod_id") == employee_id:
                db.collection("departments").document(existing_dept).update({"hod_id": None})
        except Exception as e:
            logger.warning(f"Failed clearing old hod_id on department {existing_dept}: {e}")

    if new_role == "HOD" and new_dept_id:
        try:
            db.collection("departments").document(new_dept_id).update({"hod_id": employee_id})
        except Exception as e:
            logger.warning(f"Failed to update hod_id on department {new_dept_id}: {e}")

    doc_ref.update(update_data)
    user_cache.delete(employee_id)
    if existing_data.get("email"):
        user_cache.delete(normalize_email(existing_data.get("email")))

    # Propagate updated display name across open tasks, goals, and milestones
    if "name" in update_data and update_data["name"] != existing_data.get("name"):
        sync_employee_name_across_records(
            db,
            employee_id,
            existing_data.get("name") or "",
            update_data["name"],
        )

    updated_doc = doc_ref.get().to_dict()
    if updated_doc.get("role"):
        updated_doc["role"] = normalize_role(updated_doc.get("role"))
    return updated_doc


@router.delete("/employees/{employee_id}")
def delete_employee(
    employee_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD])),
):
    """
    Admin / HOD member deletion:
    Soft-deletes the member by setting status to 'DELETED' so historical records
    (completed tasks, audits, comments, events) retain historical integrity,
    while reassigning/unassigning active open tasks, active goals/milestones,
    and removing them from active directories and dropdowns.
    """
    from app.services.employee_lifecycle import cascade_employee_deletion

    if employee_id == current_user.id:
        raise HTTPException(status_code=400, detail="Users cannot delete their own account.")

    doc_ref = db.collection("users").document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")

    user_data = doc.to_dict()
    target_role = normalize_role(user_data.get("role"))
    actor_role = (current_user.role.value if hasattr(current_user.role, "value") else str(current_user.role)).upper()

    if actor_role == "HOD":
        if target_role in ("ADMIN", "HOD"):
            raise HTTPException(status_code=403, detail="HODs cannot delete Admin or HOD accounts.")
        if user_data.get("department_id") and current_user.department_id and user_data.get("department_id") != current_user.department_id:
            raise HTTPException(status_code=403, detail="HODs can only remove members within their own department.")

    now_iso = datetime.utcnow().isoformat()

    # Soft delete in Firestore
    doc_ref.update({
        "status": "DELETED",
        "deleted_at": now_iso,
        "deleted_by": current_user.id,
    })

    # If this user was the HOD of a department, clear hod_id so it can be reassigned
    dept_id = user_data.get("department_id")
    if dept_id:
        dept_ref = db.collection("departments").document(dept_id)
        dept_doc = dept_ref.get()
        if dept_doc.exists and dept_doc.to_dict().get("hod_id") == employee_id:
            dept_ref.update({"hod_id": None})

    # Clear user cache (both id and email keys)
    user_cache.delete(employee_id)
    if user_data.get("email"):
        user_cache.delete(normalize_email(user_data.get("email")))

    # Optional: disable in Firebase Auth so they cannot log in
    try:
        firebase_auth.update_user(employee_id, disabled=True)
    except Exception as e:
        logger.warning(f"Could not disable Firebase Auth user {employee_id}: {e}")

    # Cascade cleanup across active tasks, goals, and milestones while preserving completed history
    cascade_summary = cascade_employee_deletion(db, employee_id, user_data, current_user)

    # Log in activity logs
    try:
        db.collection("activity_logs").document().set({
            "user_id": current_user.id,
            "user_name": current_user.name,
            "action": f"Member Deleted: {user_data.get('name')}",
            "category": "user_management",
            "details": f"{actor_role} deleted member {user_data.get('email')} ({target_role})",
            "timestamp": now_iso,
        })
    except Exception:
        pass

    return {
        "message": f"Member {user_data.get('name')} successfully deleted.",
        **cascade_summary,
    }

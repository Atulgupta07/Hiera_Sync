from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status, Query
from typing import List, Optional
from fastapi.security import OAuth2PasswordRequestForm
from app.database.session import get_db
from app.schemas.schemas import (
    UserCreate, UserResponse, LoginRequest, LoginResponse,
    EmployeeResponse, EmployeeCreate, EmployeeUpdate, ForgotPasswordRequest
)
from app.models.models import User, RoleEnum
from app.auth.password import get_password_hash, verify_password
from app.auth.jwt import create_access_token
from app.auth.permissions import get_current_active_user, get_current_user, check_role
from datetime import timedelta
from app.config.settings import settings
import firebase_admin
from firebase_admin import auth as firebase_auth
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from google.api_core.exceptions import GoogleAPICallError, ResourceExhausted
from app.utils.cache import user_cache
from app.utils.logging import logger

router = APIRouter()

@router.post("/register", response_model=UserResponse)
def register(user_in: UserCreate, db: Client = Depends(get_db)):
    users_ref = db.collection('users')
    query = users_ref.where(filter=FieldFilter('email', '==', user_in.email)).stream()
    if list(query):
        raise HTTPException(status_code=400, detail="Email already registered")
    
    try:
        fb_user = firebase_auth.create_user(
            email=user_in.email,
            password=user_in.password,
            display_name=user_in.name
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    hashed_password = get_password_hash(user_in.password)
    
    user_role = user_in.role.value if hasattr(user_in.role, 'value') else str(user_in.role)
    user_status = "ACTIVE" if user_role in ["HOD", "ADMIN"] else "PENDING"
    
    user_data = {
        "id": fb_user.uid,
        "name": user_in.name,
        "email": user_in.email,
        "hashed_password": hashed_password,
        "role": user_role,
        "department_id": user_in.department_id,
        "designation": user_in.designation or "Assistant Professor",
        "area_of_interest": user_in.area_of_interest,
        "joining_date": user_in.joining_date or "Not Available",
        "association": user_in.association or "Regular",
        "avatar_url": user_in.avatar_url,
        "status": user_status
    }
    
    users_ref.document(fb_user.uid).set(user_data)
    
    # Send verification email
    try:
        verify_link = firebase_auth.generate_email_verification_link(user_in.email)
        from app.services.email_service import EmailService
        EmailService.send_verification_email(user_in.email, verify_link)
    except Exception as e:
        print(f"Could not send verification email: {e}")
        
    return user_data

@router.post("/login", response_model=LoginResponse)
def login(login_in: LoginRequest, db: Client = Depends(get_db)):
    # 1. Fetch user document with limit(1) to avoid excessive Firestore reads
    try:
        users_ref = db.collection('users')
        query = users_ref.where(filter=FieldFilter('email', '==', login_in.email)).limit(1).stream()
        users = list(query)
    except (ResourceExhausted, GoogleAPICallError) as e:
        logger.warning(f"Firestore quota exceeded during login attempt: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable. Please try again shortly."
        )
    
    if not users:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    user_doc = users[0].to_dict()

    if user_doc.get("status") in ["DELETED", "INACTIVE"]:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account has been deactivated or deleted. Please contact your institution administrator.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    if not verify_password(login_in.password, user_doc.get("hashed_password", "")):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Validate selected account type against actual role
    account_type = (login_in.account_type or "").strip().upper()
    if not account_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please select your account type before signing in."
        )

    # Explicit role mapping
    role_mapping = {
        "ADMIN": [RoleEnum.ADMIN.value, RoleEnum.PRINCIPAL.value],
        "HOD": [RoleEnum.HOD.value],
        "FACULTY": [RoleEnum.FACULTY.value, RoleEnum.TEACHER.value, RoleEnum.TA.value, RoleEnum.STAFF.value, RoleEnum.LAB_ASSISTANT.value],
        "TEACHER": [RoleEnum.FACULTY.value, RoleEnum.TEACHER.value, RoleEnum.TA.value, RoleEnum.STAFF.value, RoleEnum.LAB_ASSISTANT.value],
        "STUDENT": [RoleEnum.STUDENT.value, RoleEnum.STUDENT_REP.value]
    }

    if account_type not in role_mapping:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid account type selected."
        )

    actual_user_role = (user_doc.get("role") or "").upper()
    allowed_roles = role_mapping[account_type]

    if actual_user_role not in allowed_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The selected account type does not match your account. Please select the correct account type."
        )
    
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": user_doc["email"]}, expires_delta=access_token_expires
    )

    user_id = user_doc.get("id", users[0].id)
    if user_doc.get("status") == "PENDING":
        try:
            requests_ref = db.collection('join_requests')
            req_query = requests_ref.where(filter=FieldFilter('faculty_id', '==', user_id)).where(filter=FieldFilter('status', '==', 'Approved')).limit(1).stream()
            approved_reqs = list(req_query)
            if approved_reqs:
                req_data = approved_reqs[0].to_dict()
                dept_id = req_data.get('department_id')
                user_doc["status"] = "ACTIVE"
                if dept_id:
                    user_doc["department_id"] = dept_id
                users_ref.document(user_id).update({
                    "status": "ACTIVE",
                    "department_id": user_doc["department_id"]
                })
        except Exception as e:
            logger.warning(f"Login auto-sync error: {e}")

    # Prime user cache so subsequent post-login requests do not re-query Firestore
    user_cache.set(user_doc["email"], User(**user_doc), ttl=60)
    
    user_response = UserResponse(
        id=user_id,
        name=user_doc.get("name", ""),
        email=user_doc.get("email", ""),
        role=user_doc.get("role", RoleEnum.FACULTY),
        department_id=user_doc.get("department_id"),
        designation=user_doc.get("designation", "Assistant Professor"),
        area_of_interest=user_doc.get("area_of_interest"),
        joining_date=user_doc.get("joining_date", "Not Available"),
        association=user_doc.get("association", "Regular"),
        avatar_url=user_doc.get("avatar_url"),
        classroom=user_doc.get("classroom"),
        section=user_doc.get("section"),
        semester=user_doc.get("semester"),
        status=user_doc.get("status", "ACTIVE")
    )
    
    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": user_response
    }

@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user

@router.post("/forgot-password")
def forgot_password(req: ForgotPasswordRequest):
    try:
        import requests
        # Use Google Firebase Identity Toolkit to send an official password reset email directly to the user's inbox
        api_key = "AIzaSyBrW1IZBn91ShDdfR0nMU_TKa-v9Nmuykc"
        url = f"https://identitytoolkit.googleapis.com/v1/accounts:sendOobCode?key={api_key}"
        resp = requests.post(url, json={"requestType": "PASSWORD_RESET", "email": req.email}, timeout=10)
        
        if resp.status_code != 200:
            error_data = resp.json().get("error", {})
            error_msg = error_data.get("message", "Failed to send password reset email.")
            if "EMAIL_NOT_FOUND" in error_msg:
                error_msg = "No account found with this email address."
            raise HTTPException(status_code=400, detail=error_msg)

        # Do NOT return the reset link in the response body so that attackers or unauthorized users
        # cannot see or click it on screen. The reset link only goes to the user's email inbox.
        return {
            "message": f"A secure password reset link has been sent to {req.email}. Please check your email inbox to reset your password."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

# Employee / Faculty Management Endpoints
@router.get("/employees", response_model=List[EmployeeResponse])
def list_employees(
    search: Optional[str] = Query(None, alias="q"),
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    users_ref = db.collection('users')
    docs = users_ref.stream()
    employees = []
    for doc in docs:
        data = doc.to_dict()
        # Exclude deleted or inactive members from active directories & assignment dropdowns
        if (data.get("status") or "").upper() in ["DELETED", "INACTIVE"]:
            continue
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
    current_user: User = Depends(get_current_active_user)
):
    doc_ref = db.collection('users').document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")
    return doc.to_dict()

@router.post("/employees", response_model=EmployeeResponse)
def create_employee(
    employee_in: EmployeeCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    users_ref = db.collection('users')
    query = users_ref.where(filter=FieldFilter('email', '==', employee_in.email)).stream()
    if list(query):
        raise HTTPException(status_code=400, detail="Email already exists")
    
    pwd = employee_in.password or "Sbjit@123"
    try:
        fb_user = firebase_auth.create_user(
            email=employee_in.email,
            password=pwd,
            display_name=employee_in.name
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    hashed_password = get_password_hash(pwd)
    data = {
        "id": fb_user.uid,
        "name": employee_in.name,
        "email": employee_in.email,
        "hashed_password": hashed_password,
        "role": employee_in.role.value if hasattr(employee_in.role, 'value') else str(employee_in.role),
        "department_id": employee_in.department_id,
        "designation": employee_in.designation or "Assistant Professor",
        "area_of_interest": employee_in.area_of_interest,
        "joining_date": employee_in.joining_date or "Not Available",
        "association": employee_in.association or "Regular",
        "avatar_url": employee_in.avatar_url,
        "status": "ACTIVE"
    }
    db.collection('users').document(fb_user.uid).set(data)

    # If new employee is an HOD and department_id is assigned, update department's hod_id
    if data["role"] == "HOD" and data.get("department_id"):
        try:
            db.collection('departments').document(data["department_id"]).update({"hod_id": fb_user.uid})
        except Exception as e:
            logger.warning(f"Failed to set hod_id on department {data['department_id']}: {e}")
    
    # Send welcome email with password
    try:
        from app.services.email_service import EmailService
        EmailService.send_welcome_employee_email(employee_in.email, employee_in.name, pwd)
    except Exception as e:
        print(f"Could not send welcome email: {e}")
        
    return data

@router.put("/employees/{employee_id}", response_model=EmployeeResponse)
def update_employee(
    employee_id: str,
    employee_update: EmployeeUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    doc_ref = db.collection('users').document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")
    
    update_data = {k: v for k, v in employee_update.dict(exclude_unset=True).items() if v is not None}
    if "role" in update_data and hasattr(update_data["role"], 'value'):
        update_data["role"] = update_data["role"].value

    # Allow Admin to reset or update employee/HOD password
    if "password" in update_data and update_data["password"]:
        new_pwd = update_data.pop("password")
        update_data["hashed_password"] = get_password_hash(new_pwd)
        try:
            firebase_auth.update_user(employee_id, password=new_pwd)
        except Exception as e:
            logger.warning(f"Could not update password in Firebase Auth for user {employee_id}: {e}")

    # If role changed to HOD or department_id changed, synchronize departments collection
    new_role = update_data.get("role", doc.to_dict().get("role"))
    new_dept_id = update_data.get("department_id", doc.to_dict().get("department_id"))
    if new_role == "HOD" and new_dept_id:
        try:
            db.collection('departments').document(new_dept_id).update({"hod_id": employee_id})
        except Exception as e:
            logger.warning(f"Failed to update hod_id on department {new_dept_id}: {e}")

    doc_ref.update(update_data)
    user_cache.delete(employee_id)
    updated_doc = doc_ref.get().to_dict()
    return updated_doc



@router.delete("/employees/{employee_id}")
def delete_employee(
    employee_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN]))
):
    """
    Admin member deletion:
    Soft-deletes the member by setting status to 'DELETED' so historical records
    (tasks, audits, comments, events) retain full historical integrity and ID references,
    while removing them completely from active lists and task assignment dropdowns.
    Also unbinds department hod_id if this member was the department HOD.
    """
    if employee_id == current_user.id:
        raise HTTPException(status_code=400, detail="Administrators cannot delete their own account.")

    doc_ref = db.collection('users').document(employee_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Employee not found")

    user_data = doc.to_dict()
    now_iso = datetime.utcnow().isoformat()

    # Soft delete in Firestore
    doc_ref.update({
        "status": "DELETED",
        "deleted_at": now_iso,
        "deleted_by": current_user.id
    })

    # If this user was the HOD of a department, clear hod_id so it can be reassigned
    dept_id = user_data.get("department_id")
    if dept_id:
        dept_ref = db.collection('departments').document(dept_id)
        dept_doc = dept_ref.get()
        if dept_doc.exists and dept_doc.to_dict().get("hod_id") == employee_id:
            dept_ref.update({"hod_id": None})

    # Clear user cache
    user_cache.delete(employee_id)

    # Optional: disable in Firebase Auth so they cannot log in
    try:
        firebase_auth.update_user(employee_id, disabled=True)
    except Exception as e:
        logger.warning(f"Could not disable Firebase Auth user {employee_id}: {e}")

    # Log in activity logs
    try:
        db.collection('activity_logs').document().set({
            "user_id": current_user.id,
            "user_name": current_user.name,
            "action": f"Member Deleted: {user_data.get('name')}",
            "category": "user_management",
            "details": f"Admin deleted member {user_data.get('email')} ({user_data.get('role')})",
            "timestamp": now_iso
        })
    except Exception:
        pass

    return {"message": f"Member {user_data.get('name')} successfully deleted."}

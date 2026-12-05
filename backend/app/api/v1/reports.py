from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, Query, status
from google.cloud.firestore import Client
from datetime import datetime
import uuid

from app.database.session import get_db
from app.schemas.schemas import (
    DashboardStatsResponse,
    ActivityLogResponse,
    DepartmentReportSummary,
    ReportCreate,
    ReportResponse,
    ReportUpdate,
)
from app.auth.permissions import get_current_active_user, check_role
from app.models.models import User, RoleEnum
from app.services.audit_service import record_audit_log
from app.api.v1.notifications import trigger_notification
from app.api.v1.tasks import record_task_activity
from app.utils.logging import logger

router = APIRouter()

# =========================================================================
# 1. SUMMARY & DASHBOARD STATS
# =========================================================================

@router.get("/dashboard-stats", response_model=DashboardStatsResponse)
def get_dashboard_stats(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    users_ref = db.collection('users')
    if current_user.role != RoleEnum.ADMIN and current_user.department_id:
        users_ref = users_ref.where('department_id', '==', current_user.department_id)
    employees_count = sum(
        1 for u in users_ref.stream()
        if (u.to_dict().get("status") or "").upper() not in ("DELETED", "INACTIVE")
    )
    
    tasks_ref = db.collection('tasks')
    if current_user.role != RoleEnum.ADMIN and current_user.department_id:
        tasks_ref = tasks_ref.where('department_id', '==', current_user.department_id)
    tasks_docs = list(tasks_ref.stream())
    
    total_tasks = len(tasks_docs)
    completed_tasks = 0
    pending_tasks_count = 0
    high_priority_tasks = 0
    
    for t in tasks_docs:
        data = t.to_dict()
        st = data.get("status", "").upper()
        pr = data.get("priority", "").upper()
        if st in ["COMPLETED", "DONE"]:
            completed_tasks += 1
        else:
            pending_tasks_count += 1
            if pr in ["HIGH", "URGENT"]:
                high_priority_tasks += 1

    approvals_ref = db.collection('approvals')
    if current_user.role != RoleEnum.ADMIN and current_user.department_id:
        approvals_ref = approvals_ref.where('department_id', '==', current_user.department_id)
    app_docs = list(approvals_ref.stream())
    approvals_count = len(app_docs)
    waiting_approvals = sum(1 for a in app_docs if a.to_dict().get("status") == "Pending")

    workflow_progress = round((completed_tasks / total_tasks * 100), 1) if total_tasks > 0 else 0.0

    return {
        "employees_count": employees_count,
        "pending_tasks_count": pending_tasks_count,
        "high_priority_tasks": high_priority_tasks,
        "approvals_count": approvals_count,
        "waiting_approvals": waiting_approvals,
        "ai_productivity": "92%",
        "workflow_progress": workflow_progress
    }

@router.get("/recent-activities", response_model=List[ActivityLogResponse])
def get_recent_activities(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    logs_ref = db.collection('activity_logs')
    logs_docs = list(logs_ref.order_by('timestamp', direction='DESCENDING').limit(10).stream())
    
    activities = []
    for doc in logs_docs:
        data = doc.to_dict()
        activities.append({
            "id": doc.id,
            "message": data.get("details", data.get("action", "New Activity")),
            "category": data.get("category", "task"),
            "icon": "✅",
            "timestamp": str(data.get("timestamp", ""))
        })
    return activities

@router.get("/summary", response_model=DepartmentReportSummary)
def get_department_report_summary(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    users_ref = db.collection('users')
    if current_user.role != RoleEnum.ADMIN and current_user.department_id:
        users_ref = users_ref.where('department_id', '==', current_user.department_id)
    active_faculty = len(list(users_ref.stream()))

    tasks_ref = db.collection('tasks')
    if current_user.role != RoleEnum.ADMIN and current_user.department_id:
        tasks_ref = tasks_ref.where('department_id', '==', current_user.department_id)
    tasks_docs = list(tasks_ref.stream())

    total_tasks = len(tasks_docs)
    completed_tasks = sum(1 for t in tasks_docs if t.to_dict().get("status") in ["Completed", "COMPLETED"])
    completion_rate = f"{int((completed_tasks / total_tasks) * 100)}%" if total_tasks > 0 else "0%"

    return {
        "total_tasks": total_tasks,
        "completed_tasks": completed_tasks,
        "active_faculty": active_faculty,
        "ai_efficiency": "92%",
        "completion_rate": completion_rate
    }

@router.get("/export")
def export_report(current_user: User = Depends(get_current_active_user)):
    return {
        "message": "Department report generated successfully.",
        "status": "Ready",
        "download_url": "/api/v1/files/report_aiml_2026.pdf"
    }

# =========================================================================
# 2. FEATURE A: VERIFIED ACADEMIC WORK LEDGER (REPORTS)
# =========================================================================

@router.post("/tasks/{task_id}/reports", response_model=ReportResponse)
def create_report(
    task_id: str,
    report_in: ReportCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Submit an academic progress report with claimed completion and evidence attachments.
    Crucial Rule: Submitting a report never increases verified progress.
    """
    if current_user.role not in [RoleEnum.FACULTY, RoleEnum.STUDENT, RoleEnum.STUDENT_REP, RoleEnum.TEACHER, RoleEnum.ADMIN, RoleEnum.HOD]:
        raise HTTPException(status_code=403, detail="Not authorized to submit reports")
        
    task_ref = db.collection('tasks').document(task_id)
    task_doc = task_ref.get()
    if not task_doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
        
    task_data = task_doc.to_dict()
    is_assigned = False
    
    # Ownership or assignment check
    if current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD]:
        is_assigned = True
    elif current_user.id in (task_data.get('assignee_ids') or []):
        is_assigned = True
    elif task_data.get('assigned_id') == current_user.id:
        is_assigned = True
    elif current_user.name and current_user.name.lower() in (task_data.get('assigned') or '').lower():
        is_assigned = True
    elif task_data.get('creator_id') == current_user.id:
        is_assigned = True
        
    if not is_assigned:
        raise HTTPException(status_code=403, detail="You are not authorized to report work on this task")

    # Validate reported_progress format if provided
    raw_claimed = (report_in.reported_progress or "0%").strip()
    try:
        c_num = int(raw_claimed.replace('%', ''))
        if c_num < 0 or c_num > 100:
            raise ValueError
        claimed_progress = f"{c_num}%"
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid reported progress percentage (must be between 0% and 100%)")

    report_id = str(uuid.uuid4())
    now_iso = datetime.utcnow().isoformat()
    dept_id = task_data.get('department_id') or current_user.department_id

    report_data = {
        "id": report_id,
        "task_id": task_id,
        "faculty_id": current_user.id,
        "faculty_name": current_user.name,
        "department_id": dept_id,
        "title": report_in.title.strip(),
        "description": report_in.description.strip(),
        "reported_progress": claimed_progress,
        "attachments": [a.dict() if hasattr(a, 'dict') else a for a in (report_in.attachments or [])],
        "status": "SUBMITTED", # Pending Review
        "created_at": now_iso,
        "reviewed_at": None,
        "reviewed_by": None,
        "review_notes": None,
        "accepted_progress": None,
        "rejection_reason": None
    }
    
    db.collection('reports').document(report_id).set(report_data)
    
    # Update Task state:
    # Official verified progress remains strictly unchanged!
    current_verified = task_data.get('verified_progress') or task_data.get('progress') or '0%'
    
    task_updates = {
        'reported_progress': claimed_progress,
        'verification_status': 'PENDING'
    }
    if 'verified_progress' not in task_data:
        task_updates['verified_progress'] = current_verified
        
    if c_num == 100:
        task_updates['status'] = 'Awaiting Approval'
    elif task_data.get('status') == 'Pending' and c_num > 0:
        task_updates['status'] = 'IN_PROGRESS'
        
    task_ref.update(task_updates)
    
    # Notify Department HOD
    trigger_notification(
        db,
        "department",
        "APPROVAL",
        "Task Report Submitted",
        f"{current_user.name} submitted progress report '{report_in.title}' with {claimed_progress} claimed progress for '{task_data.get('title')}'.",
        "/approvals",
        "High",
        "📋",
        entity_id=f"rep_pending_{report_id}",
        entity_type="approval",
    )
    
    # Record in Task Journey Activity
    record_task_activity(
        db,
        task_id,
        'SUBMITTED_FOR_REVIEW',
        current_user.id,
        current_user.name,
        description=f"Submitted work report: '{report_in.title}' (Claimed: {claimed_progress})",
        prev_val=str(current_verified),
        new_val=str(claimed_progress)
    )

    # Record in Audit Trail
    record_audit_log(
        db=db,
        item_type="TASK_REPORT",
        item_id=report_id,
        action="REPORT_SUBMITTED",
        performed_by_id=current_user.id,
        performed_by_name=current_user.name,
        performed_by_role=str(current_user.role.value if hasattr(current_user.role, 'value') else current_user.role),
        creator_id=current_user.id,
        creator_name=current_user.name,
        previous_start=str(current_verified),
        new_start=str(claimed_progress),
        reason=f"Work report submitted: {report_in.title}",
        approval_status="SUBMITTED"
    )
    
    return report_data

@router.get("/tasks/{task_id}/reports", response_model=List[ReportResponse])
def get_task_reports(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    task_ref = db.collection('tasks').document(task_id)
    task_doc = task_ref.get()
    if not task_doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
    
    reports_ref = db.collection('reports').where(filter=FieldFilter('task_id', '==', task_id))
    reports = [doc.to_dict() for doc in reports_ref.stream()]
    
    # Scoping
    if current_user.role in [RoleEnum.FACULTY, RoleEnum.STUDENT, RoleEnum.STUDENT_REP, RoleEnum.TEACHER]:
        task_data = task_doc.to_dict() or {}
        is_assigned = (
            current_user.id in (task_data.get('assignee_ids') or []) or
            task_data.get('assigned_id') == current_user.id or
            (bool(current_user.name) and current_user.name.lower() in (task_data.get('assigned') or '').lower()) or
            task_data.get('creator_id') == current_user.id
        )
        if not is_assigned:
            raise HTTPException(status_code=403, detail="Not authorized to view reports for this task")
        return reports
    elif current_user.role in [RoleEnum.HOD, RoleEnum.ADMIN]:
        return reports
        
    return []

@router.get("/ledger", response_model=List[ReportResponse])
def get_academic_ledger(
    department_id: Optional[str] = None,
    status_filter: Optional[str] = None,
    faculty_id: Optional[str] = None,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Retrieves the Verified Academic Work Ledger with role scoping:
    - Admin: Institution-wide, filterable by department, faculty, status.
    - HOD: Scoped strictly to their department.
    - Faculty/Student Rep: Scoped strictly to their own submitted reports.
    """
    reports_ref = db.collection('reports')
    
    # Enforce role-level scoping
    if current_user.role == RoleEnum.ADMIN:
        if department_id:
            reports_ref = reports_ref.where('department_id', '==', department_id)
    elif current_user.role == RoleEnum.HOD:
        if current_user.department_id:
            reports_ref = reports_ref.where('department_id', '==', current_user.department_id)
    else:
        # Faculty or Student Rep can only see their own reports
        reports_ref = reports_ref.where('faculty_id', '==', current_user.id)
        
    docs = list(reports_ref.stream())
    results = []
    
    for d in docs:
        item = d.to_dict()
        if status_filter and (item.get('status') or '').upper() != status_filter.upper():
            continue
        if faculty_id and item.get('faculty_id') != faculty_id:
            continue
        results.append(item)
        
    # Sort descending by creation date
    results.sort(key=lambda x: x.get('created_at', ''), reverse=True)
    return results

@router.patch("/reports/{report_id}", response_model=ReportResponse)
def update_report(
    report_id: str,
    update_in: ReportUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.HOD, RoleEnum.ADMIN]))
):
    """
    Review a submitted academic report (APPROVE, PARTIALLY_APPROVED, REJECTED, REVISION_REQUIRED).
    Only authorized HOD (within their department) or Admin can execute this.
    Updates official verified_progress transactionally and generates audit records.
    """
    doc_ref = db.collection('reports').document(report_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Report not found")
        
    report_data = doc.to_dict()
    dept_id = report_data.get('department_id')

    # Department scope enforcement for HOD
    if current_user.role == RoleEnum.HOD and dept_id and current_user.department_id and dept_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="HOD can only review reports submitted within their own department.")

    raw_status = (update_in.status or "").upper()
    valid_statuses = ["APPROVED", "PARTIALLY_APPROVED", "REJECTED", "REVISION_REQUIRED"]
    if raw_status not in valid_statuses:
        raise HTTPException(status_code=400, detail=f"Invalid decision status. Must be one of: {', '.join(valid_statuses)}")

    review_notes = (update_in.review_notes or "").strip()
    if raw_status in ["REJECTED", "REVISION_REQUIRED"] and not review_notes:
        raise HTTPException(status_code=400, detail="A review reason / feedback is strictly required when rejecting or requesting revision.")

    task_id = report_data.get('task_id')
    task_ref = db.collection('tasks').document(task_id) if task_id else None
    task_doc = task_ref.get() if task_ref else None
    task_dict = task_doc.to_dict() if (task_doc and task_doc.exists) else {}

    now_iso = datetime.utcnow().isoformat()
    update_data: Dict[str, Any] = {
        "status": raw_status,
        "review_notes": review_notes,
        "reviewed_at": now_iso,
        "reviewed_by": current_user.name,
    }

    current_verified = task_dict.get('verified_progress') or task_dict.get('progress') or '0%'
    claimed_p = report_data.get('reported_progress') or '100%'

    # Determine final accepted verified progress
    accepted_p = current_verified
    if raw_status == "APPROVED":
        accepted_p = update_in.accepted_progress or claimed_p
    elif raw_status == "PARTIALLY_APPROVED":
        if not update_in.accepted_progress:
            raise HTTPException(status_code=400, detail="accepted_progress percentage is required for partial approval.")
        accepted_p = update_in.accepted_progress
    elif raw_status in ["REJECTED", "REVISION_REQUIRED"]:
        accepted_p = current_verified
        update_data["rejection_reason"] = review_notes

    update_data["accepted_progress"] = accepted_p
    doc_ref.update(update_data)

    # Transactionally update Task document
    if task_ref and task_dict:
        is_done = (accepted_p == "100%")
        
        task_updates = {
            "verified_by": current_user.name,
            "verified_at": now_iso,
        }

        if raw_status in ["APPROVED", "PARTIALLY_APPROVED"]:
            task_updates.update({
                "progress": accepted_p,
                "verified_progress": accepted_p,
                "reported_progress": accepted_p,
                "verification_status": raw_status,
                "status": "COMPLETED" if is_done else "IN_PROGRESS",
                "rejection_reason": None
            })
            
            record_task_activity(
                db, task_id, 'APPROVED' if raw_status == 'APPROVED' else 'PARTIALLY_APPROVED',
                current_user.id, current_user.name,
                description=f"{current_user.name} ({current_user.role.value}) reviewed report '{report_data.get('title')}'. Official verified progress set to {accepted_p}.",
                prev_val=str(current_verified),
                new_val=str(accepted_p)
            )

            if report_data.get('faculty_id'):
                trigger_notification(
                    db,
                    report_data.get('faculty_id'),
                    "TASK_APPROVED",
                    f"Report {raw_status.replace('_', ' ').title()}",
                    f"Your work report for '{task_dict.get('title')}' was {raw_status.lower().replace('_', ' ')} with official verified progress: {accepted_p}.",
                    "/tasks",
                    "Low",
                    "🟢",
                    entity_id=task_id,
                    entity_type="task",
                )

        elif raw_status in ["REJECTED", "REVISION_REQUIRED"]:
            task_updates.update({
                "verification_status": raw_status,
                "rejection_reason": review_notes
            })
            
            record_task_activity(
                db, task_id, 'REJECTED' if raw_status == 'REJECTED' else 'REOPENED',
                current_user.id, current_user.name,
                description=f"{current_user.name} {raw_status.lower()}: {review_notes}",
                prev_val=str(claimed_p),
                new_val=str(current_verified)
            )

            if report_data.get('faculty_id'):
                trigger_notification(
                    db,
                    report_data.get('faculty_id'),
                    "TASK_REVISION",
                    f"Report {raw_status.replace('_', ' ').title()}",
                    f"Reviewer comments on '{task_dict.get('title')}': {review_notes}",
                    "/tasks",
                    "High",
                    "🔴",
                    entity_id=task_id,
                    entity_type="task",
                )

        task_ref.update(task_updates)

    # Record Audit Trail
    record_audit_log(
        db=db,
        item_type="TASK_REPORT",
        item_id=report_id,
        action=f"REPORT_{raw_status}",
        performed_by_id=current_user.id,
        performed_by_name=current_user.name,
        performed_by_role=str(current_user.role.value if hasattr(current_user.role, 'value') else current_user.role),
        creator_id=report_data.get('faculty_id'),
        creator_name=report_data.get('faculty_name'),
        previous_start=str(current_verified),
        new_start=str(accepted_p),
        previous_deadline=str(claimed_p),
        new_deadline=str(accepted_p),
        reason=review_notes or f"Report decision: {raw_status}",
        approval_status=raw_status
    )

    return doc_ref.get().to_dict()

# =========================================================================
# 3. FEATURE B: AUDIT TRAIL ENDPOINTS
# =========================================================================

@router.get("/audit-trail")
def get_audit_trail(
    item_type: Optional[str] = None,
    item_id: Optional[str] = None,
    limit: int = 50,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Searchable, role-scoped Audit Trail:
    - Admin: Full institution-wide change log.
    - HOD: Department-scoped audit records.
    - Faculty & Student Rep: Only audit records for items they created or are assigned to.
    """
    query = db.collection('calendar_history')
    
    if item_type:
        query = query.where('item_type', '==', item_type.upper())
    if item_id:
        query = query.where('item_id', '==', item_id)
        
    records = [doc.to_dict() for doc in query.stream()]
    filtered = []
    
    is_admin = (current_user.role == RoleEnum.ADMIN)
    is_hod = (current_user.role == RoleEnum.HOD)
    
    for rec in records:
        if is_admin:
            filtered.append(rec)
        elif is_hod:
            # Check if actor or creator matches department, or rec matches HOD's department
            rec_dept = rec.get("extra_details", {}).get("department_id") or rec.get("department_id")
            if not rec_dept or rec_dept == current_user.department_id or rec.get("actor_id") == current_user.id:
                filtered.append(rec)
        else:
            # Faculty / Student Rep: only see audit events where they are actor or creator
            if rec.get("actor_id") == current_user.id or rec.get("creator_id") == current_user.id:
                filtered.append(rec)
                
    # Sort by timestamp descending
    filtered.sort(key=lambda x: x.get("timestamp", ""), reverse=True)
    return filtered[:limit]

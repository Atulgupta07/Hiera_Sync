from app.services.audit_service import record_audit_log
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid
from fastapi import APIRouter, Depends, HTTPException, status, Query
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.database.session import get_db
from app.schemas.schemas import TaskCreate, TaskUpdate, TaskResponse, Subtask, TaskReviewRequest, TaskActivityResponse, WorkLogCreate, WorkLogResponse
from app.auth.permissions import get_current_active_user, check_role
from app.models.models import User, RoleEnum
from app.api.v1.notifications import trigger_notification
from app.utils.logging import logger

router = APIRouter()

DEFAULT_TASKS = [
    {
        "id": "tsk_1",
        "title": "AI Lab Maintenance",
        "assigned": "Mrs. Neha Gurnani",
        "deadline": "05 August 2026",
        "priority": "High",
        "status": "In Progress",
        "progress": "75%",
        "created_at": "2026-08-01T10:00:00Z"
    },
    {
        "id": "tsk_2",
        "title": "Final Year Project Review",
        "assigned": "Dr. Animesh Tayal",
        "deadline": "10 August 2026",
        "priority": "Medium",
        "status": "Pending Approval",
        "progress": "50%",
        "created_at": "2026-08-01T10:00:00Z"
    },
    {
        "id": "tsk_3",
        "title": "Student Research Tracking",
        "assigned": "Dr. Bhushan Mahendra Manjre",
        "deadline": "15 August 2026",
        "priority": "Low",
        "status": "Completed",
        "progress": "100%",
        "created_at": "2026-08-01T10:00:00Z"
    }
]

def record_task_activity(db: Client, task_id: str, event_type: str, user_id: str, user_name: str, description: Optional[str] = None, prev_val: Optional[str] = None, new_val: Optional[str] = None, doc_ref: Optional[str] = None):
    activity_id = str(uuid.uuid4())
    activity_data = {
        "id": activity_id,
        "task_id": task_id,
        "event_type": event_type,
        "user_id": user_id,
        "user_name": user_name,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "description": description,
        "previous_value": prev_val,
        "new_value": new_val,
        "document_reference": doc_ref
    }
    db.collection('task_activity').document(activity_id).set(activity_data)

def check_circular_dependencies(db: Client, current_task_id: Optional[str], candidate_depends_on: List[str]):
    """
    Traverses dependency chain using DFS to ensure candidate_depends_on does not create a cycle.
    Rejects self-dependency and transitive/circular dependencies.
    """
    if not current_task_id:
        return
    if current_task_id in candidate_depends_on:
        raise HTTPException(status_code=400, detail=f"Circular dependency detected: Task cannot depend on itself ({current_task_id}).")

    visited = set()
    queue = list(candidate_depends_on)
    while queue:
        prereq_id = queue.pop(0)
        if prereq_id == current_task_id:
            raise HTTPException(status_code=400, detail=f"Circular dependency detected: Prerequisite chain leads back to task {current_task_id}.")
        if prereq_id in visited:
            continue
        visited.add(prereq_id)
        doc = db.collection('tasks').document(prereq_id).get()
        if doc.exists:
            upstream = doc.to_dict().get('depends_on') or []
            for u_id in upstream:
                if u_id == current_task_id:
                    raise HTTPException(status_code=400, detail=f"Circular dependency detected: Cycle involving task {u_id}.")
                if u_id not in visited:
                    queue.append(u_id)

def evaluate_dependency_readiness(db: Client, depends_on_ids: List[str]) -> tuple:
    """
    Evaluates prerequisites based STRICTLY on verified progress / official completion.
    Returns (status: 'READY'|'BLOCKED', blocked_by: List[dict]).
    A prerequisite is complete only when verified_progress == '100%' or status in ['Completed', 'COMPLETED'].
    """
    if not depends_on_ids:
        return "READY", []
    
    blocked_by = []
    for prereq_id in depends_on_ids:
        doc = db.collection('tasks').document(prereq_id).get()
        if not doc.exists:
            blocked_by.append({
                "id": prereq_id,
                "title": "Unknown Task",
                "verified_progress": "0%",
                "status": "NOT_FOUND",
                "reason": "Prerequisite task does not exist"
            })
            continue
        pdata = doc.to_dict()
        v_prog = str(pdata.get("verified_progress") or (pdata.get("progress") if pdata.get("status") in ["Completed", "COMPLETED"] else "0%"))
        v_num = 0
        try:
            v_num = int(v_prog.replace("%", ""))
        except Exception:
            v_num = 0
        
        is_done = (v_num >= 100) or (pdata.get("status") in ["Completed", "COMPLETED"])
        if not is_done:
            blocked_by.append({
                "id": prereq_id,
                "title": pdata.get("title", "Untitled Task"),
                "verified_progress": f"{v_num}%",
                "status": pdata.get("status", "Pending"),
                "reason": f"Prerequisite '{pdata.get('title')}' is only {v_num}% verified (requires 100%)."
            })

    dep_status = "BLOCKED" if blocked_by else "READY"
    return dep_status, blocked_by

def calculate_task_risk(task: Dict[str, Any], faculty_workload: int = 1) -> Dict[str, Any]:
    """
    Deterministic & Explainable Deadline Risk Intelligence Engine.
    Rules:
    1. Completed tasks (status == 'COMPLETED'/'Completed' or verified_progress == '100%') have score 0, LOW risk.
    2. Uses STRICTLY verified_progress (NEVER reported_progress).
    3. Overdue tasks get high risk base (80+) plus days overdue penalty.
    4. Evaluates progress gap: expected progress based on time elapsed vs verified progress.
    5. Proximity to deadline adds risk (<=2 days: +40, <=5 days: +20).
    6. Dependency blocker: if dependency_status == 'BLOCKED', adds +30 penalty with explanatory factor.
    7. Priority modifier: High priority adds +10 penalty.
    8. Score is clamped between 0 and 100.
       Thresholds: HIGH >= 70, MEDIUM 40..69, LOW < 40.
    """
    v_prog_str = task.get("verified_progress") or (task.get("progress") if task.get("status") in ["Completed", "COMPLETED"] else "0%")
    try:
        verified_prog = int(str(v_prog_str).replace("%", ""))
    except ValueError:
        verified_prog = 0

    status_val = str(task.get("status", "")).upper()
    if status_val in ["COMPLETED", "COMPLETE"] or verified_prog >= 100:
        task["risk_score"] = 0
        task["risk_level"] = "LOW"
        task["risk_factors"] = ["Task is officially completed with 100% verified progress."]
        task["dependency_status"] = task.get("dependency_status", "READY")
        return task

    risk_score = 0
    factors = []

    # 1. Dependency blocker factor
    dep_status = task.get("dependency_status", "READY")
    blocked_by = task.get("blocked_by", [])
    if dep_status == "BLOCKED" or blocked_by:
        risk_score += 30
        blocker_titles = [b.get("title", b.get("id", "Task")) for b in blocked_by]
        if blocker_titles:
            factors.append(f"Blocked by unfinished prerequisite: {', '.join(blocker_titles)}.")
        else:
            factors.append("Blocked by prerequisite task that has not reached 100% verified progress.")

    # 2. Deadline parsing & time elapsed
    deadline_str = task.get("deadline", "")
    start_str = task.get("start_date") or task.get("created_at") or ""
    days_left = 10
    total_days = None

    if deadline_str:
        dt_deadline = None
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d %B %Y"):
            try:
                dt_deadline = datetime.strptime(deadline_str.split("T")[0] if "T" in deadline_str and fmt == "%Y-%m-%d" else deadline_str.replace("Z", ""), fmt)
                break
            except Exception:
                pass
        
        if dt_deadline:
            days_left = (dt_deadline - datetime.utcnow()).days
            if start_str:
                dt_start = None
                for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%d %B %Y"):
                    try:
                        dt_start = datetime.strptime(start_str.split("T")[0] if "T" in start_str and fmt == "%Y-%m-%d" else start_str.replace("Z", ""), fmt)
                        break
                    except Exception:
                        pass
                if dt_start and dt_deadline > dt_start:
                    total_days = (dt_deadline - dt_start).days

    # 3. Overdue or proximity evaluation
    if days_left < 0:
        overdue_days = abs(days_left)
        risk_score += 80 + min(overdue_days * 2, 15)
        factors.append(f"Task is overdue by {overdue_days} day{'s' if overdue_days != 1 else ''}.")
    else:
        if days_left == 0:
            risk_score += 45
            factors.append("Deadline is today.")
        elif days_left <= 2:
            risk_score += 40
            factors.append(f"Only {days_left} day{'s' if days_left != 1 else ''} remaining before deadline.")
        elif days_left <= 5:
            risk_score += 20
            factors.append(f"{days_left} days remaining before deadline.")

        # 4. Verified Progress Gap against expected progress
        if total_days and total_days > 0:
            elapsed_days = max(0, total_days - days_left)
            expected_prog = min(100, int((elapsed_days / total_days) * 100))
            if verified_prog < expected_prog:
                gap = expected_prog - verified_prog
                if gap >= 20:
                    penalty = int(gap * 0.4)
                    risk_score += penalty
                    factors.append(f"Verified progress ({verified_prog}%) is behind scheduled progress ({expected_prog}%).")
        else:
            # Fallback if start date missing: low progress warning
            if verified_prog < 40 and days_left <= 5:
                risk_score += 25
                factors.append(f"Verified progress is only {verified_prog}% with {days_left} days remaining.")

    # 5. Priority modifier
    prio = str(task.get("priority", "Medium")).lower()
    if prio == "high":
        risk_score += 10
        factors.append("High priority task leaves less margin for schedule delay.")

    # 6. Faculty Workload
    if faculty_workload > 3:
        risk_score += 15
        factors.append(f"Assignee active workload is high ({faculty_workload} active tasks).")

    # Clamp 0-100
    risk_score = min(max(risk_score, 0), 100)
    if risk_score >= 70:
        level = "HIGH"
    elif risk_score >= 40:
        level = "MEDIUM"
    else:
        level = "LOW"

    if not factors:
        factors.append("Sufficient time and steady verified progress.")

    task["risk_score"] = risk_score
    task["risk_level"] = level
    task["risk_factors"] = factors
    return task

def normalize_task_verification(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    Prevents legacy default verification_status='APPROVED' from appearing on
    unapproved/unverified pending tasks when no reviewer or completion exists.
    """
    ver_status = (task.get("verification_status") or "").upper()
    if ver_status == "APPROVED":
        status_upper = (task.get("status") or "").upper()
        approval_upper = (task.get("approval_status") or "").upper()
        try:
            v_num = int(str(task.get("verified_progress") or task.get("progress") or "0").replace("%", "").strip() or "0")
        except Exception:
            v_num = 0
        has_reviewer = bool(task.get("verified_by") or task.get("verified_at") or task.get("approved_by"))
        is_completed = status_upper in ["COMPLETED", "COMPLETE"]
        if not is_completed and v_num == 0 and not has_reviewer and approval_upper != "APPROVED":
            task["verification_status"] = (
                "PENDING"
                if (approval_upper == "PENDING" or status_upper == "PENDING APPROVAL")
                else "NOT_SUBMITTED"
            )
    return task

@router.get("/", response_model=List[TaskResponse])
def get_tasks(
    priority: Optional[str] = None,
    status_filter: Optional[str] = None,
    assigned_to: Optional[str] = None,
    department_id: Optional[str] = None,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    List tasks with institutional governance scoping:
    - ADMIN: Institution-wide visibility across all departments. Can filter by department_id.
    - HOD: Sees tasks in their department PLUS tasks assigned directly to the HOD by Admin.
    - FACULTY: Sees only tasks where they are an assigned faculty member.
    """
    tasks = []
    if current_user.role == RoleEnum.ADMIN:
        tasks_ref = db.collection('tasks')
        if department_id:
            tasks_ref = tasks_ref.where(filter=FieldFilter('department_id', '==', department_id))
        docs = list(tasks_ref.stream())
        all_raw_tasks = [doc.to_dict() for doc in docs]
    elif current_user.role == RoleEnum.HOD:
        # Department tasks
        dept_docs = []
        if current_user.department_id:
            dept_docs = list(db.collection('tasks').where(filter=FieldFilter('department_id', '==', current_user.department_id)).stream())
        # Also include tasks assigned directly to HOD (e.g. from Admin, single or multi-assignee)
        hod_assigned_docs = list(db.collection('tasks').where(filter=FieldFilter('assigned_id', '==', current_user.id)).stream())
        hod_multi_docs = []
        try:
            hod_multi_docs = list(db.collection('tasks').where(filter=FieldFilter('assignee_ids', 'array_contains', current_user.id)).stream())
        except Exception:
            hod_multi_docs = []

        seen_ids = set()
        all_raw_tasks = []
        for doc in (dept_docs + hod_assigned_docs + hod_multi_docs):
            t_data = doc.to_dict()
            t_id = t_data.get('id', doc.id)
            if t_id not in seen_ids:
                seen_ids.add(t_id)
                all_raw_tasks.append(t_data)
    else:
        # Faculty / Students
        dept_docs = []
        if current_user.department_id:
            dept_docs = list(db.collection('tasks').where(filter=FieldFilter('department_id', '==', current_user.department_id)).stream())
        assigned_docs = list(db.collection('tasks').where(filter=FieldFilter('assigned_id', '==', current_user.id)).stream())
        multi_docs = []
        try:
            multi_docs = list(db.collection('tasks').where(filter=FieldFilter('assignee_ids', 'array_contains', current_user.id)).stream())
        except Exception:
            multi_docs = []
        seen_ids = set()
        all_raw_tasks = []
        for doc in (dept_docs + assigned_docs + multi_docs):
            t_data = doc.to_dict()
            t_id = t_data.get('id', doc.id)
            if t_id not in seen_ids:
                seen_ids.add(t_id)
                all_raw_tasks.append(t_data)

    # Precompute faculty workload (count of active tasks per assignee)
    workload_map = {}
    for t in all_raw_tasks:
        if t.get("status") not in ["Completed", "Awaiting Approval"]:
            t_a_ids = list(dict.fromkeys([uid for uid in (t.get("assignee_ids") or []) if uid] or ([t.get("assigned_id")] if t.get("assigned_id") else [])))
            if t_a_ids:
                for uid in t_a_ids:
                    workload_map[uid] = workload_map.get(uid, 0) + 1
            elif t.get("assigned"):
                workload_map[t.get("assigned")] = workload_map.get(t.get("assigned"), 0) + 1

    for data in all_raw_tasks:
        # Prevent students and unapproved assignees from seeing tasks before HOD approval
        is_creator = data.get("creator_id") == current_user.id
        is_admin_or_hod = current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD]
        is_active = data.get("is_active", True)
        approval_status = data.get("approval_status", "NOT_REQUIRED")

        # If task requires approval and is pending/rejected, only creator or HOD/Admin can see it
        if approval_status in ["PENDING", "REJECTED"] and not is_active:
            if not (is_creator or is_admin_or_hod):
                continue

        # Secure isolation for faculty
        if current_user.role in [RoleEnum.FACULTY, RoleEnum.TEACHER]:
            is_assigned = False
            a_ids = list(data.get("assignee_ids") or [])
            assigned_str = (data.get("assigned") or "").lower()
            if current_user.id in a_ids:
                is_assigned = True
            elif data.get("assigned_id") == current_user.id:
                is_assigned = True
            elif current_user.name and current_user.name.lower() in assigned_str:
                is_assigned = True
            elif is_creator:
                is_assigned = True
            if not is_assigned:
                continue

        if priority and data.get("priority", "").lower() != priority.lower():
            continue
        if status_filter and data.get("status", "").lower() != status_filter.lower():
            continue
        if assigned_to:
            assigned_needle = assigned_to.lower()
            assignee_haystack = " ".join([data.get("assigned", "")] + list(data.get("assignees") or [])).lower()
            if assigned_needle not in assignee_haystack:
                continue
            
        # Calculate dynamic risk
        assignee_key = data.get("assigned_id") or data.get("assigned")
        workload = workload_map.get(assignee_key, 0)
        data = normalize_task_verification(calculate_task_risk(data, workload))
        
        tasks.append(data)

    return tasks

def _resolve_and_validate_assignees(
    db: Client,
    current_user: User,
    candidate_ids: List[str],
    fallback_dept_id: Optional[str] = None,
):
    """
    Validate and deduplicate one or more task assignees, preserving backward
    compatibility with single-faculty fields (`assigned_id`, `assigned`).
    """
    deduped_ids = list(dict.fromkeys([uid.strip() for uid in (candidate_ids or []) if uid and str(uid).strip()]))
    if not deduped_ids:
        return [], [], None, "", fallback_dept_id, False, None

    sender_role = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    resolved_names: List[str] = []
    assigned_roles: List[str] = []
    first_dept_id = None

    for uid in deduped_ids:
        if uid == current_user.id:
            raise HTTPException(status_code=400, detail="Self-assignment is not allowed. You cannot assign a task to yourself.")

        u_doc = db.collection('users').document(uid).get()
        if not u_doc.exists:
            raise HTTPException(status_code=400, detail="Assigned user does not exist.")

        assigned_user = u_doc.to_dict()
        assignee_role = (assigned_user.get("role") or "").upper()

        if (assigned_user.get("status") or "").upper() in ["DELETED", "INACTIVE"]:
            raise HTTPException(status_code=400, detail="Cannot assign tasks to a deleted or inactive member.")

        if sender_role == "ADMIN":
            if assignee_role == "ADMIN":
                raise HTTPException(status_code=400, detail="Admin-to-Admin task assignment is not allowed.")
        elif sender_role == "HOD":
            if assignee_role == "HOD":
                raise HTTPException(status_code=400, detail="HOD-to-HOD task assignment is not allowed.")
            if assignee_role == "ADMIN":
                raise HTTPException(status_code=403, detail="HODs cannot assign tasks to Administrators.")
            if assigned_user.get("department_id") and current_user.department_id and assigned_user.get("department_id") != current_user.department_id:
                raise HTTPException(status_code=403, detail="HODs cannot assign tasks to users outside their authorized department.")
        elif sender_role in ["FACULTY", "TEACHER"]:
            if assignee_role in ["ADMIN", "HOD"]:
                raise HTTPException(status_code=403, detail="Teachers cannot assign tasks to HODs or Administrators.")
            if assignee_role in ["FACULTY", "TEACHER"]:
                raise HTTPException(status_code=400, detail="Teacher-to-Teacher task assignment is not allowed.")
        else:
            raise HTTPException(status_code=403, detail="Students are not authorized to create or assign tasks.")

        resolved_names.append(assigned_user.get("name") or uid)
        assigned_roles.append(assignee_role)
        if not first_dept_id and assigned_user.get("department_id"):
            first_dept_id = assigned_user.get("department_id")

    if sender_role == "ADMIN":
        target_dept_id = first_dept_id or fallback_dept_id
        is_admin_assigned = any(r == "HOD" for r in assigned_roles)
    else:
        target_dept_id = current_user.department_id
        is_admin_assigned = False

    primary_id = deduped_ids[0]
    primary_role = assigned_roles[0]
    combined_assigned = ", ".join(resolved_names)
    return deduped_ids, resolved_names, primary_id, combined_assigned, target_dept_id, is_admin_assigned, primary_role


@router.post("/", response_model=TaskResponse)
def create_task(
    task: TaskCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.FACULTY, RoleEnum.TEACHER]))
):
    task_id = str(uuid.uuid4())
    db_task = task.dict()
    db_task['id'] = task_id
    db_task['created_at'] = datetime.utcnow().isoformat()
    db_task['creator_id'] = current_user.id
    db_task['creator_name'] = current_user.name
    db_task['creator_role'] = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)

    # Collect one or more assignee IDs cleanly (preserving single assigned_id compatibility)
    candidate_ids: List[str] = list(task.assignee_ids or [])
    if task.assigned_id and task.assigned_id not in candidate_ids:
        candidate_ids.insert(0, task.assigned_id)

    target_dept_id = current_user.department_id
    if candidate_ids:
        (
            deduped_ids,
            resolved_names,
            primary_id,
            combined_assigned,
            target_dept_id,
            is_admin_assigned,
            primary_role,
        ) = _resolve_and_validate_assignees(
            db,
            current_user,
            candidate_ids,
            fallback_dept_id=task.department_id or current_user.department_id,
        )
        db_task['assignee_ids'] = deduped_ids
        db_task['assignees'] = resolved_names
        db_task['assigned_id'] = primary_id
        db_task['assigned'] = combined_assigned
        db_task['is_admin_assigned'] = is_admin_assigned
        if primary_role:
            db_task['assigned_role'] = primary_role
    else:
        # Unassigned or named
        if current_user.role == RoleEnum.ADMIN and task.department_id:
            target_dept_id = task.department_id
        db_task['assignee_ids'] = []
        db_task['assignees'] = [task.assigned] if task.assigned else []
        db_task['is_admin_assigned'] = False

    db_task['department_id'] = target_dept_id

    # Deduplication check: prevent accidental double-submit within 15 seconds
    dedup_assigned_id = db_task.get('assigned_id') or ''
    existing_query = list(db.collection('tasks').where(filter=FieldFilter('title', '==', task.title)).where(filter=FieldFilter('assigned_id', '==', dedup_assigned_id)).limit(1).stream())
    if existing_query:
        ex_data = existing_query[0].to_dict()
        ex_created = ex_data.get('created_at', '')
        if ex_created:
            try:
                dt_ex = datetime.fromisoformat(ex_created.replace('Z', ''))
                if (datetime.utcnow() - dt_ex).total_seconds() < 15:
                    return ex_data
            except Exception:
                pass
    
    # Dependency validation & Cycle check
    candidate_deps = [d.strip() for d in (db_task.get('depends_on') or []) if d.strip()]
    db_task['depends_on'] = candidate_deps
    if candidate_deps:
        check_circular_dependencies(db, task_id, candidate_deps)
        # Department scoping: verify all dependencies belong to same department (unless Admin)
        if current_user.role != RoleEnum.ADMIN and current_user.department_id:
            for d_id in candidate_deps:
                p_doc = db.collection('tasks').document(d_id).get()
                if p_doc.exists and p_doc.to_dict().get('department_id') != current_user.department_id:
                    raise HTTPException(status_code=400, detail=f"Cannot add prerequisite '{d_id}' from another department.")

    # Evaluate readiness
    dep_status, blocked_by = evaluate_dependency_readiness(db, candidate_deps)
    db_task['dependency_status'] = dep_status
    db_task['blocked_by'] = blocked_by

    # Teacher-Created Task Approval Routing:
    sender_role_str = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    requires_hod_approval = sender_role_str in ["FACULTY", "TEACHER"]

    if requires_hod_approval:
        db_task['approval_status'] = "PENDING"
        db_task['status'] = "Pending Approval"
        db_task['is_active'] = False
        db_task['verification_status'] = "NOT_SUBMITTED"
        db_task['verified_by'] = None
        db_task['verified_at'] = None
        
        # Route to Department HOD
        from app.api.v1.events import find_department_hod
        hod_user = find_department_hod(db, current_user.department_id)
        if not hod_user:
            raise HTTPException(status_code=400, detail="Your department does not have an assigned HOD to approve this task.")

        approval_id = f"app_tsk_{uuid.uuid4().hex[:10]}"
        approval_record = {
            "id": approval_id,
            "title": f"Task Approval: {db_task['title']}",
            "requested": current_user.name,
            "assigned": hod_user.name,
            "requester_id": current_user.id,
            "approver_id": hod_user.id,
            "department_id": current_user.department_id,
            "task_id": task_id,
            "item_type": "TASK",
            "priority": db_task.get("priority", "Medium"),
            "status": "Pending",
            "created_at": datetime.utcnow().isoformat(),
            "reviewed_at": None,
            "comments": db_task.get("description")
        }
        db_task['approval_id'] = approval_id
        db_task['approver_id'] = hod_user.id
        db.collection('approvals').document(approval_id).set(approval_record)

        # Notify HOD
        try:
            trigger_notification(
                db=db,
                user_id=hod_user.id,
                notif_type="Approval",
                title=f"New Task Approval Request: {db_task['title']}",
                message=f"Faculty {current_user.name} submitted task '{db_task['title']}' for HOD sign-off.",
                target_route="/approvals",
                priority=db_task.get("priority", "Medium"),
                icon="📋",
                entity_id=approval_id,
                entity_type="approval",
            )
        except Exception as e:
            logger.warning(f"Failed to notify HOD of task approval request: {e}")
    else:
        db_task['approval_status'] = "NOT_REQUIRED"
        db_task['is_active'] = True
        if str(db_task.get("status") or "").upper() not in ["COMPLETED", "COMPLETE"]:
            db_task['verification_status'] = "NOT_SUBMITTED"
            db_task['verified_by'] = None
            db_task['verified_at'] = None

    # Save to Firestore
    db.collection('tasks').document(task_id).set(db_task)
    
    # Audit Log (non-blocking)
    try:
        db.collection('activity_logs').document().set({
            "user_id": current_user.id,
            "user_name": current_user.name,
            "action": f"Task Created: {task.title}",
            "category": "task",
            "details": f"New task '{task.title}' assigned to {task.assigned}",
            "timestamp": datetime.utcnow().isoformat()
        })
    except Exception as e:
        logger.warning(f"Failed to record activity log for task creation: {e}")
    
    # TASK_CREATED event
    record_task_activity(db, task_id, 'TASK_CREATED', current_user.id, current_user.name, description='Task created')
    
    if db_task.get('assigned_id') or db_task.get('assigned'):
        record_task_activity(db, task_id, 'TASK_ASSIGNED', current_user.id, current_user.name, description=f"Assigned to {db_task.get('assigned')}", new_val=db_task.get('assigned'))
    
    notify_assignee_ids = list(dict.fromkeys([uid for uid in (db_task.get('assignee_ids') or []) if uid] or ([db_task.get('assigned_id')] if db_task.get('assigned_id') else [])))
    for notify_uid in notify_assignee_ids:
        try:
            trigger_notification(
                db, 
                notify_uid, 
                "ASSIGNMENT", 
                "New Task Assigned", 
                f"New task assigned by {current_user.name}:\n{task.title}\nDeadline: {task.deadline or 'No Deadline'}", 
                "/tasks",
                task.priority,
                "🔵",
                entity_id=task_id,
                entity_type="task",
            )
        except Exception as e:
            logger.warning(f"Failed to trigger task assignment notification: {e}")
        
    return db_task

@router.get("/{task_id}", response_model=TaskResponse)
def get_task(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    doc_ref = db.collection('tasks').document(task_id)
    doc = doc_ref.get()
    
    data = None
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
    data = doc.to_dict()
    if current_user.role == RoleEnum.FACULTY:
        is_assigned = False
        a_ids = data.get("assignee_ids", [])
        if current_user.id in a_ids:
            is_assigned = True
        elif data.get("assigned_id") == current_user.id:
            is_assigned = True
        elif current_user.name.lower() in data.get("assigned", "").lower():
            is_assigned = True
        if not is_assigned:
            raise HTTPException(status_code=403, detail="Not authorized to view this task")
            
    # Quick dynamic risk calc (without full workload context)
    return normalize_task_verification(calculate_task_risk(data, 1))

@router.put("/{task_id}", response_model=TaskResponse)
def update_task(
    task_id: str,
    task_update: TaskUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Update or reschedule a task.
    Permissions:
    - Creator/Owner: Can edit and reschedule tasks they created.
    - HOD: Can edit/reschedule tasks within their department.
    - Admin: Can edit/reschedule tasks institution-wide.
    - Assignee: Can update work logs, checklist/subtasks, and report progress (pending HOD verification).
    - Other users: Cannot edit or reschedule.
    Deadline Shifting:
    - If start_date changes, deadline is automatically shifted forward/backward by the exact calendar days delta.
    - Official verified progress remains unaffected by date shifts.
    Audit Trail:
    - Records audit log in calendar_history and task_activity.
    """
    doc_ref = db.collection('tasks').document(task_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
        
    existing_data = doc.to_dict()
    creator_id = existing_data.get("creator_id")
    dept_id = existing_data.get("department_id")

    user_role_str = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    is_owner = (creator_id == current_user.id)
    is_admin = (user_role_str == "ADMIN")
    is_hod = (user_role_str == "HOD")
    is_teacher = (user_role_str in ["FACULTY", "TEACHER"])

    # Check if user is an assignee
    is_assigned = (
        existing_data.get("assigned_id") == current_user.id or
        current_user.name.lower() in existing_data.get("assigned", "").lower() or
        current_user.id in existing_data.get("assignee_ids", [])
    )

    # Department scope enforcement for HOD
    if is_hod and dept_id and current_user.department_id and dept_id != current_user.department_id:
        raise HTTPException(status_code=403, detail="HOD can only modify tasks within their own department.")

    # Authorization verification
    if not is_owner and not is_admin and not is_hod and not is_assigned:
        raise HTTPException(status_code=403, detail="Not authorized to edit or reschedule this task.")

    update_data = {k: v for k, v in task_update.dict(exclude_unset=True).items() if v is not None}

    # Security: do not allow modifying creator fields
    if "creator_id" in update_data:
        update_data.pop("creator_id")
    if "creator_name" in update_data:
        update_data.pop("creator_name")

    # Enforce edit restrictions for HOD on Admin-assigned tasks & for Teacher after HOD approval
    definition_fields = {
        "title", "description", "category", "start_date", "deadline",
        "deadline_time", "priority", "estimated_effort", "reminder",
        "require_approval", "assigned_id", "assigned", "assignees", "assignee_ids"
    }
    touches_definition = any(k in update_data for k in definition_fields)

    if is_hod and not is_admin:
        if (existing_data.get("creator_role") or "").upper() == "ADMIN" and is_assigned and touches_definition:
            raise HTTPException(
                status_code=403,
                detail="Tasks assigned directly by an Administrator can only be modified or rescheduled by an Administrator."
            )

    if is_owner and is_teacher and not is_admin and not is_hod:
        approval_status = (existing_data.get("approval_status") or "NOT_REQUIRED").upper()
        is_active = existing_data.get("is_active", True)
        is_before_approval = (
            approval_status in ["PENDING", "REJECTED", "REVISION_REQUIRED"] or
            existing_data.get("status") == "Pending Approval" or
            not is_active
        )
        if not is_before_approval and touches_definition:
            raise HTTPException(
                status_code=403,
                detail="Approved tasks cannot be modified by a teacher. Contact your HOD or Administrator to change dates or details."
            )

    reschedule_reason = update_data.pop("reschedule_reason", None)

    old_start = existing_data.get("start_date")
    new_start = update_data.get("start_date")
    old_deadline = existing_data.get("deadline")
    old_time = existing_data.get("deadline_time")

    start_changed = bool("start_date" in update_data and (new_start or "")[:10] != (old_start or "")[:10])
    deadline_changed = bool("deadline" in update_data and (update_data.get("deadline") or "")[:10] != (old_deadline or "")[:10])
    time_changed = bool("deadline_time" in update_data and (update_data.get("deadline_time") or "") != (old_time or ""))

    # If start_date shifted and deadline was not explicitly provided, auto-shift deadline by same calendar days
    if old_start and new_start and old_start[:10] != new_start[:10] and "deadline" not in update_data and old_deadline:
        try:
            d_old = datetime.fromisoformat(old_start[:10])
            d_new = datetime.fromisoformat(new_start[:10])
            delta = d_new - d_old
            if "T" in old_deadline:
                shifted_dead = (datetime.fromisoformat(old_deadline.replace("Z", "")) + delta).isoformat()
            else:
                shifted_dead = (datetime.strptime(old_deadline[:10], "%Y-%m-%d") + delta).strftime("%Y-%m-%d")
            update_data["deadline"] = shifted_dead
            deadline_changed = True
        except Exception as e:
            logger.error(f"Error shifting task deadline: {e}")

    effective_start = update_data.get("start_date", old_start) or ""
    effective_deadline = update_data.get("deadline", old_deadline) or ""
    if len(effective_start) >= 10 and len(effective_deadline) >= 10:
        try:
            dt_s = datetime.strptime(effective_start[:10], "%Y-%m-%d")
            dt_d = datetime.strptime(effective_deadline[:10], "%Y-%m-%d")
            if dt_d < dt_s:
                raise HTTPException(status_code=400, detail="Deadline date cannot be earlier than start date.")
        except ValueError:
            pass

    date_changed = start_changed or deadline_changed or time_changed

    # Case A: Assignee who is NOT creator/HOD/Admin
    if not is_owner and not is_admin and not is_hod and is_assigned:
        # Assignees cannot change start_date or deadline directly without ownership
        if "start_date" in update_data or "deadline" in update_data:
            raise HTTPException(status_code=403, detail="Only task creator, HOD, or Administrator can reschedule task dates.")

        allowed_keys = {'status', 'progress', 'subtasks', 'reported_progress'}
        filtered_update = {k: v for k, v in update_data.items() if k in allowed_keys}
        
        # Merge subtasks properly
        if 'subtasks' in filtered_update:
            existing_subtasks = existing_data.get('subtasks', [])
            new_subtasks = filtered_update['subtasks']
            merged_subtasks = []
            ext_map = {st['id']: st for st in existing_subtasks}
            for new_st in new_subtasks:
                if new_st['id'] in ext_map:
                    merged_st = ext_map[new_st['id']].copy()
                    merged_st['completed'] = new_st.get('completed', False)
                    merged_subtasks.append(merged_st)
            
            filtered_update['subtasks'] = merged_subtasks
            
            # Calculate reported checklist progress without increasing official verified progress
            if merged_subtasks:
                completed = sum(1 for st in merged_subtasks if st['completed'])
                prog_val = int((completed / len(merged_subtasks)) * 100)
                filtered_update['reported_progress'] = f"{prog_val}%"
                
                current_verified = existing_data.get('verified_progress') or existing_data.get('progress') or '0%'
                if prog_val > int(str(current_verified).replace('%', '') or '0'):
                    filtered_update['verification_status'] = 'PENDING'
                    if prog_val == 100:
                        filtered_update['status'] = 'Awaiting Approval'
                        trigger_notification(db, "department", "APPROVAL", "Approval Request", f"{existing_data.get('assigned')} submitted 100% completion for {existing_data.get('title')} for HOD review.", "/approvals", "High", "🟣", entity_id=f"tsk_verify_{task_id}", entity_type="approval")
                    else:
                        filtered_update['status'] = 'IN_PROGRESS'
        
        # Direct progress update redirected to reported_progress
        if 'progress' in filtered_update:
            claimed_prog = filtered_update.pop('progress')
            filtered_update['reported_progress'] = claimed_prog
            current_verified = existing_data.get('verified_progress') or existing_data.get('progress') or '0%'
            c_val = int(str(claimed_prog).replace('%', '') or '0')
            v_val = int(str(current_verified).replace('%', '') or '0')
            if c_val > v_val:
                filtered_update['verification_status'] = 'PENDING'
                if c_val == 100:
                    filtered_update['status'] = 'Awaiting Approval'
                    trigger_notification(db, "department", "APPROVAL", "Approval Request", f"{existing_data.get('assigned')} submitted {existing_data.get('title')} for approval.", "/approvals", "High", "🟣", entity_id=f"tsk_verify_{task_id}", entity_type="approval")
                else:
                    filtered_update['status'] = 'IN_PROGRESS'
            record_task_activity(db, task_id, 'PROGRESS_REPORTED', current_user.id, current_user.name, prev_val=str(current_verified), new_val=str(claimed_prog), description=f'Reported progress: {claimed_prog} (Awaiting HOD verification)')

        if 'verified_progress' not in existing_data:
            filtered_update['verified_progress'] = existing_data.get('progress', '0%')

        if filtered_update.get('status') and filtered_update.get('status') != existing_data.get('status'):
            if filtered_update['status'] == 'IN_PROGRESS' and existing_data.get('status') != 'IN_PROGRESS':
                record_task_activity(db, task_id, 'TASK_STARTED', current_user.id, current_user.name, prev_val=existing_data.get('status'), new_val='IN_PROGRESS')
            elif filtered_update['status'] == 'Awaiting Approval':
                record_task_activity(db, task_id, 'SUBMITTED_FOR_REVIEW', current_user.id, current_user.name, prev_val=existing_data.get('status'), new_val='Awaiting Approval')

        doc_ref.update(filtered_update)
        return normalize_task_verification(doc_ref.get().to_dict())

    # Handle depends_on updates
    if 'depends_on' in update_data:
        candidate_deps = [d.strip() for d in (update_data.get('depends_on') or []) if d.strip()]
        update_data['depends_on'] = candidate_deps
        if candidate_deps:
            check_circular_dependencies(db, task_id, candidate_deps)
            if current_user.role != RoleEnum.ADMIN and current_user.department_id:
                for d_id in candidate_deps:
                    p_doc = db.collection('tasks').document(d_id).get()
                    if p_doc.exists and p_doc.to_dict().get('department_id') != current_user.department_id:
                        raise HTTPException(status_code=400, detail=f"Cannot add prerequisite '{d_id}' from another department.")

        dep_status, blocked_by = evaluate_dependency_readiness(db, candidate_deps)
        update_data['dependency_status'] = dep_status
        update_data['blocked_by'] = blocked_by

    # Case B: Creator, HOD, or Admin
    # Handle single/multi-assignee updates with full validation & deduplication
    newly_added_assignees: List[str] = []
    if "assignee_ids" in update_data or "assigned_id" in update_data:
        if "assignee_ids" in update_data:
            raw_update_ids = list(update_data.get("assignee_ids") or [])
            if not raw_update_ids and update_data.get("assigned_id"):
                raw_update_ids = [update_data["assigned_id"]]
        else:
            raw_update_ids = [update_data["assigned_id"]] if update_data.get("assigned_id") else []

        if not raw_update_ids:
            raise HTTPException(status_code=400, detail="At least one assigned member is required.")

        (
            deduped_ids,
            resolved_names,
            primary_id,
            combined_assigned,
            target_dept_id,
            is_admin_assigned,
            primary_role,
        ) = _resolve_and_validate_assignees(
            db,
            current_user,
            raw_update_ids,
            fallback_dept_id=existing_data.get("department_id") or current_user.department_id,
        )
        prev_ids = set(existing_data.get("assignee_ids") or ([existing_data["assigned_id"]] if existing_data.get("assigned_id") else []))
        newly_added_assignees = [uid for uid in deduped_ids if uid not in prev_ids]

        update_data["assignee_ids"] = deduped_ids
        update_data["assignees"] = resolved_names
        update_data["assigned_id"] = primary_id
        update_data["assigned"] = combined_assigned
        if is_admin:
            update_data["is_admin_assigned"] = is_admin_assigned
            if target_dept_id:
                update_data["department_id"] = target_dept_id
        if primary_role:
            update_data["assigned_role"] = primary_role

    # Ensure date shifting does NOT automatically increase verified progress or mark complete
    if 'subtasks' in update_data:
        subs = update_data['subtasks']
        if subs:
            completed = sum(1 for st in subs if st['completed'])
            prog_val = int((completed / len(subs)) * 100)
            update_data['progress'] = f"{prog_val}%"
            if prog_val == 100:
                update_data['status'] = "Awaiting Approval" if update_data.get("require_approval", existing_data.get("require_approval", False)) else "Completed"
                if update_data['status'] == "Awaiting Approval":
                    trigger_notification(db, "department", "APPROVAL", "Approval Request", f"{existing_data.get('assigned')} submitted {existing_data.get('title')} for approval.", "/approvals", "High", "🟣", entity_id=f"tsk_verify_{task_id}", entity_type="approval")
            
    # Status changes by HOD
    if "status" in update_data and update_data["status"] != existing_data.get("status"):
        new_status = update_data["status"]
        if new_status == "Completed" and existing_data.get("status") == "Awaiting Approval":
            if existing_data.get("assigned_id"):
                trigger_notification(db, existing_data.get("assigned_id"), "TASK APPROVED", "Task Approved", f"Your task '{existing_data.get('title')}' was approved by HOD.", "/tasks", "Low", "🟢", entity_id=task_id, entity_type="task")
        elif new_status != "Completed" and existing_data.get("status") == "Awaiting Approval":
            if existing_data.get("assigned_id"):
                trigger_notification(db, existing_data.get("assigned_id"), "REVISION REQUIRED", "Revision Required", f"HOD requested changes to '{existing_data.get('title')}'.", "/tasks", "High", "🔴", entity_id=task_id, entity_type="task")

    if update_data.get('status') and update_data.get('status') != existing_data.get('status'):
        st = update_data['status']
        if st == 'IN_PROGRESS':
            record_task_activity(db, task_id, 'TASK_STARTED', current_user.id, current_user.name, prev_val=existing_data.get('status'), new_val=st)
        elif st == 'Completed':
            record_task_activity(db, task_id, 'TASK_COMPLETED', current_user.id, current_user.name, prev_val=existing_data.get('status'), new_val=st)
        elif st == 'Awaiting Approval':
            record_task_activity(db, task_id, 'SUBMITTED_FOR_REVIEW', current_user.id, current_user.name, prev_val=existing_data.get('status'), new_val=st)

    if update_data.get('progress') and str(update_data.get('progress')) != str(existing_data.get('progress')):
        record_task_activity(db, task_id, 'PROGRESS_UPDATED', current_user.id, current_user.name, prev_val=str(existing_data.get('progress')), new_val=str(update_data.get('progress')))

    if update_data.get('assigned') and update_data.get('assigned') != existing_data.get('assigned'):
        record_task_activity(db, task_id, 'TASK_ASSIGNED', current_user.id, current_user.name, prev_val=existing_data.get('assigned'), new_val=update_data.get('assigned'))

    for notify_uid in newly_added_assignees:
        try:
            trigger_notification(
                db,
                notify_uid,
                "ASSIGNMENT",
                "Task Assigned",
                f"You have been assigned to task '{update_data.get('title', existing_data.get('title'))}'.",
                "/tasks",
                update_data.get("priority", existing_data.get("priority", "Medium")),
                "🔵",
                entity_id=task_id,
                entity_type="task",
            )
        except Exception as e:
            logger.warning(f"Failed to notify newly assigned member {notify_uid}: {e}")

    if date_changed:
        record_task_activity(
            db, task_id, 'TASK_RESCHEDULED', current_user.id, current_user.name,
            prev_val=f"{old_start} (Deadline: {old_deadline})",
            new_val=f"{new_start} (Deadline: {update_data.get('deadline')})",
            description=f"Rescheduled by {current_user.name} ({'Creator' if is_owner else current_user.role.value}). Reason: {reschedule_reason or 'None provided'}"
        )

    doc_ref.update(update_data)
    updated_result = doc_ref.get().to_dict()

    # Keep linked pending approval record in sync if task was modified before approval
    approval_id = existing_data.get("approval_id")
    if approval_id and (existing_data.get("approval_status") or "").upper() == "PENDING":
        try:
            app_updates = {}
            if "title" in update_data:
                app_updates["title"] = f"Task Approval: {update_data['title']}"
            if "priority" in update_data:
                app_updates["priority"] = update_data["priority"]
            if "description" in update_data:
                app_updates["comments"] = update_data["description"]
            if app_updates:
                db.collection('approvals').document(approval_id).update(app_updates)
        except Exception as e:
            logger.warning(f"Failed to sync linked approval record {approval_id}: {e}")

    # Record Audit Log
    record_audit_log(
        db=db,
        item_type="TASK",
        item_id=task_id,
        action="RESCHEDULED" if date_changed else "EDITED",
        performed_by_id=current_user.id,
        performed_by_name=current_user.name,
        performed_by_role=str(current_user.role.value if hasattr(current_user.role, 'value') else current_user.role),
        creator_id=creator_id,
        creator_name=existing_data.get("creator_name"),
        previous_start=old_start,
        new_start=effective_start or old_start,
        previous_deadline=old_deadline,
        new_deadline=updated_result.get("deadline"),
        reason=reschedule_reason,
        approval_status=updated_result.get("status")
    )

    return normalize_task_verification(calculate_task_risk(updated_result, 1))

@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.FACULTY, RoleEnum.TEACHER]))
):
    doc_ref = db.collection('tasks').document(task_id)
    if not doc_ref.get().exists:
        raise HTTPException(status_code=404, detail="Task not found")
        
    doc_ref.delete()
    return None

@router.post("/{task_id}/review", response_model=TaskResponse)
def review_task(
    task_id: str,
    review_in: TaskReviewRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.FACULTY, RoleEnum.TEACHER]))
):
    doc_ref = db.collection('tasks').document(task_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")

    existing_data = doc.to_dict()
    decision = review_in.decision.upper()
    remarks = (review_in.remarks or "").strip()
    assigned_user_id = existing_data.get("assigned_id")
    task_title = existing_data.get("title", "Task")

    # Anti-Self-Approval Enforcement:
    # A task assignee CANNOT verify their own completion report under any circumstances.
    is_assignee = (
        current_user.id == assigned_user_id or
        current_user.name.lower() in existing_data.get("assigned", "").lower() or
        current_user.id in existing_data.get("assignee_ids", [])
    )
    if is_assignee and current_user.role != RoleEnum.ADMIN:
        raise HTTPException(
            status_code=403,
            detail="Self-approval prohibited: Task assignee cannot verify or sign off their own reported completion."
        )

    # If the task was assigned directly by Admin to an HOD, verification authority resides with Admin
    if existing_data.get("is_admin_assigned") or existing_data.get("creator_role") == "ADMIN":
        if current_user.role != RoleEnum.ADMIN:
            raise HTTPException(
                status_code=403,
                detail="This institutional task was assigned by an Administrator. Verification requires Administrator sign-off."
            )

    now_iso = datetime.utcnow().isoformat()
    is_creation_approval_pending = (
        (existing_data.get("approval_status") or "").upper() == "PENDING"
        or existing_data.get("status") == "Pending Approval"
    )
    linked_approval_id = existing_data.get("approval_id")

    if decision == "APPROVE":
        if is_creation_approval_pending:
            target_progress = existing_data.get("verified_progress") or existing_data.get("progress") or "0%"
            update_data = {
                "approval_status": "APPROVED",
                "is_active": True,
                "status": "IN_PROGRESS" if target_progress not in ("0%", "0", "") else "TODO",
                "verification_status": "APPROVED",
                "approved_by": current_user.id,
                "approved_at": now_iso,
                "verified_by": current_user.name,
                "verified_at": now_iso,
                "rejection_reason": None,
            }
            if linked_approval_id:
                try:
                    db.collection("approvals").document(linked_approval_id).update({
                        "status": "Approved",
                        "reviewed_at": now_iso,
                        "reviewed_by": current_user.id,
                        "reviewer_name": current_user.name,
                    })
                except Exception as e:
                    logger.warning(f"Failed to sync approval {linked_approval_id}: {e}")
            notif_type = "TASK_APPROVED"
            notif_title = "Task Approved & Activated"
            notif_msg = f"Task '{task_title}' has been approved by {current_user.name}."
            notif_icon = "🟢"
            notif_priority = "Low"
        else:
            if review_in.accepted_progress:
                raw_prog = review_in.accepted_progress.strip()
                if not raw_prog.endswith("%"):
                    raw_prog = f"{raw_prog}%"
                target_progress = raw_prog
            elif (existing_data.get("verification_status") or "").upper() == "PENDING" and existing_data.get("reported_progress"):
                target_progress = existing_data["reported_progress"]
            else:
                # If no higher pending progress claim exists (or already verified < 100%), approve completes the task
                target_progress = "100%"

            is_all_done = (target_progress == "100%")
            update_data = {
                "status": "COMPLETED" if is_all_done else "IN_PROGRESS",
                "progress": target_progress,
                "verified_progress": target_progress,
                "reported_progress": target_progress,
                "verification_status": "APPROVED",
                "verified_by": current_user.name,
                "verified_at": now_iso,
                "rejection_reason": None
            }
            notif_type = "TASK_APPROVED"
            notif_title = "Work Verified & Approved"
            notif_msg = f"Task Approved: Work on '{task_title}' verified by {current_user.name} ({target_progress})."
            notif_icon = "🟢"
            notif_priority = "Low"

    elif decision == "RECHECK":
        if not remarks:
            raise HTTPException(status_code=400, detail="Revision feedback notes are required for re-check.")
        current_verified = existing_data.get("verified_progress") or existing_data.get("progress") or "0%"
        update_data = {
            "status": "REVISION_REQUIRED",
            "progress": current_verified,
            "verified_progress": current_verified,
            "verification_status": "REVISION_REQUIRED",
            "verified_by": current_user.name,
            "verified_at": now_iso,
            "rejection_reason": remarks
        }
        notif_type = "TASK_REVISION"
        notif_title = "Action Required - Task Re-check"
        notif_msg = f"Action Required - Task Re-check: '{task_title}' was not approved. Revision notes: '{remarks}'. Please revise and resubmit."
        notif_icon = "🟡"
        notif_priority = "High"

    elif decision == "REJECT":
        if not remarks:
            raise HTTPException(status_code=400, detail="Reason for rejection is required.")
        # Rejection preserves previously verified progress! Does NOT reset to 0% if previously verified!
        current_verified = existing_data.get("verified_progress") or existing_data.get("progress") or "0%"
        update_data = {
            "status": "REJECTED",
            "progress": current_verified,
            "verified_progress": current_verified,
            "verification_status": "REJECTED",
            "verified_by": current_user.name,
            "verified_at": now_iso,
            "rejection_reason": remarks
        }
        if is_creation_approval_pending:
            update_data["approval_status"] = "REJECTED"
            update_data["is_active"] = False
            if linked_approval_id:
                try:
                    db.collection("approvals").document(linked_approval_id).update({
                        "status": "Rejected",
                        "comments": remarks,
                        "reviewed_at": now_iso,
                        "reviewed_by": current_user.id,
                        "reviewer_name": current_user.name,
                    })
                except Exception as e:
                    logger.warning(f"Failed to sync rejected approval {linked_approval_id}: {e}")
        notif_type = "TASK_REJECTED"
        notif_title = "Task Rejected"
        notif_msg = f"Task Rejected: '{task_title}' was rejected. Reason: '{remarks}'. Please re-attempt this work."
        notif_icon = "🔴"
        notif_priority = "High"

    else:
        raise HTTPException(status_code=400, detail="Invalid review decision. Must be APPROVE, RECHECK, or REJECT.")

    # Save remarks as a comment if provided
    if remarks:
        comment_id = f"cmt_{uuid.uuid4().hex[:8]}"
        comment_data = {
            "id": comment_id,
            "task_id": task_id,
            "author_id": current_user.id,
            "author_name": current_user.name,
            "content": f"[{decision}] {remarks}",
            "mentions": [],
            "created_at": datetime.utcnow().isoformat()
        }
        db.collection('task_comments').document(comment_id).set(comment_data)

    if decision == "APPROVE":
        record_task_activity(db, task_id, 'APPROVED', current_user.id, current_user.name, description=f'Approved by {current_user.name}', prev_val=existing_data.get('status'), new_val=update_data.get('status', 'COMPLETED'))
    elif decision == "RECHECK":
        record_task_activity(db, task_id, 'REOPENED', current_user.id, current_user.name, description=f'Reopened for revision: {remarks}', prev_val=existing_data.get('status'), new_val='REVISION_REQUIRED')
    elif decision == "REJECT":
        record_task_activity(db, task_id, 'REJECTED', current_user.id, current_user.name, description=f'Rejected: {remarks}', prev_val=existing_data.get('status'), new_val='REJECTED')

    doc_ref.update(update_data)

    # Audit log entry
    db.collection('activity_logs').document().set({
        "user_id": current_user.id,
        "user_name": current_user.name,
        "action": f"Task Reviewed: {decision} - {task_title}",
        "category": "task",
        "details": f"Decision: {decision}, Remarks: {remarks or 'None'}",
        "timestamp": datetime.utcnow().isoformat()
    })

    # Trigger targeted notification to assigned faculty
    if assigned_user_id:
        trigger_notification(
            db,
            user_id=assigned_user_id,
            notif_type=notif_type,
            title=notif_title,
            message=notif_msg,
            target_route="/tasks",
            priority=notif_priority,
            icon=notif_icon,
            entity_id=task_id,
            entity_type="task",
        )

    updated_data = doc_ref.get().to_dict()

    # If this task reached 100% verified or COMPLETED, unblock downstream dependent tasks
    is_now_complete = (update_data.get("verified_progress") == "100%" or update_data.get("status") in ["Completed", "COMPLETED"])
    if is_now_complete:
        dept_id = existing_data.get("department_id")
        dep_query = db.collection('tasks')
        if dept_id:
            dep_query = dep_query.where('department_id', '==', dept_id)
        downstream_docs = list(dep_query.stream())
        for ddoc in downstream_docs:
            ddata = ddoc.to_dict()
            d_deps = ddata.get("depends_on") or []
            if task_id in d_deps:
                # Re-evaluate downstream dependency readiness
                new_status, new_blocked_by = evaluate_dependency_readiness(db, d_deps)
                ddoc.reference.update({
                    "dependency_status": new_status,
                    "blocked_by": new_blocked_by
                })
                # If newly unblocked, trigger notification
                if new_status == "READY" and ddata.get("dependency_status") == "BLOCKED" and ddata.get("assigned_id"):
                    trigger_notification(
                        db,
                        user_id=ddata["assigned_id"],
                        notif_type="TASK_READY",
                        title="Prerequisite Completed - Task Ready",
                        message=f"Prerequisite '{task_title}' completed. Task '{ddata.get('title')}' is now unblocked and ready to start.",
                        target_route="/tasks",
                        priority=ddata.get("priority", "Medium"),
                        icon="🚀",
                        entity_id=ddata.get("id", ddoc.id),
                        entity_type="task",
                    )

    return normalize_task_verification(calculate_task_risk(updated_data, 1))



@router.get('/{task_id}/activity')

def get_task_activity(task_id: str, db: Client = Depends(get_db), current_user: User = Depends(get_current_active_user)):

    docs = list(db.collection('task_activity').where('task_id', '==', task_id).stream())

    activities = [d.to_dict() for d in docs]

    activities.sort(key=lambda x: x.get('timestamp', ''))

    return activities



@router.get('/{task_id}/work-log')

def get_task_work_logs(task_id: str, db: Client = Depends(get_db), current_user: User = Depends(get_current_active_user)):

    docs = list(db.collection('work_logs').where('task_id', '==', task_id).stream())

    logs = [d.to_dict() for d in docs]

    logs.sort(key=lambda x: x.get('timestamp', ''), reverse=True)

    return logs



@router.post('/{task_id}/work-log')

def add_work_log(task_id: str, work_log: WorkLogCreate, db: Client = Depends(get_db), current_user: User = Depends(get_current_active_user)):

    doc_ref = db.collection('tasks').document(task_id)

    doc = doc_ref.get()

    if not doc.exists:

        raise HTTPException(status_code=404, detail='Task not found')

    task_data = doc.to_dict()

    

    # Check permissions

    a_ids = task_data.get('assignee_ids', [])

    if current_user.id != task_data.get('assigned_id') and current_user.id not in a_ids and current_user.name.lower() not in task_data.get('assigned', '').lower():

        if current_user.role not in [RoleEnum.ADMIN, RoleEnum.HOD]:

            raise HTTPException(status_code=403, detail='Not authorized to update this task')

            

    old_progress = task_data.get('progress', '0%')

    new_progress = work_log.progress

    

    # Create work log

    log_id = str(uuid.uuid4())

    log_data = {

        'id': log_id,

        'task_id': task_id,

        'user_id': current_user.id,

        'user_name': current_user.name,

        'time_spent': work_log.time_spent,

        'progress': work_log.progress,

        'notes': work_log.notes,

        'document_reference': work_log.document_reference,

        'timestamp': datetime.utcnow().isoformat() + 'Z'

    }

    db.collection('work_logs').document(log_id).set(log_data)

    

    # Create Activity event for Work Log

    record_task_activity(db, task_id, 'WORK_LOG_ADDED', current_user.id, current_user.name, description=f'Work completed: {work_log.notes[:50]}...', doc_ref=work_log.document_reference)

    

    # Update Reported Progress and set verification_status to PENDING
    current_verified = task_data.get('verified_progress') or old_progress
    c_val = int(str(new_progress).replace('%', '') or '0')
    v_val = int(str(current_verified).replace('%', '') or '0')
    
    update_fields = {
        'reported_progress': new_progress,
        'verification_status': 'PENDING' if c_val > v_val else task_data.get('verification_status', 'NOT_SUBMITTED')
    }
    if 'verified_progress' not in task_data:
        update_fields['verified_progress'] = old_progress
        
    if c_val == 100:
        update_fields['status'] = 'Awaiting Approval'
        trigger_notification(db, "department", "APPROVAL", "Approval Request", f"{task_data.get('assigned')} submitted 100% completion on {task_data.get('title')} for HOD review.", "/approvals", "High", "🟣", entity_id=f"tsk_verify_{task_id}", entity_type="approval")
    elif task_data.get('status') == 'Pending' and c_val > 0:
        update_fields['status'] = 'IN_PROGRESS'
        
    record_task_activity(db, task_id, 'PROGRESS_REPORTED', current_user.id, current_user.name, prev_val=str(current_verified), new_val=str(new_progress), description=f'Work log reported progress: {new_progress} (Awaiting HOD verification)')
    doc_ref.update(update_fields)
    return log_data







@router.get("/{task_id}/dependencies")
def get_task_dependencies(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Returns upstream prerequisites (tasks this task depends on) 
    and downstream blocked tasks (tasks that depend on this task).
    """
    doc_ref = db.collection('tasks').document(task_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")

    task_data = doc.to_dict()
    depends_on_ids = task_data.get("depends_on") or []

    # Upstream prerequisites
    prerequisites = []
    for pid in depends_on_ids:
        pdoc = db.collection('tasks').document(pid).get()
        if pdoc.exists:
            pdata = pdoc.to_dict()
            prerequisites.append({
                "id": pid,
                "title": pdata.get("title", "Untitled"),
                "status": pdata.get("status", "Pending"),
                "assigned": pdata.get("assigned", ""),
                "verified_progress": pdata.get("verified_progress") or (pdata.get("progress") if pdata.get("status") in ["Completed", "COMPLETED"] else "0%"),
                "deadline": pdata.get("deadline", "")
            })

    # Downstream dependent tasks (tasks where this task_id is in their depends_on)
    query = db.collection('tasks')
    if task_data.get("department_id"):
        query = query.where('department_id', '==', task_data.get("department_id"))
    all_dept_tasks = [d.to_dict() for d in query.stream()]
    
    downstream_blocked = []
    for dtask in all_dept_tasks:
        if dtask.get("id") != task_id and task_id in (dtask.get("depends_on") or []):
            downstream_blocked.append({
                "id": dtask.get("id"),
                "title": dtask.get("title", "Untitled"),
                "status": dtask.get("status", "Pending"),
                "assigned": dtask.get("assigned", ""),
                "dependency_status": dtask.get("dependency_status", "BLOCKED"),
                "deadline": dtask.get("deadline", "")
            })

    return {
        "task_id": task_id,
        "dependency_status": task_data.get("dependency_status", "READY"),
        "prerequisites": prerequisites,
        "downstream_blocked": downstream_blocked
    }

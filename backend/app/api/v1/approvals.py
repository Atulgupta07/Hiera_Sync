from typing import List, Optional, Set
from datetime import datetime
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from google.cloud.firestore import Client
from app.database.session import get_db
from app.schemas.schemas import ApprovalCreate, ApprovalUpdate, ApprovalResponse, ApprovalOverrideRequest
from app.services.audit_service import record_audit_log
from app.auth.permissions import get_current_active_user, check_role
from app.auth.helpers import normalize_email
from app.models.models import User, RoleEnum
from app.api.v1.notifications import trigger_notification
from app.utils.cache import user_cache
from app.utils.logging import logger

router = APIRouter()

DEFAULT_APPROVALS = [
    {
        "id": "app_1",
        "title": "Final Year Project Review",
        "requested": "AIML Final Year Students",
        "assigned": "Dr. Animesh Tayal",
        "priority": "High",
        "status": "Pending",
        "type": "Project Review",
        "comments": "Review of ML models and implementation for batch 2026.",
        "created_at": "2026-08-01T10:00:00Z"
    },
    {
        "id": "app_2",
        "title": "AI Lab Equipment Request",
        "requested": "AI Lab Coordinator",
        "assigned": "Mrs. Neha Gurnani",
        "priority": "Medium",
        "status": "Pending",
        "type": "Equipment Request",
        "comments": "Procurement of 10 RTX 4090 GPU workstations for student lab.",
        "created_at": "2026-08-01T10:00:00Z"
    },
    {
        "id": "app_3",
        "title": "Machine Learning Workshop Approval",
        "requested": "AIML Student Club",
        "assigned": "Ms. Sweta Arun Bokade",
        "priority": "Low",
        "status": "Approved",
        "type": "Workshop Approval",
        "comments": "Hands-on PyTorch and NLP workshop scheduled for department students.",
        "created_at": "2026-08-01T10:00:00Z",
        "reviewed_at": "2026-08-02T14:30:00Z"
    },
    {
        "id": "app_4",
        "title": "Research Paper Submission Review",
        "requested": "Student Research Team",
        "assigned": "Dr. Bhushan Mahendra Manjre",
        "priority": "High",
        "status": "Pending",
        "type": "Research Review",
        "comments": "Draft paper submission on Computer Vision in Healthcare for IEEE conference.",
        "created_at": "2026-08-01T10:00:00Z"
    }
]


def _get_hod_dept_tokens(db: Client, current_user: User) -> Set[str]:
    """Collects valid department identifiers (id, code, name, AIML alias) for the current HOD."""
    tokens: Set[str] = set()
    if current_user.department_id:
        tokens.add(current_user.department_id.strip().lower())
        try:
            dept_doc = db.collection('departments').document(current_user.department_id).get()
            if dept_doc.exists:
                d = dept_doc.to_dict()
                for key in ('id', 'code', 'name'):
                    if d.get(key):
                        tokens.add(str(d[key]).strip().lower())
                if 'machine' in str(d.get('name', '')).lower() or 'ai' in str(d.get('name', '')).lower():
                    tokens.add('aiml')
        except Exception:
            pass
    return tokens


def _dept_matches(item_dept: Optional[str], current_user: User, dept_tokens: Set[str]) -> bool:
    if current_user.role == RoleEnum.ADMIN:
        return True
    if not item_dept or not current_user.department_id:
        return True
    return item_dept.strip().lower() in dept_tokens


def _resolve_target_route(item: dict) -> str:
    if item.get("target_route"):
        return item["target_route"]
    item_type = (item.get("item_type") or "").upper()
    if item.get("event_id") or item_type == "EVENT":
        return "/calendar"
    if item.get("task_id") or item_type in ("TASK", "TASK_COMPLETION", "REPORT"):
        return "/tasks"
    if item.get("join_request_id") or item_type == "JOIN_REQUEST":
        return "/employees"
    return "/approvals"


@router.get("/", response_model=List[ApprovalResponse])
def get_approvals(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Retrieve real approval requests from database with department and user scoping.
    HOD/Admin sees approvals collection items PLUS any pending calendar events,
    pending tasks, task completion sign-offs, submitted work reports, and pending
    department join requests requiring HOD/Admin review.
    Faculty/Teacher sees requests they submitted.
    """
    approvals_ref = db.collection('approvals')
    docs = list(approvals_ref.stream())
    approvals: List[dict] = []

    is_admin_or_hod = current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD]
    dept_tokens = _get_hod_dept_tokens(db, current_user) if current_user.role == RoleEnum.HOD else set()

    seen_event_ids: Set[str] = set()
    seen_task_ids: Set[str] = set()
    seen_report_ids: Set[str] = set()

    if docs:
        for doc in docs:
            app_data = doc.to_dict()
            if not app_data.get("id"):
                app_data["id"] = doc.id
            dept_id = app_data.get("department_id")

            # Role scoping
            if not is_admin_or_hod:
                if app_data.get("requester_id") != current_user.id:
                    continue
            else:
                # Allow if item matches department OR is explicitly assigned to this HOD
                is_assigned_approver = app_data.get("approver_id") == current_user.id
                if not is_assigned_approver and not _dept_matches(dept_id, current_user, dept_tokens):
                    continue

            app_data["target_route"] = _resolve_target_route(app_data)
            approvals.append(app_data)

            if app_data.get("event_id"):
                seen_event_ids.add(app_data["event_id"])
            if app_data.get("task_id"):
                seen_task_ids.add(app_data["task_id"])
            if app_data.get("report_id"):
                seen_report_ids.add(app_data["report_id"])

    # Surface any pending items requiring HOD/Admin approval that do not have an `approvals` record
    if is_admin_or_hod:
        # 1. Pending Calendar Events
        try:
            for edoc in db.collection('events').stream():
                evt = edoc.to_dict()
                eid = evt.get("id") or edoc.id
                if eid in seen_event_ids:
                    continue
                estatus = (evt.get("status") or "").upper()
                if estatus == "PENDING" or (evt.get("requires_approval") and estatus not in ("UPCOMING", "APPROVED", "COMPLETED", "REJECTED")):
                    if not _dept_matches(evt.get("department_id"), current_user, dept_tokens):
                        continue
                    approvals.append({
                        "id": f"evt_pending_{eid}",
                        "title": f"Event Approval: {evt.get('title', 'Calendar Activity')}",
                        "requested": evt.get("creator_name") or evt.get("organizer_name") or "Faculty Member",
                        "assigned": current_user.name,
                        "requester_id": evt.get("creator_id"),
                        "approver_id": current_user.id,
                        "department_id": evt.get("department_id"),
                        "event_id": eid,
                        "item_type": "EVENT",
                        "priority": evt.get("priority", "Medium"),
                        "status": "Pending",
                        "created_at": evt.get("created_at") or evt.get("updated_at"),
                        "reviewed_at": None,
                        "comments": evt.get("description") or f"Scheduled for {evt.get('start_date', 'TBD')}",
                        "target_route": "/calendar",
                    })
                    seen_event_ids.add(eid)
        except Exception as e:
            logger.warning(f"Error scanning pending events for approvals: {e}")

        # 2. Pending Tasks (teacher task creation OR task completion awaiting approval)
        try:
            for tdoc in db.collection('tasks').stream():
                tsk = tdoc.to_dict()
                tid = tsk.get("id") or tdoc.id
                if not _dept_matches(tsk.get("department_id"), current_user, dept_tokens):
                    continue

                t_approval_status = (tsk.get("approval_status") or "").upper()
                t_status = tsk.get("status") or ""
                t_verif_status = (tsk.get("verification_status") or "").upper()
                is_admin_task = (tsk.get("creator_role") or "").upper() == "ADMIN" or bool(tsk.get("is_admin_assigned"))

                # Skip Admin tasks when viewed by HOD if Admin is the required reviewer
                if current_user.role == RoleEnum.HOD and is_admin_task and tsk.get("assigned_id") == current_user.id:
                    continue

                if tid not in seen_task_ids and (t_approval_status == "PENDING" or t_status == "Pending Approval"):
                    approvals.append({
                        "id": f"tsk_create_{tid}",
                        "title": f"Task Approval: {tsk.get('title', 'Task')}",
                        "requested": tsk.get("creator_name") or tsk.get("assigned") or "Faculty",
                        "assigned": current_user.name,
                        "requester_id": tsk.get("creator_id"),
                        "approver_id": current_user.id,
                        "department_id": tsk.get("department_id"),
                        "task_id": tid,
                        "item_type": "TASK",
                        "priority": tsk.get("priority", "Medium"),
                        "status": "Pending",
                        "created_at": tsk.get("created_at"),
                        "reviewed_at": None,
                        "comments": tsk.get("description") or f"Deadline: {tsk.get('deadline', 'TBD')}",
                        "target_route": "/tasks",
                    })
                    seen_task_ids.add(tid)
                elif t_status == "Awaiting Approval" or t_verif_status == "PENDING":
                    rep_prog = tsk.get("reported_progress") or tsk.get("progress") or "100%"
                    approvals.append({
                        "id": f"tsk_verify_{tid}",
                        "title": f"Task Completion Approval: {tsk.get('title', 'Task')}",
                        "requested": tsk.get("assigned") or "Faculty",
                        "assigned": current_user.name,
                        "requester_id": tsk.get("assigned_id"),
                        "approver_id": current_user.id,
                        "department_id": tsk.get("department_id"),
                        "task_id": tid,
                        "item_type": "TASK_COMPLETION",
                        "priority": tsk.get("priority", "High"),
                        "status": "Pending",
                        "created_at": tsk.get("updated_at") or tsk.get("created_at"),
                        "reviewed_at": None,
                        "comments": f"Reported progress: {rep_prog} (awaiting verification sign-off)",
                        "target_route": "/tasks",
                    })
        except Exception as e:
            logger.warning(f"Error scanning pending tasks for approvals: {e}")

        # 3. Submitted Work Reports pending review
        try:
            for rdoc in db.collection('reports').stream():
                rep = rdoc.to_dict()
                rid = rep.get("id") or rdoc.id
                if rid in seen_report_ids:
                    continue
                if (rep.get("status") or "").upper() != "SUBMITTED":
                    continue
                if not _dept_matches(rep.get("department_id"), current_user, dept_tokens):
                    continue
                if current_user.role == RoleEnum.HOD and rep.get("faculty_id") == current_user.id:
                    continue
                approvals.append({
                    "id": f"rep_pending_{rid}",
                    "title": f"Work Report Approval: {rep.get('title', 'Work Report')}",
                    "requested": rep.get("faculty_name") or "Faculty",
                    "assigned": current_user.name,
                    "requester_id": rep.get("faculty_id"),
                    "approver_id": current_user.id,
                    "department_id": rep.get("department_id"),
                    "task_id": rep.get("task_id"),
                    "report_id": rid,
                    "item_type": "REPORT",
                    "priority": "High",
                    "status": "Pending",
                    "created_at": rep.get("created_at"),
                    "reviewed_at": None,
                    "comments": f"Claimed {rep.get('reported_progress', '100%')}: {rep.get('description', '')}",
                    "target_route": "/tasks",
                })
        except Exception as e:
            logger.warning(f"Error scanning submitted reports for approvals: {e}")

        # 4. Pending Department Join Requests
        try:
            for jdoc in db.collection('join_requests').stream():
                jreq = jdoc.to_dict()
                jid = jreq.get("id") or jdoc.id
                if (jreq.get("status") or "").lower() != "pending":
                    continue
                if not _dept_matches(jreq.get("department_id"), current_user, dept_tokens):
                    continue
                approvals.append({
                    "id": f"join_pending_{jid}",
                    "title": f"Department Join Request: {jreq.get('faculty_name', 'Faculty')}",
                    "requested": jreq.get("faculty_name") or jreq.get("faculty_email") or "Faculty",
                    "assigned": current_user.name,
                    "requester_id": jreq.get("faculty_id"),
                    "approver_id": current_user.id,
                    "department_id": jreq.get("department_id"),
                    "join_request_id": jid,
                    "item_type": "JOIN_REQUEST",
                    "priority": "High",
                    "status": "Pending",
                    "created_at": jreq.get("requested_at"),
                    "reviewed_at": None,
                    "comments": f"{jreq.get('faculty_email', '')} requested to join {jreq.get('department_name') or jreq.get('department_code', '')}",
                    "target_route": "/employees",
                })
        except Exception as e:
            logger.warning(f"Error scanning pending join requests for approvals: {e}")

    if not docs and not approvals and is_admin_or_hod:
        approvals = DEFAULT_APPROVALS

    # Sort with Pending first, then by created_at descending
    approvals.sort(key=lambda x: (0 if (x.get("status") or "").lower() == "pending" else 1, ""), reverse=False)
    pending_items = [a for a in approvals if (a.get("status") or "").lower() == "pending"]
    other_items = [a for a in approvals if (a.get("status") or "").lower() != "pending"]
    pending_items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    other_items.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return pending_items + other_items


@router.post("/", response_model=ApprovalResponse)
def create_approval(
    approval: ApprovalCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    approval_id = str(uuid.uuid4())
    db_approval = approval.dict()
    db_approval['id'] = approval_id
    db_approval['requester_id'] = current_user.id
    db_approval['department_id'] = current_user.department_id
    db_approval['created_at'] = datetime.utcnow().isoformat()
    if not db_approval.get('type'):
        db_approval['type'] = "Academic Approval"
    if not db_approval.get('requested'):
        db_approval['requested'] = current_user.name
    db_approval['user_id'] = current_user.id

    db.collection('approvals').document(approval_id).set(db_approval)
    return db_approval


def _handle_synthesized_decision(
    approval_id: str,
    decision: str,  # "APPROVE" | "REJECT"
    comments: Optional[str],
    db: Client,
    current_user: User
) -> Optional[dict]:
    """Handles approve/reject actions on synthesized pending items (events, tasks, reports, join requests)."""
    now_iso = datetime.utcnow().isoformat()
    is_approve = (decision == "APPROVE")
    status_label = "Approved" if is_approve else "Rejected"
    dept_tokens = _get_hod_dept_tokens(db, current_user) if current_user.role == RoleEnum.HOD else set()

    if approval_id.startswith("evt_pending_"):
        event_id = approval_id[len("evt_pending_"):]
        evt_ref = db.collection('events').document(event_id)
        evt_doc = evt_ref.get()
        if not evt_doc.exists:
            raise HTTPException(status_code=404, detail="Pending event not found")
        evt_data = evt_doc.to_dict()
        if not _dept_matches(evt_data.get("department_id"), current_user, dept_tokens):
            raise HTTPException(status_code=403, detail="Not authorized for this department")

        evt_title = evt_data.get("title", "Event")
        if is_approve:
            evt_ref.update({
                "status": "UPCOMING",
                "requires_approval": False,
                "approved_by": current_user.id,
                "approved_at": now_iso,
                "updated_at": now_iso,
            })
        else:
            evt_ref.update({
                "status": "REJECTED",
                "rejection_reason": comments or "Rejected by HOD",
                "rejected_by": current_user.id,
                "rejected_at": now_iso,
                "updated_at": now_iso,
            })

        if evt_data.get("creator_id"):
            trigger_notification(
                db=db,
                user_id=evt_data["creator_id"],
                notif_type="Approval",
                title=f"Event {status_label}: {evt_title}",
                message=(
                    f"HOD {current_user.name} approved your event request: '{evt_title}'."
                    if is_approve
                    else f"HOD {current_user.name} rejected your event '{evt_title}'. Reason: {comments or 'Not specified'}"
                ),
                target_route="/calendar",
                priority="High",
                icon="✅" if is_approve else "❌",
                entity_id=event_id,
                entity_type="event",
            )

        return {
            "id": approval_id,
            "title": f"Event Approval: {evt_title}",
            "requested": evt_data.get("creator_name") or "Faculty",
            "assigned": current_user.name,
            "event_id": event_id,
            "department_id": evt_data.get("department_id"),
            "requester_id": evt_data.get("creator_id"),
            "approver_id": current_user.id,
            "item_type": "EVENT",
            "priority": evt_data.get("priority", "Medium"),
            "status": status_label,
            "comments": comments or evt_data.get("description"),
            "reviewed_at": now_iso,
            "created_at": evt_data.get("created_at"),
            "target_route": "/calendar",
        }

    if approval_id.startswith("tsk_create_"):
        task_id = approval_id[len("tsk_create_"):]
        tsk_ref = db.collection('tasks').document(task_id)
        tsk_doc = tsk_ref.get()
        if not tsk_doc.exists:
            raise HTTPException(status_code=404, detail="Pending task not found")
        tsk_data = tsk_doc.to_dict()
        if not _dept_matches(tsk_data.get("department_id"), current_user, dept_tokens):
            raise HTTPException(status_code=403, detail="Not authorized for this department")

        if is_approve:
            tsk_ref.update({
                "approval_status": "APPROVED",
                "status": "TODO",
                "is_active": True,
                "approved_by": current_user.id,
                "approved_at": now_iso,
                "updated_at": now_iso,
            })
        else:
            tsk_ref.update({
                "approval_status": "REJECTED",
                "status": "REJECTED",
                "is_active": False,
                "rejection_reason": comments or "Rejected by HOD",
                "updated_at": now_iso,
            })

        if tsk_data.get("creator_id"):
            trigger_notification(
                db=db,
                user_id=tsk_data["creator_id"],
                notif_type="Approval",
                title=f"Task {status_label}: {tsk_data.get('title')}",
                message=f"HOD {current_user.name} {status_label.lower()} your task '{tsk_data.get('title')}'.",
                target_route="/tasks",
                priority="High",
                icon="✅" if is_approve else "❌",
                entity_id=task_id,
                entity_type="task",
            )
        if is_approve and tsk_data.get("assigned_id"):
            trigger_notification(
                db=db,
                user_id=tsk_data["assigned_id"],
                notif_type="Assignment",
                title=f"New Task Assigned: {tsk_data.get('title')}",
                message=f"A task assigned to you has been approved by HOD: '{tsk_data.get('title')}'",
                target_route="/tasks",
                priority=tsk_data.get("priority", "Medium"),
                icon="📋",
                entity_id=task_id,
                entity_type="task",
            )

        return {
            "id": approval_id,
            "title": f"Task Approval: {tsk_data.get('title', 'Task')}",
            "requested": tsk_data.get("creator_name") or "Faculty",
            "assigned": current_user.name,
            "task_id": task_id,
            "department_id": tsk_data.get("department_id"),
            "requester_id": tsk_data.get("creator_id"),
            "approver_id": current_user.id,
            "item_type": "TASK",
            "priority": tsk_data.get("priority", "Medium"),
            "status": status_label,
            "comments": comments or tsk_data.get("description"),
            "reviewed_at": now_iso,
            "created_at": tsk_data.get("created_at"),
            "target_route": "/tasks",
        }

    if approval_id.startswith("tsk_verify_"):
        task_id = approval_id[len("tsk_verify_"):]
        tsk_ref = db.collection('tasks').document(task_id)
        tsk_doc = tsk_ref.get()
        if not tsk_doc.exists:
            raise HTTPException(status_code=404, detail="Task not found")
        tsk_data = tsk_doc.to_dict()
        if not _dept_matches(tsk_data.get("department_id"), current_user, dept_tokens):
            raise HTTPException(status_code=403, detail="Not authorized for this department")

        if is_approve:
            target_prog = tsk_data.get("reported_progress") or tsk_data.get("progress") or "100%"
            is_done = (target_prog == "100%")
            tsk_ref.update({
                "status": "COMPLETED" if is_done else "IN_PROGRESS",
                "progress": target_prog,
                "verified_progress": target_prog,
                "reported_progress": target_prog,
                "verification_status": "APPROVED",
                "verified_by": current_user.name,
                "verified_at": now_iso,
                "rejection_reason": None,
            })
        else:
            cur_ver = tsk_data.get("verified_progress") or tsk_data.get("progress") or "0%"
            tsk_ref.update({
                "status": "REJECTED",
                "progress": cur_ver,
                "verified_progress": cur_ver,
                "verification_status": "REJECTED",
                "verified_by": current_user.name,
                "verified_at": now_iso,
                "rejection_reason": comments or "Rejected by HOD",
            })

        if tsk_data.get("assigned_id"):
            trigger_notification(
                db=db,
                user_id=tsk_data["assigned_id"],
                notif_type="TASK_APPROVED" if is_approve else "TASK_REJECTED",
                title=f"Work {status_label}: {tsk_data.get('title')}",
                message=f"HOD {current_user.name} {status_label.lower()} your completion submission for '{tsk_data.get('title')}'.",
                target_route="/tasks",
                priority="High",
                icon="✅" if is_approve else "❌",
                entity_id=task_id,
                entity_type="task",
            )

        return {
            "id": approval_id,
            "title": f"Task Completion Approval: {tsk_data.get('title', 'Task')}",
            "requested": tsk_data.get("assigned") or "Faculty",
            "assigned": current_user.name,
            "task_id": task_id,
            "department_id": tsk_data.get("department_id"),
            "requester_id": tsk_data.get("assigned_id"),
            "approver_id": current_user.id,
            "item_type": "TASK_COMPLETION",
            "priority": tsk_data.get("priority", "High"),
            "status": status_label,
            "comments": comments or tsk_data.get("description"),
            "reviewed_at": now_iso,
            "created_at": tsk_data.get("created_at"),
            "target_route": "/tasks",
        }

    if approval_id.startswith("rep_pending_"):
        report_id = approval_id[len("rep_pending_"):]
        rep_ref = db.collection('reports').document(report_id)
        rep_doc = rep_ref.get()
        if not rep_doc.exists:
            raise HTTPException(status_code=404, detail="Work report not found")
        rep_data = rep_doc.to_dict()
        if not _dept_matches(rep_data.get("department_id"), current_user, dept_tokens):
            raise HTTPException(status_code=403, detail="Not authorized for this department")

        task_id = rep_data.get("task_id")
        accepted_p = rep_data.get("reported_progress") or "100%"
        rep_status = "APPROVED" if is_approve else "REJECTED"
        rep_ref.update({
            "status": rep_status,
            "accepted_progress": accepted_p if is_approve else None,
            "review_notes": comments or f"{status_label} by {current_user.name}",
            "reviewed_at": now_iso,
            "reviewed_by": current_user.name,
        })

        if task_id:
            tsk_ref = db.collection('tasks').document(task_id)
            tsk_doc = tsk_ref.get()
            if tsk_doc.exists:
                if is_approve:
                    tsk_ref.update({
                        "progress": accepted_p,
                        "verified_progress": accepted_p,
                        "reported_progress": accepted_p,
                        "verification_status": "APPROVED",
                        "status": "COMPLETED" if accepted_p == "100%" else "IN_PROGRESS",
                        "verified_by": current_user.name,
                        "verified_at": now_iso,
                        "rejection_reason": None,
                    })
                else:
                    tsk_ref.update({
                        "verification_status": "REJECTED",
                        "rejection_reason": comments or "Rejected by HOD",
                        "verified_by": current_user.name,
                        "verified_at": now_iso,
                    })

        if rep_data.get("faculty_id"):
            trigger_notification(
                db=db,
                user_id=rep_data["faculty_id"],
                notif_type="TASK_APPROVED" if is_approve else "TASK_REVISION",
                title=f"Report {status_label}: {rep_data.get('title')}",
                message=f"HOD {current_user.name} {status_label.lower()} your work report '{rep_data.get('title')}'.",
                target_route="/tasks",
                priority="High",
                icon="✅" if is_approve else "❌",
                entity_id=task_id,
                entity_type="task",
            )

        return {
            "id": approval_id,
            "title": f"Work Report Approval: {rep_data.get('title', 'Report')}",
            "requested": rep_data.get("faculty_name") or "Faculty",
            "assigned": current_user.name,
            "task_id": task_id,
            "report_id": report_id,
            "department_id": rep_data.get("department_id"),
            "requester_id": rep_data.get("faculty_id"),
            "approver_id": current_user.id,
            "item_type": "REPORT",
            "priority": "High",
            "status": status_label,
            "comments": comments or rep_data.get("description"),
            "reviewed_at": now_iso,
            "created_at": rep_data.get("created_at"),
            "target_route": "/tasks",
        }

    if approval_id.startswith("join_pending_"):
        req_id = approval_id[len("join_pending_"):]
        j_ref = db.collection('join_requests').document(req_id)
        j_doc = j_ref.get()
        if not j_doc.exists:
            raise HTTPException(status_code=404, detail="Join request not found")
        j_data = j_doc.to_dict()
        if not _dept_matches(j_data.get("department_id"), current_user, dept_tokens):
            raise HTTPException(status_code=403, detail="Not authorized for this department")

        j_ref.update({"status": status_label})
        if is_approve and j_data.get("faculty_id"):
            db.collection('users').document(j_data["faculty_id"]).update({
                "department_id": j_data.get("department_id"),
                "status": "ACTIVE",
            })
            if j_data.get("faculty_email"):
                user_cache.delete(normalize_email(j_data["faculty_email"]))

        if j_data.get("faculty_id"):
            trigger_notification(
                db=db,
                user_id=j_data["faculty_id"],
                notif_type="SYSTEM_ALERT",
                title=f"Join Request {status_label}",
                message=f"Your request to join {j_data.get('department_name') or 'the department'} was {status_label.lower()}.",
                target_route="/dashboard" if is_approve else "/join-department",
                priority="High",
                icon="✅" if is_approve else "❌",
                entity_id=req_id,
                entity_type="join_request",
            )

        return {
            "id": approval_id,
            "title": f"Department Join Request: {j_data.get('faculty_name', 'Faculty')}",
            "requested": j_data.get("faculty_name") or "Faculty",
            "assigned": current_user.name,
            "join_request_id": req_id,
            "department_id": j_data.get("department_id"),
            "requester_id": j_data.get("faculty_id"),
            "approver_id": current_user.id,
            "item_type": "JOIN_REQUEST",
            "priority": "High",
            "status": status_label,
            "comments": comments or "",
            "reviewed_at": now_iso,
            "created_at": j_data.get("requested_at"),
            "target_route": "/employees",
        }

    return None


@router.put("/{approval_id}/approve", response_model=ApprovalResponse)
def approve_request(
    approval_id: str,
    payload: Optional[ApprovalUpdate] = None,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    """
    Approve an approval request.
    Synchronizes the corresponding event, task, report, or join request status.
    """
    synthesized_result = _handle_synthesized_decision(
        approval_id, "APPROVE", payload.comments if payload else None, db, current_user
    )
    if synthesized_result is not None:
        return synthesized_result

    doc_ref = db.collection('approvals').document(approval_id)
    doc = doc_ref.get()
    now_iso = datetime.utcnow().isoformat()
    review_comments = payload.comments if payload else None

    if not doc.exists:
        for a in DEFAULT_APPROVALS:
            if a["id"] == approval_id:
                a["status"] = "Approved"
                a["reviewed_at"] = now_iso
                if review_comments:
                    a["comments"] = review_comments
                return a
        raise HTTPException(status_code=404, detail="Approval request not found")

    app_data = doc.to_dict()
    dept_tokens = _get_hod_dept_tokens(db, current_user) if current_user.role == RoleEnum.HOD else set()
    if not _dept_matches(app_data.get("department_id"), current_user, dept_tokens) and app_data.get("approver_id") != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to approve requests from another department")

    current_status = (app_data.get("status") or "").lower()
    if current_status == "approved":
        return app_data
    if current_status == "rejected":
        raise HTTPException(status_code=400, detail="Cannot approve an already rejected request.")

    update_fields = {
        "status": "Approved",
        "reviewed_at": now_iso,
        "reviewed_by": current_user.id,
        "reviewer_name": current_user.name
    }
    if review_comments:
        update_fields["comments"] = review_comments

    doc_ref.update(update_fields)

    # Sync linked Event
    event_id = app_data.get("event_id")
    event_title = app_data.get("title", "Event")
    if event_id:
        evt_ref = db.collection('events').document(event_id)
        evt_doc = evt_ref.get()
        if evt_doc.exists:
            evt_data = evt_doc.to_dict()
            event_title = evt_data.get("title", event_title)
            evt_ref.update({
                "status": "UPCOMING",
                "requires_approval": False,
                "approved_by": current_user.id,
                "approved_at": now_iso,
                "updated_at": now_iso
            })
            logger.info(f"Synchronized event {event_id} status to UPCOMING following HOD approval.")

    # Sync linked Task
    task_id = app_data.get("task_id")
    if task_id:
        tsk_ref = db.collection('tasks').document(task_id)
        tsk_doc = tsk_ref.get()
        if tsk_doc.exists:
            tsk_data = tsk_doc.to_dict()
            tsk_ref.update({
                "approval_status": "APPROVED",
                "status": "TODO",
                "is_active": True,
                "approved_by": current_user.id,
                "approved_at": now_iso,
                "updated_at": now_iso
            })
            logger.info(f"Synchronized task {task_id} status to APPROVED/ACTIVE following HOD approval.")

            assigned_id = tsk_data.get("assigned_id")
            if assigned_id:
                try:
                    trigger_notification(
                        db=db,
                        user_id=assigned_id,
                        notif_type="Assignment",
                        title=f"New Task Assigned: {tsk_data.get('title')}",
                        message=f"A task assigned to you has been approved by HOD: '{tsk_data.get('title')}'",
                        target_route="/tasks",
                        priority=tsk_data.get("priority", "Medium"),
                        icon="📋",
                        entity_id=task_id,
                        entity_type="task",
                    )
                except Exception as e:
                    logger.warning(f"Failed to notify assignee on task approval: {e}")

    # Notify requesting teacher
    requester_id = app_data.get("requester_id")
    if requester_id:
        try:
            is_task = bool(task_id and not event_id)
            trigger_notification(
                db=db,
                user_id=requester_id,
                notif_type="Approval",
                title=f"{'Task' if is_task else 'Event'} Approved: {event_title}",
                message=f"HOD {current_user.name} approved your request: '{event_title}'.",
                target_route="/tasks" if is_task else "/calendar",
                priority="High",
                icon="✅",
                entity_id=task_id if is_task else event_id,
                entity_type="task" if is_task else "event",
            )
        except Exception as e:
            logger.error(f"Failed to notify requester {requester_id}: {e}")

    return doc_ref.get().to_dict()


@router.put("/{approval_id}/reject", response_model=ApprovalResponse)
def reject_request(
    approval_id: str,
    payload: Optional[ApprovalUpdate] = None,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    """
    Reject an approval request.
    Synchronizes the corresponding event, task, report, or join request status.
    """
    rejection_reason = payload.comments if payload and payload.comments else "No specific reason provided."
    synthesized_result = _handle_synthesized_decision(
        approval_id, "REJECT", rejection_reason, db, current_user
    )
    if synthesized_result is not None:
        return synthesized_result

    doc_ref = db.collection('approvals').document(approval_id)
    doc = doc_ref.get()
    now_iso = datetime.utcnow().isoformat()

    if not doc.exists:
        for a in DEFAULT_APPROVALS:
            if a["id"] == approval_id:
                a["status"] = "Rejected"
                a["reviewed_at"] = now_iso
                a["comments"] = rejection_reason
                return a
        raise HTTPException(status_code=404, detail="Approval request not found")

    app_data = doc.to_dict()
    dept_tokens = _get_hod_dept_tokens(db, current_user) if current_user.role == RoleEnum.HOD else set()
    if not _dept_matches(app_data.get("department_id"), current_user, dept_tokens) and app_data.get("approver_id") != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to reject requests from another department")

    current_status = (app_data.get("status") or "").lower()
    if current_status == "rejected":
        return app_data
    if current_status == "approved":
        raise HTTPException(status_code=400, detail="Cannot reject an already approved request.")

    update_fields = {
        "status": "Rejected",
        "reviewed_at": now_iso,
        "reviewed_by": current_user.id,
        "reviewer_name": current_user.name,
        "comments": rejection_reason
    }
    doc_ref.update(update_fields)

    # Sync linked Event
    event_id = app_data.get("event_id")
    event_title = app_data.get("title", "Event")
    if event_id:
        evt_ref = db.collection('events').document(event_id)
        evt_doc = evt_ref.get()
        if evt_doc.exists:
            evt_data = evt_doc.to_dict()
            event_title = evt_data.get("title", event_title)
            evt_ref.update({
                "status": "REJECTED",
                "rejection_reason": rejection_reason,
                "rejected_by": current_user.id,
                "rejected_at": now_iso,
                "updated_at": now_iso
            })
            logger.info(f"Synchronized event {event_id} status to REJECTED.")

    # Sync linked Task
    task_id = app_data.get("task_id")
    if task_id:
        tsk_ref = db.collection('tasks').document(task_id)
        tsk_doc = tsk_ref.get()
        if tsk_doc.exists:
            tsk_ref.update({
                "approval_status": "REJECTED",
                "status": "REJECTED",
                "is_active": False,
                "rejection_reason": rejection_reason,
                "updated_at": now_iso,
            })

    # Notify requesting teacher
    requester_id = app_data.get("requester_id")
    if requester_id:
        try:
            is_task = bool(task_id and not event_id)
            trigger_notification(
                db=db,
                user_id=requester_id,
                notif_type="Approval",
                title=f"{'Task' if is_task else 'Event'} Rejected: {event_title}",
                message=f"HOD {current_user.name} rejected your request '{event_title}'. Reason: {rejection_reason}",
                target_route="/tasks" if is_task else "/calendar",
                priority="High",
                icon="❌",
                entity_id=task_id if is_task else event_id,
                entity_type="task" if is_task else "event",
            )
        except Exception as e:
            logger.error(f"Failed to notify requester {requester_id}: {e}")

    return doc_ref.get().to_dict()


@router.delete("/{approval_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_approval(
    approval_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    doc_ref = db.collection('approvals').document(approval_id)
    if not doc_ref.get().exists:
        global DEFAULT_APPROVALS
        for i, a in enumerate(DEFAULT_APPROVALS):
            if a["id"] == approval_id:
                DEFAULT_APPROVALS.pop(i)
                return None
        raise HTTPException(status_code=404, detail="Approval request not found")

    doc_ref.delete()
    return None


@router.put("/{approval_id}/override", response_model=ApprovalResponse)
def admin_override_approval(
    approval_id: str,
    override_req: ApprovalOverrideRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN]))
):
    """
    Explicit Administrator Governance Override:
    Allows an Administrator to intervene and execute an authorized override
    decision (APPROVE or REJECT) on delayed, escalated, or policy-critical approvals.
    Mandates a non-empty audit justification reason and records an immutable audit log.
    """
    decision = override_req.decision.upper()
    if decision not in ["APPROVE", "REJECT"]:
        raise HTTPException(status_code=400, detail="Invalid override decision. Must be APPROVE or REJECT.")

    reason = override_req.reason.strip()
    if not reason:
        raise HTTPException(status_code=400, detail="An explicit justification reason is required for Administrator override.")

    synthesized_result = _handle_synthesized_decision(
        approval_id, decision, f"[ADMIN OVERRIDE: {reason}]", db, current_user
    )
    if synthesized_result is not None:
        return synthesized_result

    doc_ref = db.collection('approvals').document(approval_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Approval request not found.")

    app_data = doc.to_dict()
    prev_status = app_data.get("status", "Pending")
    new_status = "Approved" if decision == "APPROVE" else "Rejected"

    now_iso = datetime.utcnow().isoformat()
    update_fields = {
        "status": new_status,
        "is_overridden": True,
        "override_by_id": current_user.id,
        "override_by_name": current_user.name,
        "override_reason": reason,
        "override_at": now_iso,
        "reviewed_at": now_iso,
        "reviewed_by": current_user.id,
        "reviewer_name": f"{current_user.name} (Admin Override)",
        "comments": f"[ADMIN OVERRIDE: {reason}]"
    }
    doc_ref.update(update_fields)

    # Sync Event if item_type == "EVENT" or event_id is present
    event_id = app_data.get("event_id")
    event_title = app_data.get("title", "Event")
    if event_id:
        evt_ref = db.collection('events').document(event_id)
        evt_doc = evt_ref.get()
        if evt_doc.exists:
            evt_data = evt_doc.to_dict()
            event_title = evt_data.get("title", event_title)
            evt_update = {
                "status": "UPCOMING" if decision == "APPROVE" else "REJECTED",
                "requires_approval": False if decision == "APPROVE" else True,
                "overridden_by": current_user.id,
                "override_reason": reason,
                "updated_at": now_iso
            }
            if decision == "APPROVE":
                evt_update["approved_by"] = current_user.id
                evt_update["approved_at"] = now_iso
            else:
                evt_update["rejected_by"] = current_user.id
                evt_update["rejected_at"] = now_iso
                evt_update["rejection_reason"] = f"Admin Override: {reason}"
            evt_ref.update(evt_update)
            logger.info(f"Admin override on event {event_id}: {decision}")

    # Sync Task if task_id is present
    task_id = app_data.get("task_id")
    if task_id:
        tsk_ref = db.collection('tasks').document(task_id)
        tsk_doc = tsk_ref.get()
        if tsk_doc.exists:
            tsk_ref.update({
                "approval_status": "APPROVED" if decision == "APPROVE" else "REJECTED",
                "status": "TODO" if decision == "APPROVE" else "REJECTED",
                "is_active": decision == "APPROVE",
                "rejection_reason": None if decision == "APPROVE" else f"Admin Override: {reason}",
                "updated_at": now_iso,
            })

    # Record Audit Trail in activity_logs
    try:
        record_audit_log(
            db=db,
            item_type="EVENT" if event_id else "APPROVAL",
            item_id=event_id or approval_id,
            action="ADMIN_OVERRIDE",
            performed_by_id=current_user.id,
            performed_by_name=current_user.name,
            performed_by_role="ADMIN",
            creator_id=app_data.get("requester_id"),
            previous_deadline=prev_status,
            new_deadline=new_status,
            reason=reason,
            approval_status=new_status,
            approval_id=approval_id
        )
    except Exception as e:
        logger.warning(f"Could not record audit log for admin override: {e}")

    # Notify requester & assigned HOD
    requester_id = app_data.get("requester_id")
    approver_id = app_data.get("approver_id")

    if requester_id:
        try:
            is_task = bool(task_id and not event_id)
            trigger_notification(
                db=db,
                user_id=requester_id,
                notif_type="Approval",
                title=f"Admin Override: {event_title} ({new_status})",
                message=f"Administrator {current_user.name} enacted an institutional override ({new_status}) on '{event_title}'. Justification: {reason}",
                target_route="/tasks" if is_task else "/calendar",
                priority="High",
                icon="⚖️",
                entity_id=task_id if is_task else event_id,
                entity_type="task" if is_task else "event",
            )
        except Exception as e:
            logger.error(f"Failed to notify requester of override: {e}")

    if approver_id and approver_id != current_user.id:
        try:
            trigger_notification(
                db=db,
                user_id=approver_id,
                notif_type="Approval",
                title=f"Notice: Admin Override on {event_title}",
                message=f"Administrator {current_user.name} reviewed '{event_title}' via override ({new_status}). Reason: {reason}",
                target_route="/approvals",
                priority="Medium",
                icon="⚖️",
                entity_id=approval_id,
                entity_type="approval",
            )
        except Exception as e:
            logger.error(f"Failed to notify HOD of override: {e}")

    return doc_ref.get().to_dict()

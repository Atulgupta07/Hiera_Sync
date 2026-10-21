from typing import List, Optional
from datetime import datetime
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.database.session import get_db
from app.schemas.schemas import ApprovalCreate, ApprovalUpdate, ApprovalResponse
from app.auth.permissions import get_current_active_user, check_role
from app.models.models import User, RoleEnum
from app.api.v1.notifications import trigger_notification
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

@router.get("/", response_model=List[ApprovalResponse])
def get_approvals(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """
    Retrieve real approval requests from database with department and user scoping.
    HOD/Admin sees requests for their department or where assigned/approver_id matches.
    Faculty/Teacher sees requests they submitted.
    """
    approvals_ref = db.collection('approvals')
    docs = list(approvals_ref.stream())
    approvals = []
    
    is_admin_or_hod = current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD]
    
    if docs:
        for doc in docs:
            app_data = doc.to_dict()
            # Department scoping
            dept_id = app_data.get("department_id")
            if dept_id and current_user.department_id and dept_id != current_user.department_id:
                continue
            
            # Role scoping
            if not is_admin_or_hod:
                # Faculty only sees requests they submitted
                if app_data.get("requester_id") != current_user.id:
                    continue
            else:
                # HOD/Admin sees requests where they are approver or in their department
                if app_data.get("approver_id") and app_data.get("approver_id") != current_user.id and current_user.role != RoleEnum.ADMIN:
                    # If this HOD is not the specific approver and not in the same department, skip
                    if dept_id != current_user.department_id:
                        continue
                        
            approvals.append(app_data)
    else:
        # Fallback to defaults only if collection is completely empty
        approvals = DEFAULT_APPROVALS
        
    # Sort with Pending first, then by created_at descending
    approvals.sort(key=lambda x: (0 if (x.get("status") or "").lower() == "pending" else 1, x.get("created_at") or ""), reverse=False)
    return approvals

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

@router.put("/{approval_id}/approve", response_model=ApprovalResponse)
def approve_request(
    approval_id: str,
    payload: Optional[ApprovalUpdate] = None,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD]))
):
    """
    Approve an approval request.
    Verifies that the HOD belongs to the same department or is the designated approver.
    Synchronizes the corresponding event status to APPROVED / UPCOMING.
    """
    doc_ref = db.collection('approvals').document(approval_id)
    doc = doc_ref.get()
    
    if not doc.exists:
        for a in DEFAULT_APPROVALS:
            if a["id"] == approval_id:
                a["status"] = "Approved"
                a["reviewed_at"] = now
                if review_comments:
                    a["comments"] = review_comments
                return a
        raise HTTPException(status_code=404, detail="Approval request not found")
        
    app_data = doc.to_dict()
    
    # Enforce authorization: HOD must match department
    req_dept = app_data.get("department_id")
    if req_dept and current_user.department_id and req_dept != current_user.department_id and current_user.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized to approve requests from another department")
        
    # Check invalid transition
    current_status = (app_data.get("status") or "").lower()
    if current_status == "approved":
        return app_data
    if current_status == "rejected":
        raise HTTPException(status_code=400, detail="Cannot approve an already rejected request.")

    now_iso = datetime.utcnow().isoformat()
    update_fields = {
        "status": "Approved",
        "reviewed_at": now_iso,
        "reviewed_by": current_user.id,
        "reviewer_name": current_user.name
    }
    if payload and payload.comments:
        update_fields["comments"] = payload.comments

    doc_ref.update(update_fields)
    
    # Sync linked Event if item_type == "EVENT" or event_id is present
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
            
    # Notify requesting teacher
    requester_id = app_data.get("requester_id")
    if requester_id:
        try:
            trigger_notification(
                db=db,
                user_id=requester_id,
                notif_type="Approval",
                title=f"Event Approved: {event_title}",
                message=f"HOD {current_user.name} approved your event request: '{event_title}'. It is now scheduled on the calendar.",
                target_route="/calendar",
                priority="High",
                icon="✅"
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
    Verifies that the HOD belongs to the same department or is the designated approver.
    Synchronizes the corresponding event status to REJECTED.
    """
    doc_ref = db.collection('approvals').document(approval_id)
    doc = doc_ref.get()
    
    if not doc.exists:
        for a in DEFAULT_APPROVALS:
            if a["id"] == approval_id:
                a["status"] = "Rejected"
                a["reviewed_at"] = now
                if rejection_reason:
                    a["comments"] = rejection_reason
                return a
        raise HTTPException(status_code=404, detail="Approval request not found")
        
    app_data = doc.to_dict()
    
    # Enforce authorization: HOD must match department
    req_dept = app_data.get("department_id")
    if req_dept and current_user.department_id and req_dept != current_user.department_id and current_user.role != RoleEnum.ADMIN:
        raise HTTPException(status_code=403, detail="Not authorized to reject requests from another department")

    current_status = (app_data.get("status") or "").lower()
    if current_status == "rejected":
        return app_data
    if current_status == "approved":
        raise HTTPException(status_code=400, detail="Cannot reject an already approved request.")

    now_iso = datetime.utcnow().isoformat()
    rejection_reason = payload.comments if payload and payload.comments else "No specific reason provided."
    update_fields = {
        "status": "Rejected",
        "reviewed_at": now_iso,
        "reviewed_by": current_user.id,
        "reviewer_name": current_user.name,
        "comments": rejection_reason
    }

    doc_ref.update(update_fields)

    # Sync linked Event if item_type == "EVENT" or event_id is present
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

    # Notify requesting teacher
    requester_id = app_data.get("requester_id")
    if requester_id:
        try:
            trigger_notification(
                db=db,
                user_id=requester_id,
                notif_type="Approval",
                title=f"Event Rejected: {event_title}",
                message=f"HOD {current_user.name} rejected your event request '{event_title}'. Reason: {rejection_reason}",
                target_route="/calendar",
                priority="High",
                icon="❌"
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

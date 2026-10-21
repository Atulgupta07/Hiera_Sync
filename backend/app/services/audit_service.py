"""
Audit logging service for tasks, events, and calendar rescheduling.
Tracks item modifications, deadline shifts, and actor roles.
"""
from datetime import datetime
from typing import Optional, Dict, Any
from google.cloud.firestore import Client
from app.utils.logging import logger

def record_audit_log(
    db: Client,
    item_type: str,            # "EVENT" | "TASK"
    item_id: str,
    action: str,               # "RESCHEDULED" | "EDITED" | "DELETED" | "STATUS_CHANGED"
    performed_by_id: str,
    performed_by_name: str,
    performed_by_role: str,
    creator_id: Optional[str] = None,
    creator_name: Optional[str] = None,
    previous_start: Optional[str] = None,
    new_start: Optional[str] = None,
    previous_deadline: Optional[str] = None,
    new_deadline: Optional[str] = None,
    reason: Optional[str] = None,
    approval_status: Optional[str] = None,
    approval_id: Optional[str] = None,
    extra_details: Optional[Dict[str, Any]] = None
) -> str:
    """
    Persists an immutable audit log record to Firestore `calendar_history` and `activity_logs`.
    """
    timestamp = datetime.utcnow().isoformat()
    is_owner = (performed_by_id == creator_id) if (creator_id and performed_by_id) else False
    
    role_scope = "CREATOR" if is_owner else (
        "ADMIN" if "ADMIN" in performed_by_role.upper() else (
            "HOD" if "HOD" in performed_by_role.upper() else performed_by_role
        )
    )

    audit_entry = {
        "item_type": item_type,
        "item_id": item_id,
        "action": action,
        "actor_id": performed_by_id,
        "actor_name": performed_by_name,
        "actor_role": performed_by_role,
        "role_scope": role_scope,
        "is_creator_action": is_owner,
        "creator_id": creator_id,
        "creator_name": creator_name,
        "previous_start": previous_start,
        "new_start": new_start,
        "previous_deadline": previous_deadline,
        "new_deadline": new_deadline,
        "reason": reason,
        "approval_status": approval_status,
        "approval_id": approval_id,
        "extra_details": extra_details or {},
        "timestamp": timestamp
    }

    try:
        # Add to calendar_history collection
        doc_ref = db.collection('calendar_history').document()
        audit_entry["id"] = doc_ref.id
        doc_ref.set(audit_entry)

        # Also register in activity_logs for institution-wide timeline
        summary_msg = f"{item_type.capitalize()} '{item_id}' {action.lower()} by {performed_by_name} ({role_scope})"
        if previous_start and new_start and previous_start != new_start:
            summary_msg += f" from {previous_start} to {new_start}"

        db.collection('activity_logs').document().set({
            "user_id": performed_by_id,
            "user_name": performed_by_name,
            "action": summary_msg,
            "category": item_type.lower(),
            "details": f"Shifted deadline: {previous_deadline} -> {new_deadline}" if new_deadline else summary_msg,
            "timestamp": timestamp
        })

        return doc_ref.id
    except Exception as e:
        logger.error(f"Failed to record audit log: {e}")
        return ""

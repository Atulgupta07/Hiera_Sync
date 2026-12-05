from typing import List
from datetime import datetime
import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.database.session import get_db
from app.schemas.schemas import TaskCommentCreate, TaskCommentResponse
from app.auth.permissions import get_current_active_user
from app.models.models import User, RoleEnum
from app.api.v1.notifications import trigger_notification

router = APIRouter()

def _can_access_task_comments(task_data: dict, current_user: User) -> bool:
    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    if role_val in ["ADMIN", "HOD"]:
        return True
    assignee_ids = list(task_data.get('assignee_ids') or [])
    assigned_str = (task_data.get('assigned') or '').lower()
    return (
        task_data.get('creator_id') == current_user.id
        or task_data.get('assigned_id') == current_user.id
        or current_user.id in assignee_ids
        or (bool(current_user.name) and current_user.name.lower() in assigned_str)
    )


def _resolve_mention_user_ids(db: Client, mentions: List[str], task_data: dict) -> List[str]:
    if not mentions:
        return []
    resolved: List[str] = []
    dept_id = task_data.get("department_id")
    users_docs = list(db.collection('users').stream())
    users = []
    for udoc in users_docs:
        ud = udoc.to_dict() or {}
        ud["id"] = ud.get("id") or udoc.id
        if (ud.get("status") or "").upper() in ("DELETED", "INACTIVE"):
            continue
        users.append(ud)

    for raw_token in mentions:
        tok = (raw_token or "").strip()
        if not tok:
            continue
        tok_lower = tok.lower()
        # Exact user ID match
        id_match = next((u["id"] for u in users if u["id"] == tok), None)
        if id_match:
            resolved.append(id_match)
            continue
        # Role alias match e.g. @HOD or @ADMIN
        if tok_lower == "hod":
            hod_matches = [
                u["id"] for u in users
                if (u.get("role") or "").upper() == "HOD"
                and (not dept_id or u.get("department_id") == dept_id)
            ]
            if not hod_matches and task_data.get("approver_id"):
                hod_matches = [task_data["approver_id"]]
            resolved.extend(hod_matches)
            continue
        if tok_lower == "admin":
            resolved.extend([u["id"] for u in users if (u.get("role") or "").upper() == "ADMIN"])
            continue
        # Name / first-name match (prefer same department)
        name_matches = [
            u["id"] for u in users
            if (u.get("name") or "").strip().lower() == tok_lower
            or (u.get("name") or "").strip().lower().startswith(tok_lower + " ")
            or (u.get("name") or "").replace(" ", "").lower() == tok_lower
        ]
        resolved.extend(name_matches)

    return list(dict.fromkeys([uid for uid in resolved if uid]))


@router.get("/{task_id}", response_model=List[TaskCommentResponse])
def get_task_comments(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    # Verify task access
    task_ref = db.collection('tasks').document(task_id)
    task_doc = task_ref.get()
    if not task_doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
        
    task_data = task_doc.to_dict() or {}
    if not _can_access_task_comments(task_data, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to view comments for this task")

    comments_ref = db.collection('task_comments').where(filter=FieldFilter('task_id', '==', task_id))
    docs = list(comments_ref.stream())
    
    comments = [doc.to_dict() for doc in docs]
    comments.sort(key=lambda x: x.get('created_at', ''))
    return comments

@router.post("/{task_id}", response_model=TaskCommentResponse)
def create_task_comment(
    task_id: str,
    comment: TaskCommentCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    # Verify task access
    task_ref = db.collection('tasks').document(task_id)
    task_doc = task_ref.get()
    if not task_doc.exists:
        raise HTTPException(status_code=404, detail="Task not found")
        
    task_data = task_doc.to_dict() or {}
    if not _can_access_task_comments(task_data, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to comment on this task")

    comment_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    
    db_comment = comment.dict()
    db_comment['id'] = comment_id
    db_comment['task_id'] = task_id
    db_comment['author_id'] = current_user.id
    db_comment['author_name'] = current_user.name
    db_comment['author_role'] = current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)
    db_comment['created_at'] = now
    db_comment['updated_at'] = now
    
    db.collection('task_comments').document(comment_id).set(db_comment)
    
    # Activity Log
    db.collection('activity_logs').add({
        "timestamp": now,
        "action": "COMMENT_ADDED",
        "details": f"{current_user.name} ({db_comment['author_role']}) added a comment",
        "category": "task",
        "department_id": task_data.get("department_id", ""),
        "task_id": task_id
    })
    
    # Resolve @mentions to real user IDs and notify them
    resolved_mentions = _resolve_mention_user_ids(db, list(comment.mentions or []), task_data)
    notified_ids = {current_user.id}
    for mentioned_id in resolved_mentions:
        if mentioned_id in notified_ids:
            continue
        notified_ids.add(mentioned_id)
        trigger_notification(
            db, 
            mentioned_id, 
            "MENTION", 
            "You were mentioned", 
            f"{current_user.name} mentioned you in task: {task_data.get('title')}", 
            "/tasks",
            "Medium",
            "💬",
            entity_id=task_id,
            entity_type="task",
        )
        
    # Notify relevant task participants in both directions (Leadership <-> Faculty)
    assignee_targets = [uid for uid in (list(task_data.get("assignee_ids") or []) + ([task_data.get("assigned_id")] if task_data.get("assigned_id") else [])) if uid]
    other_targets: List[str] = list(assignee_targets)

    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    if role_val not in ["HOD", "ADMIN"]:
        if task_data.get("creator_id"):
            other_targets.append(task_data["creator_id"])
        if task_data.get("approver_id"):
            other_targets.append(task_data["approver_id"])
        # Also ensure department HOD gets notified when an assignee sends a message
        dept_id = task_data.get("department_id") or current_user.department_id
        if dept_id:
            try:
                dept_doc = db.collection('departments').document(dept_id).get()
                if dept_doc.exists and (dept_doc.to_dict() or {}).get("hod_id"):
                    other_targets.append((dept_doc.to_dict() or {})["hod_id"])
            except Exception:
                pass
    elif task_data.get("creator_id") and task_data.get("creator_id") != current_user.id:
        other_targets.append(task_data["creator_id"])

    for target_uid in dict.fromkeys(other_targets):
        if not target_uid or target_uid in notified_ids:
            continue
        notified_ids.add(target_uid)
        trigger_notification(
            db, 
            target_uid, 
            "NEW COMMENT", 
            "New Comment on Task", 
            f"{current_user.name} commented on task: {task_data.get('title')}", 
            "/tasks",
            "Low",
            "💬",
            entity_id=task_id,
            entity_type="task",
        )

    return db_comment

@router.delete("/{task_id}/{comment_id}")
def delete_task_comment(
    task_id: str,
    comment_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    doc_ref = db.collection('task_comments').document(comment_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Comment not found")
        
    data = doc.to_dict() or {}
    if data.get('task_id') != task_id:
        raise HTTPException(status_code=400, detail="Comment does not belong to this task")
        
    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    if role_val not in ["ADMIN", "HOD"] and data.get('author_id') != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this comment")
        
    doc_ref.delete()
    return {"message": "Comment deleted successfully"}

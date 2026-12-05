import os
import uuid
import shutil
import base64
import mimetypes
from typing import List, Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query, Request, Response, status
from fastapi.responses import FileResponse
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter
from app.database.session import get_db
from app.schemas.schemas import TaskAttachmentResponse
from app.auth.permissions import get_current_user, get_current_active_user
from app.models.models import User, RoleEnum
from app.api.v1.notifications import trigger_notification

router = APIRouter()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".csv", ".txt", ".png", ".jpg", ".jpeg"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
CHUNK_RAW_BYTES = 450 * 1024  # Keeps base64 chunks well below Firestore's 1 MiB document limit

def get_user_from_request_or_token(
    request: Request,
    token: Optional[str],
    db: Client
) -> User:
    auth_header = request.headers.get("Authorization")
    raw_token = None
    if auth_header and auth_header.startswith("Bearer "):
        raw_token = auth_header.split(" ", 1)[1]
    elif token:
        raw_token = token

    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return get_current_active_user(get_current_user(token=raw_token, db=db))

def validate_task_access(task_id: str, db: Client, current_user: User) -> dict:
    task_ref = db.collection('tasks').document(task_id)
    task_doc = task_ref.get()
    
    task_data: dict = {}
    if not task_doc.exists:
        from app.api.v1.tasks import DEFAULT_TASKS
        for t in DEFAULT_TASKS:
            if t.get("id") == task_id:
                task_data = t
                break
        if not task_data:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail="Task not found"
            )
    else:
        task_data = task_doc.to_dict() or {}
    
    assigned_id = task_data.get('assigned_id') or task_data.get('assigned_to')
    assignee_ids = list(task_data.get('assignee_ids') or [])
    assigned_str = (task_data.get('assigned') or '').lower()
    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    if role_val in ["FACULTY", "STUDENT", "STUDENT_REP", "TEACHER"]:
        is_creator = task_data.get('creator_id') == current_user.id
        is_assignee = (
            assigned_id == current_user.id
            or current_user.id in assignee_ids
            or (bool(current_user.name) and current_user.name.lower() in assigned_str)
        )
        if not is_creator and not is_assignee:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, 
                detail="Access denied to this task"
            )
        
    return task_data

@router.get("/{task_id}", response_model=List[TaskAttachmentResponse])
def get_task_attachments(
    task_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    validate_task_access(task_id, db, current_user)
    
    attach_ref = db.collection('task_attachments').where(filter=FieldFilter('task_id', '==', task_id))

    docs = list(attach_ref.stream())
    
    attachments = [doc.to_dict() for doc in docs]
    attachments.sort(key=lambda x: x.get('created_at', ''))
    return attachments

@router.post("/{task_id}", response_model=TaskAttachmentResponse)
def upload_task_attachment(
    task_id: str,
    file: UploadFile = File(...),
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    task_data = validate_task_access(task_id, db, current_user)
    
    # Validate file name & extension
    clean_filename = os.path.basename(file.filename or "attachment").strip() or "attachment"
    ext = os.path.splitext(clean_filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="File type not allowed")
        
    # Read file bytes cleanly so we can verify size and persist both to disk & Firestore chunks
    raw_bytes = file.file.read()
    file_size = len(raw_bytes)
    
    if file_size == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")
    if file_size > MAX_FILE_SIZE:
        raise HTTPException(status_code=400, detail="File size exceeds maximum allowed (10MB)")
        
    # Generate unique storage path
    file_id = str(uuid.uuid4())
    safe_filename = f"{file_id}{ext}"
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    storage_path = os.path.join(UPLOAD_DIR, safe_filename)
    
    # Save locally
    with open(storage_path, "wb") as buffer:
        buffer.write(raw_bytes)

    # Persist chunked backup in Firestore so downloads survive ephemeral container restarts
    chunk_count = 0
    for idx in range(0, file_size, CHUNK_RAW_BYTES):
        chunk = raw_bytes[idx:idx + CHUNK_RAW_BYTES]
        chunk_doc_id = f"{file_id}_{chunk_count}"
        db.collection('task_attachment_chunks').document(chunk_doc_id).set({
            "attachment_id": file_id,
            "task_id": task_id,
            "index": chunk_count,
            "data_b64": base64.b64encode(chunk).decode("ascii"),
        })
        chunk_count += 1
        
    # Save metadata to db
    now = datetime.utcnow().isoformat()
    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    attachment_type = "HOD_REFERENCE" if role_val in ["HOD", "ADMIN"] else "TASK_ATTACHMENT"
    
    db_attachment = {
        "id": file_id,
        "task_id": task_id,
        "file_name": clean_filename,
        "file_type": ext.lstrip('.'),
        "file_size": file_size,
        "storage_path": storage_path,
        "chunk_count": chunk_count,
        "uploaded_by": current_user.name,
        "uploaded_by_id": current_user.id,
        "uploaded_by_role": role_val,
        "attachment_type": attachment_type,
        "created_at": now
    }
    
    db.collection('task_attachments').document(file_id).set(db_attachment)
    
    # Activity Log
    db.collection('activity_logs').add({
        "timestamp": now,
        "action": "REFERENCE_DOCUMENT_UPLOADED" if attachment_type == "HOD_REFERENCE" else "TASK_ATTACHMENT_UPLOADED",
        "details": f"{current_user.name} ({role_val}) uploaded a file: {clean_filename}",
        "category": "task",
        "task_id": task_id
    })
    
    from app.api.v1.tasks import record_task_activity
    record_task_activity(db, task_id, 'DOCUMENT_UPLOADED', current_user.id, current_user.name, description=clean_filename, doc_ref=file_id)

    # Notify task creator / HOD when assignee uploads proof file
    if attachment_type != "HOD_REFERENCE":
        notify_targets = []
        if task_data.get("creator_id") and task_data.get("creator_id") != current_user.id:
            notify_targets.append(task_data["creator_id"])
        if task_data.get("approver_id") and task_data.get("approver_id") != current_user.id:
            notify_targets.append(task_data["approver_id"])
        for target_uid in dict.fromkeys(notify_targets):
            trigger_notification(
                db=db,
                user_id=target_uid,
                notif_type="TASK_ATTACHMENT",
                title=f"Proof File Uploaded: {task_data.get('title', 'Task')}",
                message=f"{current_user.name} uploaded '{clean_filename}' for task '{task_data.get('title', task_id)}'.",
                target_route="/tasks",
                priority="Medium",
                icon="📎",
                entity_id=task_id,
                entity_type="task",
            )
    
    return db_attachment

@router.get("/{task_id}/{attachment_id}/download")
def download_task_attachment(
    task_id: str,
    attachment_id: str,
    request: Request,
    token: Optional[str] = Query(None),
    db: Client = Depends(get_db)
):
    current_user = get_user_from_request_or_token(request, token, db)
    validate_task_access(task_id, db, current_user)
    
    doc_ref = db.collection('task_attachments').document(attachment_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Attachment not found")
        
    data = doc.to_dict()
    if data['task_id'] != task_id:
        raise HTTPException(status_code=400, detail="Attachment does not belong to this task")
        
    file_path = data.get('storage_path', '')
    file_name = data.get('file_name', 'document.pdf')
    mime_type, _ = mimetypes.guess_type(file_name)
    if not mime_type:
        ext = os.path.splitext(file_name)[1].lower()
        if ext == '.pdf':
            mime_type = 'application/pdf'
        elif ext in ['.jpg', '.jpeg', '.png', '.gif']:
            mime_type = f"image/{'jpeg' if ext == '.jpg' else ext.lstrip('.')}"
        else:
            mime_type = 'application/octet-stream'

    headers = {
        "Content-Disposition": f"inline; filename=\"{file_name}\"",
        "Content-Type": mime_type
    }

    if file_path and os.path.exists(file_path):
        return FileResponse(
            path=file_path, 
            filename=file_name,
            media_type=mime_type,
            headers=headers
        )

    # Reconstruct from Firestore chunks if ephemeral disk was wiped
    chunk_count = int(data.get("chunk_count") or 0)
    chunks_bytes = []
    if chunk_count > 0:
        for idx in range(chunk_count):
            c_doc = db.collection('task_attachment_chunks').document(f"{attachment_id}_{idx}").get()
            if c_doc.exists:
                c_data = c_doc.to_dict() or {}
                if c_data.get("data_b64"):
                    chunks_bytes.append(base64.b64decode(c_data["data_b64"]))
    else:
        chunk_docs = list(db.collection('task_attachment_chunks').where(filter=FieldFilter('attachment_id', '==', attachment_id)).stream())
        chunk_items = sorted([d.to_dict() or {} for d in chunk_docs], key=lambda x: x.get("index", 0))
        for item in chunk_items:
            if item.get("data_b64"):
                chunks_bytes.append(base64.b64decode(item["data_b64"]))

    if not chunks_bytes:
        raise HTTPException(status_code=404, detail="File not found on server")

    full_bytes = b"".join(chunks_bytes)
    if file_path:
        try:
            os.makedirs(os.path.dirname(file_path) or UPLOAD_DIR, exist_ok=True)
            with open(file_path, "wb") as f:
                f.write(full_bytes)
        except Exception:
            pass

    return Response(content=full_bytes, media_type=mime_type, headers=headers)

@router.delete("/{task_id}/{attachment_id}")
def delete_task_attachment(
    task_id: str,
    attachment_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    validate_task_access(task_id, db, current_user)
    
    doc_ref = db.collection('task_attachments').document(attachment_id)
    doc = doc_ref.get()
    if not doc.exists:
        raise HTTPException(status_code=404, detail="Attachment not found")
        
    data = doc.to_dict()
    if data['task_id'] != task_id:
        raise HTTPException(status_code=400, detail="Attachment does not belong to this task")
        
    att_type = data.get('attachment_type', 'TASK_ATTACHMENT')
    role_val = (current_user.role.value if hasattr(current_user.role, 'value') else str(current_user.role)).upper()
    
    if role_val in ["FACULTY", "STUDENT", "STUDENT_REP", "TEACHER"]:
        if att_type == "HOD_REFERENCE" or data.get('uploaded_by_role') in ["HOD", "ADMIN"]:
            raise HTTPException(status_code=403, detail="Not authorized to delete HOD reference documents")
        uploader_id = data.get('uploaded_by_id')
        if (uploader_id and uploader_id != current_user.id) or (not uploader_id and data.get('uploaded_by') != current_user.name):
            raise HTTPException(status_code=403, detail="Not authorized to delete this attachment")
        
    # Delete from filesystem
    file_path = data.get('storage_path')
    if file_path and os.path.exists(file_path):
        os.remove(file_path)

    # Delete Firestore chunks
    chunk_count = int(data.get("chunk_count") or 0)
    if chunk_count > 0:
        for idx in range(chunk_count):
            db.collection('task_attachment_chunks').document(f"{attachment_id}_{idx}").delete()
    else:
        for cdoc in db.collection('task_attachment_chunks').where(filter=FieldFilter('attachment_id', '==', attachment_id)).stream():
            cdoc.reference.delete()
        
    doc_ref.delete()
    return {"message": "Attachment deleted successfully"}

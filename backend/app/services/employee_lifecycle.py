"""Cross-feature synchronization helpers when an employee/faculty is edited or deleted."""
from datetime import datetime
from typing import Any, Dict, List
from google.cloud.firestore import Client

from app.api.v1.notifications import trigger_notification
from app.api.v1.tasks import record_task_activity
from app.models.models import User
from app.utils.logging import logger


COMPLETED_STATUSES = {"COMPLETED", "COMPLETE", "DONE"}


def _is_completed_task(task: Dict[str, Any]) -> bool:
    return (task.get("status") or "").strip().upper() in COMPLETED_STATUSES


def _resolve_active_names(db: Client, user_ids: List[str]) -> List[str]:
    names: List[str] = []
    for uid in user_ids:
        try:
            snap = db.collection("users").document(uid).get()
            if snap.exists:
                ud = snap.to_dict() or {}
                if (ud.get("status") or "").upper() not in ("DELETED", "INACTIVE"):
                    names.append(ud.get("name") or uid)
        except Exception:
            continue
    return names


def sync_employee_name_across_records(
    db: Client,
    employee_id: str,
    old_name: str,
    new_name: str,
) -> None:
    """Propagate a member's updated display name across open tasks, goals, and milestones."""
    if not old_name or not new_name or old_name.strip() == new_name.strip():
        return

    # 1. Active Tasks
    try:
        for doc in db.collection("tasks").stream():
            td = doc.to_dict() or {}
            if _is_completed_task(td):
                continue
            a_ids = list(td.get("assignee_ids") or [])
            if td.get("assigned_id") != employee_id and employee_id not in a_ids:
                continue

            patch: Dict[str, Any] = {}
            if a_ids:
                updated_names = _resolve_active_names(db, a_ids)
                if updated_names:
                    patch["assignees"] = updated_names
                    patch["assigned"] = ", ".join(updated_names)
            elif td.get("assigned_id") == employee_id:
                patch["assigned"] = new_name
                patch["assignees"] = [new_name]

            if patch:
                db.collection("tasks").document(doc.id).update(patch)
    except Exception as exc:
        logger.warning(f"Failed syncing renamed user {employee_id} across tasks: {exc}")

    # 2. Active Goals & Milestones
    try:
        for doc in db.collection("department_goals").stream():
            gd = doc.to_dict() or {}
            if gd.get("is_archived") or (gd.get("status") or "").upper() == "COMPLETED":
                continue
            patch: Dict[str, Any] = {}
            if gd.get("lead_faculty_id") == employee_id:
                patch["lead_faculty_name"] = new_name
            if gd.get("owner_id") == employee_id:
                patch["owner_name"] = new_name
            supp_ids = list(gd.get("supporting_faculty_ids") or [])
            if employee_id in supp_ids:
                patch["supporting_faculty_names"] = _resolve_active_names(db, supp_ids)
            if patch:
                db.collection("department_goals").document(doc.id).update(patch)

        for doc in db.collection("goal_milestones").stream():
            md = doc.to_dict() or {}
            if (md.get("status") or "").upper() == "COMPLETED":
                continue
            if md.get("assigned_faculty_id") == employee_id:
                db.collection("goal_milestones").document(doc.id).update({
                    "assigned_faculty_name": new_name,
                })
    except Exception as exc:
        logger.warning(f"Failed syncing renamed user {employee_id} across goals: {exc}")


def cascade_employee_deletion(
    db: Client,
    employee_id: str,
    deleted_user: Dict[str, Any],
    actor_user: User,
) -> Dict[str, int]:
    """
    Safely handle active tasks, goals, and milestones when an employee is deleted:
    - Completed tasks/goals keep historical assignee names intact for audit integrity.
    - Multi-assigned active tasks keep remaining assignees and promote the next primary assignee.
    - Single-assigned active tasks are cleanly marked Unassigned (Former: <Name>) and notify HOD/Admin.
    """
    deleted_name = deleted_user.get("name") or deleted_user.get("email") or employee_id
    dept_id = deleted_user.get("department_id")
    now_iso = datetime.utcnow().isoformat()

    reassigned_tasks = 0
    unassigned_tasks = 0
    updated_goals = 0
    unassigned_task_ids: List[str] = []
    unassigned_task_titles: List[str] = []

    # 1. Handle Tasks referencing deleted employee
    try:
        for doc in db.collection("tasks").stream():
            td = doc.to_dict() or {}
            tid = td.get("id", doc.id)
            a_ids = list(td.get("assignee_ids") or [])
            is_primary = td.get("assigned_id") == employee_id
            is_listed = employee_id in a_ids
            if not is_primary and not is_listed:
                continue

            if _is_completed_task(td):
                # Preserve historical audit record cleanly
                continue

            remaining_ids = [uid for uid in a_ids if uid and uid != employee_id]
            # Verify remaining IDs are actually active
            active_remaining_ids: List[str] = []
            active_remaining_names: List[str] = []
            for uid in remaining_ids:
                try:
                    usnap = db.collection("users").document(uid).get()
                    if usnap.exists:
                        ud = usnap.to_dict() or {}
                        if (ud.get("status") or "").upper() not in ("DELETED", "INACTIVE"):
                            active_remaining_ids.append(uid)
                            active_remaining_names.append(ud.get("name") or uid)
                except Exception:
                    continue

            prev_assigned = td.get("assigned") or deleted_name
            removed_history = list(td.get("removed_assignees") or [])
            removed_history.append({
                "id": employee_id,
                "name": deleted_name,
                "removed_at": now_iso,
                "reason": "MEMBER_DELETED",
            })

            if active_remaining_ids:
                new_assigned_str = ", ".join(active_remaining_names)
                db.collection("tasks").document(doc.id).update({
                    "assignee_ids": active_remaining_ids,
                    "assignees": active_remaining_names,
                    "assigned_id": active_remaining_ids[0],
                    "assigned": new_assigned_str,
                    "removed_assignees": removed_history,
                })
                record_task_activity(
                    db,
                    tid,
                    "TASK_ASSIGNEE_REMOVED",
                    actor_user.id,
                    actor_user.name,
                    prev_val=prev_assigned,
                    new_val=new_assigned_str,
                    description=f"Removed deleted member '{deleted_name}'; task remains assigned to {new_assigned_str}.",
                )
                reassigned_tasks += 1
            else:
                unassigned_label = f"Unassigned (Former: {deleted_name})"
                db.collection("tasks").document(doc.id).update({
                    "assignee_ids": [],
                    "assignees": [],
                    "assigned_id": None,
                    "assigned": unassigned_label,
                    "needs_reassignment": True,
                    "removed_assignees": removed_history,
                })
                record_task_activity(
                    db,
                    tid,
                    "TASK_UNASSIGNED",
                    actor_user.id,
                    actor_user.name,
                    prev_val=prev_assigned,
                    new_val=unassigned_label,
                    description=f"Task marked unassigned after member '{deleted_name}' was deleted; requires reassignment.",
                )
                unassigned_tasks += 1
                unassigned_task_ids.append(tid)
                unassigned_task_titles.append(td.get("title") or tid)
    except Exception as exc:
        logger.warning(f"Failed cascading task cleanup for deleted user {employee_id}: {exc}")

    # 2. Handle active Department Goals & Milestones
    try:
        fallback_owner_id = actor_user.id
        fallback_owner_name = actor_user.name
        if dept_id:
            d_snap = db.collection("departments").document(dept_id).get()
            if d_snap.exists:
                hod_id = (d_snap.to_dict() or {}).get("hod_id")
                if hod_id and hod_id != employee_id:
                    h_snap = db.collection("users").document(hod_id).get()
                    if h_snap.exists and (h_snap.to_dict() or {}).get("status", "").upper() not in ("DELETED", "INACTIVE"):
                        fallback_owner_id = hod_id
                        fallback_owner_name = (h_snap.to_dict() or {}).get("name") or actor_user.name

        for doc in db.collection("department_goals").stream():
            gd = doc.to_dict() or {}
            if gd.get("is_archived") or (gd.get("status") or "").upper() == "COMPLETED":
                continue

            patch: Dict[str, Any] = {}
            supp_ids = list(gd.get("supporting_faculty_ids") or [])
            if employee_id in supp_ids:
                next_supp = [uid for uid in supp_ids if uid != employee_id]
                patch["supporting_faculty_ids"] = next_supp
                patch["supporting_faculty_names"] = _resolve_active_names(db, next_supp)

            if gd.get("lead_faculty_id") == employee_id:
                patch["lead_faculty_id"] = None
                patch["lead_faculty_name"] = f"Unassigned (Former: {deleted_name})"
            if gd.get("owner_id") == employee_id:
                patch["owner_id"] = fallback_owner_id
                patch["owner_name"] = fallback_owner_name

            if patch:
                patch["updated_at"] = now_iso
                db.collection("department_goals").document(doc.id).update(patch)
                updated_goals += 1

        for doc in db.collection("goal_milestones").stream():
            md = doc.to_dict() or {}
            if (md.get("status") or "").upper() == "COMPLETED":
                continue
            if md.get("assigned_faculty_id") == employee_id:
                db.collection("goal_milestones").document(doc.id).update({
                    "assigned_faculty_id": None,
                    "assigned_faculty_name": "Unassigned",
                    "updated_at": now_iso,
                })
    except Exception as exc:
        logger.warning(f"Failed cascading goal cleanup for deleted user {employee_id}: {exc}")

    # 3. Notify department HOD (and actor if needed) if any open tasks became unassigned
    if unassigned_tasks > 0:
        notify_targets = [actor_user.id]
        if dept_id:
            try:
                d_snap = db.collection("departments").document(dept_id).get()
                if d_snap.exists:
                    hod_id = (d_snap.to_dict() or {}).get("hod_id")
                    if hod_id and hod_id != employee_id and hod_id not in notify_targets:
                        notify_targets.append(hod_id)
            except Exception:
                pass
        sample = ", ".join(unassigned_task_titles[:3])
        if len(unassigned_task_titles) > 3:
            sample += f" (+{len(unassigned_task_titles) - 3} more)"
        for uid in notify_targets:
            try:
                trigger_notification(
                    db=db,
                    user_id=uid,
                    notif_type="Task Reassignment",
                    title=f"{unassigned_tasks} Open Task(s) Need Reassignment",
                    message=f"Member '{deleted_name}' was deleted. Please reassign: {sample}",
                    target_route="/tasks",
                    priority="High",
                    icon="⚠️",
                    entity_id=unassigned_task_ids[0] if len(unassigned_task_ids) == 1 else None,
                    entity_type="task",
                )
            except Exception:
                pass

    return {
        "reassigned_tasks": reassigned_tasks,
        "unassigned_tasks": unassigned_tasks,
        "updated_goals": updated_goals,
    }

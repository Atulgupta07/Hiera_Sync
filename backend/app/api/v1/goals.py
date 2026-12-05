import uuid
from datetime import datetime, timedelta
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter

from app.auth.permissions import check_role, get_current_active_user
from app.database.session import get_db
from app.models.models import RoleEnum, User
from app.schemas.schemas import (
    DepartmentGoalCreate,
    DepartmentGoalResponse,
    DepartmentGoalUpdate,
    EventCreate,
    GoalCheckinCreate,
    GoalCheckinResponse,
    GoalCompletionRequest,
    GoalCompletionReviewRequest,
    GoalEvidenceCreate,
    GoalEvidenceResponse,
    GoalEvidenceReviewRequest,
    GoalHoldRequest,
    GoalLinkEntityRequest,
    GoalMilestoneCreate,
    GoalMilestoneEventCreate,
    GoalMilestoneResponse,
    GoalMilestoneTaskCreate,
    GoalMilestoneUpdate,
    GoalProposalCreate,
    GoalProposalResponse,
    GoalProposalReviewRequest,
    GoalProposalUpdate,
    TaskCreate,
)
from app.services.goals_service import (
    GOAL_TEMPLATES,
    can_manage_goal,
    can_view_goal,
    enrich_goal,
    get_department_reviewers,
    get_role_str,
    is_admin,
    is_assigned_to_goal,
    is_goal_lead,
    log_goal_activity,
    notify_users,
    resolve_user_name,
    resolve_user_names,
)

router = APIRouter()


def _get_goal_or_404(db: Client, goal_id: str) -> dict:
    snap = db.collection("department_goals").document(goal_id).get()
    if not snap.exists:
        raise HTTPException(status_code=404, detail="Goal not found")
    data = snap.to_dict()
    data["id"] = data.get("id", snap.id)
    return data


def _validate_faculty_ids_in_department(db: Client, user_ids: List[str], department_id: Optional[str], allow_cross_dept: bool):
    for uid in user_ids:
        if not uid:
            continue
        u_snap = db.collection("users").document(uid).get()
        if not u_snap.exists:
            raise HTTPException(status_code=400, detail=f"Selected faculty member '{uid}' does not exist.")
        ud = u_snap.to_dict()
        if (ud.get("status") or "").upper() in ("DELETED", "INACTIVE"):
            raise HTTPException(status_code=400, detail=f"Cannot assign deleted or inactive member '{ud.get('name', uid)}'.")
        if not allow_cross_dept and department_id and ud.get("department_id") and ud.get("department_id") != department_id:
            raise HTTPException(status_code=403, detail=f"Faculty member '{ud.get('name', uid)}' belongs to another department.")


# ==============================================================================
# TEMPLATES
# ==============================================================================

@router.get("/templates")
def get_goal_templates(current_user: User = Depends(get_current_active_user)):
    """Return predefined quick-start goal templates."""
    return GOAL_TEMPLATES


# ==============================================================================
# FACULTY GOAL PROPOSALS
# ==============================================================================

@router.get("/proposals", response_model=List[GoalProposalResponse])
def list_proposals(
    status_filter: Optional[str] = Query(None, alias="status"),
    department_id: Optional[str] = Query(None),
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    docs = list(db.collection("goal_proposals").stream())
    results = []
    admin_user = is_admin(current_user)
    hod_user = get_role_str(current_user) == "HOD"

    for doc in docs:
        p = doc.to_dict()
        p["id"] = p.get("id", doc.id)
        if admin_user:
            if department_id and p.get("department_id") != department_id:
                continue
        elif hod_user:
            if p.get("department_id") != current_user.department_id:
                continue
        else:
            if p.get("proposer_id") != current_user.id:
                continue

        if status_filter and status_filter != "ALL" and (p.get("status") or "").upper() != status_filter.upper():
            continue
        results.append(p)

    results.sort(key=lambda x: x.get("created_at") or "", reverse=True)
    return results


@router.post("/proposals", response_model=GoalProposalResponse)
def submit_proposal(
    proposal_in: GoalProposalCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.FACULTY, RoleEnum.TEACHER, RoleEnum.HOD, RoleEnum.ADMIN])),
):
    title = proposal_in.title.strip()
    desc = proposal_in.description.strip()
    if not title or not desc:
        raise HTTPException(status_code=400, detail="Proposal title and description are required.")
    if proposal_in.proposed_target_date < proposal_in.proposed_start_date:
        raise HTTPException(status_code=400, detail="Proposed target date cannot be earlier than start date.")

    target_dept = proposal_in.department_id if (is_admin(current_user) and proposal_in.department_id) else current_user.department_id

    # Duplicate active proposal guard (same proposer, identical normalized title, same year & semester)
    norm_title = " ".join(title.lower().split())
    for doc in db.collection("goal_proposals").where(filter=FieldFilter("proposer_id", "==", current_user.id)).stream():
        ex = doc.to_dict()
        if (
            " ".join((ex.get("title") or "").lower().split()) == norm_title
            and ex.get("academic_year") == proposal_in.academic_year
            and ex.get("semester") == proposal_in.semester
            and ex.get("status") in ("PENDING_REVIEW", "UNDER_REVIEW", "REVISION_REQUESTED")
        ):
            raise HTTPException(
                status_code=409,
                detail="An active proposal with this exact title already exists for this academic term.",
            )

    pid = f"prop_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().isoformat()
    payload = proposal_in.dict()
    payload.update({
        "id": pid,
        "title": title,
        "description": desc,
        "department_id": target_dept,
        "proposer_id": current_user.id,
        "proposer_name": current_user.name,
        "proposer_role": get_role_str(current_user),
        "status": "PENDING_REVIEW",
        "reviewer_id": None,
        "reviewer_name": None,
        "reviewer_comments": None,
        "review_history": [],
        "converted_goal_id": None,
        "created_at": now,
        "updated_at": now,
        "reviewed_at": None,
    })
    db.collection("goal_proposals").document(pid).set(payload)

    reviewers = get_department_reviewers(db, target_dept)
    notify_users(
        db,
        reviewers,
        title=f"New Goal Proposal: {title}",
        message=f"{current_user.name} submitted a goal proposal '{title}' for {proposal_in.academic_year} ({proposal_in.semester}).",
        notif_type="Goal",
        priority="Medium",
        icon="💡",
        exclude_user_id=current_user.id,
        entity_id=pid,
        entity_type="goal_proposal",
    )
    return payload


@router.patch("/proposals/{proposal_id}", response_model=GoalProposalResponse)
def update_proposal(
    proposal_id: str,
    proposal_update: GoalProposalUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    doc_ref = db.collection("goal_proposals").document(proposal_id)
    snap = doc_ref.get()
    if not snap.exists:
        raise HTTPException(status_code=404, detail="Proposal not found")
    existing = snap.to_dict()

    if existing.get("proposer_id") != current_user.id:
        raise HTTPException(status_code=403, detail="Only the submitting faculty member can edit this proposal.")

    if existing.get("status") not in ("PENDING_REVIEW", "REVISION_REQUESTED"):
        raise HTTPException(status_code=400, detail="Only pending or revision-requested proposals can be modified.")

    patch = {k: v for k, v in proposal_update.dict(exclude_unset=True).items() if v is not None}
    new_start = patch.get("proposed_start_date", existing.get("proposed_start_date"))
    new_target = patch.get("proposed_target_date", existing.get("proposed_target_date"))
    if new_start and new_target and new_target < new_start:
        raise HTTPException(status_code=400, detail="Proposed target date cannot be earlier than start date.")

    was_revision = existing.get("status") == "REVISION_REQUESTED"
    now = datetime.utcnow().isoformat()
    patch["updated_at"] = now
    if was_revision:
        patch["status"] = "PENDING_REVIEW"
        history = list(existing.get("review_history") or [])
        history.append({
            "action": "RESUBMITTED",
            "actor_id": current_user.id,
            "actor_name": current_user.name,
            "comments": "Faculty revised and resubmitted proposal.",
            "timestamp": now,
        })
        patch["review_history"] = history

    doc_ref.update(patch)
    updated = doc_ref.get().to_dict()

    if was_revision:
        reviewers = get_department_reviewers(db, updated.get("department_id"))
        notify_users(
            db,
            reviewers,
            title=f"Revised Goal Proposal: {updated.get('title')}",
            message=f"{current_user.name} updated and resubmitted '{updated.get('title')}' for review.",
            notif_type="Goal",
            priority="Medium",
            icon="🔄",
            exclude_user_id=current_user.id,
            entity_id=proposal_id,
            entity_type="goal_proposal",
        )
    return updated


@router.post("/proposals/{proposal_id}/review", response_model=GoalProposalResponse)
def review_proposal(
    proposal_id: str,
    review: GoalProposalReviewRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    doc_ref = db.collection("goal_proposals").document(proposal_id)
    snap = doc_ref.get()
    if not snap.exists:
        raise HTTPException(status_code=404, detail="Proposal not found")
    proposal = snap.to_dict()

    if not is_admin(current_user) and proposal.get("department_id") != current_user.department_id:
        raise HTTPException(status_code=403, detail="Not authorized to review proposals outside your department.")
    if proposal.get("proposer_id") == current_user.id and not is_admin(current_user):
        raise HTTPException(status_code=403, detail="You cannot approve or review your own goal proposal.")
    if proposal.get("status") in ("APPROVED", "REJECTED"):
        raise HTTPException(status_code=400, detail=f"Proposal has already been {proposal.get('status')}.")

    decision = (review.decision or "").strip().upper()
    if decision not in ("APPROVE", "REJECT", "REQUEST_REVISION", "UNDER_REVIEW"):
        raise HTTPException(status_code=400, detail="Invalid review decision.")

    now = datetime.utcnow().isoformat()
    history = list(proposal.get("review_history") or [])
    history.append({
        "action": decision,
        "actor_id": current_user.id,
        "actor_name": current_user.name,
        "actor_role": get_role_str(current_user),
        "comments": review.comments or "",
        "timestamp": now,
    })

    if decision in ("REJECT", "REQUEST_REVISION") and not (review.comments or "").strip():
        raise HTTPException(status_code=400, detail="Please provide review comments explaining the decision.")

    update_fields = {
        "reviewer_id": current_user.id,
        "reviewer_name": current_user.name,
        "reviewer_comments": review.comments,
        "review_history": history,
        "updated_at": now,
        "reviewed_at": now,
    }

    if decision == "UNDER_REVIEW":
        update_fields["status"] = "UNDER_REVIEW"
        doc_ref.update(update_fields)
        return doc_ref.get().to_dict()

    if decision == "REJECT":
        update_fields["status"] = "REJECTED"
        doc_ref.update(update_fields)
        notify_users(
            db,
            [proposal.get("proposer_id")],
            title=f"Proposal Rejected: {proposal.get('title')}",
            message=f"Your proposal '{proposal.get('title')}' was rejected by {current_user.name}: {review.comments}",
            priority="High",
            icon="❌",
            entity_id=proposal_id,
            entity_type="goal_proposal",
        )
        return doc_ref.get().to_dict()

    if decision == "REQUEST_REVISION":
        update_fields["status"] = "REVISION_REQUESTED"
        doc_ref.update(update_fields)
        notify_users(
            db,
            [proposal.get("proposer_id")],
            title=f"Revision Requested: {proposal.get('title')}",
            message=f"{current_user.name} requested modifications to '{proposal.get('title')}': {review.comments}",
            priority="Medium",
            icon="✏️",
            entity_id=proposal_id,
            entity_type="goal_proposal",
        )
        return doc_ref.get().to_dict()

    # APPROVE -> Atomically convert proposal into an official Department Goal
    lead_id = review.lead_faculty_id or proposal.get("suggested_lead_faculty_id") or proposal.get("proposer_id")
    supp_ids_raw = review.supporting_faculty_ids if review.supporting_faculty_ids is not None else (proposal.get("suggested_supporting_faculty_ids") or [])
    _validate_faculty_ids_in_department(
        db,
        [lead_id] + list(supp_ids_raw),
        proposal.get("department_id"),
        allow_cross_dept=is_admin(current_user),
    )
    supp_ids, supp_names = resolve_user_names(db, [s for s in supp_ids_raw if s != lead_id])
    lead_name = resolve_user_name(db, lead_id) or proposal.get("proposer_name")

    goal_id = str(uuid.uuid4())
    goal_doc = {
        "id": goal_id,
        "title": proposal.get("title"),
        "description": proposal.get("description"),
        "category": proposal.get("category") or "General",
        "academic_year": proposal.get("academic_year") or "2026-2027",
        "semester": proposal.get("semester") or "Odd",
        "priority": review.priority or "Medium",
        "department_id": proposal.get("department_id"),
        "created_by": proposal.get("proposer_id"),
        "created_by_role": proposal.get("proposer_role"),
        "owner_id": lead_id,
        "owner_name": lead_name,
        "lead_faculty_id": lead_id,
        "lead_faculty_name": lead_name,
        "supporting_faculty_ids": supp_ids,
        "supporting_faculty_names": supp_names,
        "start_date": proposal.get("proposed_start_date"),
        "target_date": proposal.get("proposed_target_date"),
        "target_metric": proposal.get("target_metric"),
        "target_value": proposal.get("target_value"),
        "target_unit": proposal.get("target_unit"),
        "measurement_method": None,
        "expected_outcome": proposal.get("expected_outcome"),
        "achieved_value": 0.0,
        "status": "NOT_STARTED",
        "progress": 0.0,
        "progress_pct": "0%",
        "source_proposal_id": proposal_id,
        "approved_by": current_user.id,
        "approved_by_name": current_user.name,
        "approved_at": now,
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
        "completion_requested": False,
        "is_archived": False,
    }

    db.collection("department_goals").document(goal_id).set(goal_doc)
    update_fields["status"] = "APPROVED"
    update_fields["converted_goal_id"] = goal_id
    doc_ref.update(update_fields)

    log_goal_activity(
        db,
        goal_id,
        current_user,
        "PROPOSAL_APPROVED",
        f"Approved proposal from {proposal.get('proposer_name')} and created official goal (Lead: {lead_name}).",
        related_entity_id=proposal_id,
    )

    recipients = [proposal.get("proposer_id"), lead_id] + supp_ids
    notify_users(
        db,
        recipients,
        title=f"Goal Proposal Approved: {proposal.get('title')}",
        message=f"'{proposal.get('title')}' was approved by {current_user.name}. Lead: {lead_name}.",
        priority="High",
        icon="✅",
        entity_id=goal_id,
        entity_type="goal",
    )
    return doc_ref.get().to_dict()


# ==============================================================================
# OFFICIAL GOALS CRUD & LIFECYCLE
# ==============================================================================

@router.get("/", response_model=List[DepartmentGoalResponse])
def get_goals(
    department_id: Optional[str] = Query(None),
    academic_year: Optional[str] = Query(None),
    semester: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    lead_faculty_id: Optional[str] = Query(None),
    status_filter: Optional[str] = Query(None, alias="status"),
    priority: Optional[str] = Query(None),
    include_archived: bool = Query(False),
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goals_ref = db.collection("department_goals")
    if is_admin(current_user):
        if department_id:
            docs = list(goals_ref.where(filter=FieldFilter("department_id", "==", department_id)).stream())
        else:
            docs = list(goals_ref.stream())
    else:
        docs = list(goals_ref.stream())

    goals = []
    for doc in docs:
        gd = doc.to_dict()
        gd["id"] = gd.get("id", doc.id)
        if not can_view_goal(current_user, gd):
            continue
        enriched = enrich_goal(db, gd, include_details=False)
        if not include_archived and enriched.get("status") == "ARCHIVED":
            continue
        if academic_year and enriched.get("academic_year") != academic_year:
            continue
        if semester and (enriched.get("semester") or "").lower() != semester.lower():
            continue
        if category and (enriched.get("category") or "").lower() != category.lower():
            continue
        if lead_faculty_id and enriched.get("lead_faculty_id") != lead_faculty_id and enriched.get("owner_id") != lead_faculty_id:
            continue
        if status_filter and status_filter != "ALL" and (enriched.get("status") or "").upper() != status_filter.upper():
            continue
        if priority and (enriched.get("priority") or "").lower() != priority.lower():
            continue
        goals.append(enriched)

    goals.sort(key=lambda g: g.get("target_date") or "9999-12-31")
    return goals


@router.post("/", response_model=DepartmentGoalResponse)
def create_goal(
    goal: DepartmentGoalCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    if not goal.title.strip():
        raise HTTPException(status_code=400, detail="Goal title is required.")
    if goal.target_date and goal.start_date and goal.target_date < goal.start_date:
        raise HTTPException(status_code=400, detail="Target deadline cannot be earlier than start date.")

    goal_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    target_dept = goal.department_id if (is_admin(current_user) and goal.department_id) else current_user.department_id

    lead_id = goal.lead_faculty_id or current_user.id
    _validate_faculty_ids_in_department(
        db,
        [lead_id] + list(goal.supporting_faculty_ids or []),
        target_dept,
        allow_cross_dept=is_admin(current_user),
    )
    lead_name = resolve_user_name(db, lead_id) or current_user.name
    supp_ids, supp_names = resolve_user_names(db, [s for s in (goal.supporting_faculty_ids or []) if s != lead_id])

    db_goal = goal.dict(exclude={"initial_milestones", "template_id"})
    db_goal.update({
        "id": goal_id,
        "title": goal.title.strip(),
        "description": goal.description.strip(),
        "created_by": current_user.id,
        "created_by_role": get_role_str(current_user),
        "owner_id": lead_id,
        "owner_name": lead_name,
        "lead_faculty_id": lead_id,
        "lead_faculty_name": lead_name,
        "supporting_faculty_ids": supp_ids,
        "supporting_faculty_names": supp_names,
        "department_id": target_dept,
        "approved_by": current_user.id,
        "approved_by_name": current_user.name,
        "approved_at": now,
        "created_at": now,
        "updated_at": now,
        "completed_at": None,
        "completion_requested": False,
        "is_archived": False,
        "status": "NOT_STARTED",
        "progress": 0.0,
        "progress_pct": "0%",
        "template_used": goal.template_id,
    })

    db.collection("department_goals").document(goal_id).set(db_goal)

    # Create initial milestones if provided (e.g., from quick-start template)
    for idx, m_in in enumerate(goal.initial_milestones or []):
        m_id = str(uuid.uuid4())
        m_assignee = m_in.assigned_faculty_id or lead_id
        m_doc = m_in.dict()
        m_doc.update({
            "id": m_id,
            "goal_id": goal_id,
            "order": m_in.order or (idx + 1),
            "status": "NOT_STARTED",
            "assigned_faculty_id": m_assignee,
            "assigned_faculty_name": resolve_user_name(db, m_assignee) or lead_name,
            "verification_status": "NOT_SUBMITTED",
            "progress": 0.0,
            "created_at": now,
            "updated_at": now,
            "completed_at": None,
        })
        db.collection("goal_milestones").document(m_id).set(m_doc)

    log_goal_activity(db, goal_id, current_user, "GOAL_CREATED", f"Official goal '{db_goal['title']}' created.")
    notify_users(
        db,
        [lead_id] + supp_ids,
        title=f"New Goal Assigned: {db_goal['title']}",
        message=f"You have been assigned to goal '{db_goal['title']}' (Target: {db_goal['target_date']}).",
        priority=db_goal.get("priority") or "Medium",
        icon="🎯",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return enrich_goal(db, db_goal, include_details=True)


@router.get("/{goal_id}", response_model=DepartmentGoalResponse)
def get_goal(
    goal_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal_data = _get_goal_or_404(db, goal_id)
    if not can_view_goal(current_user, goal_data):
        raise HTTPException(status_code=403, detail="Not authorized to view this goal")
    return enrich_goal(db, goal_data, include_details=True)


@router.patch("/{goal_id}", response_model=DepartmentGoalResponse)
def update_goal(
    goal_id: str,
    update_data: DepartmentGoalUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    existing = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, existing):
        raise HTTPException(status_code=403, detail="Not authorized to edit this goal")

    update_dict = {k: v for k, v in update_data.dict(exclude_unset=True).items() if v is not None}
    if "department_id" in update_dict and not is_admin(current_user):
        update_dict.pop("department_id", None)

    new_start = update_dict.get("start_date", existing.get("start_date"))
    new_target = update_dict.get("target_date", existing.get("target_date"))
    if new_start and new_target and new_target < new_start:
        raise HTTPException(status_code=400, detail="Target deadline cannot be earlier than start date.")

    target_dept = update_dict.get("department_id", existing.get("department_id"))
    new_assignments: List[str] = []

    if "lead_faculty_id" in update_dict and update_dict["lead_faculty_id"]:
        _validate_faculty_ids_in_department(db, [update_dict["lead_faculty_id"]], target_dept, allow_cross_dept=is_admin(current_user))
        lead_name = resolve_user_name(db, update_dict["lead_faculty_id"])
        update_dict["owner_id"] = update_dict["lead_faculty_id"]
        update_dict["owner_name"] = lead_name
        update_dict["lead_faculty_name"] = lead_name
        if update_dict["lead_faculty_id"] != existing.get("lead_faculty_id"):
            new_assignments.append(update_dict["lead_faculty_id"])

    if "supporting_faculty_ids" in update_dict:
        lead_id = update_dict.get("lead_faculty_id", existing.get("lead_faculty_id"))
        _validate_faculty_ids_in_department(db, update_dict["supporting_faculty_ids"], target_dept, allow_cross_dept=is_admin(current_user))
        supp_ids, supp_names = resolve_user_names(db, [s for s in update_dict["supporting_faculty_ids"] if s != lead_id])
        update_dict["supporting_faculty_ids"] = supp_ids
        update_dict["supporting_faculty_names"] = supp_names
        prev_supp = set(existing.get("supporting_faculty_ids") or [])
        new_assignments.extend([s for s in supp_ids if s not in prev_supp])

    # Prevent direct status jump to COMPLETED without verification endpoint unless explicitly allowed?
    # Keeping COMPLETED strictly via verify-completion preserves Section 10 rule.
    if (update_dict.get("status") or "").upper() == "COMPLETED" and existing.get("status") != "COMPLETED":
        raise HTTPException(status_code=400, detail="Use completion verification to mark an official goal COMPLETED.")

    update_dict["updated_at"] = datetime.utcnow().isoformat()
    db.collection("department_goals").document(goal_id).update(update_dict)

    if new_assignments:
        log_goal_activity(db, goal_id, current_user, "FACULTY_ASSIGNED", f"Updated faculty assignments on goal '{existing.get('title')}'.")
        notify_users(
            db,
            new_assignments,
            title=f"Goal Assignment: {existing.get('title')}",
            message=f"You have been assigned to department goal '{existing.get('title')}'.",
            priority="Medium",
            icon="🎯",
            exclude_user_id=current_user.id,
            entity_id=goal_id,
            entity_type="goal",
        )
    else:
        log_goal_activity(db, goal_id, current_user, "GOAL_UPDATED", f"Updated goal details for '{existing.get('title')}'.")

    return enrich_goal(db, _get_goal_or_404(db, goal_id), include_details=True)


@router.post("/{goal_id}/hold", response_model=DepartmentGoalResponse)
def toggle_goal_hold(
    goal_id: str,
    payload: GoalHoldRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    goal = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized")

    if payload.on_hold and not (payload.reason or "").strip():
        raise HTTPException(status_code=400, detail="Please provide a reason for putting the goal on hold.")

    now = datetime.utcnow().isoformat()
    patch = {
        "status": "ON_HOLD" if payload.on_hold else "IN_PROGRESS",
        "hold_reason": payload.reason.strip() if payload.on_hold else None,
        "updated_at": now,
    }
    db.collection("department_goals").document(goal_id).update(patch)
    log_goal_activity(
        db,
        goal_id,
        current_user,
        "GOAL_ON_HOLD" if payload.on_hold else "GOAL_RESUMED",
        f"Put goal on hold: {payload.reason}" if payload.on_hold else "Resumed goal from hold.",
    )
    return enrich_goal(db, _get_goal_or_404(db, goal_id), include_details=True)


@router.post("/{goal_id}/request-completion", response_model=DepartmentGoalResponse)
def request_goal_completion(
    goal_id: str,
    payload: GoalCompletionRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not (is_assigned_to_goal(current_user, goal) or can_manage_goal(current_user, goal)):
        raise HTTPException(status_code=403, detail="Only assigned faculty or goal managers can request completion verification.")
    if goal.get("status") == "COMPLETED":
        raise HTTPException(status_code=400, detail="Goal is already completed.")

    now = datetime.utcnow().isoformat()
    db.collection("department_goals").document(goal_id).update({
        "completion_requested": True,
        "completion_requested_by": current_user.id,
        "completion_requested_at": now,
        "status": "PENDING_COMPLETION",
        "updated_at": now,
    })
    log_goal_activity(
        db,
        goal_id,
        current_user,
        "COMPLETION_REQUESTED",
        f"Requested final goal completion verification. {payload.notes or ''}".strip(),
    )
    reviewers = get_department_reviewers(db, goal.get("department_id"))
    notify_users(
        db,
        reviewers,
        title=f"Goal Completion Verification Requested: {goal.get('title')}",
        message=f"{current_user.name} submitted '{goal.get('title')}' for final completion verification.",
        priority="High",
        icon="📋",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return enrich_goal(db, _get_goal_or_404(db, goal_id), include_details=True)


@router.post("/{goal_id}/verify-completion", response_model=DepartmentGoalResponse)
def verify_goal_completion(
    goal_id: str,
    review: GoalCompletionReviewRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    goal = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to verify completion for this goal.")

    decision = (review.decision or "").strip().upper()
    if decision not in ("APPROVE", "REJECT"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVE or REJECT.")
    if decision == "REJECT" and not (review.comments or "").strip():
        raise HTTPException(status_code=400, detail="Comments are required when rejecting completion.")

    now = datetime.utcnow().isoformat()
    if decision == "APPROVE":
        patch = {
            "status": "COMPLETED",
            "completed_at": now,
            "approved_by": current_user.id,
            "approved_by_name": current_user.name,
            "approved_at": now,
            "completion_requested": False,
            "updated_at": now,
        }
        msg = f"Final goal completion verified and approved by {current_user.name}."
    else:
        patch = {
            "status": "IN_PROGRESS",
            "completion_requested": False,
            "updated_at": now,
        }
        msg = f"Final goal completion rejected by {current_user.name}: {review.comments}"

    db.collection("department_goals").document(goal_id).update(patch)
    log_goal_activity(db, goal_id, current_user, f"COMPLETION_{decision}D", msg)

    recipients = [goal.get("owner_id"), goal.get("lead_faculty_id")] + list(goal.get("supporting_faculty_ids") or [])
    notify_users(
        db,
        recipients,
        title=f"Goal Completion {decision.title()}: {goal.get('title')}",
        message=msg,
        priority="High",
        icon="✅" if decision == "APPROVE" else "⚠️",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return enrich_goal(db, _get_goal_or_404(db, goal_id), include_details=True)


@router.post("/{goal_id}/archive", response_model=DepartmentGoalResponse)
def archive_goal(
    goal_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    goal = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to archive this goal.")
    now = datetime.utcnow().isoformat()
    db.collection("department_goals").document(goal_id).update({
        "status": "ARCHIVED",
        "is_archived": True,
        "updated_at": now,
    })
    log_goal_activity(db, goal_id, current_user, "GOAL_ARCHIVED", f"Archived goal '{goal.get('title')}'.")
    return enrich_goal(db, _get_goal_or_404(db, goal_id), include_details=True)


@router.delete("/{goal_id}")
def delete_goal(
    goal_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    goal = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to delete this goal")

    for coll in ("goal_milestones", "goal_checkins", "goal_evidence", "goal_activity_logs"):
        for doc in db.collection(coll).where(filter=FieldFilter("goal_id", "==", goal_id)).stream():
            db.collection(coll).document(doc.id).delete()

    db.collection("department_goals").document(goal_id).delete()
    return {"message": "Goal deleted successfully"}


# ==============================================================================
# MILESTONES + TASKS & CALENDAR INTEGRATION
# ==============================================================================

def _can_edit_milestone(user: User, goal: dict) -> bool:
    return can_manage_goal(user, goal) or is_goal_lead(user, goal)


def _get_milestone_or_404(db: Client, goal_id: str, milestone_id: str) -> dict:
    snap = db.collection("goal_milestones").document(milestone_id).get()
    if not snap.exists or snap.to_dict().get("goal_id") != goal_id:
        raise HTTPException(status_code=404, detail="Milestone not found")
    data = snap.to_dict()
    data["id"] = data.get("id", snap.id)
    return data


@router.post("/{goal_id}/milestones", response_model=GoalMilestoneResponse)
def create_milestone(
    goal_id: str,
    milestone: GoalMilestoneCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not _can_edit_milestone(current_user, goal):
        raise HTTPException(status_code=403, detail="Only HoD, Admin, or the Goal Lead can create milestones.")

    m_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    assignee_id = milestone.assigned_faculty_id or goal.get("lead_faculty_id") or goal.get("owner_id")
    if assignee_id:
        _validate_faculty_ids_in_department(db, [assignee_id], goal.get("department_id"), allow_cross_dept=is_admin(current_user))

    raw_status = (milestone.status or "NOT_STARTED").upper()
    if raw_status == "PENDING":
        raw_status = "NOT_STARTED"
    if raw_status == "COMPLETED" and not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Submit completion evidence for HoD/Admin verification instead of marking completed directly.")

    db_m = milestone.dict()
    db_m.update({
        "id": m_id,
        "goal_id": goal_id,
        "status": raw_status,
        "weight": float(milestone.weight or 1.0) if (milestone.weight or 1.0) > 0 else 1.0,
        "assigned_faculty_id": assignee_id,
        "assigned_faculty_name": resolve_user_name(db, assignee_id),
        "verification_status": "APPROVED" if raw_status == "COMPLETED" else "NOT_SUBMITTED",
        "progress": 100.0 if raw_status == "COMPLETED" else 0.0,
        "created_at": now,
        "updated_at": now,
        "completed_at": now if raw_status == "COMPLETED" else None,
    })

    db.collection("goal_milestones").document(m_id).set(db_m)
    db.collection("department_goals").document(goal_id).update({"updated_at": now})
    log_goal_activity(db, goal_id, current_user, "MILESTONE_CREATED", f"Created milestone '{db_m['title']}' (Due: {db_m['due_date']}).", related_entity_id=m_id)

    if assignee_id:
        notify_users(
            db,
            [assignee_id],
            title=f"Milestone Assigned: {db_m['title']}",
            message=f"You are responsible for milestone '{db_m['title']}' under goal '{goal.get('title')}' (Due: {db_m['due_date']}).",
            priority=db_m.get("priority") or "Medium",
            icon="📌",
            exclude_user_id=current_user.id,
            entity_id=goal_id,
            entity_type="goal",
        )
    return db_m


@router.patch("/{goal_id}/milestones/{milestone_id}", response_model=GoalMilestoneResponse)
def update_milestone(
    goal_id: str,
    milestone_id: str,
    update_data: GoalMilestoneUpdate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not _can_edit_milestone(current_user, goal):
        raise HTTPException(status_code=403, detail="Only HoD, Admin, or the Goal Lead can update milestones.")

    existing_m = _get_milestone_or_404(db, goal_id, milestone_id)
    update_dict = {k: v for k, v in update_data.dict(exclude_unset=True).items() if v is not None}

    if "status" in update_dict:
        next_status = update_dict["status"].upper()
        if next_status == "PENDING":
            next_status = "NOT_STARTED"
        if next_status == "COMPLETED" and not can_manage_goal(current_user, goal):
            raise HTTPException(
                status_code=403,
                detail="Faculty must submit completion evidence for HoD/Admin verification before a milestone can be marked COMPLETED.",
            )
        update_dict["status"] = next_status

    if "weight" in update_dict and not can_manage_goal(current_user, goal):
        update_dict.pop("weight", None)

    if "assigned_faculty_id" in update_dict and update_dict["assigned_faculty_id"]:
        _validate_faculty_ids_in_department(db, [update_dict["assigned_faculty_id"]], goal.get("department_id"), allow_cross_dept=is_admin(current_user))
        update_dict["assigned_faculty_name"] = resolve_user_name(db, update_dict["assigned_faculty_id"])

    now = datetime.utcnow().isoformat()
    update_dict["updated_at"] = now

    if update_dict.get("status") == "COMPLETED" and existing_m.get("status") != "COMPLETED":
        update_dict["completed_at"] = now
        update_dict["progress"] = 100.0
        update_dict["verification_status"] = "APPROVED"
    elif update_dict.get("status") in ("NOT_STARTED", "IN_PROGRESS", "BLOCKED"):
        update_dict["completed_at"] = None
        if update_dict.get("status") == "NOT_STARTED":
            update_dict["progress"] = 0.0

    db.collection("goal_milestones").document(milestone_id).update(update_dict)
    db.collection("department_goals").document(goal_id).update({"updated_at": now})
    log_goal_activity(db, goal_id, current_user, "MILESTONE_UPDATED", f"Updated milestone '{existing_m.get('title')}'.", related_entity_id=milestone_id)

    if update_dict.get("assigned_faculty_id") and update_dict["assigned_faculty_id"] != existing_m.get("assigned_faculty_id"):
        notify_users(
            db,
            [update_dict["assigned_faculty_id"]],
            title=f"Milestone Assigned: {existing_m.get('title')}",
            message=f"You have been assigned milestone '{existing_m.get('title')}' under '{goal.get('title')}'.",
            priority="Medium",
            icon="📌",
            exclude_user_id=current_user.id,
            entity_id=goal_id,
            entity_type="goal",
        )

    return _get_milestone_or_404(db, goal_id, milestone_id)


@router.delete("/{goal_id}/milestones/{milestone_id}")
def delete_milestone(
    goal_id: str,
    milestone_id: str,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not _can_edit_milestone(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to delete milestones on this goal.")

    m = _get_milestone_or_404(db, goal_id, milestone_id)
    db.collection("goal_milestones").document(milestone_id).delete()
    db.collection("department_goals").document(goal_id).update({"updated_at": datetime.utcnow().isoformat()})
    log_goal_activity(db, goal_id, current_user, "MILESTONE_DELETED", f"Deleted milestone '{m.get('title')}'.", related_entity_id=milestone_id)
    return {"message": "Milestone deleted successfully"}


@router.post("/{goal_id}/milestones/{milestone_id}/link-task", response_model=GoalMilestoneResponse)
def link_existing_task_to_milestone(
    goal_id: str,
    milestone_id: str,
    payload: GoalLinkEntityRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not _can_edit_milestone(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to link tasks to this milestone.")

    milestone = _get_milestone_or_404(db, goal_id, milestone_id)
    task_snap = db.collection("tasks").document(payload.entity_id).get()
    if not task_snap.exists:
        raise HTTPException(status_code=404, detail="Task not found")
    task_data = task_snap.to_dict()
    if not is_admin(current_user) and goal.get("department_id") and task_data.get("department_id") and task_data.get("department_id") != goal.get("department_id"):
        raise HTTPException(status_code=403, detail="Cannot link a task from another department.")

    linked_ids = list(milestone.get("linked_task_ids") or [])
    if payload.entity_id not in linked_ids:
        linked_ids.append(payload.entity_id)
        db.collection("goal_milestones").document(milestone_id).update({
            "linked_task_ids": linked_ids,
            "updated_at": datetime.utcnow().isoformat(),
        })
        db.collection("tasks").document(payload.entity_id).update({
            "goal_id": goal_id,
            "milestone_id": milestone_id,
        })
        log_goal_activity(
            db,
            goal_id,
            current_user,
            "TASK_LINKED",
            f"Linked existing task '{task_data.get('title')}' to milestone '{milestone.get('title')}'.",
            related_entity_id=payload.entity_id,
        )
    return _get_milestone_or_404(db, goal_id, milestone_id)


@router.post("/{goal_id}/milestones/{milestone_id}/tasks")
def create_task_from_milestone(
    goal_id: str,
    milestone_id: str,
    payload: GoalMilestoneTaskCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.api.v1.tasks import create_task

    goal = _get_goal_or_404(db, goal_id)
    if not (_can_edit_milestone(current_user, goal) or is_assigned_to_goal(current_user, goal)):
        raise HTTPException(status_code=403, detail="Not authorized to create tasks for this goal.")
    milestone = _get_milestone_or_404(db, goal_id, milestone_id)

    assignee_id = payload.assigned_id or milestone.get("assigned_faculty_id") or goal.get("lead_faculty_id")
    assignee_name = resolve_user_name(db, assignee_id) or "Department Faculty"

    task_in = TaskCreate(
        title=payload.title.strip(),
        description=payload.description or f"Linked to Goal '{goal.get('title')}' / Milestone '{milestone.get('title')}'",
        assigned=assignee_name,
        assigned_id=assignee_id,
        deadline=payload.deadline,
        priority=payload.priority or "Medium",
        category=payload.category or goal.get("category") or "General",
        goal_id=goal_id,
        milestone_id=milestone_id,
        department_id=goal.get("department_id"),
    )
    created_task = create_task(task_in, db=db, current_user=current_user)
    task_id = created_task["id"]

    linked_ids = list(milestone.get("linked_task_ids") or [])
    if task_id not in linked_ids:
        linked_ids.append(task_id)
        db.collection("goal_milestones").document(milestone_id).update({
            "linked_task_ids": linked_ids,
            "updated_at": datetime.utcnow().isoformat(),
        })

    log_goal_activity(
        db,
        goal_id,
        current_user,
        "TASK_CREATED_AND_LINKED",
        f"Created task '{created_task.get('title')}' under milestone '{milestone.get('title')}'.",
        related_entity_id=task_id,
    )
    return created_task


@router.post("/{goal_id}/milestones/{milestone_id}/link-event", response_model=GoalMilestoneResponse)
def link_existing_event_to_milestone(
    goal_id: str,
    milestone_id: str,
    payload: GoalLinkEntityRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not _can_edit_milestone(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to link calendar events to this milestone.")

    milestone = _get_milestone_or_404(db, goal_id, milestone_id)
    evt_snap = db.collection("events").document(payload.entity_id).get()
    if not evt_snap.exists:
        raise HTTPException(status_code=404, detail="Calendar event not found")
    evt_data = evt_snap.to_dict()
    if not is_admin(current_user) and goal.get("department_id") and evt_data.get("department_id") and evt_data.get("department_id") != goal.get("department_id"):
        raise HTTPException(status_code=403, detail="Cannot link a calendar event from another department.")

    linked_events = list(milestone.get("linked_event_ids") or [])
    if payload.entity_id not in linked_events:
        linked_events.append(payload.entity_id)
        db.collection("goal_milestones").document(milestone_id).update({
            "linked_event_ids": linked_events,
            "updated_at": datetime.utcnow().isoformat(),
        })
        log_goal_activity(
            db,
            goal_id,
            current_user,
            "EVENT_LINKED",
            f"Linked calendar event '{evt_data.get('title')}' to milestone '{milestone.get('title')}'.",
            related_entity_id=payload.entity_id,
        )
    return _get_milestone_or_404(db, goal_id, milestone_id)


@router.post("/{goal_id}/milestones/{milestone_id}/events")
def create_event_from_milestone(
    goal_id: str,
    milestone_id: str,
    payload: GoalMilestoneEventCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    from app.api.v1.events import create_event

    goal = _get_goal_or_404(db, goal_id)
    if not (_can_edit_milestone(current_user, goal) or is_assigned_to_goal(current_user, goal)):
        raise HTTPException(status_code=403, detail="Not authorized to create calendar events for this goal.")
    milestone = _get_milestone_or_404(db, goal_id, milestone_id)

    participant_ids = payload.participant_ids or list(
        dict.fromkeys([uid for uid in [goal.get("lead_faculty_id"), *(goal.get("supporting_faculty_ids") or [])] if uid])
    )
    _, participant_names = resolve_user_names(db, participant_ids)

    evt_in = EventCreate(
        title=payload.title.strip(),
        date=payload.start_date,
        start_date=payload.start_date,
        end_date=payload.end_date or payload.start_date,
        start_time=payload.start_time or "09:00 AM",
        end_time=payload.end_time or "11:00 AM",
        category=payload.category or "Workshop",
        type=payload.category or "Workshop",
        location=payload.location or "Campus",
        description=payload.description or f"Scheduled under Goal '{goal.get('title')}' / Milestone '{milestone.get('title')}'",
        priority=payload.priority or "Medium",
        person=resolve_user_name(db, goal.get("lead_faculty_id")) or current_user.name,
        organizer_id=current_user.id,
        participant_ids=participant_ids,
        participant_names=participant_names,
    )
    created_evt = create_event(evt_in, db=db, current_user=current_user)
    evt_id = created_evt["id"]

    linked_events = list(milestone.get("linked_event_ids") or [])
    if evt_id not in linked_events:
        linked_events.append(evt_id)
        db.collection("goal_milestones").document(milestone_id).update({
            "linked_event_ids": linked_events,
            "updated_at": datetime.utcnow().isoformat(),
        })

    log_goal_activity(
        db,
        goal_id,
        current_user,
        "EVENT_CREATED_AND_LINKED",
        f"Created calendar event '{created_evt.get('title')}' under milestone '{milestone.get('title')}'.",
        related_entity_id=evt_id,
    )
    return created_evt


# ==============================================================================
# PROGRESS CHECK-INS & COMPLETION EVIDENCE
# ==============================================================================

@router.post("/{goal_id}/checkins", response_model=GoalCheckinResponse)
def add_goal_checkin(
    goal_id: str,
    payload: GoalCheckinCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not (can_manage_goal(current_user, goal) or is_assigned_to_goal(current_user, goal)):
        raise HTTPException(status_code=403, detail="Only assigned faculty or goal managers can post progress updates.")
    if not payload.message.strip():
        raise HTTPException(status_code=400, detail="Update message cannot be empty.")

    if payload.milestone_id:
        _get_milestone_or_404(db, goal_id, payload.milestone_id)

    cid = f"gchk_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().isoformat()
    doc = {
        "id": cid,
        "goal_id": goal_id,
        "milestone_id": payload.milestone_id,
        "user_id": current_user.id,
        "user_name": current_user.name,
        "user_role": get_role_str(current_user),
        "message": payload.message.strip(),
        "created_at": now,
    }
    db.collection("goal_checkins").document(cid).set(doc)
    db.collection("department_goals").document(goal_id).update({"updated_at": now})
    log_goal_activity(db, goal_id, current_user, "CHECKIN_POSTED", f"Progress update: {doc['message']}", related_entity_id=cid)

    recipients = [goal.get("owner_id"), goal.get("lead_faculty_id")] + get_department_reviewers(db, goal.get("department_id"))
    notify_users(
        db,
        recipients,
        title=f"Goal Update: {goal.get('title')}",
        message=f"{current_user.name}: {doc['message']}",
        priority="Low",
        icon="💬",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return doc


@router.post("/{goal_id}/evidence", response_model=GoalEvidenceResponse)
def submit_goal_evidence(
    goal_id: str,
    payload: GoalEvidenceCreate,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    goal = _get_goal_or_404(db, goal_id)
    if not (can_manage_goal(current_user, goal) or is_assigned_to_goal(current_user, goal)):
        raise HTTPException(status_code=403, detail="Only assigned faculty or goal managers can submit evidence.")
    if not payload.title.strip():
        raise HTTPException(status_code=400, detail="Evidence title is required.")

    if payload.file_id:
        f_snap = db.collection("files").document(payload.file_id).get()
        if not f_snap.exists:
            raise HTTPException(status_code=400, detail="Referenced uploaded file does not exist.")

    if payload.milestone_id:
        _get_milestone_or_404(db, goal_id, payload.milestone_id)

    ev_id = f"gev_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow().isoformat()
    doc = {
        "id": ev_id,
        "goal_id": goal_id,
        "milestone_id": payload.milestone_id,
        "submitted_by": current_user.id,
        "submitted_by_name": current_user.name,
        "evidence_type": (payload.evidence_type or "DOCUMENT").upper(),
        "title": payload.title.strip(),
        "description": (payload.description or "").strip(),
        "file_id": payload.file_id,
        "file_url": payload.file_url,
        "filename": payload.filename,
        "status": "PENDING",
        "reviewed_by": None,
        "reviewed_by_name": None,
        "review_comments": None,
        "created_at": now,
        "reviewed_at": None,
    }
    db.collection("goal_evidence").document(ev_id).set(doc)
    db.collection("department_goals").document(goal_id).update({"updated_at": now})

    if payload.milestone_id and payload.submit_for_verification:
        db.collection("goal_milestones").document(payload.milestone_id).update({
            "verification_status": "PENDING_VERIFICATION",
            "completion_evidence": payload.file_url or payload.title,
            "updated_at": now,
        })

    log_goal_activity(db, goal_id, current_user, "EVIDENCE_SUBMITTED", f"Submitted evidence '{doc['title']}'.", related_entity_id=ev_id)

    reviewers = get_department_reviewers(db, goal.get("department_id"))
    notify_users(
        db,
        reviewers,
        title=f"Completion Evidence Submitted: {goal.get('title')}",
        message=f"{current_user.name} uploaded '{doc['title']}' for verification.",
        priority="High",
        icon="📎",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return doc


@router.post("/{goal_id}/evidence/{evidence_id}/review", response_model=GoalEvidenceResponse)
def review_goal_evidence(
    goal_id: str,
    evidence_id: str,
    review: GoalEvidenceReviewRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    goal = _get_goal_or_404(db, goal_id)
    if not can_manage_goal(current_user, goal):
        raise HTTPException(status_code=403, detail="Not authorized to verify evidence for this goal.")

    ev_ref = db.collection("goal_evidence").document(evidence_id)
    ev_snap = ev_ref.get()
    if not ev_snap.exists or ev_snap.to_dict().get("goal_id") != goal_id:
        raise HTTPException(status_code=404, detail="Evidence record not found")
    ev_data = ev_snap.to_dict()

    if ev_data.get("submitted_by") == current_user.id and not is_admin(current_user):
        raise HTTPException(status_code=403, detail="You cannot verify evidence that you submitted yourself.")

    decision = (review.decision or "").strip().upper()
    if decision not in ("APPROVE", "REJECT", "REQUEST_DOCUMENTS"):
        raise HTTPException(status_code=400, detail="Decision must be APPROVE, REJECT, or REQUEST_DOCUMENTS.")
    if decision in ("REJECT", "REQUEST_DOCUMENTS") and not (review.comments or "").strip():
        raise HTTPException(status_code=400, detail="Comments are required when rejecting or requesting additional documents.")

    now = datetime.utcnow().isoformat()
    status_map = {
        "APPROVE": "APPROVED",
        "REJECT": "REJECTED",
        "REQUEST_DOCUMENTS": "DOCUMENTS_REQUESTED",
    }
    ev_ref.update({
        "status": status_map[decision],
        "reviewed_by": current_user.id,
        "reviewed_by_name": current_user.name,
        "review_comments": review.comments,
        "reviewed_at": now,
    })

    if ev_data.get("milestone_id"):
        m_patch = {"updated_at": now, "verification_comments": review.comments}
        if decision == "APPROVE":
            m_patch.update({
                "status": "COMPLETED",
                "verification_status": "APPROVED",
                "completed_at": now,
                "progress": 100.0,
            })
        elif decision == "REJECT":
            m_patch["verification_status"] = "REJECTED"
        else:
            m_patch["verification_status"] = "REVISION_REQUESTED"
        db.collection("goal_milestones").document(ev_data["milestone_id"]).update(m_patch)

    db.collection("department_goals").document(goal_id).update({"updated_at": now})
    log_goal_activity(
        db,
        goal_id,
        current_user,
        f"EVIDENCE_{status_map[decision]}",
        f"Evidence '{ev_data.get('title')}' marked {status_map[decision]} by {current_user.name}.",
        related_entity_id=evidence_id,
    )
    notify_users(
        db,
        [ev_data.get("submitted_by"), goal.get("lead_faculty_id")],
        title=f"Evidence {status_map[decision].replace('_', ' ').title()}: {ev_data.get('title')}",
        message=f"{current_user.name} marked evidence '{ev_data.get('title')}' as {status_map[decision]}. {review.comments or ''}".strip(),
        priority="High" if decision != "APPROVE" else "Medium",
        icon="✅" if decision == "APPROVE" else "⚠️",
        exclude_user_id=current_user.id,
        entity_id=goal_id,
        entity_type="goal",
    )
    return ev_ref.get().to_dict()

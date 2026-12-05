"""Business logic, progress/health calculation, templates, and logging for Goals."""
import uuid
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from google.cloud.firestore import Client
from google.cloud.firestore_v1.base_query import FieldFilter

from app.api.v1.notifications import trigger_notification
from app.models.models import RoleEnum, User
from app.utils.logging import logger


GOAL_TEMPLATES: List[Dict[str, Any]] = [
    {
        "id": "odd_even_academic",
        "name": "Odd/Even Semester Academic Goals",
        "category": "Academic Performance",
        "priority": "High",
        "target_metric": "Syllabus & Academic Outcome Completion",
        "target_value": 90.0,
        "target_unit": "%",
        "measurement_method": "Course file audits, CO attainment reports, and CAE performance tracking",
        "expected_outcome": "Achieve at least 90% timely syllabus completion and improved CO attainment across all courses.",
        "description": "Ensure timely course planning, syllabus coverage, continuous assessment transparency, and remedial support throughout the semester.",
        "milestones": [
            {"title": "Teaching Plan & Course Files Finalized", "description": "Collect and review all faculty lesson plans and audit course rubrics.", "order": 1, "weight": 1.0, "offset_days": 14},
            {"title": "Mid-Semester Attendance & Syllabus Audit", "description": "Audit syllabus coverage and issue warning letters if needed.", "order": 2, "weight": 1.0, "offset_days": 45},
            {"title": "Remedial Classes & CO Attainment Review", "description": "Conduct slow-learner remedial sessions and verify CAE CO attainment.", "order": 3, "weight": 1.0, "offset_days": 75},
            {"title": "Final Continuous Assessment & Academic Closure", "description": "Submit verified sessional marks and end-semester academic summary.", "order": 4, "weight": 1.0, "offset_days": 105},
        ],
    },
    {
        "id": "faculty_dev_research",
        "name": "Faculty Development and Research Goals",
        "category": "Research and Publications",
        "priority": "High",
        "target_metric": "Research Papers & FDP Certifications",
        "target_value": 3.0,
        "target_unit": "papers",
        "measurement_method": "Published/accepted Scopus/IEEE papers and verified FDP certificates",
        "expected_outcome": "Publish 3 quality research papers and complete departmental FDP targets.",
        "description": "Strengthen departmental research output, journal/conference publications, and faculty upskilling.",
        "milestones": [
            {"title": "Research Topics & Faculty Clusters Assigned", "description": "Finalize research focus areas and co-author pairs.", "order": 1, "weight": 1.0, "offset_days": 15},
            {"title": "Manuscript Drafts & Internal Peer Review", "description": "Complete drafts and perform departmental technical review.", "order": 2, "weight": 1.0, "offset_days": 45},
            {"title": "Journal / Conference Submissions & FDP Attendance", "description": "Submit papers to indexed venues and upload FDP participation proof.", "order": 3, "weight": 1.0, "offset_days": 80},
            {"title": "Acceptance Proofs & Department Research Dossier", "description": "Compile acceptance letters, DOIs, and certificates for verification.", "order": 4, "weight": 1.0, "offset_days": 110},
        ],
    },
    {
        "id": "student_placement_readiness",
        "name": "Student Activities and Placement Readiness Goals",
        "category": "Placement and Career Development",
        "priority": "Medium",
        "target_metric": "Students Trained & Hackathon Participation",
        "target_value": 50.0,
        "target_unit": "students",
        "measurement_method": "Attendance sheets, mock interview scores, and competition participation certificates",
        "expected_outcome": "Prepare 50+ students for campus placements and external technical hackathons.",
        "description": "Boost student employability through aptitude bootcamps, coding contests, mock interviews, and hackathon mentoring.",
        "milestones": [
            {"title": "Baseline Skill Assessment & Cohort Formation", "description": "Assess technical/aptitude readiness and group students by level.", "order": 1, "weight": 1.0, "offset_days": 14},
            {"title": "Technical & Aptitude Training Bootcamp", "description": "Conduct structured DSA, aptitude, and communication workshops.", "order": 2, "weight": 1.0, "offset_days": 45},
            {"title": "Mock Interviews & Hackathon Participation", "description": "Run industry mock interviews and mentor teams for national hackathons.", "order": 3, "weight": 1.0, "offset_days": 80},
            {"title": "Placement Readiness Report & Evidence Submission", "description": "Submit final assessment outcomes and participant certificates.", "order": 4, "weight": 1.0, "offset_days": 105},
        ],
    },
    {
        "id": "department_workshops_events",
        "name": "Department Workshops and Events",
        "category": "Events and Workshops",
        "priority": "Medium",
        "target_metric": "Technical Workshops Conducted",
        "target_value": 4.0,
        "target_unit": "workshops",
        "measurement_method": "Approved event reports, attendance logs, and feedback summaries",
        "expected_outcome": "Successfully conduct 4 hands-on technical workshops with industry/academic experts.",
        "description": "Plan, schedule, execute, and document hands-on technical workshops and expert sessions for students.",
        "milestones": [
            {"title": "Proposal and Speaker Finalized", "description": "Confirm workshop topics, resource persons, and budget approval.", "order": 1, "weight": 1.0, "offset_days": 15},
            {"title": "Registration and Venue Booked", "description": "Open student registrations, reserve lab/seminar hall, and publish schedule.", "order": 2, "weight": 1.0, "offset_days": 35},
            {"title": "Workshops Conducted", "description": "Deliver hands-on sessions and collect participant attendance & feedback.", "order": 3, "weight": 1.0, "offset_days": 75},
            {"title": "Report and Documentation Submitted", "description": "Upload event report, photos, feedback analysis, and certificates.", "order": 4, "weight": 1.0, "offset_days": 95},
        ],
    },
]


def get_role_str(user: User) -> str:
    return (user.role.value if hasattr(user.role, "value") else str(user.role)).upper()


def is_admin(user: User) -> bool:
    return get_role_str(user) in ("ADMIN", "PRINCIPAL")


def is_hod(user: User) -> bool:
    return get_role_str(user) == "HOD"


def is_manager(user: User) -> bool:
    return is_admin(user) or is_hod(user)


def is_goal_lead(user: User, goal_data: dict) -> bool:
    return user.id in (goal_data.get("owner_id"), goal_data.get("lead_faculty_id"))


def is_assigned_to_goal(user: User, goal_data: dict) -> bool:
    if is_goal_lead(user, goal_data):
        return True
    return user.id in (goal_data.get("supporting_faculty_ids") or [])


def can_view_goal(user: User, goal_data: dict) -> bool:
    if is_admin(user):
        return True
    goal_dept = goal_data.get("department_id")
    if user.department_id and goal_dept and goal_dept != user.department_id:
        return is_assigned_to_goal(user, goal_data)
    if is_hod(user):
        return goal_dept == user.department_id
    return goal_dept == user.department_id or is_assigned_to_goal(user, goal_data)


def can_manage_goal(user: User, goal_data: dict) -> bool:
    if is_admin(user):
        return True
    if is_hod(user):
        return goal_data.get("department_id") == user.department_id
    return False


def resolve_user_name(db: Client, user_id: Optional[str]) -> Optional[str]:
    if not user_id:
        return None
    try:
        snap = db.collection("users").document(user_id).get()
        if snap.exists:
            return snap.to_dict().get("name")
    except Exception:
        pass
    return None


def resolve_user_names(db: Client, user_ids: List[str]) -> Tuple[List[str], List[str]]:
    clean_ids = []
    seen = set()
    for uid in user_ids or []:
        if uid and uid not in seen:
            seen.add(uid)
            clean_ids.append(uid)
    names = []
    for uid in clean_ids:
        names.append(resolve_user_name(db, uid) or uid)
    return clean_ids, names


def get_department_reviewers(db: Client, department_id: Optional[str]) -> List[str]:
    """Find HoDs in the department plus active Admins to notify on proposals/evidence."""
    reviewer_ids: List[str] = []
    seen = set()
    try:
        users_docs = list(db.collection("users").stream())
        for d in users_docs:
            ud = d.to_dict()
            if (ud.get("status") or "").upper() in ("DELETED", "INACTIVE"):
                continue
            uid = ud.get("id", d.id)
            role = (ud.get("role") or "").upper()
            if role in ("ADMIN", "PRINCIPAL"):
                if uid not in seen:
                    seen.add(uid)
                    reviewer_ids.append(uid)
            elif role == "HOD" and (not department_id or ud.get("department_id") == department_id):
                if uid not in seen:
                    seen.add(uid)
                    reviewer_ids.append(uid)
    except Exception as e:
        logger.warning(f"Failed to resolve department reviewers: {e}")
    return reviewer_ids


def log_goal_activity(
    db: Client,
    goal_id: str,
    user: User,
    action_type: str,
    description: str,
    related_entity_id: Optional[str] = None,
) -> Dict[str, Any]:
    entry = {
        "id": f"gact_{uuid.uuid4().hex[:12]}",
        "goal_id": goal_id,
        "user_id": user.id,
        "user_name": user.name,
        "user_role": get_role_str(user),
        "action_type": action_type,
        "description": description,
        "timestamp": datetime.utcnow().isoformat(),
        "related_entity_id": related_entity_id,
    }
    try:
        db.collection("goal_activity_logs").document(entry["id"]).set(entry)
    except Exception as e:
        logger.warning(f"Failed to write goal activity log: {e}")
    return entry


def notify_users(
    db: Client,
    user_ids: List[str],
    title: str,
    message: str,
    notif_type: str = "Goal",
    priority: str = "Medium",
    icon: str = "🎯",
    exclude_user_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    entity_type: Optional[str] = "goal",
    target_route: str = "/goals",
):
    seen = set()
    for uid in user_ids:
        if not uid or uid in seen or uid == exclude_user_id:
            continue
        seen.add(uid)
        trigger_notification(
            db=db,
            user_id=uid,
            notif_type=notif_type,
            title=title,
            message=message,
            target_route=target_route,
            priority=priority,
            icon=icon,
            entity_id=entity_id,
            entity_type=entity_type,
        )


def _parse_iso_date(date_str: Optional[str]) -> Optional[datetime]:
    if not date_str:
        return None
    try:
        return datetime.strptime(date_str[:10], "%Y-%m-%d")
    except Exception:
        return None


def enrich_goal(db: Client, goal_data: dict, include_details: bool = False) -> dict:
    """
    Compute live weighted progress, milestone overdue flags, linked tasks/events,
    and multi-signal goal health status without mutating completed verification status.
    """
    goal_id = goal_data["id"]
    now = datetime.utcnow()
    today_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
    today_str = today_dt.strftime("%Y-%m-%d")

    # 1. Fetch tasks linked to this goal (via goal_id or milestone linked_task_ids)
    tasks_by_id: Dict[str, dict] = {}
    for t_doc in db.collection("tasks").where(filter=FieldFilter("goal_id", "==", goal_id)).stream():
        td = t_doc.to_dict()
        tid = td.get("id", t_doc.id)
        td["id"] = tid
        tasks_by_id[tid] = td

    # 2. Fetch milestones for this goal
    m_docs = list(db.collection("goal_milestones").where(filter=FieldFilter("goal_id", "==", goal_id)).stream())
    milestones: List[dict] = []
    extra_task_ids: set[str] = set()
    all_event_ids: List[str] = []
    seen_event_ids: set[str] = set()

    for m_doc in m_docs:
        md = m_doc.to_dict()
        md["id"] = md.get("id", m_doc.id)
        for tid in (md.get("linked_task_ids") or []):
            if tid and tid not in tasks_by_id:
                extra_task_ids.add(tid)
        for eid in (md.get("linked_event_ids") or []):
            if eid and eid not in seen_event_ids:
                seen_event_ids.add(eid)
                all_event_ids.append(eid)
        milestones.append(md)

    for tid in extra_task_ids:
        t_snap = db.collection("tasks").document(tid).get()
        if t_snap.exists:
            td = t_snap.to_dict()
            td["id"] = td.get("id", t_snap.id)
            tasks_by_id[tid] = td

    milestones.sort(key=lambda x: (x.get("order", 0), x.get("due_date") or ""))

    # 3. Fetch linked calendar events
    linked_events: List[dict] = []
    for eid in all_event_ids:
        e_snap = db.collection("events").document(eid).get()
        if e_snap.exists:
            ed = e_snap.to_dict()
            ed["id"] = ed.get("id", e_snap.id)
            linked_events.append({
                "id": ed["id"],
                "title": ed.get("title", ""),
                "start_date": ed.get("start_date") or ed.get("date", ""),
                "end_date": ed.get("end_date") or ed.get("start_date") or "",
                "status": ed.get("status", "UPCOMING"),
                "category": ed.get("category", "Academic"),
                "location": ed.get("location", ""),
            })

    # 4. Evaluate each milestone's status, overdue state, and task sub-progress
    overdue_milestones = 0
    approaching_milestones = 0
    total_weight = 0.0
    completed_weight = 0.0

    for md in milestones:
        m_status = (md.get("status") or "NOT_STARTED").upper()
        if m_status == "PENDING":
            m_status = "NOT_STARTED"
        weight = float(md.get("weight") or 1.0)
        if weight <= 0:
            weight = 1.0
        md["weight"] = weight

        # Linked task sub-progress on this milestone
        m_tids = set(md.get("linked_task_ids") or [])
        for tid, td in tasks_by_id.items():
            if td.get("milestone_id") == md["id"]:
                m_tids.add(tid)
        md["linked_task_ids"] = list(m_tids)

        if m_tids:
            done_m_tasks = sum(
                1 for tid in m_tids
                if tasks_by_id.get(tid, {}).get("status") in ("Completed", "COMPLETED", "Awaiting Approval")
            )
            m_task_pct = round((done_m_tasks / len(m_tids)) * 100.0, 1)
            if md.get("task_completion_contributes") and m_status != "COMPLETED":
                md["progress"] = m_task_pct
                if m_task_pct > 0 and m_status == "NOT_STARTED":
                    m_status = "IN_PROGRESS"
        elif m_status == "COMPLETED":
            md["progress"] = 100.0

        due_dt = _parse_iso_date(md.get("due_date"))
        if m_status != "COMPLETED" and due_dt is not None:
            days_until = (due_dt - today_dt).days
            if days_until < 0:
                m_status = "OVERDUE"
                overdue_milestones += 1
            elif days_until <= 5:
                approaching_milestones += 1

        md["status"] = m_status
        total_weight += weight
        if m_status == "COMPLETED":
            md["progress"] = 100.0
            completed_weight += weight

    # 5. Summarize linked tasks
    linked_tasks: List[dict] = []
    completed_tasks = 0
    overdue_tasks = 0
    for td in tasks_by_id.values():
        t_status = td.get("status", "Pending")
        is_done = t_status in ("Completed", "COMPLETED", "Awaiting Approval")
        if is_done:
            completed_tasks += 1
        d_dt = _parse_iso_date(td.get("deadline"))
        if not is_done and d_dt is not None and d_dt < today_dt:
            overdue_tasks += 1
        linked_tasks.append({
            "id": td["id"],
            "title": td.get("title", ""),
            "status": t_status,
            "assigned": td.get("assigned", ""),
            "assigned_id": td.get("assigned_id"),
            "deadline": td.get("deadline", ""),
            "priority": td.get("priority", "Medium"),
            "milestone_id": td.get("milestone_id"),
        })

    # 6. Calculate Goal Progress strictly from weighted milestones (or measurable target metric if no milestones)
    if total_weight > 0:
        pct = round((completed_weight / total_weight) * 100.0, 1)
    elif (goal_data.get("target_value") or 0) > 0:
        achieved = float(goal_data.get("achieved_value") or 0.0)
        target_v = float(goal_data["target_value"])
        pct = round(min(100.0, max(0.0, (achieved / target_v) * 100.0)), 1)
    else:
        pct = 0.0

    # 7. Calculate Goal Status (NEVER auto-set COMPLETED without verified approval!)
    stored_status = (goal_data.get("status") or "NOT_STARTED").upper()
    if stored_status in ("COMPLETED", "ON_HOLD", "ARCHIVED", "PENDING_COMPLETION"):
        effective_status = stored_status
    elif pct > 0 or any(m.get("status") in ("IN_PROGRESS", "OVERDUE", "BLOCKED") for m in milestones) or linked_tasks:
        effective_status = "IN_PROGRESS"
    else:
        effective_status = "NOT_STARTED"

    # 8. Calculate Health Status & Warnings using deadlines, workload, staleness, and progress
    warnings: List[str] = []
    target_dt = _parse_iso_date(goal_data.get("target_date"))
    start_dt = _parse_iso_date(goal_data.get("start_date"))

    if overdue_milestones > 0:
        warnings.append(f"{overdue_milestones} milestone(s) overdue.")
    if approaching_milestones > 0:
        warnings.append(f"{approaching_milestones} milestone(s) due within 5 days.")
    if overdue_tasks > 0:
        warnings.append(f"{overdue_tasks} linked task(s) past deadline.")

    stale = False
    upd_dt = _parse_iso_date(goal_data.get("updated_at"))
    if upd_dt is not None and effective_status not in ("COMPLETED", "ARCHIVED", "NOT_STARTED") and (today_dt - upd_dt).days > 14:
        stale = True
        warnings.append("No progress update recorded in the last 14 days.")

    blocked_milestones = sum(1 for m in milestones if m.get("status") == "BLOCKED")
    if blocked_milestones > 0:
        warnings.append(f"{blocked_milestones} milestone(s) currently blocked.")

    if effective_status == "COMPLETED" or effective_status == "ARCHIVED":
        health = "COMPLETED"
    elif effective_status == "ON_HOLD":
        health = "ON_HOLD"
    elif target_dt is not None and target_dt < today_dt and pct < 100.0:
        health = "BEHIND_SCHEDULE"
        warnings.append("Target completion date has passed.")
    elif overdue_milestones > 0 or overdue_tasks >= 2 or blocked_milestones > 0:
        health = "BEHIND_SCHEDULE" if (overdue_milestones >= 2 or (target_dt and (target_dt - today_dt).days <= 7 and pct < 75.0)) else "AT_RISK"
    elif approaching_milestones > 0 or overdue_tasks > 0 or stale:
        health = "AT_RISK"
    elif start_dt and target_dt and target_dt > start_dt and today_dt > start_dt:
        elapsed_ratio = min(1.0, (today_dt - start_dt).days / max(1, (target_dt - start_dt).days))
        if elapsed_ratio > 0.7 and pct < 40.0:
            health = "AT_RISK"
            warnings.append("Schedule elapsed (>70%) with progress below 40%; likely to miss target date.")
        elif pct > 0 or effective_status == "IN_PROGRESS":
            health = "ON_TRACK"
        else:
            health = "NOT_STARTED"
    elif effective_status == "IN_PROGRESS":
        health = "ON_TRACK"
    else:
        health = "NOT_STARTED"

    # Trigger deduplicated deadline notifications for approaching/overdue milestones (never throws)
    if milestones and effective_status not in ("COMPLETED", "ARCHIVED", "ON_HOLD"):
        _emit_milestone_deadline_notifications(db, goal_data, milestones, today_dt)

    # Resolve names cleanly
    lead_id = goal_data.get("lead_faculty_id") or goal_data.get("owner_id")
    if not goal_data.get("lead_faculty_name") and lead_id:
        goal_data["lead_faculty_name"] = resolve_user_name(db, lead_id) or goal_data.get("owner_name")
    if not goal_data.get("owner_name") and goal_data.get("owner_id"):
        goal_data["owner_name"] = resolve_user_name(db, goal_data.get("owner_id"))
    supp_ids = goal_data.get("supporting_faculty_ids") or []
    if supp_ids and not goal_data.get("supporting_faculty_names"):
        _, supp_names = resolve_user_names(db, supp_ids)
        goal_data["supporting_faculty_names"] = supp_names

    goal_data["status"] = effective_status
    goal_data["health_status"] = health
    goal_data["health_warnings"] = warnings
    goal_data["progress"] = float(pct)
    goal_data["progress_pct"] = f"{int(round(pct))}%"
    goal_data["milestone_ids"] = [m["id"] for m in milestones]
    goal_data["milestones"] = milestones
    goal_data["linked_tasks"] = linked_tasks
    goal_data["linked_tasks_count"] = len(linked_tasks)
    goal_data["completed_tasks_count"] = completed_tasks
    goal_data["linked_events"] = linked_events
    goal_data["linked_events_count"] = len(linked_events)

    if include_details:
        checkins = [c.to_dict() for c in db.collection("goal_checkins").where(filter=FieldFilter("goal_id", "==", goal_id)).stream()]
        checkins.sort(key=lambda c: c.get("created_at") or "", reverse=True)
        evidence = [ev.to_dict() for ev in db.collection("goal_evidence").where(filter=FieldFilter("goal_id", "==", goal_id)).stream()]
        evidence.sort(key=lambda ev: ev.get("created_at") or "", reverse=True)
        logs = [lg.to_dict() for lg in db.collection("goal_activity_logs").where(filter=FieldFilter("goal_id", "==", goal_id)).stream()]
        logs.sort(key=lambda lg: lg.get("timestamp") or "", reverse=True)
        goal_data["checkins"] = checkins
        goal_data["evidence"] = evidence
        goal_data["activity_history"] = logs
    else:
        goal_data.setdefault("checkins", [])
        goal_data.setdefault("evidence", [])
        goal_data.setdefault("activity_history", [])

    # Normalize defaults for legacy docs
    goal_data.setdefault("academic_year", "2026-2027")
    goal_data.setdefault("semester", "Odd")
    goal_data.setdefault("supporting_faculty_ids", [])
    goal_data.setdefault("supporting_faculty_names", [])
    goal_data.setdefault("completion_requested", False)
    goal_data.setdefault("is_archived", effective_status == "ARCHIVED")
    return goal_data


def _emit_milestone_deadline_notifications(db: Client, goal_data: dict, milestones: List[dict], today_dt: datetime):
    goal_title = goal_data.get("title", "Department Goal")
    managers = get_department_reviewers(db, goal_data.get("department_id"))
    for md in milestones:
        m_status = md.get("status")
        if m_status == "COMPLETED":
            continue
        due_dt = _parse_iso_date(md.get("due_date"))
        if not due_dt:
            continue
        days_left = (due_dt - today_dt).days
        assignee = md.get("assigned_faculty_id") or goal_data.get("lead_faculty_id") or goal_data.get("owner_id")
        if days_left < 0:
            recipients = ([assignee] if assignee else []) + managers
            notify_users(
                db,
                recipients,
                title=f"Overdue Milestone: {md.get('title')}",
                message=f"Milestone '{md.get('title')}' for goal '{goal_title}' was due on {md.get('due_date')}.",
                priority="High",
                icon="⚠️",
                entity_id=goal_data.get("id"),
                entity_type="goal",
            )
        elif 0 <= days_left <= 3:
            recipients = ([assignee] if assignee else []) + ([goal_data.get("lead_faculty_id")] if goal_data.get("lead_faculty_id") else [])
            notify_users(
                db,
                recipients,
                title=f"Upcoming Milestone Deadline: {md.get('title')}",
                message=f"Milestone '{md.get('title')}' for goal '{goal_title}' is due on {md.get('due_date')}.",
                priority="Medium",
                icon="⏰",
                entity_id=goal_data.get("id"),
                entity_type="goal",
            )

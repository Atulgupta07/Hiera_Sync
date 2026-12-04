import json
import urllib.request
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from google.cloud.firestore import Client

from app.api.v1.tasks import calculate_task_risk
from app.config.settings import settings
from app.models.models import RoleEnum, User
from app.services.goals_service import can_view_goal, enrich_goal, get_role_str, is_admin, is_manager
from app.utils.logging import logger


GEMINI_MODELS = (
    "gemini-3.5-flash-lite",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
    "gemini-3.8-flash",
    "gemini-2.5-flash",
)


def is_gemini_configured() -> bool:
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        return False
    lowered = api_key.lower()
    return "your_key_here" not in lowered and "your_gemini_api_key" not in lowered


def parse_date_safe(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        clean = str(value).strip()
        if "T" in clean or "Z" in clean:
            return datetime.strptime(clean.replace("Z", "").split("T")[0], "%Y-%m-%d").date()
        for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y", "%d-%m-%Y"):
            try:
                return datetime.strptime(clean, fmt).date()
            except ValueError:
                continue
    except Exception:
        return None
    return None


def get_days_overdue(item: Dict[str, Any], date_key: str = "deadline") -> int:
    parsed = parse_date_safe(item.get(date_key))
    if not parsed:
        return 0
    diff = (datetime.utcnow().date() - parsed).days
    return diff if diff > 0 else 0


def get_days_remaining(item: Dict[str, Any], date_key: str = "deadline") -> Optional[int]:
    parsed = parse_date_safe(item.get(date_key))
    if not parsed:
        return None
    return (parsed - datetime.utcnow().date()).days


def _in_user_department(doc: Dict[str, Any], current_user: User) -> bool:
    if is_admin(current_user):
        return True
    doc_dept = doc.get("department_id")
    if doc_dept and current_user.department_id and doc_dept != current_user.department_id:
        return False
    return True


def _is_task_assigned_to_user(task: Dict[str, Any], current_user: User) -> bool:
    uid = current_user.id
    if task.get("assigned_id") == uid:
        return True
    if uid and uid in (task.get("assignee_ids") or []):
        return True
    uname = (current_user.name or "").strip().lower()
    assigned_str = (task.get("assigned") or "").strip().lower()
    if uname and assigned_str and (uname == assigned_str or uname in assigned_str):
        return True
    return False


def _resolve_department_name(db: Client, department_id: Optional[str]) -> str:
    if not department_id:
        return "Institution-Wide"
    try:
        snap = db.collection("departments").document(department_id).get()
        if snap.exists:
            data = snap.to_dict() or {}
            if data.get("name"):
                return data["name"]
    except Exception:
        pass
    return department_id


def _safe_stream(db: Client, collection_name: str) -> List[Dict[str, Any]]:
    try:
        rows = []
        for doc in db.collection(collection_name).stream():
            d = doc.to_dict() or {}
            d["id"] = d.get("id", doc.id)
            rows.append(d)
        return rows
    except Exception as e:
        logger.warning(f"AI context failed streaming '{collection_name}': {e}")
        return []


def build_ai_context(db: Client, current_user: User) -> Dict[str, Any]:
    """
    Build live, role- and department-scoped workspace context across Tasks, Goals,
    Milestones, Proposals, Approvals, Events, Notifications, and Faculty Workload.
    """
    today = datetime.utcnow().date()
    tomorrow = today + timedelta(days=1)
    yesterday = today - timedelta(days=1)
    start_of_week = today - timedelta(days=today.weekday())
    end_of_week = start_of_week + timedelta(days=6)

    role_str = get_role_str(current_user)
    dept_name = _resolve_department_name(db, current_user.department_id)

    # 1. Tasks (scoped)
    raw_tasks = [t for t in _safe_stream(db, "tasks") if _in_user_department(t, current_user)]
    workload_counts: Dict[str, int] = {}
    for t in raw_tasks:
        st = (t.get("status") or "").strip().upper()
        if st not in ("COMPLETED", "AWAITING APPROVAL"):
            key = t.get("assigned_id") or t.get("assigned")
            if key:
                workload_counts[key] = workload_counts.get(key, 0) + 1

    all_tasks: List[Dict[str, Any]] = []
    my_tasks: List[Dict[str, Any]] = []
    overdue_tasks: List[Dict[str, Any]] = []
    high_risk_tasks: List[Dict[str, Any]] = []

    for raw in raw_tasks:
        key = raw.get("assigned_id") or raw.get("assigned")
        t = calculate_task_risk(dict(raw), workload_counts.get(key, 0))
        d_date = parse_date_safe(t.get("deadline"))
        t["is_today"] = d_date == today if d_date else False
        t["is_tomorrow"] = d_date == tomorrow if d_date else False
        t["is_yesterday"] = d_date == yesterday if d_date else False
        t["is_this_week"] = (start_of_week <= d_date <= end_of_week) if d_date else False

        raw_st = (t.get("status") or "").strip().upper()
        if raw_st in ("COMPLETED", "APPROVED", "DONE"):
            t["status_normalized"] = "COMPLETED"
        elif raw_st in ("IN_PROGRESS", "IN PROGRESS", "DOING"):
            t["status_normalized"] = "IN_PROGRESS"
        else:
            t["status_normalized"] = "PENDING"

        days_over = get_days_overdue(t)
        t["days_overdue"] = days_over
        if t["status_normalized"] != "COMPLETED":
            if days_over > 0:
                overdue_tasks.append(t)
            if (t.get("risk_score") or 0) >= 65:
                high_risk_tasks.append(t)

        all_tasks.append(t)
        if _is_task_assigned_to_user(t, current_user):
            my_tasks.append(t)

    # Keep my_tasks honest — only fallback to dept view inside summary analytics if user is a manager asking dept questions
    my_open_tasks = [t for t in my_tasks if t.get("status_normalized") != "COMPLETED"]

    # 2. Approvals (scoped)
    raw_approvals = [a for a in _safe_stream(db, "approvals") if _in_user_department(a, current_user)]
    pending_approvals = [
        a for a in raw_approvals
        if (a.get("status") or "").strip().upper() in ("PENDING", "AWAITING APPROVAL", "AWAITING_APPROVAL")
    ]

    # 3. Events (department + approved institutional events)
    raw_events = _safe_stream(db, "events")
    scoped_events = [
        e for e in raw_events
        if e.get("is_institutional")
        or e.get("source") == "INSTITUTIONAL_CALENDAR"
        or _in_user_department(e, current_user)
    ]
    scoped_events.sort(key=lambda e: (e.get("start_date") or e.get("date") or "9999-12-31", e.get("start_time") or ""))

    upcoming_events = []
    for e in scoped_events:
        st = (e.get("status") or "").strip().upper()
        if st in ("CANCELLED", "REJECTED"):
            continue
        edate = parse_date_safe(e.get("end_date") or e.get("start_date") or e.get("date"))
        if edate is None or edate >= today:
            upcoming_events.append(e)

    # 4. Department Goals & Milestones (via goals_service)
    raw_goals = _safe_stream(db, "department_goals")
    visible_goals: List[Dict[str, Any]] = []
    for g in raw_goals:
        if g.get("is_archived"):
            continue
        if can_view_goal(current_user, g):
            try:
                visible_goals.append(enrich_goal(db, dict(g), include_details=False))
            except Exception as exc:
                logger.warning(f"Failed enriching goal {g.get('id')}: {exc}")

    active_goals = [g for g in visible_goals if (g.get("status") or "").upper() != "COMPLETED"]
    at_risk_goals = [
        g for g in active_goals
        if (g.get("health_status") or "").upper() in ("AT_RISK", "BEHIND_SCHEDULE")
    ]
    my_goals = [
        g for g in visible_goals
        if current_user.id in (
            [g.get("owner_id"), g.get("lead_faculty_id")] + list(g.get("supporting_faculty_ids") or [])
        )
    ]
    overdue_milestones: List[Dict[str, Any]] = []
    upcoming_milestones: List[Dict[str, Any]] = []
    for g in active_goals:
        for m in g.get("milestones") or []:
            ms = (m.get("status") or "").upper()
            if ms == "COMPLETED":
                continue
            item = {
                "goal_id": g.get("id"),
                "goal_title": g.get("title"),
                "milestone_id": m.get("id"),
                "title": m.get("title"),
                "due_date": m.get("due_date"),
                "status": ms,
                "assigned_faculty_name": m.get("assigned_faculty_name") or g.get("lead_faculty_name"),
            }
            if ms == "OVERDUE":
                overdue_milestones.append(item)
            else:
                rem = get_days_remaining(m, "due_date")
                if rem is not None and 0 <= rem <= 7:
                    item["days_remaining"] = rem
                    upcoming_milestones.append(item)

    completion_pending_goals = [
        g for g in active_goals if g.get("completion_requested") or (g.get("status") or "").upper() == "PENDING_COMPLETION"
    ]

    # 5. Goal Proposals
    raw_proposals = _safe_stream(db, "goal_proposals")
    visible_proposals = []
    for p in raw_proposals:
        if is_admin(current_user):
            visible_proposals.append(p)
        elif role_str == "HOD":
            if p.get("department_id") == current_user.department_id:
                visible_proposals.append(p)
        elif p.get("proposer_id") == current_user.id:
            visible_proposals.append(p)

    pending_proposals = [
        p for p in visible_proposals
        if (p.get("status") or "").upper() in ("PENDING_REVIEW", "UNDER_REVIEW", "REVISION_REQUESTED")
    ]

    # 6. Unread Notifications for user
    raw_notifs = _safe_stream(db, "notifications")
    unread_notifications = [
        n for n in raw_notifs
        if (not n.get("is_read")) and (n.get("user_id") in (current_user.id, None, "all"))
    ]
    unread_notifications.sort(key=lambda n: n.get("created_at") or "", reverse=True)

    # 7. Faculty Workload summary (managers only)
    faculty_workload: List[Dict[str, Any]] = []
    if is_manager(current_user):
        users = _safe_stream(db, "users")
        for u in users:
            u_role = str(u.get("role") or "").upper()
            if u_role not in ("FACULTY", "TEACHER", "HOD") or (u.get("status") or "").upper() == "DELETED":
                continue
            if not is_admin(current_user) and u.get("department_id") != current_user.department_id:
                continue
            uid = u.get("id")
            uname = u.get("name") or uid
            u_open = [
                t for t in all_tasks
                if t.get("status_normalized") != "COMPLETED"
                and (t.get("assigned_id") == uid or uname.lower() in (t.get("assigned") or "").lower())
            ]
            u_overdue = [t for t in u_open if (t.get("days_overdue") or 0) > 0]
            u_lead_goals = [g for g in active_goals if g.get("lead_faculty_id") == uid]
            faculty_workload.append({
                "faculty_id": uid,
                "name": uname,
                "role": u_role,
                "open_tasks": len(u_open),
                "overdue_tasks": len(u_overdue),
                "lead_goals": len(u_lead_goals),
            })
        faculty_workload.sort(key=lambda x: (x["open_tasks"], x["overdue_tasks"], x["lead_goals"]), reverse=True)

    return {
        "_db": db,
        "role": role_str,
        "department_name": dept_name,
        "server_today": today,
        "tomorrow": tomorrow,
        "yesterday": yesterday,
        "start_of_week": start_of_week,
        "end_of_week": end_of_week,
        "all_tasks": all_tasks,
        "my_tasks": my_tasks,
        "my_open_tasks": my_open_tasks,
        "overdue_tasks": overdue_tasks,
        "high_risk_tasks": high_risk_tasks,
        "approvals": raw_approvals,
        "pending_approvals": pending_approvals,
        "events": scoped_events,
        "upcoming_events": upcoming_events,
        "goals": visible_goals,
        "active_goals": active_goals,
        "at_risk_goals": at_risk_goals,
        "my_goals": my_goals,
        "overdue_milestones": overdue_milestones,
        "upcoming_milestones": upcoming_milestones,
        "completion_pending_goals": completion_pending_goals,
        "proposals": visible_proposals,
        "pending_proposals": pending_proposals,
        "unread_notifications": unread_notifications,
        "faculty_workload": faculty_workload,
    }


def _compact_task(t: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": t.get("title"),
        "assigned": t.get("assigned"),
        "deadline": t.get("deadline"),
        "priority": t.get("priority"),
        "status": t.get("status"),
        "progress": t.get("progress"),
        "risk_level": t.get("risk_level"),
        "risk_score": t.get("risk_score"),
        "is_today": t.get("is_today"),
        "is_tomorrow": t.get("is_tomorrow"),
        "is_this_week": t.get("is_this_week"),
        "days_overdue": t.get("days_overdue"),
    }


def _compact_goal(g: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "title": g.get("title"),
        "category": g.get("category"),
        "academic_year": g.get("academic_year"),
        "semester": g.get("semester"),
        "priority": g.get("priority"),
        "status": g.get("status"),
        "health_status": g.get("health_status"),
        "progress_pct": g.get("progress_pct"),
        "lead_faculty": g.get("lead_faculty_name"),
        "target_date": g.get("target_date"),
        "target_metric": g.get("target_metric"),
        "target_value": g.get("target_value"),
        "target_unit": g.get("target_unit"),
        "health_warnings": g.get("health_warnings") or [],
        "completion_requested": g.get("completion_requested"),
        "milestones": [
            {
                "title": m.get("title"),
                "due_date": m.get("due_date"),
                "status": m.get("status"),
                "weight": m.get("weight"),
            }
            for m in (g.get("milestones") or [])[:6]
        ],
    }


def _get_recent_history(db: Client, user_id: str, limit: int = 6) -> List[Dict[str, str]]:
    try:
        docs = list(db.collection("ai_chats").where("user_id", "==", user_id).stream())
        rows = [d.to_dict() or {} for d in docs]
        rows.sort(key=lambda x: x.get("created_at") or "")
        return [
            {"user": r.get("message", ""), "ai": r.get("response", "")}
            for r in rows[-limit:]
            if r.get("message") and r.get("response")
        ]
    except Exception:
        return []


def call_gemini_with_context(
    db: Client,
    current_user: User,
    query: str,
    context: Dict[str, Any],
) -> Tuple[Optional[str], Optional[str]]:
    """Call Gemini models (`2.5-flash -> 2.0-flash -> 1.5-flash`) with grounded workspace JSON."""
    if not is_gemini_configured():
        return None, None

    api_key = settings.GEMINI_API_KEY.strip()
    today = context["server_today"]
    tomorrow = context["tomorrow"]
    history = _get_recent_history(db, current_user.id, limit=6)

    grounded_snapshot = {
        "user": {
            "name": current_user.name,
            "role": context["role"],
            "department": context["department_name"],
        },
        "dates": {
            "today": today.strftime("%Y-%m-%d"),
            "weekday": today.strftime("%A"),
            "tomorrow": tomorrow.strftime("%Y-%m-%d"),
        },
        "my_tasks": [_compact_task(t) for t in context["my_tasks"][:15]],
        "department_tasks_sample": [_compact_task(t) for t in context["all_tasks"][:20]] if is_manager(current_user) else [],
        "overdue_tasks": [_compact_task(t) for t in context["overdue_tasks"][:10]],
        "goals": [_compact_goal(g) for g in context["goals"][:12]],
        "overdue_milestones": context["overdue_milestones"][:10],
        "upcoming_milestones_7d": context["upcoming_milestones"][:10],
        "pending_proposals": [
            {
                "title": p.get("title"),
                "proposer": p.get("proposer_name"),
                "status": p.get("status"),
                "category": p.get("category"),
                "target_date": p.get("proposed_target_date"),
            }
            for p in context["pending_proposals"][:10]
        ],
        "pending_approvals": [
            {
                "title": a.get("title"),
                "requested": a.get("requested") or a.get("requested_by"),
                "priority": a.get("priority"),
                "status": a.get("status"),
            }
            for a in context["pending_approvals"][:12]
        ],
        "upcoming_events": [
            {
                "title": e.get("title"),
                "start_date": e.get("start_date") or e.get("date"),
                "start_time": e.get("start_time"),
                "category": e.get("category") or e.get("type"),
                "is_institutional": bool(e.get("is_institutional")),
            }
            for e in context["upcoming_events"][:18]
        ],
        "unread_notifications_count": len(context["unread_notifications"]),
        "faculty_workload": context["faculty_workload"][:10] if is_manager(current_user) else [],
    }

    system_instruction = (
        "You are HiéraSync AI, the institutional & academic workflow assistant for CampusPulse / HiéraSync.\n"
        "STRICT RULES:\n"
        "1. Ground EVERY fact (tasks, deadlines, goals, milestones, approvals, faculty names, events) strictly in the JSON snapshot below. Never fabricate names, dates, or records.\n"
        "2. Temporal precision: for 'today', filter strictly to today's date; for 'tomorrow' (including typos like 'twomorow'), filter strictly to tomorrow's date. If none exist, say so clearly.\n"
        "3. Role governance: Faculty CANNOT create official department goals directly or approve proposals — if a faculty user asks to create or draft a goal, guide them to 'Suggest a Goal' (proposal workflow) instead.\n"
        "4. Be concise, well-structured in GitHub Markdown, highlight urgent risks first, and give actionable next steps.\n\n"
        f"LIVE WORKSPACE SNAPSHOT:\n{json.dumps(grounded_snapshot, ensure_ascii=False)}"
    )

    contents: List[Dict[str, Any]] = [{"role": "user", "parts": [{"text": system_instruction}]}]
    for turn in history:
        contents.append({"role": "user", "parts": [{"text": turn["user"]}]})
        contents.append({"role": "model", "parts": [{"text": turn["ai"]}]})
    contents.append({"role": "user", "parts": [{"text": query}]})

    payload = json.dumps({"contents": contents}).encode("utf-8")

    for model_name in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            req = urllib.request.Request(
                url,
                data=payload,
                headers={"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=12) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            text = (
                result.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
            )
            if text and text.strip():
                return text.strip(), model_name
        except Exception as exc:
            logger.warning(f"Gemini call failed on {model_name}: {exc}")
            continue

    return None, None


def execute_local_intelligence_query(
    query: str,
    current_user: User,
    context: Dict[str, Any],
) -> str:
    """Deterministic multi-module assistant when Gemini API key is unconfigured or offline."""
    q = (query or "").strip().lower()
    role_str = context["role"]
    dept_name = context["department_name"]
    manager = is_manager(current_user)

    today = context["server_today"]
    tomorrow = context["tomorrow"]
    yesterday = context["yesterday"]

    my_tasks = context["my_tasks"]
    dept_tasks = context["all_tasks"]
    scope_tasks = dept_tasks if (manager and any(k in q for k in ["department", "all ", "team", "faculty", "overall"])) else my_tasks
    if not scope_tasks and manager and not my_tasks:
        scope_tasks = dept_tasks

    pending_approvals = context["pending_approvals"]
    upcoming_events = context["upcoming_events"]
    goals = context["goals"]
    active_goals = context["active_goals"]
    at_risk_goals = context["at_risk_goals"]
    overdue_milestones = context["overdue_milestones"]
    upcoming_milestones = context["upcoming_milestones"]
    pending_proposals = context["pending_proposals"]
    unread_notifs = context["unread_notifications"]
    workload = context["faculty_workload"]

    # 1. Daily / Executive Briefing
    if any(k in q for k in ["brief", "briefing", "morning", "what needs attention", "daily overview", "focus today"]):
        lines = [
            f"### 🌅 Daily Intelligence Brief — {current_user.name}",
            f"**Department:** {dept_name} • **Role:** `{role_str}` • **Date:** {today.strftime('%Y-%m-%d')}\n",
        ]
        due_today = [t for t in scope_tasks if t.get("is_today") and t.get("status_normalized") != "COMPLETED"]
        lines.append(f"- 📋 **Open Tasks Assigned to You:** **{len(context['my_open_tasks'])}** ({len(due_today)} due today)")
        lines.append(f"- ⚠️ **Overdue Tasks:** **{len(context['overdue_tasks'])}** | **High-Risk Tasks:** **{len(context['high_risk_tasks'])}**")
        lines.append(f"- 🎯 **Active Department Goals:** **{len(active_goals)}** ({len(at_risk_goals)} At Risk / Behind Schedule)")
        lines.append(f"- 🚩 **Milestones Attention:** **{len(overdue_milestones)}** overdue • **{len(upcoming_milestones)}** due in 7 days")
        lines.append(f"- 📑 **Pending Approvals:** **{len(pending_approvals)}** | **Open Proposals:** **{len(pending_proposals)}**")
        lines.append(f"- 🔔 **Unread Notifications:** **{len(unread_notifs)}**\n")

        if overdue_milestones:
            lines.append("#### 🚨 Immediate Goal Milestone Escalations")
            for m in overdue_milestones[:4]:
                lines.append(f"- **{m['title']}** (*{m['goal_title']}*) — Due `{m['due_date']}` • Lead: {m.get('assigned_faculty_name') or 'Unassigned'}")
            lines.append("")
        if context["overdue_tasks"]:
            lines.append("#### ⏰ Overdue Tasks")
            for t in context["overdue_tasks"][:4]:
                lines.append(f"- **{t.get('title')}** — {t.get('days_overdue')}d overdue (Assignee: {t.get('assigned')})")
            lines.append("")
        if upcoming_events:
            e0 = upcoming_events[0]
            lines.append(f"#### 📅 Next Scheduled Event\n- **{e0.get('title')}** on `{e0.get('start_date') or e0.get('date')}`")
        return "\n".join(lines)

    # 2. Temporal task queries (tomorrow / today / yesterday / this week)
    is_tomorrow = any(k in q for k in ["tomorrow", "twomorow", "twomorows", "tomorrows", "to morrow"])
    is_today = any(k in q for k in ["today", "today's", "todays"])
    is_yesterday = any(k in q for k in ["yesterday", "yesterday's"])
    is_week = any(k in q for k in ["this week", "week's"])

    if is_tomorrow and not any(k in q for k in ["event", "calendar", "exam", "holiday"]):
        matches = [t for t in scope_tasks if t.get("is_tomorrow") or parse_date_safe(t.get("deadline")) == tomorrow]
        if not matches:
            return f"You have no tasks scheduled for tomorrow ({tomorrow.strftime('%Y-%m-%d')})."
        out = [f"### 📋 Tasks Due Tomorrow ({tomorrow.strftime('%Y-%m-%d')})\n"]
        for t in matches:
            out.append(f"- **{t.get('title')}** — `{t.get('priority', 'Medium')}` | `{t.get('status', 'Pending')}` | Progress: {t.get('progress', '0%')} (Assignee: {t.get('assigned')})")
        return "\n".join(out)

    if is_today and any(k in q for k in ["task", "work", "todo", "assigned", "deadline"]):
        matches = [t for t in scope_tasks if t.get("is_today") or parse_date_safe(t.get("deadline")) == today]
        if not matches:
            return f"You have no tasks due today ({today.strftime('%Y-%m-%d')})."
        out = [f"### 📋 Tasks Due Today ({today.strftime('%Y-%m-%d')})\n"]
        for t in matches:
            out.append(f"- **{t.get('title')}** — `{t.get('priority', 'Medium')}` | `{t.get('status', 'Pending')}` | Progress: {t.get('progress', '0%')}")
        return "\n".join(out)

    if is_yesterday and any(k in q for k in ["task", "work", "todo"]):
        matches = [t for t in scope_tasks if t.get("is_yesterday") or parse_date_safe(t.get("deadline")) == yesterday]
        if not matches:
            return f"No tasks had a deadline yesterday ({yesterday.strftime('%Y-%m-%d')})."
        out = [f"### 📋 Yesterday's Tasks ({yesterday.strftime('%Y-%m-%d')})\n"]
        for t in matches:
            out.append(f"- **{t.get('title')}** — Status: `{t.get('status')}`")
        return "\n".join(out)

    if is_week and any(k in q for k in ["task", "work", "todo"]):
        matches = [t for t in scope_tasks if t.get("is_this_week")]
        if not matches:
            return "You have no tasks due this week."
        out = ["### 📋 Tasks Due This Week\n"]
        for t in matches[:10]:
            out.append(f"- **{t.get('title')}** — Due `{t.get('deadline')}` | `{t.get('priority', 'Medium')}` | `{t.get('status')}`")
        return "\n".join(out)

    # 3. Draft / Proposal / Action Plan assistant
    if any(k in q for k in ["draft", "checklist", "action plan", "break down", "steps for"]):
        topic = query.strip()
        lines = [
            f"### 📝 Structured Plan & Proposal Draft",
            f"**Topic:** {topic}\n",
        ]
        if not manager:
            lines.append("> ℹ️ *Note: As Faculty, submit this as a proposal using **Goals → Suggest a Goal** for HoD/Admin approval.*\n")
        lines.extend([
            "**Suggested Goal / Task Outline:**",
            "- **Category**: Academic Performance / Events and Workshops / Faculty Development",
            f"- **Proposed Timeline**: `{today.strftime('%Y-%m-%d')}` → `{(today + timedelta(days=60)).strftime('%Y-%m-%d')}`",
            "- **Measurable Target**: Define exact metric (e.g., Workshops Conducted = 2, Attendance >= 80%)",
            "\n**Recommended 4-Stage Milestones:**",
            "1. **Scope, Budget & Coordinator Finalization** *(Weight: 1.0)* — Due Week 2",
            "2. **Scheduling, Calendar Lock & Resource Prep** *(Weight: 1.0)* — Due Week 4",
            "3. **Execution & Faculty Task Tracking** *(Weight: 2.0)* — Due Week 6",
            "4. **Outcome Verification & Evidence Archival** *(Weight: 1.0)* — Due Week 8",
        ])
        return "\n".join(lines)

    # 4. Goals, Milestones & Proposals
    if any(k in q for k in ["goal", "milestone", "proposal", "target", "at risk", "at-risk", "behind", "evidence", "verification"]):
        if "proposal" in q:
            if not pending_proposals and not context["proposals"]:
                return "### 💡 Goal Proposals\n\nThere are currently no goal proposals in your scope. Faculty members can submit ideas anytime via **Goals → Suggest a Goal**."
            target_props = pending_proposals or context["proposals"]
            lines = [f"### 💡 Goal Proposals Summary ({len(target_props)})\n"]
            for p in target_props[:8]:
                lines.append(
                    f"- **{p.get('title')}** — Status: `{p.get('status')}` | By: {p.get('proposer_name')} | Target: `{p.get('proposed_target_date')}`"
                )
            if manager and pending_proposals:
                lines.append("\n👉 *Action:* Review pending proposals under **Goals → Faculty Proposals**.")
            return "\n".join(lines)

        want_risk = any(k in q for k in ["risk", "at-risk", "behind", "overdue", "warning", "delay"])
        pool = at_risk_goals if want_risk else active_goals
        if not pool and not goals:
            return "### 🎯 Department Goals\n\nNo official department goals are currently set."
        if want_risk and not at_risk_goals:
            return "### 🎯 Goal Health Check\n\n✅ All active department goals are currently on track with no overdue milestones."

        lines = [
            f"### 🎯 {'At-Risk Goals & Overdue Milestones' if want_risk else 'Department Goals & Progress'} ({len(pool or goals)})\n"
        ]
        for g in (pool or goals)[:8]:
            lines.append(
                f"- **{g.get('title')}** — **{g.get('progress_pct', '0%')}** | Health: `{g.get('health_status')}` | Lead: {g.get('lead_faculty_name') or 'Unassigned'} | Due: `{g.get('target_date')}`"
            )
            for w in (g.get("health_warnings") or [])[:2]:
                lines.append(f"  - ⚠️ {w}")
        if context["completion_pending_goals"]:
            lines.append(f"\n📋 **{len(context['completion_pending_goals'])} goal(s)** awaiting final completion verification.")
        if upcoming_milestones:
            lines.append(f"⏰ **{len(upcoming_milestones)} milestone(s)** due within the next 7 days.")
        return "\n".join(lines)

    # 5. Faculty Workload & Bandwidth
    if any(k in q for k in ["workload", "overload", "bandwidth", "faculty load", "allocation", "team capacity"]):
        if not manager:
            return (
                f"### 👤 Your Current Workload ({current_user.name})\n\n"
                f"- **Open Tasks:** {len(context['my_open_tasks'])}\n"
                f"- **Overdue Tasks:** {len([t for t in context['my_open_tasks'] if (t.get('days_overdue') or 0) > 0])}\n"
                f"- **Assigned Goals:** {len(context['my_goals'])}"
            )
        if not workload:
            return "### 👥 Faculty Workload\n\nNo active faculty workload records found in your department."
        lines = [f"### 👥 Faculty Workload & Capacity ({dept_name})\n"]
        for row in workload[:10]:
            flag = "🔴 Overloaded" if row["open_tasks"] >= 5 else ("🟡 Busy" if row["open_tasks"] >= 3 else "🟢 Available")
            lines.append(
                f"- **{row['name']}** (`{row['role']}`) — **{row['open_tasks']}** open task(s), **{row['overdue_tasks']}** overdue, **{row['lead_goals']}** lead goal(s) • {flag}"
            )
        return "\n".join(lines)

    # 6. Overdue / Risk Tasks
    if any(k in q for k in ["overdue", "risk", "late", "delay", "urgent"]):
        ov_tasks = context["overdue_tasks"]
        hr_tasks = context["high_risk_tasks"]
        if not ov_tasks and not hr_tasks and not overdue_milestones:
            return "### ✅ Risk & Overdue Check\n\nNo overdue tasks, high-risk tasks, or overdue goal milestones detected."
        lines = ["### 🚨 Overdue & High-Risk Items\n"]
        if ov_tasks:
            lines.append(f"#### Overdue Tasks ({len(ov_tasks)})")
            for t in ov_tasks[:6]:
                lines.append(f"- **{t.get('title')}** — {t.get('days_overdue')}d overdue | Assignee: {t.get('assigned')} | Priority: `{t.get('priority')}`")
        if hr_tasks:
            lines.append(f"\n#### High-Risk Tasks ({len(hr_tasks)})")
            for t in hr_tasks[:6]:
                lines.append(f"- **{t.get('title')}** — Risk `{t.get('risk_score')}%` (`{t.get('risk_level')}`) | Due `{t.get('deadline')}`")
        if overdue_milestones:
            lines.append(f"\n#### Overdue Goal Milestones ({len(overdue_milestones)})")
            for m in overdue_milestones[:5]:
                lines.append(f"- **{m['title']}** (*{m['goal_title']}*) — Due `{m['due_date']}`")
        return "\n".join(lines)

    # 7. Unread Notifications
    if any(k in q for k in ["notification", "alert", "unread"]):
        if not unread_notifs:
            return "### 🔔 Notifications\n\nYou are all caught up — zero unread notifications."
        lines = [f"### 🔔 Unread Notifications ({len(unread_notifs)})\n"]
        for n in unread_notifs[:8]:
            lines.append(f"- {n.get('icon') or '🔔'} **{n.get('title')}** (`{n.get('priority', 'Normal')}`) — {n.get('message')}")
        return "\n".join(lines)

    # 8. Approvals
    if any(k in q for k in ["approval", "requisition", "leave", "request", "review"]):
        if not pending_approvals and not (manager and pending_proposals):
            return "### 📑 Pending Department Approvals\n\nThere are currently no pending approvals or goal proposals awaiting review."
        lines = [f"### 📑 Pending Reviews & Approvals ({dept_name})\n"]
        if pending_approvals:
            lines.append(f"#### Approvals ({len(pending_approvals)})")
            for a in pending_approvals[:8]:
                lines.append(
                    f"- **{a.get('title')}** — Requested by: {a.get('requested') or a.get('requested_by') or 'Staff'} | Priority: `{a.get('priority', 'Medium')}` | Status: `{a.get('status')}`"
                )
        if manager and pending_proposals:
            lines.append(f"\n#### Faculty Goal Proposals Pending Review ({len(pending_proposals)})")
            for p in pending_proposals[:5]:
                lines.append(f"- **{p.get('title')}** — Proposed by {p.get('proposer_name')} (`{p.get('status')}`)")
        return "\n".join(lines)

    # 9. Reports / Analytics
    if any(k in q for k in ["report", "performance", "analytics", "insight", "summary", "metrics"]):
        rep = build_live_department_report(current_user, context)
        lines = [f"### 📊 {rep['title']}\n", rep["summary"], "\n#### Key Recommendations"]
        for idx, rec in enumerate(rep["recommendations"], start=1):
            lines.append(f"{idx}. {rec}")
        return "\n".join(lines)

    # 10. Calendar / Institutional Events
    if any(k in q for k in [
        "calendar", "event", "schedule", "upcoming", "meeting", "hackathon", "workshop",
        "assessment", "exam", "fdp", "activity", "activities", "holiday", "this month",
        "january", "february", "march", "april", "may", "june", "july", "august",
        "september", "october", "november", "december",
    ]):
        inst_answer = None
        try:
            from app.services.institutional_ai import query_institutional_calendar
            res = query_institutional_calendar(context["_db"], current_user, query)
            if res and res.get("sources_count", 0) > 0 and res.get("answer"):
                inst_answer = res["answer"]
        except Exception:
            pass
        if inst_answer and "no " not in inst_answer[:30].lower():
            return inst_answer
        if not upcoming_events:
            return "### 📅 Department Calendar\n\nNo upcoming events or deadlines are currently scheduled."
        lines = [f"### 📅 Upcoming Events & Schedule ({len(upcoming_events)})\n"]
        for e in upcoming_events[:8]:
            lines.append(
                f"- **{e.get('title')}** — `{e.get('start_date') or e.get('date') or 'TBA'}` at {e.get('start_time') or 'All Day'} (`{e.get('category') or e.get('type') or 'Academic'}`)"
            )
        return "\n".join(lines)

    # 11. General Tasks list (completed / pending / all)
    if any(k in q for k in ["task", "assigned", "work", "todo", "progress"]):
        if "completed" in q or "done" in q or "finished" in q:
            comp = [t for t in scope_tasks if t.get("status_normalized") == "COMPLETED"]
            if not comp:
                return "You have no completed tasks matching this view."
            lines = [f"### ✅ Completed Tasks ({len(comp)})\n"]
            for t in comp[:10]:
                lines.append(f"- **{t.get('title')}** — Assignee: {t.get('assigned')}")
            return "\n".join(lines)

        open_list = [t for t in scope_tasks if t.get("status_normalized") != "COMPLETED"] if ("pending" in q or "open" in q or "active" in q) else scope_tasks
        if not open_list:
            return f"### 📋 Tasks\n\nNo matching tasks found for {current_user.name}."
        lines = [f"### 📋 Tasks Summary ({len(open_list)})\n"]
        for t in open_list[:8]:
            lines.append(
                f"- **{t.get('title')}** — Assignee: {t.get('assigned')} | `{t.get('priority', 'Medium')}` | `{t.get('status')}` | Progress: {t.get('progress', '0%')} | Due: `{t.get('deadline', 'N/A')}`"
            )
        return "\n".join(lines)

    # 12. Greeting / General Context Help
    lines = [
        f"### 🤖 HiéraSync AI — {dept_name}",
        f"Hello **{current_user.name}** (`{role_str}`). Here is your live workspace snapshot for **{today.strftime('%Y-%m-%d')}**:\n",
        f"- 📋 **Your Open Tasks:** {len(context['my_open_tasks'])} ({len(context['overdue_tasks'])} overdue in dept scope)",
        f"- 🎯 **Active Goals:** {len(active_goals)} ({len(at_risk_goals)} At Risk / Behind Schedule)",
        f"- 📑 **Pending Approvals:** {len(pending_approvals)} | **Open Proposals:** {len(pending_proposals)}",
        f"- 📅 **Upcoming Events:** {len(upcoming_events)} | **Unread Alerts:** {len(unread_notifs)}\n",
        "Ask me for a **daily brief**, **at-risk goals & overdue milestones**, **faculty workload balance**, **pending approvals**, **upcoming calendar dates**, or a **department performance report**.",
    ]
    return "\n".join(lines)


def generate_suggested_followups(
    query: str,
    current_user: User,
    context: Dict[str, Any],
) -> List[str]:
    q = (query or "").lower()
    manager = is_manager(current_user)
    suggestions: List[str] = []

    if context["overdue_tasks"] or context["overdue_milestones"]:
        suggestions.append("Show all overdue tasks and milestones")
    if context["at_risk_goals"]:
        suggestions.append("Which goals are at risk or behind schedule?")
    if manager and context["pending_proposals"]:
        suggestions.append("Show pending faculty goal proposals")
    if manager and context["faculty_workload"]:
        suggestions.append("Show faculty workload distribution")
    if not any(k in q for k in ["brief", "morning"]):
        suggestions.append("Give me my daily briefing")
    if not any(k in q for k in ["calendar", "event"]):
        suggestions.append("What events are coming up this week?")
    if not any(k in q for k in ["report", "analytics"]):
        suggestions.append("Generate live department performance report")

    return suggestions[:3]


def build_live_department_report(current_user: User, context: Dict[str, Any]) -> Dict[str, Any]:
    dept_name = context["department_name"]
    all_tasks = context["all_tasks"]
    completed_tasks = sum(1 for t in all_tasks if t.get("status_normalized") == "COMPLETED")
    open_tasks = len(all_tasks) - completed_tasks
    completion_pct = round((completed_tasks / len(all_tasks)) * 100, 1) if all_tasks else 0.0

    goals = context["goals"]
    avg_goal_progress = (
        round(sum(float(g.get("progress") or 0) for g in goals) / len(goals), 1)
        if goals else 0.0
    )

    summary = (
        f"**{dept_name}** currently tracks **{len(all_tasks)}** total task(s) "
        f"(**{completed_tasks}** completed / **{completion_pct}%** completion rate, **{open_tasks}** open, "
        f"**{len(context['overdue_tasks'])}** overdue) and **{len(goals)}** department goal(s) "
        f"averaging **{avg_goal_progress}%** milestone progress (**{len(context['at_risk_goals'])}** at risk/behind). "
        f"There are **{len(context['pending_approvals'])}** pending approval(s), "
        f"**{len(context['pending_proposals'])}** open goal proposal(s), and "
        f"**{len(context['upcoming_events'])}** upcoming calendar event(s)."
    )

    recommendations: List[str] = []
    if context["overdue_tasks"]:
        recommendations.append(
            f"Resolve or reschedule {len(context['overdue_tasks'])} overdue task(s), starting with '{context['overdue_tasks'][0].get('title')}'."
        )
    if context["at_risk_goals"]:
        recommendations.append(
            f"Review {len(context['at_risk_goals'])} at-risk/behind goal(s), especially '{context['at_risk_goals'][0].get('title')}'."
        )
    if context["overdue_milestones"]:
        recommendations.append(
            f"Escalate {len(context['overdue_milestones'])} overdue goal milestone(s) with assigned faculty leads."
        )
    if context["pending_approvals"] or context["pending_proposals"]:
        recommendations.append(
            f"Process {len(context['pending_approvals'])} pending approval(s) and {len(context['pending_proposals'])} goal proposal(s) to prevent workflow bottlenecks."
        )
    overloaded = [w for w in context["faculty_workload"] if w["open_tasks"] >= 5]
    if overloaded:
        recommendations.append(
            f"Rebalance task assignments for {len(overloaded)} overloaded faculty member(s) ({', '.join(w['name'] for w in overloaded[:2])})."
        )
    if not recommendations:
        recommendations.append("All tasks, milestones, and approvals in your scope are progressing on schedule.")

    return {
        "title": f"HiéraSync AI Performance Report — {dept_name}",
        "summary": summary,
        "recommendations": recommendations,
        "generated_at": datetime.utcnow().isoformat(),
    }

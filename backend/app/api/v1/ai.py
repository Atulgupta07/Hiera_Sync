import time
import uuid
from datetime import datetime
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from google.cloud.firestore import Client

from app.auth.permissions import check_role, get_current_active_user
from app.database.session import get_db
from app.models.models import RoleEnum, User
from app.schemas.schemas import (
    AIChatHistoryItem,
    AIChatRequest,
    AIChatResponse,
    AIChecklistRequest,
    AIChecklistResponse,
    AIContextSummaryResponse,
    AIDashboardSummaryResponse,
    AIPriorityItem,
    AIReportResponse,
    HODActionItem,
)
from app.services.ai_assistant_service import (
    build_ai_context,
    build_live_department_report,
    call_gemini_with_context,
    execute_local_intelligence_query,
    generate_suggested_followups,
    get_days_overdue,
    get_days_remaining,
    is_gemini_configured,
)
from app.utils.logging import logger

router = APIRouter()


@router.get("/dashboard-summary", response_model=AIDashboardSummaryResponse)
def get_ai_dashboard_summary(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    department_tasks = ctx["all_tasks"]
    my_tasks = ctx["my_tasks"]

    workload_map = {}
    for t in department_tasks:
        if t.get("status") not in ["Completed", "Awaiting Approval"]:
            assignee = t.get("assigned_id") or t.get("assigned")
            if assignee:
                workload_map[assignee] = workload_map.get(assignee, 0) + 1

    teacher_priorities = []
    hod_actions = []

    if current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL]:
        for t in department_tasks:
            status = t.get("status", "")
            if status in ["Completed"]:
                continue

            days_overdue = get_days_overdue(t)
            risk_score = t.get("risk_score", 0)

            if days_overdue > 0 and status != "Awaiting Approval":
                hod_actions.append(
                    HODActionItem(
                        type="CRITICAL",
                        title=t.get("title", "Unknown Task"),
                        description=f"{days_overdue} days overdue",
                        target_id=t.get("id"),
                        target_route="/tasks",
                        priority_level=100 + days_overdue,
                    )
                )
            elif risk_score > 70 and status != "Awaiting Approval":
                hod_actions.append(
                    HODActionItem(
                        type="HIGH RISK",
                        title=t.get("title", "Unknown Task"),
                        description=f"{risk_score}% delay risk",
                        target_id=t.get("id"),
                        target_route="/tasks",
                        priority_level=80 + int(risk_score / 10),
                    )
                )
            elif status == "Awaiting Approval":
                hod_actions.append(
                    HODActionItem(
                        type="APPROVAL",
                        title=t.get("title", "Unknown Task"),
                        description=f"Waiting for approval from {t.get('assigned', 'Faculty')}",
                        target_id=t.get("id"),
                        target_route="/approvals",
                        priority_level=60,
                    )
                )

        # Surface overdue goal milestones & pending proposals in HOD action center too
        for m in ctx["overdue_milestones"]:
            hod_actions.append(
                HODActionItem(
                    type="CRITICAL",
                    title=f"Milestone: {m['title']}",
                    description=f"Overdue under '{m['goal_title']}' (Due {m['due_date']})",
                    target_id=m["goal_id"],
                    target_route="/goals",
                    priority_level=95,
                )
            )
        for p in ctx["pending_proposals"]:
            hod_actions.append(
                HODActionItem(
                    type="APPROVAL",
                    title=f"Proposal: {p.get('title')}",
                    description=f"Proposed by {p.get('proposer_name')}",
                    target_id=p.get("id"),
                    target_route="/goals",
                    priority_level=65,
                )
            )

        for fac_id, load in workload_map.items():
            if load > 4:
                fac_name = fac_id
                for d in department_tasks:
                    if d.get("assigned_id") == fac_id or d.get("assigned") == fac_id:
                        fac_name = d.get("assigned", fac_id)
                        break
                hod_actions.append(
                    HODActionItem(
                        type="WORKLOAD",
                        title=fac_name,
                        description=f"At {load} active tasks workload",
                        target_id=fac_id,
                        target_route="/employees",
                        priority_level=50 + load,
                    )
                )

        hod_actions.sort(key=lambda x: x.priority_level, reverse=True)
        hod_actions = hod_actions[:10]
    else:
        scored_priorities = []
        for t in my_tasks:
            status = t.get("status", "")
            if status in ["Completed", "Awaiting Approval"]:
                continue

            days_overdue = get_days_overdue(t)
            days_remaining = get_days_remaining(t)
            risk_score = t.get("risk_score", 0)
            priority = t.get("priority", "Medium").upper()
            priority_multiplier = 30 if priority == "HIGH" else (15 if priority == "MEDIUM" else 5)

            score = (days_overdue * 50) + risk_score + priority_multiplier
            if days_remaining is not None and 0 <= days_remaining <= 3:
                score += (4 - days_remaining) * 10

            why = []
            if days_overdue > 0:
                why.append("Task is overdue")
            elif days_remaining is not None and days_remaining <= 2:
                why.append(f"Deadline is in {days_remaining} days")

            progress_raw = str(t.get("progress", "0%")).replace("%", "").strip()
            try:
                progress_num = int(float(progress_raw)) if progress_raw else 0
            except ValueError:
                progress_num = 0
            if progress_num < 40 and days_remaining is not None and days_remaining <= 5:
                why.append(f"Progress is only {progress_num}%")

            if risk_score > 70:
                why.append("High deadline risk")
            if priority == "HIGH":
                why.append("High priority task")
            if not why:
                why.append("Upcoming deadline or general priority")

            item = AIPriorityItem(
                task_id=t.get("id", ""),
                title=t.get("title", ""),
                priority=priority,
                risk_score=risk_score,
                rank=0,
                why=why,
            )
            scored_priorities.append((score, item))

        scored_priorities.sort(key=lambda pair: pair[0], reverse=True)
        for idx, (_, item) in enumerate(scored_priorities[:5]):
            item.rank = idx + 1
            teacher_priorities.append(item)

    total_scoped = len(department_tasks)
    completed_scoped = sum(1 for t in department_tasks if t.get("status_normalized") == "COMPLETED")
    productivity = f"{round((completed_scoped / total_scoped) * 100)}%" if total_scoped > 0 else "100%"

    return {
        "greeting": f"Good Morning, {current_user.name}",
        "teacher_priorities": teacher_priorities,
        "hod_actions": hod_actions,
        "productivity_score": productivity,
    }


@router.get("/context-summary", response_model=AIContextSummaryResponse)
def get_ai_context_summary(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    gemini_ready = is_gemini_configured()
    return {
        "department_name": ctx["department_name"],
        "user_role": ctx["role"],
        "gemini_configured": gemini_ready,
        "active_engine": "Gemini 3.5 Flash Lite" if gemini_ready else "Local Context Intelligence Engine",
        "my_open_tasks": len(ctx["my_open_tasks"]),
        "overdue_tasks": len(ctx["overdue_tasks"]),
        "high_risk_tasks": len(ctx["high_risk_tasks"]),
        "active_goals": len(ctx["active_goals"]),
        "at_risk_goals": len(ctx["at_risk_goals"]),
        "overdue_milestones": len(ctx["overdue_milestones"]),
        "pending_approvals": len(ctx["pending_approvals"]),
        "pending_proposals": len(ctx["pending_proposals"]),
        "upcoming_events": len(ctx["upcoming_events"]),
        "unread_notifications": len(ctx["unread_notifications"]),
    }


@router.post("/chat", response_model=AIChatResponse)
def gemini_query(
    request: AIChatRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    started = time.perf_counter()
    query_text = (request.message or "").strip()
    if not query_text:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")

    context = build_ai_context(db, current_user)
    ai_answer, model_used = call_gemini_with_context(db, current_user, query_text, context)

    if not ai_answer:
        ai_answer = execute_local_intelligence_query(query_text, current_user, context)
        engine_label = "Local Intelligence Engine"
    else:
        engine_label = model_used or "Gemini 2.5 Flash"

    latency_ms = max(1, int((time.perf_counter() - started) * 1000))
    followups = generate_suggested_followups(query_text, current_user, context)

    chat_id = f"chat_{uuid.uuid4().hex[:12]}"
    now = datetime.utcnow()
    chat_record = {
        "id": chat_id,
        "user_id": current_user.id,
        "message": query_text,
        "response": ai_answer,
        "engine": engine_label,
        "latency_ms": latency_ms,
        "created_at": now.isoformat(),
        "timestamp_readable": now.strftime("%Y-%m-%d %H:%M:%S"),
    }
    try:
        db.collection("ai_chats").document(chat_id).set(chat_record)
    except Exception as e:
        logger.error(f"Failed to save AI chat message to Firestore ai_chats: {e}")

    return {
        "user": query_text,
        "ai": ai_answer,
        "engine": engine_label,
        "latency_ms": latency_ms,
        "suggested_followups": followups,
    }


@router.get("/history", response_model=List[AIChatHistoryItem])
def get_ai_chat_history(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        chats_ref = db.collection("ai_chats")
        docs = list(chats_ref.where("user_id", "==", current_user.id).stream())
        history = [doc.to_dict() for doc in docs]
        history.sort(key=lambda x: x.get("created_at", ""))
        return history
    except Exception as e:
        logger.error(f"Error reading ai_chats history: {e}")
        return []


@router.delete("/history")
def clear_ai_chat_history(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    try:
        chats_ref = db.collection("ai_chats")
        docs = list(chats_ref.where("user_id", "==", current_user.id).stream())
        for doc in docs:
            db.collection("ai_chats").document(doc.id).delete()
        return {"message": "Chat history cleared successfully"}
    except Exception as e:
        logger.error(f"Error clearing ai_chats history: {e}")
        raise HTTPException(status_code=500, detail="Failed to clear chat history")


@router.post("/generate-report", response_model=AIReportResponse)
def generate_ai_report(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    return build_live_department_report(current_user, ctx)


@router.post("/checklist-suggestions", response_model=AIChecklistResponse)
def get_checklist_suggestions(
    req: AIChecklistRequest,
    db: Client = Depends(get_db),
    current_user: User = Depends(check_role([RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL])),
):
    combined = f"{req.title or ''} {req.description or ''}".lower()
    suggestions: List[str] = []

    if any(k in combined for k in ("accreditation", "naac", "nba", "audit", "iqac", "report")):
        suggestions.extend([
            "Collect faculty qualification & publication records",
            "Compile course attainment & attendance metrics",
            "Verify supporting documents and geo-tagged evidence",
            "Conduct internal quality review draft",
            "Finalize and archive signed compliance report",
        ])
    elif any(k in combined for k in ("event", "workshop", "hackathon", "seminar", "fdp", "bootcamp")):
        suggestions.extend([
            "Finalize resource person, agenda, and budget approval",
            "Reserve auditorium/lab venue and publish calendar notice",
            "Open student/faculty registrations and verify prerequisites",
            "Conduct session and capture attendance + photos",
            "Submit post-event completion report and feedback summary",
        ])
    elif any(k in combined for k in ("exam", "test", "cae", "assessment", "viva")):
        suggestions.extend([
            "Finalize question paper moderation and CO-PO mapping",
            "Publish timetable and assign invigilation duties",
            "Coordinate answer-script evaluation and mark verification",
            "Review slow-learner remediation & final grade submission",
        ])
    elif any(k in combined for k in ("syllabus", "course", "teaching", "curriculum")):
        suggestions.extend([
            "Publish lesson plan and lab manual schedule",
            "Track mid-semester unit completion checkpoint",
            "Review internal assessment scores and identify at-risk students",
            "Complete 100% syllabus and submit course file audit",
        ])
    else:
        suggestions.extend([
            "Define measurable target outcome and assign faculty lead",
            "Set intermediate milestone deadlines and link tasks",
            "Track weekly check-in progress and resolve blockers",
            "Upload completion evidence and submit for final verification",
        ])

    return {"suggestions": suggestions}


@router.get("/calendar-insights")
def get_calendar_insights(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    upcoming = ctx["upcoming_events"]
    due_soon_milestones = ctx["upcoming_milestones"]
    next_evt = upcoming[0] if upcoming else None
    msg = (
        f"Calendar AI ({ctx['department_name']}): {len(upcoming)} upcoming event(s) and "
        f"{len(due_soon_milestones)} goal milestone(s) due within 7 days."
    )
    if next_evt:
        msg += f" Next scheduled: '{next_evt.get('title')}' on {next_evt.get('start_date') or next_evt.get('date')}."
    return {
        "message": msg,
        "upcoming_events_count": len(upcoming),
        "upcoming_milestones_count": len(due_soon_milestones),
    }


@router.get("/approval-suggestions")
def get_approval_suggestions(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    suggestions: List[str] = []
    if ctx["pending_approvals"]:
        suggestions.append(
            f"Prioritize {len(ctx['pending_approvals'])} pending approval(s), starting with '{ctx['pending_approvals'][0].get('title')}'."
        )
    if ctx["pending_proposals"] and current_user.role in [RoleEnum.ADMIN, RoleEnum.HOD, RoleEnum.PRINCIPAL]:
        suggestions.append(
            f"Review {len(ctx['pending_proposals'])} Faculty Goal Proposal(s) under Goals → Faculty Proposals."
        )
    if ctx["completion_pending_goals"]:
        suggestions.append(
            f"Verify completion evidence for {len(ctx['completion_pending_goals'])} goal(s) awaiting closure."
        )
    if not suggestions:
        suggestions.append("No pending approval bottlenecks detected in your current department queue.")
    return {"suggestions": suggestions}


@router.post("/notification-summary")
def get_notification_summary(
    db: Client = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    ctx = build_ai_context(db, current_user)
    unread = ctx["unread_notifications"]
    if not unread and not ctx["overdue_tasks"] and not ctx["overdue_milestones"]:
        summary = f"AI Summary ({ctx['department_name']}): All notifications read and no overdue items requiring urgent attention."
    else:
        summary = (
            f"AI Summary ({ctx['department_name']}): You have {len(unread)} unread notification(s), "
            f"{len(ctx['overdue_tasks'])} overdue task(s), and {len(ctx['overdue_milestones'])} overdue goal milestone(s)."
        )
        if unread:
            summary += f" Latest alert: {unread[0].get('title')}."
    return {"summary": summary, "unread_count": len(unread)}

from copy import deepcopy
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

from app.auth.permissions import get_current_active_user
from app.database.session import get_db
from app.main import app
from app.models.models import RoleEnum, User


class _FakeSnapshot:
    def __init__(self, doc_id: str, data):
        self.id = doc_id
        self._data = deepcopy(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return deepcopy(self._data) if self._data is not None else None


class _FakeDocRef:
    def __init__(self, store: dict, doc_id: str):
        self._store = store
        self.id = doc_id

    def get(self):
        return _FakeSnapshot(self.id, self._store.get(self.id))

    def set(self, data: dict, merge: bool = False):
        if merge and self.id in self._store:
            self._store[self.id].update(deepcopy(data))
        else:
            self._store[self.id] = deepcopy(data)

    def update(self, data: dict):
        if self.id not in self._store:
            self._store[self.id] = {}
        self._store[self.id].update(deepcopy(data))

    def delete(self):
        self._store.pop(self.id, None)


class _FakeQuery:
    def __init__(self, store: dict, filters=None, limit_count=None):
        self._store = store
        self._filters = list(filters or [])
        self._limit_count = limit_count

    def where(self, *args, **kwargs):
        new_filters = list(self._filters)
        if "filter" in kwargs and kwargs["filter"] is not None:
            f = kwargs["filter"]
            new_filters.append((f.field_path, f.op_string, f.value))
        elif len(args) == 3:
            new_filters.append((args[0], args[1], args[2]))
        return _FakeQuery(self._store, new_filters, self._limit_count)

    def limit(self, count: int):
        return _FakeQuery(self._store, self._filters, count)

    def _matches(self, doc: dict) -> bool:
        for field, op, value in self._filters:
            actual = doc.get(field)
            if op == "==" and actual != value:
                return False
            if op == "!=" and actual == value:
                return False
        return True

    def stream(self):
        res = [
            _FakeSnapshot(doc_id, data)
            for doc_id, data in list(self._store.items())
            if self._matches(data)
        ]
        return res[: self._limit_count] if self._limit_count is not None else res

    def get(self):
        return self.stream()


class _FakeCollection:
    def __init__(self, store: dict):
        self._store = store

    def document(self, doc_id: str):
        return _FakeDocRef(self._store, doc_id)

    def where(self, *args, **kwargs):
        return _FakeQuery(self._store).where(*args, **kwargs)

    def stream(self):
        return [_FakeSnapshot(doc_id, data) for doc_id, data in list(self._store.items())]


class _FakeDB:
    def __init__(self):
        self.collections = {
            "departments": {},
            "users": {},
            "tasks": {},
            "approvals": {},
            "events": {},
            "department_goals": {},
            "goal_milestones": {},
            "goal_proposals": {},
            "notifications": {},
            "ai_chats": {},
        }

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


def _seed_workspace():
    db = _FakeDB()
    today = datetime.utcnow().date()

    db.collection("departments").document("dept_aiml").set({"id": "dept_aiml", "name": "CSE (AI & ML)"})
    db.collection("departments").document("dept_cse").set({"id": "dept_cse", "name": "Computer Science"})

    hod_aiml = User(id="hod_aiml", name="Dr. Sharma", email="hod@aiml.edu", role=RoleEnum.HOD, department_id="dept_aiml", is_active=True)
    fac_aiml = User(id="fac_1", name="Prof. Ananya", email="ananya@aiml.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True)

    for u in (hod_aiml, fac_aiml):
        db.collection("users").document(u.id).set({
            "id": u.id, "name": u.name, "email": u.email, "role": u.role.value,
            "department_id": u.department_id, "status": "ACTIVE",
        })

    # Tasks in AIML + 1 outsider task in CSE (must be isolated)
    db.collection("tasks").document("t1").set({
        "id": "t1", "title": "Prepare NAAC Lab Audit", "assigned": "Prof. Ananya", "assigned_id": "fac_1",
        "department_id": "dept_aiml", "deadline": (today - timedelta(days=2)).isoformat(),
        "priority": "High", "status": "In Progress", "progress": "30%",
    })
    db.collection("tasks").document("t2").set({
        "id": "t2", "title": "Submit Workshop Agenda", "assigned": "Prof. Ananya", "assigned_id": "fac_1",
        "department_id": "dept_aiml", "deadline": (today + timedelta(days=1)).isoformat(),
        "priority": "Medium", "status": "Pending", "progress": "0%",
    })
    db.collection("tasks").document("t_cse").set({
        "id": "t_cse", "title": "CSE Confidential Budget", "assigned": "CSE Faculty", "assigned_id": "fac_cse",
        "department_id": "dept_cse", "deadline": (today + timedelta(days=1)).isoformat(),
        "priority": "High", "status": "Pending", "progress": "0%",
    })

    # Active Goal + Overdue Milestone
    db.collection("department_goals").document("g1").set({
        "id": "g1", "title": "Conduct 4 AI Workshops", "description": "Hands-on sessions",
        "category": "Events and Workshops", "priority": "High", "department_id": "dept_aiml",
        "owner_id": "fac_1", "lead_faculty_id": "fac_1", "supporting_faculty_ids": [],
        "start_date": (today - timedelta(days=20)).isoformat(),
        "target_date": (today + timedelta(days=40)).isoformat(),
        "status": "IN_PROGRESS", "is_archived": False,
        "created_at": today.isoformat(), "updated_at": today.isoformat(),
    })
    db.collection("goal_milestones").document("m1").set({
        "id": "m1", "goal_id": "g1", "title": "Speaker Selection & Schedule",
        "due_date": (today - timedelta(days=3)).isoformat(), "order": 1, "weight": 1.0,
        "status": "IN_PROGRESS", "assigned_faculty_id": "fac_1", "assigned_faculty_name": "Prof. Ananya",
    })

    # Pending Proposal & Approval & Event & Unread Notification
    db.collection("goal_proposals").document("p1").set({
        "id": "p1", "title": "Generative AI Bootcamp", "proposer_id": "fac_1", "proposer_name": "Prof. Ananya",
        "department_id": "dept_aiml", "category": "Events and Workshops",
        "proposed_target_date": (today + timedelta(days=60)).isoformat(), "status": "PENDING_REVIEW",
    })
    db.collection("approvals").document("a1").set({
        "id": "a1", "title": "GPU Lab Upgrade Request", "requested": "Prof. Ananya",
        "department_id": "dept_aiml", "priority": "High", "status": "Pending",
    })
    db.collection("events").document("e1").set({
        "id": "e1", "title": "ML Industry Guest Lecture", "start_date": (today + timedelta(days=4)).isoformat(),
        "start_time": "11:00 AM", "category": "Seminar", "department_id": "dept_aiml", "status": "UPCOMING",
    })
    db.collection("notifications").document("n1").set({
        "id": "n1", "user_id": "fac_1", "title": "Milestone Due Warning",
        "message": "Speaker Selection milestone is overdue.", "priority": "High", "is_read": False,
        "created_at": today.isoformat(),
    })

    return db, hod_aiml, fac_aiml, today


def _client_for(db, user):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: user
    return TestClient(app)


def test_context_summary_scoped_and_accurate(monkeypatch):
    monkeypatch.setattr("app.services.ai_assistant_service.is_gemini_configured", lambda: False)
    db, _, fac_aiml, _ = _seed_workspace()

    client = _client_for(db, fac_aiml)
    try:
        res = client.get("/api/v1/ai/context-summary")
        assert res.status_code == 200
        data = res.json()
        assert data["department_name"] == "CSE (AI & ML)"
        assert data["my_open_tasks"] == 2  # CSE outsider task NOT leaked
        assert data["overdue_tasks"] == 1
        assert data["active_goals"] == 1
        assert data["at_risk_goals"] == 1
        assert data["overdue_milestones"] == 1
        assert data["pending_proposals"] == 1
        assert data["pending_approvals"] == 1
        assert data["upcoming_events"] == 1
        assert data["unread_notifications"] >= 1  # Seeded alert + auto-generated overdue milestone alert
    finally:
        app.dependency_overrides.clear()


def test_ai_chat_queries_memory_and_clear_history(monkeypatch):
    monkeypatch.setattr("app.services.ai_assistant_service.is_gemini_configured", lambda: False)
    db, hod_aiml, fac_aiml, _ = _seed_workspace()

    # Faculty asks temporal tomorrow query -> only AIML tomorrow task, never CSE task
    client = _client_for(db, fac_aiml)
    try:
        tom_res = client.post("/api/v1/ai/chat", json={"message": "Show tomorrow's tasks"})
        assert tom_res.status_code == 200
        tom_body = tom_res.json()
        assert "Submit Workshop Agenda" in tom_body["ai"]
        assert "CSE Confidential Budget" not in tom_body["ai"]
        assert tom_body["engine"] == "Local Intelligence Engine"
        assert isinstance(tom_body["latency_ms"], int)
        assert len(tom_body["suggested_followups"]) >= 1

        # Faculty asking to draft a goal gets proposal guidance
        draft_res = client.post("/api/v1/ai/chat", json={"message": "Help me draft a goal for AI bootcamp"})
        assert draft_res.status_code == 200
        assert "Suggest a Goal" in draft_res.json()["ai"]

        # History persisted and can be cleared cleanly (HTTPException regression test)
        assert len(client.get("/api/v1/ai/history").json()) == 2
        del_res = client.delete("/api/v1/ai/history")
        assert del_res.status_code == 200
        assert client.get("/api/v1/ai/history").json() == []
    finally:
        app.dependency_overrides.clear()

    # HoD queries goals, workload & executive brief
    client = _client_for(db, hod_aiml)
    try:
        brief_res = client.post("/api/v1/ai/chat", json={"message": "Give me my daily briefing"})
        assert brief_res.status_code == 200
        assert "Conduct 4 AI Workshops" in brief_res.json()["ai"] or "1** overdue" in brief_res.json()["ai"]

        wl_res = client.post("/api/v1/ai/chat", json={"message": "Show faculty workload capacity"})
        assert wl_res.status_code == 200
        assert "Prof. Ananya" in wl_res.json()["ai"]
    finally:
        app.dependency_overrides.clear()


def test_live_report_insights_and_dashboard_summary(monkeypatch):
    monkeypatch.setattr("app.services.ai_assistant_service.is_gemini_configured", lambda: False)
    db, hod_aiml, _, _ = _seed_workspace()

    client = _client_for(db, hod_aiml)
    try:
        rep = client.post("/api/v1/ai/generate-report").json()
        assert "CSE (AI & ML)" in rep["title"]
        assert "100%" not in rep["summary"]  # Live completion is 0% (0/2 completed), not hardcoded text
        assert len(rep["recommendations"]) >= 2

        cal = client.get("/api/v1/ai/calendar-insights").json()
        assert cal["upcoming_events_count"] == 1
        assert "ML Industry Guest Lecture" in cal["message"]

        app_sug = client.get("/api/v1/ai/approval-suggestions").json()
        assert any("GPU Lab Upgrade Request" in s for s in app_sug["suggestions"])
        assert any("Faculty Goal Proposal" in s for s in app_sug["suggestions"])

        dash = client.get("/api/v1/ai/dashboard-summary").json()
        titles = [a["title"] for a in dash["hod_actions"]]
        assert any("Speaker Selection" in t for t in titles)
        assert any("Generative AI Bootcamp" in t for t in titles)
    finally:
        app.dependency_overrides.clear()

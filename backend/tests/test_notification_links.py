from copy import deepcopy
from fastapi.testclient import TestClient

from app.auth.permissions import get_current_active_user
from app.database.session import get_db
from app.main import app
from app.models.models import RoleEnum, User
from app.utils.cache import notification_cache, unread_count_cache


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
            if op == "in" and actual not in value:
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


class _FakeCollection(_FakeQuery):
    def __init__(self, store: dict):
        super().__init__(store)

    def document(self, doc_id=None):
        import uuid

        doc_id = doc_id or f"doc_{uuid.uuid4().hex[:8]}"
        return _FakeDocRef(self._store, doc_id)

    def add(self, data: dict):
        ref = self.document()
        ref.set(data)
        return (None, ref)


class _FakeDB:
    def __init__(self, initial=None):
        self.collections = {
            "users": {},
            "departments": {},
            "tasks": {},
            "task_comments": {},
            "task_activity_logs": {},
            "department_goals": {},
            "goal_proposals": {},
            "goal_milestones": {},
            "goal_activity_logs": {},
            "goal_checkins": {},
            "goal_evidence": {},
            "events": {},
            "approvals": {},
            "notifications": {},
            "activity_logs": {},
        }
        if initial:
            for k, v in initial.items():
                self.collections[k] = deepcopy(v)

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


def test_notifications_carry_deep_link_entity_metadata_across_features():
    notification_cache.clear()
    unread_count_cache.clear()

    hod_user = User(
        id="hod_1",
        email="hod@sbjit.edu.in",
        name="HOD User",
        role=RoleEnum.HOD,
        department_id="dept_aiml",
        status="ACTIVE",
    )
    fac_user = User(
        id="fac_1",
        email="fac1@sbjit.edu.in",
        name="Faculty One",
        role=RoleEnum.FACULTY,
        department_id="dept_aiml",
        status="ACTIVE",
    )
    db = _FakeDB(
        {
            "departments": {"dept_aiml": {"id": "dept_aiml", "name": "CSE AI & ML", "hod_id": "hod_1"}},
            "users": {
                "hod_1": {"id": "hod_1", "name": "HOD User", "email": "hod@sbjit.edu.in", "role": "HOD", "department_id": "dept_aiml", "status": "ACTIVE"},
                "fac_1": {"id": "fac_1", "name": "Faculty One", "email": "fac1@sbjit.edu.in", "role": "FACULTY", "department_id": "dept_aiml", "status": "ACTIVE"},
            },
        }
    )

    active_user = [hod_user]
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: active_user[0]

    try:
        client = TestClient(app)

        # 1. HOD assigns a task to Faculty -> task notification should store task entity_id
        t_res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "NAAC File Verification",
                "assigned": "Faculty One",
                "assigned_id": "fac_1",
                "assignee_ids": ["fac_1"],
                "assignees": ["Faculty One"],
                "deadline": "2026-12-20",
                "priority": "High",
            },
        )
        assert t_res.status_code == 200, t_res.text
        created_task_id = t_res.json()["id"]

        # 2. HOD adds a comment mentioning Faculty -> comment notification should store task entity_id
        c_res = client.post(
            f"/api/v1/comments/{created_task_id}",
            json={"content": "Please check section 2 @Faculty One", "mentions": ["fac_1"]},
        )
        assert c_res.status_code == 200, c_res.text

        # 3. HOD creates a goal assigned to Faculty -> goal notification should store goal entity_id
        g_res = client.post(
            "/api/v1/goals/",
            json={
                "title": "NBA Accreditation Readiness",
                "description": "Prepare NBA documentation and course files.",
                "category": "Accreditation",
                "academic_year": "2026-2027",
                "semester": "Odd",
                "priority": "High",
                "start_date": "2026-12-01",
                "target_date": "2027-03-01",
                "lead_faculty_id": "fac_1",
            },
        )
        assert g_res.status_code == 200, g_res.text
        created_goal_id = g_res.json()["id"]

        # 4. Faculty fetches notifications & marks one read
        active_user[0] = fac_user
        notification_cache.clear()
        unread_count_cache.clear()

        n_res = client.get("/api/v1/notifications/")
        assert n_res.status_code == 200, n_res.text
        notifs = n_res.json()

        task_notifs = [n for n in notifs if n.get("entity_type") == "task" and n.get("entity_id") == created_task_id]
        goal_notifs = [n for n in notifs if n.get("entity_type") == "goal" and n.get("entity_id") == created_goal_id]
        assert len(task_notifs) >= 2
        assert all(n.get("target_route") == "/tasks" for n in task_notifs)
        assert len(goal_notifs) == 1
        assert goal_notifs[0].get("target_route") == "/goals"

        # Mark read succeeds
        read_res = client.put(f"/api/v1/notifications/{task_notifs[0]['id']}/read")
        assert read_res.status_code == 200, read_res.text
        assert read_res.json()["is_read"] is True

        # 5. Faculty submits a goal proposal -> HOD gets goal_proposal entity metadata
        p_res = client.post(
            "/api/v1/goals/proposals",
            json={
                "title": "AI Research Lab Modernization",
                "description": "Upgrade GPU workstations and dataset storage.",
                "category": "Infrastructure",
                "academic_year": "2026-2027",
                "semester": "Odd",
                "proposed_start_date": "2026-12-15",
                "proposed_target_date": "2027-04-01",
            },
        )
        assert p_res.status_code == 200, p_res.text
        proposal_id = p_res.json()["id"]

        active_user[0] = hod_user
        notification_cache.clear()
        unread_count_cache.clear()
        hod_notifs = client.get("/api/v1/notifications/").json()
        prop_notifs = [n for n in hod_notifs if n.get("entity_type") == "goal_proposal" and n.get("entity_id") == proposal_id]
        assert len(prop_notifs) == 1
        assert prop_notifs[0].get("target_route") == "/goals"
    finally:
        app.dependency_overrides.clear()

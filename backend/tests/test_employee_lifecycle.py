from copy import deepcopy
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

    def document(self, doc_id: str | None = None):
        if not doc_id:
            doc_id = f"auto_{len(self._store) + 1}"
        return _FakeDocRef(self._store, doc_id)

    def where(self, *args, **kwargs):
        return _FakeQuery(self._store).where(*args, **kwargs)

    def stream(self):
        return [_FakeSnapshot(doc_id, data) for doc_id, data in list(self._store.items())]


class _FakeDB:
    def __init__(self):
        self.collections = {
            "users": {},
            "departments": {},
            "tasks": {},
            "department_goals": {},
            "goal_milestones": {},
            "notifications": {},
            "task_activity": {},
            "activity_logs": {},
            "approvals": {},
        }

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


def _seed_data():
    db = _FakeDB()
    db.collection("departments").document("dept_aiml").set({
        "id": "dept_aiml",
        "name": "AIML",
        "code": "AIML26",
        "hod_id": "hod_1",
    })
    db.collection("departments").document("dept_cse").set({
        "id": "dept_cse",
        "name": "CSE",
        "code": "CSE26",
        "hod_id": "hod_cse",
    })

    admin = User(id="admin_1", name="Admin User", email="admin@sbjit.edu", role=RoleEnum.ADMIN, department_id="dept_aiml", is_active=True)
    hod = User(id="hod_1", name="Dr. HOD", email="hod@sbjit.edu", role=RoleEnum.HOD, department_id="dept_aiml", is_active=True)
    fac1 = User(id="fac_1", name="Prof. Old", email="old@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True)
    fac2 = User(id="fac_2", name="Prof. Remaining", email="rem@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True)
    fac_cse = User(id="fac_cse", name="Prof. CSE", email="cse@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_cse", is_active=True)

    for u in (admin, hod, fac1, fac2, fac_cse):
        db.collection("users").document(u.id).set({
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role.value,
            "department_id": u.department_id,
            "status": "ACTIVE",
            "is_active": True,
        })

    # Seed tasks (single open, multi open, completed historical)
    db.collection("tasks").document("t_single").set({
        "id": "t_single",
        "title": "Lab File Audit",
        "assigned_id": "fac_1",
        "assigned": "Prof. Old",
        "assignee_ids": ["fac_1"],
        "assignees": ["Prof. Old"],
        "department_id": "dept_aiml",
        "status": "In Progress",
        "progress": "20%",
        "deadline": "2026-12-20",
    })
    db.collection("tasks").document("t_multi").set({
        "id": "t_multi",
        "title": "Workshop Coordination",
        "assigned_id": "fac_1",
        "assigned": "Prof. Old, Prof. Remaining",
        "assignee_ids": ["fac_1", "fac_2"],
        "assignees": ["Prof. Old", "Prof. Remaining"],
        "department_id": "dept_aiml",
        "status": "Pending",
        "progress": "0%",
        "deadline": "2026-12-25",
    })
    db.collection("tasks").document("t_done").set({
        "id": "t_done",
        "title": "Archived Completed Work",
        "assigned_id": "fac_1",
        "assigned": "Prof. Old",
        "assignee_ids": ["fac_1"],
        "assignees": ["Prof. Old"],
        "department_id": "dept_aiml",
        "status": "Completed",
        "progress": "100%",
        "deadline": "2026-11-01",
    })

    # Seed active goal & milestone
    db.collection("department_goals").document("g1").set({
        "id": "g1",
        "title": "Department Workshops",
        "department_id": "dept_aiml",
        "owner_id": "fac_1",
        "owner_name": "Prof. Old",
        "lead_faculty_id": "fac_1",
        "lead_faculty_name": "Prof. Old",
        "supporting_faculty_ids": ["fac_1", "fac_2"],
        "supporting_faculty_names": ["Prof. Old", "Prof. Remaining"],
        "status": "IN_PROGRESS",
        "is_archived": False,
    })
    db.collection("goal_milestones").document("m1").set({
        "id": "m1",
        "goal_id": "g1",
        "title": "Finalize Speaker",
        "assigned_faculty_id": "fac_1",
        "assigned_faculty_name": "Prof. Old",
        "status": "IN_PROGRESS",
    })

    return db, admin, hod, fac1, fac2, fac_cse


def _client_for(db, user):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: user
    return TestClient(app)


def test_hod_edit_permissions_and_name_sync(monkeypatch):
    monkeypatch.setattr("app.api.v1.auth.firebase_auth.update_user", lambda *a, **k: None)
    db, _, hod, _, _, _ = _seed_data()

    client = _client_for(db, hod)
    try:
        # 1. HOD can rename departmental faculty -> syncs across active tasks, goals, milestones (but not completed task)
        res = client.put("/api/v1/auth/employees/fac_1", json={"name": "Prof. Renamed", "designation": "Associate Professor"})
        assert res.status_code == 200
        assert res.json()["name"] == "Prof. Renamed"

        assert db.collections["tasks"]["t_single"]["assigned"] == "Prof. Renamed"
        assert db.collections["tasks"]["t_multi"]["assigned"] == "Prof. Renamed, Prof. Remaining"
        assert db.collections["tasks"]["t_done"]["assigned"] == "Prof. Old"  # Historical completed preserved
        assert db.collections["department_goals"]["g1"]["lead_faculty_name"] == "Prof. Renamed"
        assert db.collections["goal_milestones"]["m1"]["assigned_faculty_name"] == "Prof. Renamed"

        # 2. HOD blocked from editing Admin, cross-dept faculty, promoting to HOD/Admin, or transferring dept
        assert client.put("/api/v1/auth/employees/admin_1", json={"name": "Hack"}).status_code == 403
        assert client.put("/api/v1/auth/employees/fac_cse", json={"name": "Cross"}).status_code == 403
        assert client.put("/api/v1/auth/employees/fac_1", json={"role": "ADMIN"}).status_code == 403
        assert client.put("/api/v1/auth/employees/fac_1", json={"department_id": "dept_cse"}).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_hod_and_admin_delete_faculty_cascades_tasks_goals_and_analytics(monkeypatch):
    monkeypatch.setattr("app.api.v1.auth.firebase_auth.update_user", lambda *a, **k: None)
    db, admin, hod, _, _, _ = _seed_data()

    # HOD blocked from deleting admin or cross-dept member, allowed for own-dept faculty
    client_hod = _client_for(db, hod)
    try:
        assert client_hod.delete("/api/v1/auth/employees/admin_1").status_code == 403
        assert client_hod.delete("/api/v1/auth/employees/fac_cse").status_code == 403
        assert client_hod.delete("/api/v1/auth/employees/hod_1").status_code == 400

        del_res = client_hod.delete("/api/v1/auth/employees/fac_1")
        assert del_res.status_code == 200
        summary = del_res.json()
        assert summary["reassigned_tasks"] == 1
        assert summary["unassigned_tasks"] == 1
        assert summary["updated_goals"] == 1

        # Active directory excludes deleted user
        active_ids = [e["id"] for e in client_hod.get("/api/v1/auth/employees").json()]
        assert "fac_1" not in active_ids
        assert "fac_2" in active_ids

        # Multi-faculty open task promotes remaining co-assignee cleanly
        t_multi = db.collections["tasks"]["t_multi"]
        assert t_multi["assigned_id"] == "fac_2"
        assert t_multi["assignee_ids"] == ["fac_2"]
        assert t_multi["assigned"] == "Prof. Remaining"
        assert len(t_multi["removed_assignees"]) == 1

        # Single-faculty open task becomes Unassigned with reassignment flag + notification
        t_single = db.collections["tasks"]["t_single"]
        assert t_single["assigned_id"] is None
        assert t_single["assignee_ids"] == []
        assert "Unassigned" in t_single["assigned"]
        assert t_single["needs_reassignment"] is True
        assert len(db.collections["notifications"]) >= 1

        # Completed historical task preserves original assignee record
        t_done = db.collections["tasks"]["t_done"]
        assert t_done["assigned_id"] == "fac_1"
        assert t_done["assigned"] == "Prof. Old"

        # Active goal & milestone updated cleanly
        g1 = db.collections["department_goals"]["g1"]
        assert g1["lead_faculty_id"] is None
        assert "Unassigned" in g1["lead_faculty_name"]
        assert g1["supporting_faculty_ids"] == ["fac_2"]
        assert g1["owner_id"] == "hod_1"
        assert db.collections["goal_milestones"]["m1"]["assigned_faculty_id"] is None

        # Analytics & Reports exclude deleted fac_1
        perf_ids = [p["faculty_id"] for p in client_hod.get("/api/v1/analytics/faculty-performance").json()]
        assert "fac_1" not in perf_ids
        assert "fac_2" in perf_ids

        stats = client_hod.get("/api/v1/reports/dashboard-stats").json()
        assert stats["employees_count"] == 3  # admin_1, hod_1, fac_2 in AIML (fac_1 excluded!)
    finally:
        app.dependency_overrides.clear()

    # Admin can delete HOD cleanly (clearing department hod_id)
    client_admin = _client_for(db, admin)
    try:
        res = client_admin.delete("/api/v1/auth/employees/hod_1")
        assert res.status_code == 200
        assert db.collections["departments"]["dept_aiml"]["hod_id"] is None
    finally:
        app.dependency_overrides.clear()

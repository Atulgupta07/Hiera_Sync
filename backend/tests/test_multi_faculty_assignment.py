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
            if op == "in" and actual not in (value or []):
                return False
            if op == "array_contains" and (not isinstance(actual, list) or value not in actual):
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
            "tasks": {},
            "users": {},
            "notifications": {},
            "activity_logs": {},
            "task_activity": {},
            "calendar_history": {},
            "audit_logs": {},
            "approvals": {},
        }

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


def _seed_users(db: _FakeDB):
    users = {
        "admin_1": User(id="admin_1", name="Admin User", email="admin@sbjit.edu", role=RoleEnum.ADMIN, department_id="dept_aiml", is_active=True),
        "hod_1": User(id="hod_1", name="Dr. HOD AIML", email="hod@sbjit.edu", role=RoleEnum.HOD, department_id="dept_aiml", is_active=True),
        "fac_1": User(id="fac_1", name="Prof. Ananya", email="ananya@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True),
        "fac_2": User(id="fac_2", name="Prof. Vikram", email="vikram@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True),
        "fac_3": User(id="fac_3", name="Prof. Neha", email="neha@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_aiml", is_active=True),
        "fac_other": User(id="fac_other", name="Prof. Outsider", email="other@sbjit.edu", role=RoleEnum.FACULTY, department_id="dept_cse", is_active=True),
    }
    for uid, u in users.items():
        db.collection("users").document(uid).set({
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role.value,
            "department_id": u.department_id,
            "status": "ACTIVE",
            "is_active": True,
        })
    return users


def _client_for(db: _FakeDB, user: User):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: user
    return TestClient(app)


def test_hod_single_and_multiple_faculty_assignment_edit_and_removal():
    db = _FakeDB()
    users = _seed_users(db)
    deadline = (datetime.utcnow().date() + timedelta(days=7)).isoformat()

    client = _client_for(db, users["hod_1"])
    try:
        # 1. Assign multiple faculty members (including duplicate ID that should be deduped)
        res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "NAAC Accreditation File Review",
                "assigned": "Prof. Ananya",
                "assigned_id": "fac_1",
                "assignee_ids": ["fac_1", "fac_2", "fac_1", "fac_3"],
                "assignees": ["Prof. Ananya", "Prof. Vikram", "Prof. Neha"],
                "deadline": deadline,
                "priority": "High",
            },
        )
        assert res.status_code == 200
        created = res.json()
        assert created["assignee_ids"] == ["fac_1", "fac_2", "fac_3"]
        assert created["assignees"] == ["Prof. Ananya", "Prof. Vikram", "Prof. Neha"]
        assert created["assigned_id"] == "fac_1"
        assert created["assigned"] == "Prof. Ananya, Prof. Vikram, Prof. Neha"

        # 2. Remove one faculty member (fac_2) without replacing remaining ones (fac_1, fac_3)
        patch_res = client.put(
            f"/api/v1/tasks/{created['id']}",
            json={"assignee_ids": ["fac_1", "fac_3"]},
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["assignee_ids"] == ["fac_1", "fac_3"]
        assert updated["assignees"] == ["Prof. Ananya", "Prof. Neha"]
        assert updated["assigned"] == "Prof. Ananya, Prof. Neha"

        # 3. Filter by secondary assignee name in GET /tasks/
        filtered = client.get("/api/v1/tasks/", params={"assigned_to": "Neha"}).json()
        assert any(t["id"] == created["id"] for t in filtered)

        # 4. Backward compatibility: single assigned_id without assignee_ids still works
        single_res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Legacy Single Faculty Task",
                "assigned": "Prof. Vikram",
                "assigned_id": "fac_2",
                "deadline": deadline,
                "priority": "Medium",
            },
        )
        assert single_res.status_code == 200
        single_task = single_res.json()
        assert single_task["assignee_ids"] == ["fac_2"]
        assert single_task["assignees"] == ["Prof. Vikram"]
        assert single_task["assigned"] == "Prof. Vikram"

        # 5. HOD still blocked from cross-department faculty inside multi-select
        bad_dept = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Cross Dept Blocked",
                "assigned": "Prof. Ananya",
                "assignee_ids": ["fac_1", "fac_other"],
                "deadline": deadline,
            },
        )
        assert bad_dept.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Verify fac_3 (secondary assignee) also sees the multi-assigned task cleanly
    client_f3 = _client_for(db, users["fac_3"])
    try:
        f3_tasks = client_f3.get("/api/v1/tasks/").json()
        assert any(t["title"] == "NAAC Accreditation File Review" for t in f3_tasks)
    finally:
        app.dependency_overrides.clear()

    # Verify removed fac_2 does NOT see the task after removal
    client_f2 = _client_for(db, users["fac_2"])
    try:
        f2_tasks = client_f2.get("/api/v1/tasks/").json()
        assert not any(t["title"] == "NAAC Accreditation File Review" for t in f2_tasks)
        assert any(t["title"] == "Legacy Single Faculty Task" for t in f2_tasks)
    finally:
        app.dependency_overrides.clear()


def test_admin_multiple_faculty_assignment_and_edit_persistence():
    db = _FakeDB()
    users = _seed_users(db)
    deadline = (datetime.utcnow().date() + timedelta(days=10)).isoformat()

    client = _client_for(db, users["admin_1"])
    try:
        # 1. Admin assigns task to 2 faculty members initially
        res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Institutional Hackathon Coordination",
                "assigned": "Prof. Ananya, Prof. Vikram",
                "assignee_ids": ["fac_1", "fac_2"],
                "deadline": deadline,
                "priority": "High",
            },
        )
        assert res.status_code == 200
        created = res.json()
        assert created["assignee_ids"] == ["fac_1", "fac_2"]
        assert created["assignees"] == ["Prof. Ananya", "Prof. Vikram"]

        # 2. Admin adds a 3rd faculty member (plus cross-dept faculty) when editing without losing previous 2
        patch_res = client.put(
            f"/api/v1/tasks/{created['id']}",
            json={"assignee_ids": ["fac_1", "fac_2", "fac_other"]},
        )
        assert patch_res.status_code == 200
        updated = patch_res.json()
        assert updated["assignee_ids"] == ["fac_1", "fac_2", "fac_other"]
        assert updated["assignees"] == ["Prof. Ananya", "Prof. Vikram", "Prof. Outsider"]

        # 3. Re-fetch single task via GET /tasks/{id} confirms persistence
        fetched = client.get(f"/api/v1/tasks/{created['id']}").json()
        assert fetched["assignee_ids"] == ["fac_1", "fac_2", "fac_other"]
        assert "Prof. Outsider" in fetched["assigned"]

        # 4. Admin-to-Admin assignment remains blocked even inside multi-select
        bad_admin = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Invalid Admin Assign",
                "assigned": "Admin User",
                "assignee_ids": ["fac_1", "admin_1"],
                "deadline": deadline,
            },
        )
        assert bad_admin.status_code == 400
    finally:
        app.dependency_overrides.clear()

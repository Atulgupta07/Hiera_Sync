import os
from copy import deepcopy
from fastapi.testclient import TestClient

from app.auth.jwt import create_access_token
from app.auth.permissions import get_current_active_user
from app.database.session import get_db
from app.main import app
from app.models.models import RoleEnum, User
from app.utils.cache import notification_cache, unread_count_cache, user_cache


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
            if op == "array_contains":
                if not isinstance(actual, list) or value not in actual:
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
            "task_attachments": {},
            "task_attachment_chunks": {},
            "task_activity_logs": {},
            "reports": {},
            "notifications": {},
            "activity_logs": {},
            "audit_logs": {},
        }
        if initial:
            for k, v in initial.items():
                self.collections[k] = deepcopy(v)

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return _FakeCollection(self.collections[name])


def test_hod_and_admin_assign_task_faculty_chat_and_proof_upload(tmp_path, monkeypatch):
    import app.api.v1.attachments as attachments_mod

    monkeypatch.setattr(attachments_mod, "UPLOAD_DIR", str(tmp_path))
    notification_cache.clear()
    unread_count_cache.clear()

    admin_user = User(
        id="admin_1",
        email="admin@sbjit.edu.in",
        name="Principal Admin",
        role=RoleEnum.ADMIN,
        department_id="dept_aiml",
        status="ACTIVE",
    )
    hod_user = User(
        id="hod_1",
        email="hod@sbjit.edu.in",
        name="HOD AIML",
        role=RoleEnum.HOD,
        department_id="dept_aiml",
        status="ACTIVE",
    )
    fac_user = User(
        id="fac_1",
        email="fac1@sbjit.edu.in",
        name="Atul Gupta",
        role=RoleEnum.FACULTY,
        department_id="dept_aiml",
        status="ACTIVE",
    )
    fac_other = User(
        id="fac_cse",
        email="cse@sbjit.edu.in",
        name="CSE Faculty",
        role=RoleEnum.FACULTY,
        department_id="dept_cse",
        status="ACTIVE",
    )

    db = _FakeDB(
        {
            "departments": {
                "dept_aiml": {"id": "dept_aiml", "name": "CSE AI & ML", "hod_id": "hod_1"},
                "dept_cse": {"id": "dept_cse", "name": "CSE", "hod_id": "hod_cse"},
            },
            "users": {
                "admin_1": {"id": "admin_1", "name": "Principal Admin", "email": "admin@sbjit.edu.in", "role": "ADMIN", "department_id": "dept_aiml", "status": "ACTIVE"},
                "hod_1": {"id": "hod_1", "name": "HOD AIML", "email": "hod@sbjit.edu.in", "role": "HOD", "department_id": "dept_aiml", "status": "ACTIVE"},
                "fac_1": {"id": "fac_1", "name": "Atul Gupta", "email": "fac1@sbjit.edu.in", "role": "FACULTY", "department_id": "dept_aiml", "status": "ACTIVE"},
                "fac_cse": {"id": "fac_cse", "name": "CSE Faculty", "email": "cse@sbjit.edu.in", "role": "FACULTY", "department_id": "dept_cse", "status": "ACTIVE"},
            },
        }
    )

    active_user = [hod_user]
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: active_user[0]

    try:
        client = TestClient(app)

        # 1a. HOD cannot assign task to another department's faculty
        bad_res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Cross Dept Check",
                "assigned": "CSE Faculty",
                "assigned_id": "fac_cse",
                "assignee_ids": ["fac_cse"],
                "assignees": ["CSE Faculty"],
                "deadline": "2026-12-25",
                "priority": "Medium",
            },
        )
        assert bad_res.status_code == 403

        # 1b. HOD assigns task to AIML faculty
        hod_task_res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "Lab Equipment Audit",
                "assigned": "Atul Gupta",
                "assigned_id": "fac_1",
                "assignee_ids": ["fac_1"],
                "assignees": ["Atul Gupta"],
                "deadline": "2026-12-25",
                "priority": "High",
            },
        )
        assert hod_task_res.status_code == 200, hod_task_res.text
        hod_task_id = hod_task_res.json()["id"]

        # 1c. Admin assigns task directly to faculty
        active_user[0] = admin_user
        admin_task_res = client.post(
            "/api/v1/tasks/",
            json={
                "title": "NBA SSR Verification",
                "assigned": "Atul Gupta",
                "assigned_id": "fac_1",
                "assignee_ids": ["fac_1"],
                "assignees": ["Atul Gupta"],
                "deadline": "2026-12-28",
                "priority": "High",
            },
        )
        assert admin_task_res.status_code == 200, admin_task_res.text
        admin_task_id = admin_task_res.json()["id"]

        # 2. Faculty sees both HOD and Admin tasks
        active_user[0] = fac_user
        list_res = client.get("/api/v1/tasks/")
        assert list_res.status_code == 200
        returned_ids = {t["id"] for t in list_res.json()}
        assert hod_task_id in returned_ids
        assert admin_task_id in returned_ids

        # 3. Faculty chats in task discussion and mentions @HOD -> HOD gets real notification
        msg_res = client.post(
            f"/api/v1/comments/{hod_task_id}",
            json={"content": "Hi @HOD I have started the lab audit check.", "mentions": ["HOD"]},
        )
        assert msg_res.status_code == 200, msg_res.text
        assert msg_res.json()["author_id"] == "fac_1"

        hod_notifs = [n for n in db.collections["notifications"].values() if n.get("user_id") == "hod_1" and n.get("entity_id") == hod_task_id]
        assert len(hod_notifs) >= 1

        # HOD replies -> Faculty can read both messages cleanly
        active_user[0] = hod_user
        reply_res = client.post(
            f"/api/v1/comments/{hod_task_id}",
            json={"content": "Great, please attach the signed lab sheet @Atul.", "mentions": ["Atul"]},
        )
        assert reply_res.status_code == 200, reply_res.text

        active_user[0] = fac_user
        thread_res = client.get(f"/api/v1/comments/{hod_task_id}")
        assert thread_res.status_code == 200
        assert len(thread_res.json()) == 2

        # 4. Faculty uploads proof file & submits Work Report referencing it
        proof_bytes = b"%PDF-1.4\nSigned Lab Audit Proof Content\n"
        up_res = client.post(
            f"/api/v1/attachments/{hod_task_id}",
            files={"file": ("lab_audit_proof.pdf", proof_bytes, "application/pdf")},
        )
        assert up_res.status_code == 200, up_res.text
        att_doc = up_res.json()
        assert att_doc["attachment_type"] == "TASK_ATTACHMENT"

        rep_res = client.post(
            f"/api/v1/reports/tasks/{hod_task_id}/reports",
            json={
                "title": "Lab Audit Completed",
                "description": "Attached signed lab verification PDF.",
                "reported_progress": "100%",
                "attachments": [att_doc],
            },
        )
        assert rep_res.status_code == 200, rep_res.text
        assert len(rep_res.json()["attachments"]) == 1

        # 5. Simulate Render ephemeral disk wipe -> HOD can STILL download proof from Firestore chunks!
        stored_path = db.collections["task_attachments"][att_doc["id"]]["storage_path"]
        assert os.path.exists(stored_path)
        os.remove(stored_path)
        assert not os.path.exists(stored_path)

        user_cache.clear()
        hod_token = create_access_token({"sub": hod_user.email})
        dl_res = client.get(f"/api/v1/attachments/{hod_task_id}/{att_doc['id']}/download?token={hod_token}")
        assert dl_res.status_code == 200, dl_res.text
        assert dl_res.content == proof_bytes

        # Cross-dept faculty still cannot access the task proof
        active_user[0] = fac_other
        deny_res = client.get(f"/api/v1/attachments/{hod_task_id}")
        assert deny_res.status_code == 403
    finally:
        app.dependency_overrides.clear()

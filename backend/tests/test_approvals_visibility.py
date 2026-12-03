import unittest

from fastapi.testclient import TestClient

from app.auth.jwt import create_access_token
from app.database.session import get_db
from app.main import app
from app.utils.cache import user_cache


class _FakeDocSnapshot:
    def __init__(self, doc_id: str, data: dict | None):
        self.id = doc_id
        self._data = dict(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class _FakeQuery:
    def __init__(self, store: dict, filters=None, limit_n=None):
        self._store = store
        self._filters = filters or []
        self._limit_n = limit_n

    def where(self, filter=None, field_path=None, op_string=None, value=None):
        if isinstance(filter, str):
            fp, op, val = filter, field_path, op_string
        elif filter is not None:
            fp, op, val = filter.field_path, filter.op_string, filter.value
        else:
            fp, op, val = field_path, op_string, value
        return _FakeQuery(self._store, self._filters + [(fp, op, val)], self._limit_n)

    def limit(self, n: int):
        return _FakeQuery(self._store, self._filters, n)

    def stream(self):
        results = []
        for doc_id, doc_data in self._store.items():
            matched = True
            for fp, op, val in self._filters:
                if op == "==" and doc_data.get(fp) != val:
                    matched = False
                    break
            if matched:
                results.append(_FakeDocSnapshot(doc_id, doc_data))
                if self._limit_n is not None and len(results) >= self._limit_n:
                    break
        return iter(results)


class _FakeDocRef:
    def __init__(self, store: dict, doc_id: str):
        self._store = store
        self._doc_id = doc_id
        self.id = doc_id

    def get(self):
        return _FakeDocSnapshot(self._doc_id, self._store.get(self._doc_id))

    def set(self, data: dict, merge: bool = False):
        if merge and self._doc_id in self._store:
            self._store[self._doc_id].update(data)
        else:
            self._store[self._doc_id] = dict(data)

    def update(self, data: dict):
        if self._doc_id in self._store:
            self._store[self._doc_id].update(data)


class _FakeCollection:
    def __init__(self, store: dict):
        self._store = store

    def where(self, filter=None, field_path=None, op_string=None, value=None):
        return _FakeQuery(self._store).where(filter=filter, field_path=field_path, op_string=op_string, value=value)

    def limit(self, n: int):
        return _FakeQuery(self._store, limit_n=n)

    def stream(self):
        return _FakeQuery(self._store).stream()

    def document(self, doc_id: str | None = None):
        return _FakeDocRef(self._store, doc_id or f"doc_{len(self._store) + 1}")


class _FakeFirestoreDB:
    def __init__(self):
        self.collections = {
            "users": {},
            "departments": {},
            "approvals": {},
            "events": {},
            "tasks": {},
            "reports": {},
            "join_requests": {},
            "notifications": {},
            "task_activity": {},
            "calendar_history": {},
            "activity_logs": {},
        }

    def collection(self, name: str):
        return _FakeCollection(self.collections.setdefault(name, {}))


class ApprovalsVisibilityTests(unittest.TestCase):
    def setUp(self):
        user_cache.clear()
        self.fake_db = _FakeFirestoreDB()
        app.dependency_overrides[get_db] = lambda: self.fake_db
        self.client = TestClient(app)

        self.fake_db.collections["departments"]["dept_aiml_uuid"] = {
            "id": "dept_aiml_uuid",
            "name": "Machinelearning",
            "code": "8FTEOOCV",
            "hod_id": "hod_aiml",
        }
        self.fake_db.collections["users"] = {
            "hod_aiml": {
                "id": "hod_aiml",
                "name": "HOD AIML",
                "email": "hod@sbjit.edu.in",
                "role": "HOD",
                "department_id": "dept_aiml_uuid",
                "status": "ACTIVE",
            },
            "hod_cse": {
                "id": "hod_cse",
                "name": "HOD CSE",
                "email": "hodcse@sbjit.edu.in",
                "role": "HOD",
                "department_id": "dept_cse_uuid",
                "status": "ACTIVE",
            },
            "teacher_1": {
                "id": "teacher_1",
                "name": "Prof. Tanvi",
                "email": "tanvi@sbjit.edu.in",
                "role": "FACULTY",
                "department_id": "AIML",  # legacy dept token
                "status": "ACTIVE",
            },
        }

        # 1. Pending event WITHOUT an approvals doc (or legacy AIML dept token)
        self.fake_db.collections["events"]["evt_1"] = {
            "id": "evt_1",
            "title": "AI Symposium",
            "creator_id": "teacher_1",
            "creator_name": "Prof. Tanvi",
            "department_id": "AIML",
            "start_date": "2026-12-20",
            "status": "PENDING",
            "requires_approval": True,
            "priority": "High",
            "created_at": "2026-12-03T10:00:00",
        }

        # 2. Task awaiting completion approval (status Awaiting Approval, no approvals doc)
        self.fake_db.collections["tasks"]["tsk_comp_1"] = {
            "id": "tsk_comp_1",
            "title": "NBA File Review",
            "assigned": "Prof. Tanvi",
            "assigned_id": "teacher_1",
            "creator_id": "hod_aiml",
            "creator_role": "HOD",
            "department_id": "dept_aiml_uuid",
            "status": "Awaiting Approval",
            "progress": "0%",
            "reported_progress": "100%",
            "verification_status": "PENDING",
            "priority": "High",
            "created_at": "2026-12-03T11:00:00",
        }

        # 3. Submitted work report
        self.fake_db.collections["reports"]["rep_1"] = {
            "id": "rep_1",
            "task_id": "tsk_comp_1",
            "faculty_id": "teacher_1",
            "faculty_name": "Prof. Tanvi",
            "department_id": "dept_aiml_uuid",
            "title": "Completed NBA File",
            "description": "Uploaded all evidence",
            "reported_progress": "100%",
            "status": "SUBMITTED",
            "created_at": "2026-12-03T12:00:00",
        }

        # 4. Pending task creation approval in approvals collection
        self.fake_db.collections["tasks"]["tsk_new_1"] = {
            "id": "tsk_new_1",
            "title": "Student Lab Prep",
            "assigned": "Student",
            "assigned_id": "stud_1",
            "creator_id": "teacher_1",
            "department_id": "dept_aiml_uuid",
            "approval_status": "PENDING",
            "status": "Pending Approval",
            "is_active": False,
        }
        self.fake_db.collections["approvals"]["app_tsk_new_1"] = {
            "id": "app_tsk_new_1",
            "title": "Task Approval: Student Lab Prep",
            "requested": "Prof. Tanvi",
            "assigned": "HOD AIML",
            "requester_id": "teacher_1",
            "approver_id": "other_hod_id",  # even if another HOD ID was set in same dept
            "department_id": "dept_aiml_uuid",
            "task_id": "tsk_new_1",
            "item_type": "TASK",
            "priority": "Medium",
            "status": "Pending",
            "created_at": "2026-12-03T09:00:00",
        }

    def tearDown(self):
        app.dependency_overrides.clear()
        user_cache.clear()

    def _auth_header(self, email: str):
        token = create_access_token({"sub": email})
        return {"Authorization": f"Bearer {token}"}

    def test_hod_sees_all_pending_approvals_including_events_tasks_and_reports(self):
        resp = self.client.get("/api/v1/approvals/", headers=self._auth_header("hod@sbjit.edu.in"))
        self.assertEqual(resp.status_code, 200)
        items = resp.json()
        ids = {i["id"] for i in items}
        self.assertIn("evt_pending_evt_1", ids)
        self.assertIn("tsk_verify_tsk_comp_1", ids)
        self.assertIn("rep_pending_rep_1", ids)
        self.assertIn("app_tsk_new_1", ids)
        self.assertTrue(all(i["status"] == "Pending" for i in items))

    def test_other_department_hod_does_not_see_aiml_pending_items(self):
        resp = self.client.get("/api/v1/approvals/", headers=self._auth_header("hodcse@sbjit.edu.in"))
        self.assertEqual(resp.status_code, 200)
        items = resp.json()
        ids = {i["id"] for i in items}
        self.assertNotIn("evt_pending_evt_1", ids)
        self.assertNotIn("tsk_verify_tsk_comp_1", ids)
        self.assertNotIn("app_tsk_new_1", ids)

    def test_hod_can_approve_synthesized_event_and_task_completion(self):
        # Approve calendar event
        ev_resp = self.client.put(
            "/api/v1/approvals/evt_pending_evt_1/approve",
            headers=self._auth_header("hod@sbjit.edu.in"),
        )
        self.assertEqual(ev_resp.status_code, 200)
        self.assertEqual(ev_resp.json()["status"], "Approved")
        self.assertEqual(self.fake_db.collections["events"]["evt_1"]["status"], "UPCOMING")
        self.assertFalse(self.fake_db.collections["events"]["evt_1"]["requires_approval"])

        # Approve task completion
        t_resp = self.client.put(
            "/api/v1/approvals/tsk_verify_tsk_comp_1/approve",
            headers=self._auth_header("hod@sbjit.edu.in"),
        )
        self.assertEqual(t_resp.status_code, 200)
        self.assertEqual(t_resp.json()["status"], "Approved")
        self.assertEqual(self.fake_db.collections["tasks"]["tsk_comp_1"]["status"], "COMPLETED")
        self.assertEqual(self.fake_db.collections["tasks"]["tsk_comp_1"]["verification_status"], "APPROVED")

    def test_rejecting_task_approval_syncs_task_status(self):
        rj_resp = self.client.put(
            "/api/v1/approvals/app_tsk_new_1/reject",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"comments": "Needs revised deadline"},
        )
        self.assertEqual(rj_resp.status_code, 200)
        self.assertEqual(rj_resp.json()["status"], "Rejected")
        self.assertEqual(self.fake_db.collections["tasks"]["tsk_new_1"]["approval_status"], "REJECTED")
        self.assertFalse(self.fake_db.collections["tasks"]["tsk_new_1"]["is_active"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

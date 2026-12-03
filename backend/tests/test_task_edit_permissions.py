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
            "tasks": {},
            "approvals": {},
            "task_activity": {},
            "audit_logs": {},
            "calendar_history": {},
            "activity_logs": {},
            "notifications": {},
        }

    def collection(self, name: str):
        return _FakeCollection(self.collections.setdefault(name, {}))


class TaskEditPermissionsTests(unittest.TestCase):
    def setUp(self):
        user_cache.clear()
        self.fake_db = _FakeFirestoreDB()
        app.dependency_overrides[get_db] = lambda: self.fake_db
        self.client = TestClient(app)

        self.fake_db.collections["users"] = {
            "admin_1": {
                "id": "admin_1",
                "name": "Admin User",
                "email": "admin@sbjit.edu.in",
                "role": "ADMIN",
                "department_id": "dept_aiml",
                "status": "ACTIVE",
            },
            "hod_1": {
                "id": "hod_1",
                "name": "HOD AIML",
                "email": "hod@sbjit.edu.in",
                "role": "HOD",
                "department_id": "dept_aiml",
                "status": "ACTIVE",
            },
            "hod_other": {
                "id": "hod_other",
                "name": "HOD CSE",
                "email": "hodcse@sbjit.edu.in",
                "role": "HOD",
                "department_id": "dept_cse",
                "status": "ACTIVE",
            },
            "teacher_1": {
                "id": "teacher_1",
                "name": "Prof. Tanvi",
                "email": "tanvi@sbjit.edu.in",
                "role": "FACULTY",
                "department_id": "dept_aiml",
                "status": "ACTIVE",
            },
            "student_1": {
                "id": "student_1",
                "name": "Student Rep",
                "email": "student@sbjit.edu.in",
                "role": "STUDENT",
                "department_id": "dept_aiml",
                "status": "ACTIVE",
            },
        }

        # Task 1: Admin-created task with wrong year 2005
        self.fake_db.collections["tasks"]["task_admin"] = {
            "id": "task_admin",
            "title": "academic calender",
            "assigned": "TANVI BEER",
            "assigned_id": "teacher_1",
            "creator_id": "admin_1",
            "creator_name": "Admin User",
            "creator_role": "ADMIN",
            "department_id": "dept_aiml",
            "start_date": "2005-12-12",
            "deadline": "2005-12-13",
            "priority": "High",
            "status": "Pending",
            "progress": "0%",
            "approval_status": "NOT_REQUIRED",
            "is_active": True,
        }

        # Task 2: Admin task assigned directly to HOD
        self.fake_db.collections["tasks"]["task_admin_to_hod"] = {
            "id": "task_admin_to_hod",
            "title": "NBA Audit",
            "assigned": "HOD AIML",
            "assigned_id": "hod_1",
            "creator_id": "admin_1",
            "creator_name": "Admin User",
            "creator_role": "ADMIN",
            "department_id": "dept_aiml",
            "start_date": "2026-12-10",
            "deadline": "2026-12-20",
            "priority": "High",
            "status": "Pending",
            "progress": "0%",
            "approval_status": "NOT_REQUIRED",
            "is_active": True,
        }

        # Task 3: Teacher-created task BEFORE HOD approval
        self.fake_db.collections["tasks"]["task_teacher_pending"] = {
            "id": "task_teacher_pending",
            "title": "Lab Submission",
            "assigned": "Student Rep",
            "assigned_id": "student_1",
            "creator_id": "teacher_1",
            "creator_name": "Prof. Tanvi",
            "creator_role": "FACULTY",
            "department_id": "dept_aiml",
            "start_date": "2026-12-10",
            "deadline": "2026-12-15",
            "priority": "Medium",
            "status": "Pending Approval",
            "progress": "0%",
            "approval_status": "PENDING",
            "approval_id": "app_tsk_1",
            "is_active": False,
        }
        self.fake_db.collections["approvals"]["app_tsk_1"] = {
            "id": "app_tsk_1",
            "title": "Task Approval: Lab Submission",
            "priority": "Medium",
            "status": "Pending",
            "task_id": "task_teacher_pending",
        }

        # Task 4: Teacher-created task AFTER HOD approval
        self.fake_db.collections["tasks"]["task_teacher_approved"] = {
            "id": "task_teacher_approved",
            "title": "Approved Assignment",
            "assigned": "Student Rep",
            "assigned_id": "student_1",
            "creator_id": "teacher_1",
            "creator_name": "Prof. Tanvi",
            "creator_role": "FACULTY",
            "department_id": "dept_aiml",
            "start_date": "2026-12-10",
            "deadline": "2026-12-15",
            "priority": "Medium",
            "status": "TODO",
            "progress": "0%",
            "approval_status": "APPROVED",
            "is_active": True,
        }

    def tearDown(self):
        app.dependency_overrides.clear()
        user_cache.clear()

    def _auth_header(self, email: str):
        token = create_access_token({"sub": email})
        return {"Authorization": f"Bearer {token}"}

    def test_admin_can_edit_dates_and_recalculates_risk(self):
        resp = self.client.put(
            "/api/v1/tasks/task_admin",
            headers=self._auth_header("admin@sbjit.edu.in"),
            json={
                "start_date": "2026-12-12",
                "deadline": "2026-12-20",
                "reschedule_reason": "Corrected year from 2005 to 2026",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["start_date"], "2026-12-12")
        self.assertEqual(body["deadline"], "2026-12-20")
        self.assertLess(body["risk_score"], 100)
        history_entries = list(self.fake_db.collections["calendar_history"].values())
        self.assertTrue(len(history_entries) >= 1)
        self.assertEqual(history_entries[0]["action"], "RESCHEDULED")

    def test_hod_can_edit_department_task_but_not_admin_directive_to_self_or_other_dept(self):
        # Allowed on department task
        resp = self.client.put(
            "/api/v1/tasks/task_admin",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"deadline": "2026-12-18"},
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["deadline"], "2026-12-18")

        # Forbidden on Admin directive assigned directly to the HOD
        denied_self = self.client.put(
            "/api/v1/tasks/task_admin_to_hod",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"deadline": "2026-12-25"},
        )
        self.assertEqual(denied_self.status_code, 403)

        # Forbidden for HOD from a different department
        denied_other = self.client.put(
            "/api/v1/tasks/task_admin",
            headers=self._auth_header("hodcse@sbjit.edu.in"),
            json={"deadline": "2026-12-25"},
        )
        self.assertEqual(denied_other.status_code, 403)

    def test_teacher_can_edit_before_approval_and_syncs_approval(self):
        resp = self.client.put(
            "/api/v1/tasks/task_teacher_pending",
            headers=self._auth_header("tanvi@sbjit.edu.in"),
            json={
                "title": "Lab Submission Revised",
                "start_date": "2026-12-11",
                "deadline": "2026-12-18",
                "priority": "High",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["title"], "Lab Submission Revised")
        self.assertEqual(body["deadline"], "2026-12-18")
        # Linked pending approval should stay synced
        linked_app = self.fake_db.collections["approvals"]["app_tsk_1"]
        self.assertEqual(linked_app["title"], "Task Approval: Lab Submission Revised")
        self.assertEqual(linked_app["priority"], "High")

    def test_teacher_cannot_edit_after_approval(self):
        resp = self.client.put(
            "/api/v1/tasks/task_teacher_approved",
            headers=self._auth_header("tanvi@sbjit.edu.in"),
            json={"deadline": "2026-12-25"},
        )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("approved", resp.json()["detail"].lower())

    def test_deadline_before_start_date_rejected(self):
        resp = self.client.put(
            "/api/v1/tasks/task_admin",
            headers=self._auth_header("admin@sbjit.edu.in"),
            json={"start_date": "2026-12-20", "deadline": "2026-12-10"},
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("earlier than start date", resp.json()["detail"].lower())

    def test_hod_approval_milestone_and_final_completion(self):
        self.fake_db.collections["tasks"]["task_hod_to_teacher"] = {
            "id": "task_hod_to_teacher",
            "title": "Open day notice circulate",
            "assigned": "Prof. Tanvi",
            "assigned_id": "teacher_1",
            "creator_id": "hod_1",
            "creator_name": "HOD AIML",
            "creator_role": "HOD",
            "department_id": "dept_aiml",
            "start_date": "2026-12-12",
            "deadline": "2026-12-14",
            "priority": "High",
            "status": "Pending",
            "progress": "0%",
            "reported_progress": "50%",
            "verification_status": "PENDING",
            "approval_status": "NOT_REQUIRED",
            "is_active": True,
        }

        # 1. Approve 50% milestone
        m_resp = self.client.post(
            "/api/v1/tasks/task_hod_to_teacher/review",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"decision": "APPROVE", "remarks": "Milestone verified"},
        )
        self.assertEqual(m_resp.status_code, 200)
        m_body = m_resp.json()
        self.assertEqual(m_body["verification_status"], "APPROVED")
        self.assertEqual(m_body["verified_progress"], "50%")
        self.assertEqual(m_body["status"], "IN_PROGRESS")

        # 2. Approve final completion (without higher pending claim -> marks 100% COMPLETED)
        f_resp = self.client.post(
            "/api/v1/tasks/task_hod_to_teacher/review",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"decision": "APPROVE", "remarks": "Final completion approved"},
        )
        self.assertEqual(f_resp.status_code, 200)
        f_body = f_resp.json()
        self.assertEqual(f_body["verification_status"], "APPROVED")
        self.assertEqual(f_body["verified_progress"], "100%")
        self.assertEqual(f_body["status"], "COMPLETED")

    def test_hod_approving_pending_teacher_task_activates_it(self):
        resp = self.client.post(
            "/api/v1/tasks/task_teacher_pending/review",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={"decision": "APPROVE", "remarks": "Approved for student"},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["approval_status"], "APPROVED")
        self.assertEqual(body["verification_status"], "APPROVED")
        self.assertTrue(body["is_active"])
        self.assertEqual(body["status"], "TODO")
        self.assertEqual(self.fake_db.collections["approvals"]["app_tsk_1"]["status"], "Approved")

    def test_new_and_legacy_unapproved_tasks_never_default_to_verified_approved(self):
        # 1. HOD creating a new task must not default verification_status to APPROVED
        create_resp = self.client.post(
            "/api/v1/tasks/",
            headers=self._auth_header("hod@sbjit.edu.in"),
            json={
                "title": "cae timetable",
                "assigned": "Prof. Tanvi",
                "assigned_id": "teacher_1",
                "deadline": "2026-12-17",
                "priority": "High",
            },
        )
        self.assertEqual(create_resp.status_code, 200)
        created = create_resp.json()
        self.assertEqual(created["status"], "Pending")
        self.assertEqual(created["verification_status"], "NOT_SUBMITTED")

        # 2. Teacher creating a student task awaiting HOD approval must not be verification_status=APPROVED
        t_resp = self.client.post(
            "/api/v1/tasks/",
            headers=self._auth_header("tanvi@sbjit.edu.in"),
            json={
                "title": "Lab Quiz",
                "assigned": "Student Rep",
                "assigned_id": "student_1",
                "deadline": "2026-12-19",
                "priority": "Medium",
            },
        )
        self.assertEqual(t_resp.status_code, 200)
        t_created = t_resp.json()
        self.assertEqual(t_created["status"], "Pending Approval")
        self.assertEqual(t_created["approval_status"], "PENDING")
        self.assertEqual(t_created["verification_status"], "NOT_SUBMITTED")

        # 3. Legacy unapproved task already saved with verification_status='APPROVED' and 0% progress is normalized
        self.fake_db.collections["tasks"]["legacy_cae"] = {
            "id": "legacy_cae",
            "title": "cae timetable",
            "assigned": "Prof. Tanvi",
            "assigned_id": "teacher_1",
            "creator_id": "hod_1",
            "creator_role": "HOD",
            "department_id": "dept_aiml",
            "deadline": "2026-12-17",
            "priority": "High",
            "status": "Pending",
            "progress": "0%",
            "verified_progress": "0%",
            "verification_status": "APPROVED",
            "approval_status": "NOT_REQUIRED",
            "is_active": True,
        }
        list_resp = self.client.get("/api/v1/tasks/", headers=self._auth_header("hod@sbjit.edu.in"))
        self.assertEqual(list_resp.status_code, 200)
        by_id = {item["id"]: item for item in list_resp.json()}
        self.assertEqual(by_id["legacy_cae"]["verification_status"], "NOT_SUBMITTED")


if __name__ == "__main__":
    unittest.main(verbosity=2)

import smtplib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.auth.password import get_password_hash, verify_password
from app.config.settings import settings
from app.database.session import get_db
from app.main import app
from app.services.email_service import EmailService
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
        if filter is not None:
            fp = filter.field_path
            op = filter.op_string
            val = filter.value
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

    def get(self):
        return _FakeDocSnapshot(self._doc_id, self._store.get(self._doc_id))

    def set(self, data: dict):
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
            "join_requests": {},
            "departments": {},
            "activity_logs": {},
        }

    def collection(self, name: str):
        return _FakeCollection(self.collections.setdefault(name, {}))


class AuthFlowTests(unittest.TestCase):
    def setUp(self):
        user_cache.clear()
        self.fake_db = _FakeFirestoreDB()
        app.dependency_overrides[get_db] = lambda: self.fake_db
        self.client = TestClient(app)

        # Seed representative existing users (bcrypt hashes, roles, statuses)
        self.faculty_pw = "Faculty@123"
        self.hod_pw = "Hod@12345"
        self.admin_pw = "Admin@123"
        self.pending_pw = "Pending@123"
        self.inactive_pw = "Inactive@123"
        self.legacy_pw = "Legacy@123"

        self.fake_db.collections["users"]["uid_faculty"] = {
            "id": "uid_faculty",
            "name": "Prof. Faculty",
            "email": "faculty@sbjit.edu.in",
            "hashed_password": get_password_hash(self.faculty_pw),
            "role": "FACULTY",
            "department_id": "dept_aiml",
            "status": "ACTIVE",
            "email_verified": True,
        }
        self.fake_db.collections["users"]["uid_teacher"] = {
            "id": "uid_teacher",
            "name": "Prof. Teacher",
            "email": "teacher@sbjit.edu.in",
            "hashed_password": get_password_hash(self.faculty_pw),
            "role": "Teacher",  # mixed-case role compatibility
            "department_id": "dept_aiml",
            "status": "ACTIVE",
            "email_verified": True,
        }
        self.fake_db.collections["users"]["uid_hod"] = {
            "id": "uid_hod",
            "name": "Dr. HOD",
            "email": "hod@sbjit.edu.in",
            "hashed_password": get_password_hash(self.hod_pw),
            "role": "HOD",
            "department_id": "dept_aiml",
            "status": "ACTIVE",
            "email_verified": True,
        }
        self.fake_db.collections["users"]["uid_admin"] = {
            "id": "uid_admin",
            "name": "Admin User",
            "email": "admin@sbjit.edu.in",
            "hashed_password": get_password_hash(self.admin_pw),
            "role": "ADMIN",
            "department_id": "dept_aiml",
            "status": "ACTIVE",
            "email_verified": True,
        }
        self.fake_db.collections["users"]["uid_pending"] = {
            "id": "uid_pending",
            "name": "Pending User",
            "email": "pending@sbjit.edu.in",
            "hashed_password": get_password_hash(self.pending_pw),
            "role": "FACULTY",
            "department_id": None,
            "status": "PENDING",
            "email_verified": False,
        }
        self.fake_db.collections["users"]["uid_inactive"] = {
            "id": "uid_inactive",
            "name": "Inactive User",
            "email": "inactive@sbjit.edu.in",
            "hashed_password": get_password_hash(self.inactive_pw),
            "role": "FACULTY",
            "department_id": "dept_aiml",
            "status": "INACTIVE",
            "email_verified": True,
        }
        self.fake_db.collections["users"]["uid_legacy"] = {
            "id": "uid_legacy",
            "name": "Legacy Mixed Case",
            "email": "Legacy.User@sbjit.edu.in",
            "hashed_password": get_password_hash(self.legacy_pw),
            "role": "Faculty",
            "department_id": "dept_aiml",
            "status": "ACTIVE",
        }

    def tearDown(self):
        app.dependency_overrides.clear()
        user_cache.clear()

    def test_1_correct_email_and_password_with_normalization(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "  Faculty@SBJIT.EDU.IN ",
                "password": self.faculty_pw,
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertIn("access_token", body)
        self.assertEqual(body["user"]["email"], "faculty@sbjit.edu.in")
        self.assertEqual(body["user"]["role"], "FACULTY")

        # Verify JWT works on /me
        me_resp = self.client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        self.assertEqual(me_resp.status_code, 200)
        self.assertEqual(me_resp.json()["id"], "uid_faculty")

    def test_2_correct_email_incorrect_password(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "faculty@sbjit.edu.in",
                "password": "WrongPassword!",
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["detail"], "Incorrect email or password")

    def test_3_unregistered_email_returns_generic_401(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "nobody@sbjit.edu.in",
                "password": "SomePassword123",
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(resp.status_code, 401)
        self.assertEqual(resp.json()["detail"], "Incorrect email or password")

    def test_4_faculty_and_teacher_role_variants_and_restrictions(self):
        # TEACHER role logs in under Faculty / Staff label
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "teacher@sbjit.edu.in",
                "password": self.faculty_pw,
                "account_type": "Faculty / Staff (Teacher)",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user"]["role"], "TEACHER")

        # Faculty cannot log in as HOD or ADMIN
        denied = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "faculty@sbjit.edu.in",
                "password": self.faculty_pw,
                "account_type": "HOD",
            },
        )
        self.assertEqual(denied.status_code, 403)

    def test_5_hod_account_login_and_restriction(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "hod@sbjit.edu.in",
                "password": self.hod_pw,
                "account_type": "HOD",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user"]["role"], "HOD")

        # HOD cannot bypass into ADMIN account type
        denied = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "hod@sbjit.edu.in",
                "password": self.hod_pw,
                "account_type": "ADMIN",
            },
        )
        self.assertEqual(denied.status_code, 403)

    def test_6_admin_account_login_and_restriction(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@sbjit.edu.in",
                "password": self.admin_pw,
                "account_type": "Administrator",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user"]["role"], "ADMIN")

        # Admin cannot log in under FACULTY type
        denied = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@sbjit.edu.in",
                "password": self.admin_pw,
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(denied.status_code, 403)

    def test_7_pending_account_login_and_active_route_guard(self):
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "pending@sbjit.edu.in",
                "password": self.pending_pw,
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["user"]["status"], "PENDING")

        # Accessing an active-only endpoint (e.g., list employees) returns clear pending message
        emp_resp = self.client.get(
            "/api/v1/auth/employees",
            headers={"Authorization": f"Bearer {body['access_token']}"},
        )
        self.assertEqual(emp_resp.status_code, 403)
        self.assertIn("pending approval", emp_resp.json()["detail"].lower())

    def test_8_inactive_account_rejected_only_after_password_check(self):
        # Wrong password on inactive user should NOT leak inactive status
        wrong_pw = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "inactive@sbjit.edu.in",
                "password": "WrongPassword",
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(wrong_pw.status_code, 401)
        self.assertEqual(wrong_pw.json()["detail"], "Incorrect email or password")

        # Correct password on inactive user returns clear inactive message
        right_pw = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "inactive@sbjit.edu.in",
                "password": self.inactive_pw,
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(right_pw.status_code, 403)
        self.assertIn("inactive", right_pw.json()["detail"].lower())

    def test_9a_registration_email_delivery_failure_does_not_mark_verified(self):
        with patch("app.api.v1.auth.firebase_auth.create_user") as mock_create, \
             patch("app.api.v1.auth.firebase_auth.generate_email_verification_link", return_value="https://example.com/verify"), \
             patch("app.services.email_service.smtplib.SMTP", side_effect=smtplib.SMTPServerDisconnected("Connection unexpectedly closed")), \
             patch.object(settings, "SMTP_EMAIL", "sender@sbjit.edu.in"), \
             patch.object(settings, "SMTP_PASSWORD", "app-secret-value"):
            mock_create.return_value = SimpleNamespace(uid="uid_new_1")
            resp = self.client.post(
                "/api/v1/auth/register",
                json={
                    "name": "New Faculty",
                    "email": "  New.User@SBJIT.EDU.IN ",
                    "password": "StrongPassword@123",
                    "role": "FACULTY",
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["email"], "new.user@sbjit.edu.in")
        self.assertFalse(data["email_verified"])
        self.assertFalse(data["email_verification_sent"])
        self.assertIn("could not send the verification email", data["message"].lower())
        # Ensure persisted record also keeps email_verified=False and hashes password cleanly
        saved = self.fake_db.collections["users"]["uid_new_1"]
        self.assertFalse(saved["email_verified"])
        self.assertTrue(verify_password("StrongPassword@123", saved["hashed_password"]))

    def test_9b_login_blocked_when_email_verification_required_and_unverified(self):
        with patch.object(settings, "REQUIRE_EMAIL_VERIFICATION", True), \
             patch("app.api.v1.auth.firebase_auth.get_user", return_value=SimpleNamespace(email_verified=False)):
            resp = self.client.post(
                "/api/v1/auth/login",
                json={
                    "email": "pending@sbjit.edu.in",
                    "password": self.pending_pw,
                    "account_type": "FACULTY",
                },
            )
        self.assertEqual(resp.status_code, 403)
        self.assertIn("email verification required", resp.json()["detail"].lower())

    def test_10_existing_legacy_user_compatibility_and_safe_password_edge_cases(self):
        # Legacy mixed-case email & role record in Firestore
        resp = self.client.post(
            "/api/v1/auth/login",
            json={
                "email": "Legacy.User@sbjit.edu.in",
                "password": self.legacy_pw,
                "account_type": "FACULTY",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["user"]["role"], "FACULTY")

        # Malformed/empty hashes must return False safely without 500
        self.assertFalse(verify_password("anything", ""))
        self.assertFalse(verify_password("anything", None))
        self.assertFalse(verify_password("anything", "not-a-bcrypt-hash"))

    def test_placeholder_smtp_credentials_are_rejected_safely(self):
        with patch.object(settings, "SMTP_EMAIL", "your_email@example.com"), \
             patch.object(settings, "SMTP_PASSWORD", "your_password"):
            result = EmailService.send_verification_email("user@sbjit.edu.in", "https://example.com/verify")
        self.assertFalse(result["sent"])
        self.assertEqual(result["code"], "SMTP_NOT_CONFIGURED")

    def test_database_connection_failure_returns_503(self):
        with patch("app.api.v1.auth.find_user_by_email", side_effect=ConnectionError("Firestore unreachable")):
            resp = self.client.post(
                "/api/v1/auth/login",
                json={
                    "email": "faculty@sbjit.edu.in",
                    "password": self.faculty_pw,
                    "account_type": "FACULTY",
                },
            )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("temporarily unavailable", resp.json()["detail"].lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)

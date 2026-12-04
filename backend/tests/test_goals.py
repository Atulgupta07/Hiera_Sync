from copy import deepcopy
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

from app.auth.permissions import get_current_active_user
from app.database.session import get_db
from app.main import app
from app.models.models import RoleEnum, User


class FakeSnapshot:
    def __init__(self, doc_id: str, data):
        self.id = doc_id
        self._data = deepcopy(data) if data is not None else None
        self.exists = data is not None

    def to_dict(self):
        return deepcopy(self._data) if self._data is not None else None


class FakeDocumentRef:
    def __init__(self, store: dict, doc_id: str):
        self._store = store
        self.id = doc_id

    def get(self):
        return FakeSnapshot(self.id, self._store.get(self.id))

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


class FakeQuery:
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
        return FakeQuery(self._store, new_filters, self._limit_count)

    def limit(self, count: int):
        return FakeQuery(self._store, self._filters, count)

    def _matches(self, doc: dict) -> bool:
        for field, op, value in self._filters:
            actual = doc.get(field)
            if op == "==":
                if actual != value:
                    return False
            elif op == "!=":
                if actual == value:
                    return False
            elif op == "in":
                if actual not in (value or []):
                    return False
            elif op == "array_contains":
                if not isinstance(actual, list) or value not in actual:
                    return False
        return True

    def stream(self):
        res = [
            FakeSnapshot(doc_id, data)
            for doc_id, data in list(self._store.items())
            if self._matches(data)
        ]
        if self._limit_count is not None:
            return res[: self._limit_count]
        return res

    def get(self):
        return self.stream()


class FakeCollection:
    def __init__(self, store: dict):
        self._store = store

    def document(self, doc_id: str):
        return FakeDocumentRef(self._store, doc_id)

    def where(self, *args, **kwargs):
        return FakeQuery(self._store).where(*args, **kwargs)

    def limit(self, count: int):
        return FakeQuery(self._store).limit(count)

    def stream(self):
        return [FakeSnapshot(doc_id, data) for doc_id, data in list(self._store.items())]

    def get(self):
        return self.stream()


class FakeDB:
    def __init__(self):
        self.collections = {
            "department_goals": {},
            "goal_milestones": {},
            "goal_proposals": {},
            "goal_checkins": {},
            "goal_evidence": {},
            "goal_activity_logs": {},
            "tasks": {},
            "events": {},
            "approvals": {},
            "files": {},
            "notifications": {},
            "users": {},
            "departments": {},
        }

    def collection(self, name: str):
        if name not in self.collections:
            self.collections[name] = {}
        return FakeCollection(self.collections[name])


def _seed_users(db: FakeDB):
    users = {
        "admin_1": User(
            id="admin_1",
            name="Principal Admin",
            email="admin@campus.edu",
            role=RoleEnum.ADMIN,
            department_id="dept_aiml",
            is_active=True,
        ),
        "hod_aiml": User(
            id="hod_aiml",
            name="Dr. Sharma (HoD AIML)",
            email="hod.aiml@campus.edu",
            role=RoleEnum.HOD,
            department_id="dept_aiml",
            is_active=True,
        ),
        "hod_cse": User(
            id="hod_cse",
            name="Dr. Rao (HoD CSE)",
            email="hod.cse@campus.edu",
            role=RoleEnum.HOD,
            department_id="dept_cse",
            is_active=True,
        ),
        "fac_1": User(
            id="fac_1",
            name="Prof. Ananya",
            email="ananya@campus.edu",
            role=RoleEnum.FACULTY,
            department_id="dept_aiml",
            is_active=True,
        ),
        "fac_2": User(
            id="fac_2",
            name="Prof. Vikram",
            email="vikram@campus.edu",
            role=RoleEnum.FACULTY,
            department_id="dept_aiml",
            is_active=True,
        ),
        "fac_cse": User(
            id="fac_cse",
            name="Prof. Meera (CSE)",
            email="meera@campus.edu",
            role=RoleEnum.FACULTY,
            department_id="dept_cse",
            is_active=True,
        ),
    }
    for uid, u in users.items():
        db.collection("users").document(uid).set({
            "id": u.id,
            "name": u.name,
            "email": u.email,
            "role": u.role.value,
            "department_id": u.department_id,
            "is_active": True,
            "status": "ACTIVE",
        })
    return users


def _with_user(db: FakeDB, user: User):
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_active_user] = lambda: user
    return TestClient(app)


def test_templates_and_official_goal_with_initial_milestones():
    db = FakeDB()
    users = _seed_users(db)
    today = datetime.utcnow().date()

    client = _with_user(db, users["hod_aiml"])
    try:
        tpl_res = client.get("/api/v1/goals/templates")
        assert tpl_res.status_code == 200
        assert len(tpl_res.json()) == 4

        create_res = client.post(
            "/api/v1/goals",
            json={
                "title": "Conduct 4 Technical Workshops",
                "description": "Hands-on AI/ML workshops for students.",
                "category": "Events and Workshops",
                "academic_year": "2026-2027",
                "semester": "Odd",
                "priority": "High",
                "start_date": today.isoformat(),
                "target_date": (today + timedelta(days=90)).isoformat(),
                "lead_faculty_id": "fac_1",
                "supporting_faculty_ids": ["fac_2"],
                "target_metric": "Workshops Conducted",
                "target_value": 4,
                "target_unit": "Workshops",
                "measurement_method": "Attendance & Feedback Reports",
                "expected_outcome": "200+ students trained",
                "initial_milestones": [
                    {
                        "title": "Speaker & Proposal Finalized",
                        "description": "Lock speakers and budget.",
                        "due_date": (today + timedelta(days=15)).isoformat(),
                        "order": 1,
                        "weight": 1.0,
                    },
                    {
                        "title": "Workshops Conducted & Report Submitted",
                        "description": "Complete sessions and archive reports.",
                        "due_date": (today + timedelta(days=60)).isoformat(),
                        "order": 2,
                        "weight": 3.0,
                    },
                ],
            },
        )
        assert create_res.status_code == 200
        goal = create_res.json()
        assert goal["lead_faculty_name"] == "Prof. Ananya"
        assert goal["supporting_faculty_names"] == ["Prof. Vikram"]
        assert len(goal["milestones"]) == 2
        assert goal["progress"] == 0.0
        assert goal["progress_pct"] == "0%"
        assert len(goal["activity_history"]) >= 1
    finally:
        app.dependency_overrides.clear()


def test_faculty_proposal_revision_resubmit_and_admin_conversion():
    db = FakeDB()
    users = _seed_users(db)
    today = datetime.utcnow().date()

    # 1. Faculty submits proposal + duplicate guard check
    client = _with_user(db, users["fac_1"])
    try:
        prop_res = client.post(
            "/api/v1/goals/proposals",
            json={
                "title": "Student AI Hackathon Series",
                "description": "Department-wide 24h AI hackathon.",
                "category": "Student Activities",
                "academic_year": "2026-2027",
                "semester": "Odd",
                "proposed_start_date": today.isoformat(),
                "proposed_target_date": (today + timedelta(days=75)).isoformat(),
                "target_metric": "Participants",
                "target_value": 50,
                "target_unit": "Students",
                "expected_outcome": "50 students build ML prototypes",
                "suggested_lead_faculty_id": "fac_1",
                "suggested_supporting_faculty_ids": ["fac_2"],
            },
        )
        assert prop_res.status_code == 200
        proposal = prop_res.json()
        assert proposal["status"] == "PENDING_REVIEW"

        # Duplicate title in same academic term is blocked cleanly
        dup_res = client.post(
            "/api/v1/goals/proposals",
            json={
                "title": "Student AI Hackathon Series",
                "description": "Duplicate attempt",
                "category": "Student Activities",
                "academic_year": "2026-2027",
                "semester": "Odd",
                "proposed_start_date": today.isoformat(),
                "proposed_target_date": (today + timedelta(days=75)).isoformat(),
            },
        )
        assert dup_res.status_code == 409

        # Faculty cannot review/approve own proposal
        self_review = client.post(
            f"/api/v1/goals/proposals/{proposal['id']}/review",
            json={"decision": "APPROVE"},
        )
        assert self_review.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Official goal does not exist yet before approval
    assert len(db.collections["department_goals"]) == 0

    # 2. HoD requests modification (requires comment)
    client = _with_user(db, users["hod_aiml"])
    try:
        bad_rev = client.post(
            f"/api/v1/goals/proposals/{proposal['id']}/review",
            json={"decision": "REQUEST_REVISION", "comments": ""},
        )
        assert bad_rev.status_code == 400

        req_rev = client.post(
            f"/api/v1/goals/proposals/{proposal['id']}/review",
            json={
                "decision": "REQUEST_REVISION",
                "comments": "Clarify evaluation rubric and industry mentors.",
            },
        )
        assert req_rev.status_code == 200
        assert req_rev.json()["status"] == "REVISION_REQUESTED"
    finally:
        app.dependency_overrides.clear()

    # 3. Faculty edits & resubmits -> returns to PENDING_REVIEW with preserved history
    client = _with_user(db, users["fac_1"])
    try:
        resub = client.patch(
            f"/api/v1/goals/proposals/{proposal['id']}",
            json={
                "description": "Department-wide 24h AI hackathon with 3 industry mentors & rubric.",
            },
        )
        assert resub.status_code == 200
        resub_data = resub.json()
        assert resub_data["status"] == "PENDING_REVIEW"
        assert len(resub_data["review_history"]) == 2
        assert resub_data["review_history"][0]["action"] == "REQUEST_REVISION"
        assert resub_data["review_history"][1]["action"] == "RESUBMITTED"
    finally:
        app.dependency_overrides.clear()

    # 4. Admin approves proposal -> converts to official goal
    client = _with_user(db, users["admin_1"])
    try:
        approve_res = client.post(
            f"/api/v1/goals/proposals/{proposal['id']}/review",
            json={
                "decision": "APPROVE",
                "comments": "Approved for Odd semester execution.",
                "lead_faculty_id": "fac_1",
                "supporting_faculty_ids": ["fac_2"],
                "priority": "High",
            },
        )
        assert approve_res.status_code == 200
        approved_prop = approve_res.json()
        assert approved_prop["status"] == "APPROVED"
        goal_id = approved_prop["converted_goal_id"]
        assert goal_id

        goal_res = client.get(f"/api/v1/goals/{goal_id}")
        assert goal_res.status_code == 200
        goal = goal_res.json()
        assert goal["source_proposal_id"] == proposal["id"]
        assert goal["created_by"] == "fac_1"
        assert goal["lead_faculty_id"] == "fac_1"
        assert goal["supporting_faculty_ids"] == ["fac_2"]
        assert len(db.collections["notifications"]) >= 1
    finally:
        app.dependency_overrides.clear()


def test_weighted_progress_overdue_health_and_tasks_events_integration():
    db = FakeDB()
    users = _seed_users(db)
    today = datetime.utcnow().date()

    client = _with_user(db, users["hod_aiml"])
    try:
        goal_res = client.post(
            "/api/v1/goals",
            json={
                "title": "Publish 3 Research Papers",
                "description": "Scopus/IEEE publications.",
                "category": "Research and Publications",
                "start_date": (today - timedelta(days=30)).isoformat(),
                "target_date": (today + timedelta(days=45)).isoformat(),
                "lead_faculty_id": "fac_1",
                "supporting_faculty_ids": ["fac_2"],
                "initial_milestones": [
                    {
                        "title": "Abstract & Outline Approved",
                        "description": "Initial milestone",
                        "due_date": (today - timedelta(days=10)).isoformat(),
                        "order": 1,
                        "weight": 1.0,
                    },
                    {
                        "title": "Paper Draft Review",
                        "description": "Overdue peer review",
                        "due_date": (today - timedelta(days=3)).isoformat(),
                        "order": 2,
                        "weight": 3.0,
                    },
                ],
            },
        )
        assert goal_res.status_code == 200
        goal = goal_res.json()
        m1 = [m for m in goal["milestones"] if m["order"] == 1][0]
        m2 = [m for m in goal["milestones"] if m["order"] == 2][0]

        # HoD marks milestone 1 completed & milestone 2 in progress -> 1.0 / (1.0 + 3.0) * 100 = 25.0
        assert client.patch(f"/api/v1/goals/{goal['id']}/milestones/{m1['id']}", json={"status": "COMPLETED"}).status_code == 200
        assert client.patch(f"/api/v1/goals/{goal['id']}/milestones/{m2['id']}", json={"status": "IN_PROGRESS"}).status_code == 200

        goal = client.get(f"/api/v1/goals/{goal['id']}").json()
        # 1.0 completed out of 4.0 total weight -> 25%
        assert goal["progress"] == 25.0
        assert goal["progress_pct"] == "25%"
        assert goal["health_status"] == "AT_RISK"
        assert any("overdue" in w.lower() for w in goal["health_warnings"])

        m2 = [m for m in goal["milestones"] if m["order"] == 2][0]
        assert m2["status"] == "OVERDUE"

        # Link/Create a calendar event from milestone 2 -> never auto-completes milestone
        evt_res = client.post(
            f"/api/v1/goals/{goal['id']}/milestones/{m2['id']}/events",
            json={
                "title": "Internal Paper Review Colloquium",
                "start_date": (today + timedelta(days=2)).isoformat(),
                "location": "Seminar Hall B",
            },
        )
        assert evt_res.status_code == 200
        evt = evt_res.json()

        # Create a linked task from milestone 2
        task_res = client.post(
            f"/api/v1/goals/{goal['id']}/milestones/{m2['id']}/tasks",
            json={
                "title": "Format IEEE manuscript PDF",
                "deadline": (today + timedelta(days=5)).isoformat(),
                "assigned_id": "fac_1",
                "priority": "High",
            },
        )
        assert task_res.status_code == 200
        task = task_res.json()
        assert task["goal_id"] == goal["id"]
        assert task["milestone_id"] == m2["id"]

        updated_goal = client.get(f"/api/v1/goals/{goal['id']}").json()
        assert updated_goal["progress"] == 25.0  # Calendar event did NOT mark milestone complete
        assert updated_goal["linked_events_count"] == 1
        assert updated_goal["linked_tasks_count"] == 1
        assert evt["id"] in [e["id"] for e in updated_goal["linked_events"]]
        assert task["id"] in [t["id"] for t in updated_goal["linked_tasks"]]
    finally:
        app.dependency_overrides.clear()


def test_evidence_verification_and_completion_governance():
    db = FakeDB()
    users = _seed_users(db)
    today = datetime.utcnow().date()

    # Seed goal with 1 milestone led by fac_1
    client = _with_user(db, users["hod_aiml"])
    goal = client.post(
        "/api/v1/goals",
        json={
            "title": "Achieve 90% Syllabus Completion",
            "description": "Track unit progress.",
            "start_date": today.isoformat(),
            "target_date": (today + timedelta(days=60)).isoformat(),
            "lead_faculty_id": "fac_1",
            "supporting_faculty_ids": ["fac_2"],
            "initial_milestones": [
                {
                    "title": "Complete Units 1-5 & Submit Audit",
                    "description": "All units covered",
                    "due_date": (today + timedelta(days=30)).isoformat(),
                    "order": 1,
                    "weight": 1.0,
                }
            ],
        },
    ).json()
    m_id = goal["milestones"][0]["id"]
    app.dependency_overrides.clear()

    # Faculty checks in, cannot self-complete milestone or goal directly, submits evidence
    client = _with_user(db, users["fac_1"])
    try:
        chk = client.post(
            f"/api/v1/goals/{goal['id']}/checkins",
            json={"milestone_id": m_id, "message": "Completed Units 1-5 with lab demos."},
        )
        assert chk.status_code == 200

        # Blocked from directly completing milestone
        direct_ms = client.patch(
            f"/api/v1/goals/{goal['id']}/milestones/{m_id}",
            json={"status": "COMPLETED"},
        )
        assert direct_ms.status_code == 403

        # Blocked from directly completing official goal
        direct_goal = client.patch(
            f"/api/v1/goals/{goal['id']}",
            json={"status": "COMPLETED"},
        )
        assert direct_goal.status_code == 403

        ev_res = client.post(
            f"/api/v1/goals/{goal['id']}/evidence",
            json={
                "milestone_id": m_id,
                "evidence_type": "DOCUMENT",
                "title": "Syllabus Completion Audit Sheet",
                "file_url": "/uploads/audit.pdf",
                "filename": "audit.pdf",
                "submit_for_verification": True,
            },
        )
        assert ev_res.status_code == 200
        ev = ev_res.json()

        # Faculty cannot verify own evidence
        self_ev = client.post(
            f"/api/v1/goals/{goal['id']}/evidence/{ev['id']}/review",
            json={"decision": "APPROVE"},
        )
        assert self_ev.status_code == 403
    finally:
        app.dependency_overrides.clear()

    # Admin verifies evidence -> milestone becomes COMPLETED & progress reaches 100%, yet goal stays open until verified
    client = _with_user(db, users["admin_1"])
    try:
        ver_ev = client.post(
            f"/api/v1/goals/{goal['id']}/evidence/{ev['id']}/review",
            json={"decision": "APPROVE", "comments": "Verified audit log."},
        )
        assert ver_ev.status_code == 200
        assert ver_ev.json()["status"] == "APPROVED"

        mid_goal = client.get(f"/api/v1/goals/{goal['id']}").json()
        assert mid_goal["progress"] == 100.0
        assert mid_goal["status"] != "COMPLETED"  # Completion requires verification!
    finally:
        app.dependency_overrides.clear()

    # Lead faculty requests final goal completion -> Admin approves -> Archived
    client = _with_user(db, users["fac_1"])
    req_comp = client.post(
        f"/api/v1/goals/{goal['id']}/request-completion",
        json={"notes": "All syllabus audit deliverables verified."},
    )
    assert req_comp.status_code == 200
    assert req_comp.json()["completion_requested"] is True
    assert req_comp.json()["status"] == "PENDING_COMPLETION"
    app.dependency_overrides.clear()

    client = _with_user(db, users["admin_1"])
    try:
        final_res = client.post(
            f"/api/v1/goals/{goal['id']}/verify-completion",
            json={"decision": "APPROVE", "comments": "Closed cleanly."},
        )
        assert final_res.status_code == 200
        final_goal = final_res.json()
        assert final_goal["status"] == "COMPLETED"
        assert final_goal["health_status"] == "COMPLETED"

        arch_res = client.post(f"/api/v1/goals/{goal['id']}/archive")
        assert arch_res.status_code == 200
        assert arch_res.json()["is_archived"] is True
    finally:
        app.dependency_overrides.clear()


def test_cross_department_isolation_and_admin_authority():
    db = FakeDB()
    users = _seed_users(db)

    db.collection("department_goals").document("g_cse").set({
        "id": "g_cse",
        "title": "CSE Accreditation Goal",
        "description": "NAAC criteria 3 for CSE",
        "category": "Department Development",
        "priority": "High",
        "department_id": "dept_cse",
        "owner_id": "hod_cse",
        "lead_faculty_id": "fac_cse",
        "supporting_faculty_ids": [],
        "start_date": "2026-07-01",
        "target_date": "2026-12-01",
        "status": "IN_PROGRESS",
        "is_archived": False,
        "created_at": "2026-07-01T00:00:00",
        "updated_at": "2026-07-01T00:00:00",
    })

    # AIML HoD and AIML Faculty are blocked from CSE goal
    for outsider in (users["hod_aiml"], users["fac_1"]):
        client = _with_user(db, outsider)
        try:
            assert client.get("/api/v1/goals/g_cse").status_code == 403
            assert client.patch("/api/v1/goals/g_cse", json={"title": "Hijack"}).status_code == 403
            assert client.post(
                "/api/v1/goals/g_cse/checkins",
                json={"message": "Unauthorized update"},
            ).status_code == 403
            assert client.delete("/api/v1/goals/g_cse").status_code == 403
        finally:
            app.dependency_overrides.clear()

    # Admin can view & manage authorized scope
    client = _with_user(db, users["admin_1"])
    try:
        assert client.get("/api/v1/goals/g_cse").status_code == 200
        assert client.patch("/api/v1/goals/g_cse", json={"priority": "Medium"}).status_code == 200
        assert client.delete("/api/v1/goals/g_cse").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_faculty_and_teacher_cannot_create_official_goal():
    db = FakeDB()
    users = _seed_users(db)
    teacher_user = User(
        id="teach_1",
        name="Prof. Teacher",
        email="teacher@campus.edu",
        role=RoleEnum.TEACHER,
        department_id="dept_aiml",
        is_active=True,
    )
    today = datetime.utcnow().date()

    for non_manager in (users["fac_1"], teacher_user):
        client = _with_user(db, non_manager)
        try:
            create_res = client.post(
                "/api/v1/goals",
                json={
                    "title": "Unauthorized Direct Goal",
                    "description": "Faculty should not create official goals directly.",
                    "start_date": today.isoformat(),
                    "target_date": (today + timedelta(days=30)).isoformat(),
                },
            )
            assert create_res.status_code == 403
        finally:
            app.dependency_overrides.clear()

    assert len(db.collections["department_goals"]) == 0


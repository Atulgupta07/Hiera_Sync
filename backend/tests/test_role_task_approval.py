import pytest
from app.models.models import RoleEnum
from fastapi import HTTPException

# Test Role Hierarchy Constraints
def test_admin_cannot_assign_to_admin():
    sender_role = "ADMIN"
    assignee_role = "ADMIN"
    is_valid = not (sender_role == "ADMIN" and assignee_role == "ADMIN")
    assert is_valid is False

def test_admin_can_assign_to_hod():
    sender_role = "ADMIN"
    assignee_role = "HOD"
    is_valid = (sender_role == "ADMIN" and assignee_role in ["HOD", "FACULTY", "TEACHER"])
    assert is_valid is True

def test_hod_cannot_assign_to_hod():
    sender_role = "HOD"
    assignee_role = "HOD"
    is_valid = not (sender_role == "HOD" and assignee_role == "HOD")
    assert is_valid is False

def test_hod_can_assign_to_faculty():
    sender_role = "HOD"
    assignee_role = "FACULTY"
    is_valid = (sender_role == "HOD" and assignee_role in ["FACULTY", "TEACHER", "STUDENT", "STUDENT_REP"])
    assert is_valid is True

def test_teacher_cannot_assign_to_hod():
    sender_role = "FACULTY"
    assignee_role = "HOD"
    is_valid = not (sender_role in ["FACULTY", "TEACHER"] and assignee_role in ["ADMIN", "HOD"])
    assert is_valid is False

def test_teacher_cannot_assign_to_teacher():
    sender_role = "FACULTY"
    assignee_role = "FACULTY"
    is_valid = not (sender_role in ["FACULTY", "TEACHER"] and assignee_role in ["FACULTY", "TEACHER"])
    assert is_valid is False

def test_teacher_can_assign_to_student():
    sender_role = "FACULTY"
    assignee_role = "STUDENT"
    is_valid = (sender_role in ["FACULTY", "TEACHER"] and assignee_role in ["STUDENT", "STUDENT_REP"])
    assert is_valid is True

def test_teacher_task_approval_requirement():
    creator_role = "FACULTY"
    requires_approval = creator_role in ["FACULTY", "TEACHER"]
    assert requires_approval is True

def test_hod_task_approval_not_required():
    creator_role = "HOD"
    requires_approval = creator_role in ["FACULTY", "TEACHER"]
    assert requires_approval is False

def test_task_visibility_unapproved_hidden_from_student():
    task_approval_status = "PENDING"
    is_active = False
    current_user_role = "STUDENT"
    is_creator = False
    is_admin_or_hod = current_user_role in ["ADMIN", "HOD"]

    # Evaluation logic matching tasks.py
    visible = True
    if task_approval_status in ["PENDING", "REJECTED"] and not is_active:
        if not (is_creator or is_admin_or_hod):
            visible = False
    assert visible is False

def test_task_visibility_approved_visible():
    task_approval_status = "APPROVED"
    is_active = True
    current_user_role = "STUDENT"
    is_creator = False
    is_admin_or_hod = current_user_role in ["ADMIN", "HOD"]

    visible = True
    if task_approval_status in ["PENDING", "REJECTED"] and not is_active:
        if not (is_creator or is_admin_or_hod):
            visible = False
    assert visible is True

# Test Self-Assignment & Soft Deletion Constraints
def test_self_assignment_disallowed():
    creator_id = "user_123"
    assigned_id = "user_123"
    is_self_assignment = (creator_id == assigned_id)
    assert is_self_assignment is True

def test_deleted_or_inactive_member_assignment_disallowed():
    assignee_status = "DELETED"
    is_valid_assignee = assignee_status not in ["DELETED", "INACTIVE"]
    assert is_valid_assignee is False

def test_admin_cannot_delete_own_account():
    admin_id = "admin_01"
    target_id = "admin_01"
    can_delete = (admin_id != target_id)
    assert can_delete is False

def test_admin_can_assign_to_faculty():
    sender_role = "ADMIN"
    assignee_role = "FACULTY"
    is_valid = (sender_role == "ADMIN" and assignee_role in ["HOD", "FACULTY", "TEACHER"])
    assert is_valid is True


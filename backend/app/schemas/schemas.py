from pydantic import BaseModel, EmailStr, Field, field_validator
from typing import Optional, List
from datetime import datetime
from app.models.models import RoleEnum, PriorityEnum, TaskStatusEnum
from app.auth.helpers import normalize_email, normalize_role

# User Schemas
class UserBase(BaseModel):
    name: str
    email: EmailStr
    role: RoleEnum = RoleEnum.FACULTY
    department_id: Optional[str] = None
    designation: Optional[str] = "Assistant Professor"
    area_of_interest: Optional[str] = None
    joining_date: Optional[str] = "Not Available"
    association: Optional[str] = "Regular"
    avatar_url: Optional[str] = None
    phone: Optional[str] = None
    whatsapp_enabled: Optional[bool] = False
    classroom: Optional[str] = None
    section: Optional[str] = None
    semester: Optional[str] = None

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v):
        return normalize_email(v) if isinstance(v, str) else v

    @field_validator("role", mode="before")
    @classmethod
    def _normalize_role(cls, v):
        return normalize_role(v) if isinstance(v, str) else v

class UserCreate(UserBase):
    password: str

class UserResponse(UserBase):
    id: str
    status: str
    email_verified: Optional[bool] = None
    email_verification_sent: Optional[bool] = None
    message: Optional[str] = None
    
    class Config:
        from_attributes = True

class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    account_type: str

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v):
        return normalize_email(v) if isinstance(v, str) else v

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse

class EmployeeResponse(UserBase):
    id: str
    status: str = "ACTIVE"
    
    class Config:
        from_attributes = True

class EmployeeCreate(UserBase):
    password: Optional[str] = "Sbjit@123"

class EmployeeUpdate(BaseModel):
    name: Optional[str] = None
    designation: Optional[str] = None
    area_of_interest: Optional[str] = None
    joining_date: Optional[str] = None
    association: Optional[str] = None
    role: Optional[RoleEnum] = None
    avatar_url: Optional[str] = None
    phone: Optional[str] = None
    whatsapp_enabled: Optional[bool] = None
    department_id: Optional[str] = None
    password: Optional[str] = None

class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email", mode="before")
    @classmethod
    def _normalize_email(cls, v):
        return normalize_email(v) if isinstance(v, str) else v

# Token Schemas
class Token(BaseModel):
    access_token: str
    token_type: str

class TokenData(BaseModel):
    email: Optional[str] = None

# Dashboard & Report Schemas
class DashboardStatsResponse(BaseModel):
    employees_count: int = 0
    pending_tasks_count: int = 0
    high_priority_tasks: int = 0
    total_tasks_count: int = 0
    completed_tasks_count: int = 0
    in_progress_tasks_count: int = 0
    overdue_tasks_count: int = 0
    requests_count: int = 0
    pending_requests_count: int = 0
    approved_requests_count: int = 0
    rejected_requests_count: int = 0
    goals_count: int = 0
    completed_goals_count: int = 0
    in_progress_goals_count: int = 0
    at_risk_goals_count: int = 0
    approvals_count: int = 0
    waiting_approvals: int = 0
    ai_productivity: str = "0%"
    workflow_progress: float = 0.0
    completion_rate: str = "0%"

class FacultyDashboardStatsResponse(BaseModel):
    my_total_tasks: int = 0
    my_active_tasks: int = 0
    my_pending_tasks: int = 0
    my_in_progress_tasks: int = 0
    my_completed_tasks: int = 0
    my_overdue_tasks: int = 0
    my_total_requests: int = 0
    my_pending_requests: int = 0
    my_approved_requests: int = 0
    my_rejected_requests: int = 0
    my_total_goals: int = 0
    my_active_goals: int = 0
    my_goal_progress: float = 0.0
    unread_notifications: int = 0
    upcoming_deadlines_count: int = 0

class ActivityLogResponse(BaseModel):
    id: str
    message: str
    category: Optional[str] = "task"
    icon: Optional[str] = "✅"
    timestamp: Optional[str] = None

class DepartmentReportSummary(BaseModel):
    total_tasks: int = 0
    completed_tasks: int = 0
    pending_tasks: int = 0
    in_progress_tasks: int = 0
    overdue_tasks: int = 0
    active_faculty: int = 0
    ai_efficiency: str = "0%"
    completion_rate: str = "0%"

class AnalyticsReportResponse(BaseModel):
    task_metrics: dict
    request_metrics: dict
    goal_metrics: dict
    faculty_workload: List[dict] = Field(default_factory=list)
    academic_activity: dict = Field(default_factory=dict)

# Event Schemas
class EventCreate(BaseModel):
    title: str
    date: Optional[str] = None
    start_date: Optional[str] = None
    start_time: Optional[str] = None
    end_date: Optional[str] = None
    end_time: Optional[str] = None
    category: Optional[str] = "Academic"
    type: Optional[str] = "Academic"
    person: Optional[str] = None
    organizer_id: Optional[str] = None
    organizer_name: Optional[str] = None
    participant_ids: Optional[List[str]] = Field(default_factory=list)
    participant_names: Optional[List[str]] = Field(default_factory=list)
    location: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = "Medium"
    status: Optional[str] = "UPCOMING"
    recurrence: Optional[str] = "Does not repeat"
    meeting_link: Optional[str] = None
    notes: Optional[str] = None
    send_whatsapp_reminder: Optional[bool] = False
    reminder_timing: Optional[str] = "1 day before"
    is_institutional: Optional[bool] = False
    is_institutional_calendar: Optional[bool] = False
    is_academic_calendar: Optional[bool] = False
    department_id: Optional[str] = None
    teaching_learning_notes: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    approved_by: Optional[str] = None
    approved_by_name: Optional[str] = None
    published_at: Optional[str] = None
    source: Optional[str] = "MANUAL"

class EventUpdate(BaseModel):
    title: Optional[str] = None
    date: Optional[str] = None
    start_date: Optional[str] = None
    start_time: Optional[str] = None
    end_date: Optional[str] = None
    end_time: Optional[str] = None
    category: Optional[str] = None
    type: Optional[str] = None
    person: Optional[str] = None
    organizer_id: Optional[str] = None
    organizer_name: Optional[str] = None
    participant_ids: Optional[List[str]] = None
    participant_names: Optional[List[str]] = None
    location: Optional[str] = None
    description: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    recurrence: Optional[str] = None
    meeting_link: Optional[str] = None
    notes: Optional[str] = None
    send_whatsapp_reminder: Optional[bool] = None
    reminder_timing: Optional[str] = None
    reschedule_reason: Optional[str] = None


# Institutional Academic Calendar Schemas
class InstitutionalEventItem(BaseModel):
    id: Optional[str] = None
    title: str = ""
    date: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    category: str = "Teaching & Learning"
    description: Optional[str] = ""
    teaching_learning_notes: Optional[str] = ""
    location: Optional[str] = ""
    
    # Intelligent Calendar Reader extensions
    event_type: Optional[str] = "EVENT"  # "EVENT", "DEADLINE", "HOLIDAY", "EXAMINATION"
    date_precision: Optional[str] = "EXACT"  # "EXACT", "RANGE", "DEADLINE", "APPROXIMATE", "RECURRING"
    confidence: Optional[float] = 0.95
    review_status: Optional[str] = "PENDING"  # "PENDING", "APPROVED", "FLAGGED", "REJECTED"
    uncertainty_reason: Optional[str] = None
    is_tentative: Optional[bool] = False
    source_page: Optional[int] = 1
    source_text: Optional[str] = ""
    original_date_text: Optional[str] = ""
    is_duplicate: Optional[bool] = False
    duplicate_of_id: Optional[str] = None
    duplicate_reason: Optional[str] = None
    extraction_method: Optional[str] = "DIGITAL_TEXT"  # "DIGITAL_TEXT", "DIGITAL_TABLES", "OCR", "AI_INTERPRETED"

class InstitutionalCalendarUploadResponse(BaseModel):
    draft_id: str
    filename: str
    file_url: str
    academic_year: Optional[str] = "2026-2027"
    semester: Optional[str] = "Odd Semester"
    total_extracted: int
    events: List[InstitutionalEventItem]
    message: str
    pages_processed: Optional[int] = 1
    high_confidence_count: Optional[int] = 0
    medium_confidence_count: Optional[int] = 0
    low_confidence_count: Optional[int] = 0
    duplicate_count: Optional[int] = 0
    tentative_count: Optional[int] = 0

class InstitutionalCalendarPublishRequest(BaseModel):
    draft_id: Optional[str] = None
    academic_year: Optional[str] = "2026-2027"
    semester: Optional[str] = "Odd Semester"
    events: List[InstitutionalEventItem]

class InstitutionalCalendarHistoryItem(BaseModel):
    id: str
    event_id: Optional[str] = None
    event_title: str
    action_type: str  # "PUBLISH", "UPDATE", "DELETE", "ADD"
    field_changed: Optional[str] = None
    previous_value: Optional[str] = None
    updated_value: Optional[str] = None
    modified_by: str
    modified_by_role: Optional[str] = "HOD"
    modified_at: str

class AICalendarQueryRequest(BaseModel):
    question: str

class AICalendarQueryResponse(BaseModel):
    question: str
    answer: str
    sources_count: int = 0

class EventResponse(EventCreate):
    id: str
    creator_id: Optional[str] = "admin"
    creator_name: Optional[str] = None
    creator_role: Optional[str] = None
    department_id: Optional[str] = None
    approval_id: Optional[str] = None
    approver_id: Optional[str] = None
    requires_approval: Optional[bool] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    class Config:
        from_attributes = True

# Task Schemas
class TaskActivityBase(BaseModel):
    event_type: str
    description: Optional[str] = None
    previous_value: Optional[str] = None
    new_value: Optional[str] = None
    document_reference: Optional[str] = None

class TaskActivityCreate(TaskActivityBase):
    task_id: str
    user_id: str
    user_name: str

class TaskActivityResponse(TaskActivityCreate):
    id: str
    timestamp: str

class WorkLogBase(BaseModel):
    time_spent: str
    progress: str
    notes: str
    document_reference: Optional[str] = None

class WorkLogCreate(WorkLogBase):
    pass

class WorkLogResponse(WorkLogBase):
    id: str
    task_id: str
    user_id: str
    user_name: str
    timestamp: str


class RequestCommentBase(BaseModel):
    content: str

class RequestCommentCreate(RequestCommentBase):
    pass

class RequestCommentResponse(RequestCommentBase):
    id: str
    request_id: str
    author_id: str
    author_name: str
    author_role: Optional[str] = None
    created_at: str

class RequestAttachmentBase(BaseModel):
    file_name: str
    file_type: str
    file_size: int
    storage_path: str
    uploaded_by: str

class RequestAttachmentResponse(RequestAttachmentBase):
    id: str
    request_id: str
    created_at: str

class TaskRequestBase(BaseModel):
    title: str
    description: str
    request_type: Optional[str] = "Task Request"
    category: Optional[str] = "General"
    priority: Optional[str] = "Medium"
    suggested_deadline: Optional[str] = None
    estimated_effort: Optional[str] = None
    additional_notes: Optional[str] = None
    department_id: Optional[str] = None
    attachments: Optional[List[dict]] = None

class TaskRequestCreate(TaskRequestBase):
    pass

class TaskRequestUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    request_type: Optional[str] = None
    priority: Optional[str] = None
    suggested_deadline: Optional[str] = None
    status: Optional[str] = None # PENDING, UNDER_REVIEW, APPROVED, REJECTED, COMPLETED, CANCELLED
    rejection_reason: Optional[str] = None
    created_task_id: Optional[str] = None
    linked_task_id: Optional[str] = None

class TaskRequestResponse(TaskRequestBase):
    id: str
    requester_id: str
    requester_name: str
    status: str
    created_at: str
    updated_at: Optional[str] = None
    reviewed_at: Optional[str] = None
    reviewed_by: Optional[str] = None
    rejection_reason: Optional[str] = None
    created_task_id: Optional[str] = None
    linked_task_id: Optional[str] = None
    attachments: Optional[List[dict]] = Field(default_factory=list)
    comments: Optional[List[RequestCommentResponse]] = Field(default_factory=list)

class TaskCommentCreate(BaseModel):
    content: str
    mentions: List[str] = Field(default_factory=list)

class TaskCommentResponse(TaskCommentCreate):
    id: str
    task_id: str
    author_id: str
    author_name: str
    author_role: Optional[str] = None
    created_at: str
    updated_at: str

class TaskAttachmentBase(BaseModel):
    file_name: str
    file_type: str
    file_size: Optional[int] = 0

class TaskAttachmentCreate(TaskAttachmentBase):
    storage_path: str

class TaskAttachmentResponse(TaskAttachmentCreate):
    id: str
    task_id: str
    uploaded_by: str
    uploaded_by_role: Optional[str] = None
    attachment_type: Optional[str] = "TASK_ATTACHMENT"
    created_at: str

class GoalMilestoneBase(BaseModel):
    title: str
    description: str = ""
    start_date: Optional[str] = None
    due_date: str
    order: int = 1
    status: str = "NOT_STARTED"  # NOT_STARTED, IN_PROGRESS, BLOCKED, COMPLETED, OVERDUE, PENDING
    priority: Optional[str] = "Medium"
    weight: float = 1.0
    assigned_faculty_id: Optional[str] = None
    assigned_faculty_name: Optional[str] = None
    linked_task_ids: List[str] = Field(default_factory=list)
    linked_event_ids: List[str] = Field(default_factory=list)
    task_completion_contributes: bool = False
    completion_evidence: Optional[str] = None
    verification_status: Optional[str] = "NOT_SUBMITTED"  # NOT_SUBMITTED, PENDING_VERIFICATION, APPROVED, REJECTED, REVISION_REQUESTED
    verification_comments: Optional[str] = None
    progress: float = 0.0

class GoalMilestoneCreate(GoalMilestoneBase):
    pass

class GoalMilestoneUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    start_date: Optional[str] = None
    due_date: Optional[str] = None
    order: Optional[int] = None
    status: Optional[str] = None
    priority: Optional[str] = None
    weight: Optional[float] = None
    assigned_faculty_id: Optional[str] = None
    task_completion_contributes: Optional[bool] = None
    completion_evidence: Optional[str] = None
    completed_at: Optional[str] = None

class GoalMilestoneResponse(GoalMilestoneBase):
    id: str
    goal_id: str
    completed_at: Optional[str] = None
    created_at: str
    updated_at: str

class DepartmentGoalBase(BaseModel):
    title: str
    description: str
    category: str = "General"
    academic_year: Optional[str] = "2026-2027"
    semester: Optional[str] = "Odd"  # Odd, Even, Annual
    priority: Optional[str] = "Medium"
    start_date: str
    target_date: str
    status: str = "NOT_STARTED"  # NOT_STARTED, IN_PROGRESS, AT_RISK, COMPLETED, OVERDUE, ON_HOLD, ARCHIVED, PENDING_COMPLETION
    department_id: Optional[str] = None
    lead_faculty_id: Optional[str] = None
    supporting_faculty_ids: List[str] = Field(default_factory=list)
    target_metric: Optional[str] = None
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    measurement_method: Optional[str] = None
    expected_outcome: Optional[str] = None
    achieved_value: Optional[float] = 0.0
    progress: str = "0%"

class DepartmentGoalCreate(DepartmentGoalBase):
    template_id: Optional[str] = None
    initial_milestones: Optional[List[GoalMilestoneCreate]] = Field(default_factory=list)

class DepartmentGoalUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    priority: Optional[str] = None
    start_date: Optional[str] = None
    target_date: Optional[str] = None
    status: Optional[str] = None
    department_id: Optional[str] = None
    lead_faculty_id: Optional[str] = None
    supporting_faculty_ids: Optional[List[str]] = None
    target_metric: Optional[str] = None
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    measurement_method: Optional[str] = None
    expected_outcome: Optional[str] = None
    achieved_value: Optional[float] = None

class GoalCheckinCreate(BaseModel):
    message: str
    milestone_id: Optional[str] = None

class GoalCheckinResponse(BaseModel):
    id: str
    goal_id: str
    milestone_id: Optional[str] = None
    user_id: str
    user_name: str
    user_role: str
    message: str
    created_at: str

class GoalEvidenceCreate(BaseModel):
    milestone_id: Optional[str] = None
    evidence_type: str = "REPORT"  # REPORT, CERTIFICATE, PHOTO, DOCUMENT
    title: str
    description: Optional[str] = ""
    file_id: Optional[str] = None
    file_url: Optional[str] = None
    filename: Optional[str] = None
    submit_for_verification: bool = True

class GoalEvidenceReviewRequest(BaseModel):
    decision: str  # APPROVE, REJECT, REQUEST_DOCUMENTS
    comments: Optional[str] = None

class GoalEvidenceResponse(BaseModel):
    id: str
    goal_id: str
    milestone_id: Optional[str] = None
    submitted_by: str
    submitted_by_name: str
    evidence_type: str
    title: str
    description: Optional[str] = ""
    file_id: Optional[str] = None
    file_url: Optional[str] = None
    filename: Optional[str] = None
    status: str  # PENDING, APPROVED, REJECTED, DOCUMENTS_REQUESTED
    reviewed_by: Optional[str] = None
    reviewed_by_name: Optional[str] = None
    review_comments: Optional[str] = None
    created_at: str
    reviewed_at: Optional[str] = None

class GoalActivityResponse(BaseModel):
    id: str
    goal_id: str
    user_id: str
    user_name: Optional[str] = None
    user_role: str
    action_type: str
    description: str
    timestamp: str
    related_entity_id: Optional[str] = None

class GoalProposalCreate(BaseModel):
    title: str
    description: str
    category: str = "Academic Performance"
    academic_year: str = "2026-2027"
    semester: str = "Odd"
    proposed_start_date: str
    proposed_target_date: str
    target_metric: Optional[str] = None
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    expected_outcome: Optional[str] = None
    suggested_lead_faculty_id: Optional[str] = None
    suggested_supporting_faculty_ids: List[str] = Field(default_factory=list)
    supporting_document_url: Optional[str] = None
    supporting_document_name: Optional[str] = None
    department_id: Optional[str] = None

class GoalProposalUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    academic_year: Optional[str] = None
    semester: Optional[str] = None
    proposed_start_date: Optional[str] = None
    proposed_target_date: Optional[str] = None
    target_metric: Optional[str] = None
    target_value: Optional[float] = None
    target_unit: Optional[str] = None
    expected_outcome: Optional[str] = None
    suggested_lead_faculty_id: Optional[str] = None
    suggested_supporting_faculty_ids: Optional[List[str]] = None
    supporting_document_url: Optional[str] = None
    supporting_document_name: Optional[str] = None

class GoalProposalReviewRequest(BaseModel):
    decision: str  # APPROVE, REJECT, REQUEST_REVISION, UNDER_REVIEW
    comments: Optional[str] = None
    lead_faculty_id: Optional[str] = None
    supporting_faculty_ids: Optional[List[str]] = None
    priority: Optional[str] = "Medium"

class GoalProposalResponse(GoalProposalCreate):
    id: str
    proposer_id: str
    proposer_name: str
    proposer_role: str
    status: str  # PENDING_REVIEW, UNDER_REVIEW, REVISION_REQUESTED, APPROVED, REJECTED
    reviewer_id: Optional[str] = None
    reviewer_name: Optional[str] = None
    reviewer_comments: Optional[str] = None
    review_history: List[dict] = Field(default_factory=list)
    converted_goal_id: Optional[str] = None
    created_at: str
    updated_at: str
    reviewed_at: Optional[str] = None

class GoalHoldRequest(BaseModel):
    on_hold: bool = True
    reason: Optional[str] = None

class GoalCompletionRequest(BaseModel):
    notes: Optional[str] = None

class GoalCompletionReviewRequest(BaseModel):
    decision: str  # APPROVE, REJECT
    comments: Optional[str] = None

class GoalLinkEntityRequest(BaseModel):
    entity_id: str

class GoalMilestoneTaskCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    assigned_id: Optional[str] = None
    deadline: str
    priority: str = "Medium"
    category: Optional[str] = "Goal Task"

class GoalMilestoneEventCreate(BaseModel):
    title: str
    description: Optional[str] = ""
    start_date: str
    end_date: Optional[str] = None
    start_time: Optional[str] = "09:00 AM"
    end_time: Optional[str] = "11:00 AM"
    location: Optional[str] = "Campus / Seminar Hall"
    category: Optional[str] = "Workshop"
    priority: Optional[str] = "Medium"
    participant_ids: List[str] = Field(default_factory=list)

class DepartmentGoalResponse(DepartmentGoalBase):
    id: str
    owner_id: str
    owner_name: Optional[str] = None
    created_by: Optional[str] = None
    created_by_role: Optional[str] = None
    lead_faculty_name: Optional[str] = None
    supporting_faculty_names: List[str] = Field(default_factory=list)
    health_status: str = "NOT_STARTED"  # ON_TRACK, AT_RISK, BEHIND_SCHEDULE, COMPLETED, NOT_STARTED, ON_HOLD
    health_warnings: List[str] = Field(default_factory=list)
    hold_reason: Optional[str] = None
    milestone_ids: List[str] = Field(default_factory=list)
    source_proposal_id: Optional[str] = None
    approved_by: Optional[str] = None
    approved_by_name: Optional[str] = None
    approved_at: Optional[str] = None
    completed_at: Optional[str] = None
    completion_requested: bool = False
    completion_requested_by: Optional[str] = None
    completion_requested_at: Optional[str] = None
    is_archived: bool = False
    created_at: str
    updated_at: str
    progress: Optional[float] = 0.0
    progress_pct: Optional[str] = "0%"
    linked_tasks_count: Optional[int] = 0
    completed_tasks_count: Optional[int] = 0
    linked_events_count: Optional[int] = 0
    milestones: List[GoalMilestoneResponse] = Field(default_factory=list)
    linked_tasks: Optional[List[dict]] = Field(default_factory=list)
    linked_events: Optional[List[dict]] = Field(default_factory=list)
    checkins: List[GoalCheckinResponse] = Field(default_factory=list)
    evidence: List[GoalEvidenceResponse] = Field(default_factory=list)
    activity_history: List[GoalActivityResponse] = Field(default_factory=list)

class Subtask(BaseModel):
    id: str
    title: str
    completed: bool = False

class TaskCreate(BaseModel):
    title: str
    assigned: str
    deadline: str
    priority: str = "High"
    status: Optional[str] = "Pending"
    progress: Optional[str] = "0%"
    verified_progress: Optional[str] = "0%"
    reported_progress: Optional[str] = "0%"
    verification_status: Optional[str] = "NOT_SUBMITTED"
    verified_by: Optional[str] = None
    verified_at: Optional[str] = None
    rejection_reason: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = "General"
    start_date: Optional[str] = None
    deadline_time: Optional[str] = None
    estimated_effort: Optional[str] = None
    reminder: Optional[str] = None
    require_approval: Optional[bool] = False
    creator_id: Optional[str] = None
    creator_name: Optional[str] = None
    creator_role: Optional[str] = None
    assigned_id: Optional[str] = None
    assignees: Optional[List[str]] = Field(default_factory=list)
    co_assignee_id: Optional[str] = None
    co_assignee_name: Optional[str] = None
    assignee_ids: Optional[List[str]] = Field(default_factory=list)
    subtasks: List[Subtask] = Field(default_factory=list)
    goal_id: Optional[str] = None
    milestone_id: Optional[str] = None
    department_id: Optional[str] = None
    depends_on: Optional[List[str]] = Field(default_factory=list)
    dependency_status: Optional[str] = "READY"
    blocked_by: Optional[List[dict]] = Field(default_factory=list)
    approval_status: Optional[str] = "NOT_REQUIRED"  # "NOT_REQUIRED", "PENDING", "APPROVED", "REJECTED"
    approval_id: Optional[str] = None
    approval_rejection_reason: Optional[str] = None

class TaskUpdate(BaseModel):
    title: Optional[str] = None
    assigned: Optional[str] = None
    deadline: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None
    progress: Optional[str] = None
    reported_progress: Optional[str] = None
    verified_progress: Optional[str] = None
    verification_status: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[str] = None
    rejection_reason: Optional[str] = None
    description: Optional[str] = None
    category: Optional[str] = None
    start_date: Optional[str] = None
    deadline_time: Optional[str] = None
    estimated_effort: Optional[str] = None
    reminder: Optional[str] = None
    require_approval: Optional[bool] = None
    assigned_id: Optional[str] = None
    assignees: Optional[List[str]] = None
    approval_status: Optional[str] = None
    approval_id: Optional[str] = None
    approval_rejection_reason: Optional[str] = None
    co_assignee_id: Optional[str] = None
    co_assignee_name: Optional[str] = None
    assignee_ids: Optional[List[str]] = None
    department_id: Optional[str] = None
    subtasks: Optional[List[Subtask]] = None
    goal_id: Optional[str] = None
    reschedule_reason: Optional[str] = None
    depends_on: Optional[List[str]] = None
    dependency_status: Optional[str] = None
    blocked_by: Optional[List[dict]] = None

class TaskReviewRequest(BaseModel):
    decision: str
    remarks: Optional[str] = None
    accepted_progress: Optional[str] = None

class TaskResponse(TaskCreate):
    id: str
    created_at: Optional[str] = None
    is_active: Optional[bool] = None
    goal_title: Optional[str] = None
    risk_score: Optional[int] = None
    risk_level: Optional[str] = None
    risk_factors: Optional[List[str]] = Field(default_factory=list)
    comments: Optional[List[TaskCommentResponse]] = Field(default_factory=list)
    attachments: Optional[List[TaskAttachmentResponse]] = Field(default_factory=list)
    blocks: Optional[List[dict]] = Field(default_factory=list)

    class Config:
        from_attributes = True

# Approval Schemas
class ApprovalCreate(BaseModel):
    title: str
    requested: str
    assigned: str
    priority: str = "High"
    status: Optional[str] = "Pending"
    comments: Optional[str] = None
    event_id: Optional[str] = None
    department_id: Optional[str] = None
    requester_id: Optional[str] = None
    approver_id: Optional[str] = None
    item_type: Optional[str] = "EVENT"

class ApprovalUpdate(BaseModel):
    status: Optional[str] = None
    comments: Optional[str] = None


class ApprovalOverrideRequest(BaseModel):
    decision: str  # "APPROVE" or "REJECT"
    reason: str

class ApprovalResponse(ApprovalCreate):
    id: str
    task_id: Optional[str] = None
    report_id: Optional[str] = None
    join_request_id: Optional[str] = None
    target_route: Optional[str] = None
    reviewed_at: Optional[str] = None
    created_at: Optional[str] = None

    class Config:
        from_attributes = True

# Notification Schemas
class NotificationCreate(BaseModel):
    title: str
    message: str
    type: str = "Task"
    priority: Optional[str] = "Medium"
    target_route: Optional[str] = None
    entity_id: Optional[str] = None
    entity_type: Optional[str] = None
    icon: Optional[str] = "📋"
    status: Optional[str] = "New"
    time: Optional[str] = "Just now"
    is_read: bool = False
    user_id: Optional[str] = None

class NotificationResponse(NotificationCreate):
    id: str
    created_at: Optional[str] = None
    user_id: Optional[str] = None

    class Config:
        from_attributes = True

class UnreadCountResponse(BaseModel):
    unread_count: int

# AI Schemas
class AIChatRequest(BaseModel):
    message: str

class AIChatResponse(BaseModel):
    user: str
    ai: str
    engine: Optional[str] = None
    latency_ms: Optional[int] = None
    suggested_followups: Optional[List[str]] = None

class AIChatHistoryItem(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    message: Optional[str] = ""
    response: Optional[str] = ""
    engine: Optional[str] = None
    latency_ms: Optional[int] = None
    created_at: Optional[str] = None
    timestamp_readable: Optional[str] = None

class AIContextSummaryResponse(BaseModel):
    department_name: str
    user_role: str
    gemini_configured: bool
    active_engine: str
    my_open_tasks: int = 0
    overdue_tasks: int = 0
    high_risk_tasks: int = 0
    active_goals: int = 0
    at_risk_goals: int = 0
    overdue_milestones: int = 0
    pending_approvals: int = 0
    pending_proposals: int = 0
    upcoming_events: int = 0
    unread_notifications: int = 0

class AcademicCalendarUploadResponse(BaseModel):
    message: str
    total_imported: int
    department_id: str
    events: List[EventResponse]
    academic_calendar_last_updated: str

class AIPriorityItem(BaseModel):
    task_id: str
    title: str
    priority: str
    risk_score: int
    rank: int
    why: List[str]

class HODActionItem(BaseModel):
    type: str # CRITICAL, HIGH RISK, APPROVAL, WORKLOAD
    title: str
    description: str
    target_id: Optional[str] = None
    target_route: Optional[str] = None
    priority_level: int

class AIDashboardSummaryResponse(BaseModel):
    greeting: str
    teacher_priorities: Optional[List[AIPriorityItem]] = None
    hod_actions: Optional[List[HODActionItem]] = None
    productivity_score: Optional[str] = None

class AIReportResponse(BaseModel):
    title: str = "HieraSync AI Workflow Analysis Report"
    summary: str
    recommendations: List[str]
    generated_at: str

class FacultyPerformance(BaseModel):
    faculty_id: str
    faculty_name: str
    total_tasks: int
    completed: int
    on_time: int
    late: int
    pending: int
    overdue: int
    completion_rate: float
    on_time_rate: float
    average_completion_time: Optional[float] = None
    current_workload: int
    productivity_score: float
    productivity_explanation: str

# Settings Schemas
class UserSettingsResponse(BaseModel):
    user_id: str
    ai_recommendation: bool = True
    task_analysis: bool = True
    deadline_alert: bool = True
    email_notifications: bool = True

class UserSettingsUpdate(BaseModel):
    ai_recommendation: Optional[bool] = None
    task_analysis: Optional[bool] = None
    deadline_alert: Optional[bool] = None
    email_notifications: Optional[bool] = None

class DepartmentProfileResponse(BaseModel):
    department: str = "Artificial Intelligence & Machine Learning"
    institute: str = "SBJIT Nagpur"
    platform: str = "HieraSync AI"
    purpose: str = "Organizational Workflow Management"
    version: str = "1.0"
    status: str = "Active"

# Global Search Schemas
class SearchResultItem(BaseModel):
    id: str
    title: str
    type: str  # task | faculty | notification | event

class GlobalSearchResponse(BaseModel):
    query: str
    results: List[SearchResultItem]

# Department Schemas
class DepartmentCreate(BaseModel):
    name: str

class DepartmentResponse(BaseModel):
    id: str
    name: str
    code: str
    hod_id: str

# Join Request Schemas
class JoinRequestCreate(BaseModel):
    code: str

class JoinRequestResponse(BaseModel):
    id: str
    faculty_id: str
    faculty_name: str
    faculty_email: str
    department_id: str
    department_name: Optional[str] = None
    department_code: str
    status: str
    requested_at: str

# Conflict Detection Schemas
class ConflictCheckRequest(BaseModel):
    event_id: Optional[str] = None
    start_date: str
    start_time: str
    end_date: str
    end_time: str
    participant_ids: List[str] = Field(default_factory=list)
    participant_names: List[str] = Field(default_factory=list)

class ConflictItem(BaseModel):
    faculty_id: Optional[str] = None
    faculty_name: str
    conflicting_event_id: str
    conflicting_event_title: str
    start_date: str
    start_time: str
    end_date: str
    end_time: str

class ConflictCheckResponse(BaseModel):
    has_conflict: bool
    conflicts: List[ConflictItem] = Field(default_factory=list)

# WhatsApp Schemas
class WhatsAppSendRequest(BaseModel):
    faculty_id: str
    message: str
    template_name: Optional[str] = None

class WhatsAppMessageResponse(BaseModel):
    id: str
    sender_id: str
    sender_name: Optional[str] = None
    recipient_id: str
    recipient_name: Optional[str] = None
    recipient_phone: str
    message: str
    message_type: Optional[str] = "text"
    template_name: Optional[str] = None
    status: str # sending, sent, delivered, read, failed
    provider_message_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    sent_at: Optional[str] = None

class WhatsAppFacultyStatus(BaseModel):
    id: str
    name: str
    email: str
    designation: Optional[str] = None
    phone: Optional[str] = None
    whatsapp_enabled: bool = False
    current_workload: Optional[int] = 0

class WhatsAppOptInUpdate(BaseModel):
    phone: Optional[str] = None
    whatsapp_enabled: bool

# Report Schemas
class ReportBase(BaseModel):
    title: str
    description: str
    reported_progress: Optional[str] = None

class ReportCreate(ReportBase):
    attachments: Optional[List[TaskAttachmentResponse]] = Field(default_factory=list)

class ReportUpdate(BaseModel):
    status: Optional[str] = None # APPROVED, PARTIALLY_APPROVED, REJECTED, REVISION_REQUIRED
    review_notes: Optional[str] = None
    accepted_progress: Optional[str] = None # Required or used when approving or partially approving

class ReportResponse(ReportBase):
    id: str
    task_id: str
    faculty_id: str
    faculty_name: str
    department_id: str
    status: str
    created_at: str
    attachments: Optional[List[TaskAttachmentResponse]] = Field(default_factory=list)
    review_notes: Optional[str] = None
    reviewed_at: Optional[str] = None
    reviewed_by: Optional[str] = None
    accepted_progress: Optional[str] = None
    rejection_reason: Optional[str] = None

# AI Checklist Schemas
class AIChecklistRequest(BaseModel):
    title: str
    description: Optional[str] = None

class AIChecklistResponse(BaseModel):
    suggestions: List[str]

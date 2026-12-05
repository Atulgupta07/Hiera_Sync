export type RoleEnum = 'FACULTY' | 'ADMIN' | 'HOD' | 'PRINCIPAL' | 'STUDENT' | 'STUDENT_REP' | 'TEACHER' | 'TA' | 'STAFF' | 'LAB_ASSISTANT';

export interface UserBase {
  name: string;
  email: string;
  role: RoleEnum;
  department_id?: string;
  designation?: string;
  classroom?: string;
  section?: string;
  semester?: string;
  phone?: string;
  area_of_interest?: string;
  joining_date?: string;
  association?: string;
  avatar_url?: string;
  whatsapp_enabled?: boolean;
}

export interface UserResponse extends UserBase {
  id: string;
  status: string;
  email_verified?: boolean;
  email_verification_sent?: boolean;
  message?: string;
}

export interface LoginRequest {
  email: string;
  password?: string;
  account_type: string;
  rememberMe?: boolean;
}

export interface ForgotPasswordRequest {
  email: string;
}

export interface RegisterRequest {
  name: string;
  email: string;
  password?: string;
  role?: string;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  user: UserResponse;
}

export interface EmployeeResponse extends UserBase {
  id: string;
  status: string;
}

export interface EmployeeCreate extends UserBase {
  password?: string;
}

export interface EmployeeUpdate {
  name?: string;
  designation?: string;
  area_of_interest?: string;
  joining_date?: string;
  association?: string;
  role?: RoleEnum;
  avatar_url?: string;
  phone?: string;
  whatsapp_enabled?: boolean;
}

export interface DashboardStatsResponse {
  employees_count: number;
  pending_tasks_count: number;
  high_priority_tasks: number;
  approvals_count: number;
  waiting_approvals: number;
  ai_productivity: string;
  workflow_progress: number;
}

export interface ActivityLogResponse {
  id: string;
  message: string;
  category?: string;
  icon?: string;
  timestamp?: string;
}

export interface DepartmentReportSummary {
  total_tasks: number;
  completed_tasks: number;
  active_faculty: number;
  ai_efficiency: string;
  completion_rate: string;
}

export interface EventCreate {
  title: string;
  date?: string;
  start_date?: string;
  start_time?: string;
  end_date?: string;
  end_time?: string;
  category?: string;
  type?: string;
  person?: string;
  description?: string;
  organizer_id?: string;
  organizer_name?: string;
  participant_ids?: string[];
  participant_names?: string[];
  location?: string;
  status?: string;
  priority?: string;
  recurrence?: string;
  meeting_link?: string;
  notes?: string;
  send_whatsapp_reminder?: boolean;
  reminder_timing?: string;
  is_institutional?: boolean;
  is_institutional_calendar?: boolean;
  is_academic_calendar?: boolean;
  department_id?: string;
  teaching_learning_notes?: string;
  academic_year?: string;
  semester?: string;
  approved_by?: string;
  approved_by_name?: string;
  published_at?: string;
  source?: string;
}

export interface EventUpdate {
  title?: string;
  date?: string;
  start_date?: string;
  start_time?: string;
  end_date?: string;
  end_time?: string;
  category?: string;
  type?: string;
  person?: string;
  description?: string;
  organizer_id?: string;
  organizer_name?: string;
  participant_ids?: string[];
  participant_names?: string[];
  location?: string;
  priority?: string;
  status?: string;
  recurrence?: string;
  meeting_link?: string;
  notes?: string;
  send_whatsapp_reminder?: boolean;
  reminder_timing?: string;
  reschedule_reason?: string;
  is_institutional?: boolean;
  is_institutional_calendar?: boolean;
  is_academic_calendar?: boolean;
  department_id?: string;
  teaching_learning_notes?: string;
  academic_year?: string;
  semester?: string;
  approved_by?: string;
  approved_by_name?: string;
  published_at?: string;
  source?: string;
}

export interface EventResponse extends EventCreate {
  id: string;
  creator_id?: string;
  creator_name?: string;
  creator_role?: string;
  created_at?: string;
  updated_at?: string;
  approval_id?: string;
  requires_approval?: boolean;
}

export interface InstitutionalEventItem {
  id?: string;
  title: string;
  date?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  category: string;
  description?: string;
  teaching_learning_notes?: string;
  location?: string;
  event_type?: string;
  date_precision?: string;
  confidence?: number;
  review_status?: string;
  uncertainty_reason?: string;
  is_tentative?: boolean;
  source_page?: number;
  source_text?: string;
  original_date_text?: string;
  is_duplicate?: boolean;
  duplicate_of_id?: string;
  duplicate_reason?: string;
  extraction_method?: string;
}

export interface InstitutionalCalendarUploadResponse {
  draft_id: string;
  filename: string;
  file_url: string;
  academic_year: string;
  semester: string;
  total_extracted: number;
  events: InstitutionalEventItem[];
  message: string;
  pages_processed?: number;
  high_confidence_count?: number;
  medium_confidence_count?: number;
  low_confidence_count?: number;
  duplicate_count?: number;
  tentative_count?: number;
}

export interface InstitutionalCalendarPublishRequest {
  draft_id?: string;
  academic_year?: string;
  semester?: string;
  events: InstitutionalEventItem[];
}

export interface InstitutionalCalendarHistoryItem {
  id: string;
  event_id?: string;
  event_title: string;
  action_type: string;
  field_changed?: string;
  previous_value?: string;
  updated_value?: string;
  modified_by: string;
  modified_by_role?: string;
  modified_at: string;
}

export interface AICalendarQueryRequest {
  question: string;
}

export interface AICalendarQueryResponse {
  question: string;
  answer: string;
  sources_count: number;
}

export interface Subtask {
  id: string;
  title: string;
  completed: boolean;
}

export interface TaskCreate {
  title: string;
  assigned: string;
  deadline: string;
  assignees?: string[];
  assignee_ids?: string[];
  priority?: string;
  status?: string;
  progress?: string;
  description?: string;
  category?: string;
  start_date?: string;
  deadline_time?: string;
  estimated_effort?: string;
  reminder?: string;
  require_approval?: boolean;
  assigned_id?: string;
  subtasks?: Subtask[];
  goal_id?: string;
  department_id?: string;
  is_admin_assigned?: boolean;
  assigned_role?: string;
  verified_progress?: string;
  reported_progress?: string;
  verification_status?: string;
  verified_by?: string;
  verified_at?: string;
  rejection_reason?: string;
  depends_on?: string[];
  dependency_status?: "READY" | "BLOCKED" | "COMPLETED";
  blocked_by?: any[];
}

export interface TaskUpdate {
  title?: string;
  assigned?: string;
  deadline?: string;
  priority?: string;
  status?: string;
  progress?: string;
  description?: string;
  category?: string;
  start_date?: string;
  deadline_time?: string;
  estimated_effort?: string;
  reminder?: string;
  require_approval?: boolean;
  assigned_id?: string;
  assignees?: string[];
  assignee_ids?: string[];
  subtasks?: Subtask[];
  goal_id?: string;
  reschedule_reason?: string;
  depends_on?: string[];
  dependency_status?: "READY" | "BLOCKED" | "COMPLETED";
  blocked_by?: any[];
}

export interface TaskResponse extends TaskCreate {
  id: string;
  created_at?: string;
  creator_id?: string;
  creator_name?: string;
  creator_role?: string;
  approval_status?: string;
  approval_id?: string;
  approved_by?: string;
  is_active?: boolean;
  risk_score?: number;
  risk_level?: "LOW" | "MEDIUM" | "HIGH";
  risk_factors?: string[];
  comments?: TaskCommentResponse[];
  attachments?: TaskAttachmentResponse[];
  blocks?: any[];
}

export interface ApprovalCreate {
  title: string;
  requested: string;
  assigned: string;
  priority?: string;
  status?: string;
  comments?: string;
  event_id?: string;
  department_id?: string;
  requester_id?: string;
  approver_id?: string;
  item_type?: string;
}

export interface ApprovalUpdate {
  status?: string;
  comments?: string;
}

export interface ApprovalResponse extends ApprovalCreate {
  id: string;
  task_id?: string;
  report_id?: string;
  join_request_id?: string;
  target_route?: string;
  reviewed_at?: string;
  created_at?: string;
}

export interface NotificationCreate {
  title: string;
  message: string;
  type?: string;
  priority?: string;
  target_route?: string;
  entity_id?: string;
  entity_type?: string;
  icon?: string;
  status?: string;
  time?: string;
  is_read?: boolean;
}

export interface NotificationResponse extends NotificationCreate {
  id: string;
  created_at?: string;
}

export interface UnreadCountResponse {
  unread_count: number;
}

export interface AIChatRequest {
  message: string;
}

export interface AIChatResponse {
  user: string;
  ai: string;
  engine?: string;
  latency_ms?: number;
  suggested_followups?: string[];
}

export interface AIChatHistoryItem {
  id: string;
  user_id: string;
  message: string;
  response: string;
  engine?: string;
  latency_ms?: number;
  created_at: string;
  timestamp_readable: string;
}

export interface AIContextSummaryResponse {
  department_name: string;
  user_role: string;
  gemini_configured: boolean;
  active_engine: string;
  my_open_tasks: number;
  overdue_tasks: number;
  high_risk_tasks: number;
  active_goals: number;
  at_risk_goals: number;
  overdue_milestones: number;
  pending_approvals: number;
  pending_proposals: number;
  upcoming_events: number;
  unread_notifications: number;
}

export interface AcademicCalendarUploadResponse {
  message: string;
  total_imported: number;
  department_id: string;
  events: EventResponse[];
  academic_calendar_last_updated: string;
}

export interface AIReportResponse {
  title?: string;
  summary: string;
  recommendations: string[];
  generated_at: string;
}

export interface UserSettingsResponse {
  user_id: string;
  ai_recommendation?: boolean;
  task_analysis?: boolean;
  deadline_alert?: boolean;
  email_notifications?: boolean;
}

export interface UserSettingsUpdate {
  ai_recommendation?: boolean;
  task_analysis?: boolean;
  deadline_alert?: boolean;
  email_notifications?: boolean;
}

export interface DepartmentProfileResponse {
  department?: string;
  institute?: string;
  platform?: string;
  purpose?: string;
  version?: string;
  status?: string;
}

export interface SearchResultItem {
  id: string;
  title: string;
  type: string;
}

export interface GlobalSearchResponse {
  query: string;
  results: SearchResultItem[];
}


export interface TaskRequestCreate {
  title: string;
  description: string;
  category?: string;
  priority?: string;
  suggested_deadline: string;
  estimated_effort?: string;
  additional_notes?: string;
}

export interface TaskRequestResponse extends TaskRequestCreate {
  id: string;
  requester_id: string;
  requester_name: string;
  status: string;
  created_at: string;
  reviewed_at?: string;
  reviewed_by?: string;
  rejection_reason?: string;
  created_task_id?: string;
}

export interface TaskCommentCreate {
  content: string;
  mentions: string[];
}

export interface TaskCommentResponse extends TaskCommentCreate {
  id: string;
  task_id: string;
  author_id: string;
  author_name: string;
  author_role?: string;
  created_at: string;
  updated_at: string;
}

export interface TaskAttachmentResponse {
  id: string;
  task_id: string;
  file_name: string;
  file_type: string;
  file_size: number;
  storage_path: string;
  uploaded_by: string;
  uploaded_by_role?: string;
  attachment_type?: string;
  created_at: string;
}

export interface GoalMilestoneCreate {
  title: string;
  description: string;
  start_date?: string;
  due_date: string;
  order: number;
  status?: string;
  priority?: string;
  weight?: number;
  assigned_faculty_id?: string;
  task_completion_contributes?: boolean;
}

export interface GoalMilestoneResponse extends GoalMilestoneCreate {
  id: string;
  goal_id: string;
  assigned_faculty_name?: string;
  linked_task_ids?: string[];
  linked_event_ids?: string[];
  completion_evidence?: string;
  verification_status?: string;
  verification_comments?: string;
  progress?: number;
  completed_at?: string;
  created_at: string;
  updated_at: string;
}

export interface GoalCheckinResponse {
  id: string;
  goal_id: string;
  milestone_id?: string;
  user_id: string;
  user_name: string;
  user_role: string;
  message: string;
  created_at: string;
}

export interface GoalEvidenceResponse {
  id: string;
  goal_id: string;
  milestone_id?: string;
  submitted_by: string;
  submitted_by_name: string;
  evidence_type: string;
  title: string;
  description?: string;
  file_id?: string;
  file_url?: string;
  filename?: string;
  status: string;
  reviewed_by?: string;
  reviewed_by_name?: string;
  review_comments?: string;
  created_at: string;
  reviewed_at?: string;
}

export interface GoalActivityResponse {
  id: string;
  goal_id: string;
  user_id: string;
  user_name?: string;
  user_role: string;
  action_type: string;
  description: string;
  timestamp: string;
  related_entity_id?: string;
}

export interface GoalTemplate {
  id: string;
  name: string;
  category: string;
  priority: string;
  target_metric: string;
  target_value: number;
  target_unit: string;
  measurement_method: string;
  expected_outcome: string;
  description: string;
  milestones: Array<{
    title: string;
    description: string;
    order: number;
    weight: number;
    offset_days: number;
  }>;
}

export interface GoalProposalCreate {
  title: string;
  description: string;
  category: string;
  academic_year: string;
  semester: string;
  proposed_start_date: string;
  proposed_target_date: string;
  target_metric?: string;
  target_value?: number;
  target_unit?: string;
  expected_outcome?: string;
  suggested_lead_faculty_id?: string;
  suggested_supporting_faculty_ids?: string[];
  supporting_document_url?: string;
  supporting_document_name?: string;
  department_id?: string;
}

export interface GoalProposalResponse extends GoalProposalCreate {
  id: string;
  proposer_id: string;
  proposer_name: string;
  proposer_role: string;
  status: 'PENDING_REVIEW' | 'UNDER_REVIEW' | 'REVISION_REQUESTED' | 'APPROVED' | 'REJECTED';
  reviewer_id?: string;
  reviewer_name?: string;
  reviewer_comments?: string;
  review_history: Array<{
    action: string;
    actor_id: string;
    actor_name: string;
    actor_role?: string;
    comments?: string;
    timestamp: string;
  }>;
  converted_goal_id?: string;
  created_at: string;
  updated_at: string;
  reviewed_at?: string;
}

export interface DepartmentGoalCreate {
  title: string;
  description: string;
  category?: string;
  academic_year?: string;
  semester?: string;
  priority?: string;
  start_date: string;
  target_date: string;
  status?: string;
  department_id?: string | null;
  lead_faculty_id?: string;
  supporting_faculty_ids?: string[];
  target_metric?: string;
  target_value?: number;
  target_unit?: string;
  measurement_method?: string;
  expected_outcome?: string;
  achieved_value?: number;
  template_id?: string;
  initial_milestones?: GoalMilestoneCreate[];
}

export interface DepartmentGoalResponse extends DepartmentGoalCreate {
  id: string;
  owner_id: string;
  owner_name?: string;
  created_by?: string;
  created_by_role?: string;
  lead_faculty_name?: string;
  supporting_faculty_names?: string[];
  health_status?: string;
  health_warnings?: string[];
  hold_reason?: string;
  milestone_ids?: string[];
  source_proposal_id?: string;
  approved_by?: string;
  approved_by_name?: string;
  approved_at?: string;
  completed_at?: string;
  completion_requested?: boolean;
  completion_requested_by?: string;
  completion_requested_at?: string;
  is_archived?: boolean;
  progress?: number;
  progress_pct?: string;
  linked_tasks_count?: number;
  completed_tasks_count?: number;
  linked_events_count?: number;
  created_at: string;
  updated_at: string;
  milestones: GoalMilestoneResponse[];
  linked_tasks?: Array<{
    id: string;
    title: string;
    status: string;
    assigned?: string;
    assigned_id?: string;
    deadline?: string;
    priority?: string;
    milestone_id?: string;
  }>;
  linked_events?: Array<{
    id: string;
    title: string;
    start_date: string;
    end_date?: string;
    status: string;
    category?: string;
    location?: string;
  }>;
  checkins?: GoalCheckinResponse[];
  evidence?: GoalEvidenceResponse[];
  activity_history?: GoalActivityResponse[];
}

export interface AIPriorityItem {
  task_id: string;
  title: string;
  risk_level: 'HIGH' | 'MEDIUM' | 'LOW';
  priority_score: number;
  rank?: number;
  priority?: string;
  risk_score?: number;
  why?: string[];
  reason: string;
  suggested_action: string;
}

export interface HODActionItem {
  id: string;
  type: string;
  title: string;
  urgency: 'HIGH' | 'MEDIUM' | 'LOW';
  description: string;
  target_route: string | null;
  target_id?: string;
  priority_level: number;
}

export interface FacultyPerformance {
  faculty_id: string;
  faculty_name: string;
  total_tasks: number;
  completed: number;
  on_time: number;
  late: number;
  pending: number;
  overdue: number;
  completion_rate: number;
  on_time_rate: number;
  average_completion_time: number | null;
  current_workload: number;
  productivity_score: number;
  productivity_explanation: string;
}

export interface AIDashboardSummaryResponse {
  department_health_score: number;
  department_health_trend: string;
  risk_summary: string;
  ai_insights: string[];
  insights?: string[];
  teacher_priorities?: AIPriorityItem[];
  hod_actions?: HODActionItem[];
}

export interface ReportAttachmentItem {
  id: string;
  name: string;
  url: string;
  size: string;
  type: string;
}

export interface ReportCreate {
  title: string;
  description: string;
  reported_progress?: string;
  attachments?: TaskAttachmentResponse[];
}

export interface ReportUpdate {
  status?: string;
  review_notes?: string;
  accepted_progress?: string;
}

export interface ReportResponse {
  id: string;
  task_id: string;
  faculty_id: string;
  faculty_name: string;
  department_id: string;
  title: string;
  description: string;
  reported_progress?: string;
  attachments: TaskAttachmentResponse[];
  status: string;
  created_at: string;
  review_notes?: string;
  reviewed_at?: string;
  reviewed_by?: string;
  accepted_progress?: string;
  rejection_reason?: string;
}

export interface AIChecklistResponse {
  suggestions: string[];
}

export interface ConflictCheckRequest {
  event_id?: string;
  start_date: string;
  start_time: string;
  end_date: string;
  end_time: string;
  participant_ids: string[];
  participant_names: string[];
}

export interface ConflictItem {
  faculty_id?: string;
  faculty_name: string;
  conflicting_event_id: string;
  conflicting_event_title: string;
  start_date: string;
  start_time: string;
  end_date: string;
  end_time: string;
}

export interface ConflictCheckResponse {
  has_conflict: boolean;
  conflicts: ConflictItem[];
}

export interface WhatsAppSendRequest {
  faculty_id: string;
  message: string;
  template_name?: string;
}

export interface WhatsAppMessage {
  id: string;
  sender_id: string;
  sender_name?: string;
  recipient_id: string;
  recipient_name?: string;
  recipient_phone: string;
  message: string;
  message_type?: string;
  template_name?: string;
  status: 'sending' | 'sent' | 'delivered' | 'read' | 'failed';
  provider_message_id?: string;
  error_message?: string;
  created_at: string;
  sent_at?: string;
}

export interface WhatsAppFacultyStatus {
  id: string;
  name: string;
  email: string;
  designation?: string;
  phone?: string;
  whatsapp_enabled: boolean;
  current_workload?: number;
}

export interface WhatsAppOptInUpdate {
  phone?: string;
  whatsapp_enabled: boolean;
}

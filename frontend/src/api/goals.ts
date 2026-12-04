import { client, getAuthToken } from './client';
import {
  DepartmentGoalCreate,
  DepartmentGoalResponse,
  GoalActivityResponse,
  GoalCheckinResponse,
  GoalEvidenceResponse,
  GoalMilestoneCreate,
  GoalMilestoneResponse,
  GoalProposalCreate,
  GoalProposalResponse,
  GoalTemplate,
} from '../types';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api/v1';

export const goalsApi = {
  getTemplates: () => client<GoalTemplate[]>('/goals/templates'),

  getAll: (params?: {
    department_id?: string;
    academic_year?: string;
    semester?: string;
    category?: string;
    lead_faculty_id?: string;
    status?: string;
    priority?: string;
    include_archived?: boolean;
  }) => {
    const sp = new URLSearchParams();
    if (params) {
      if (params.department_id) sp.append('department_id', params.department_id);
      if (params.academic_year) sp.append('academic_year', params.academic_year);
      if (params.semester) sp.append('semester', params.semester);
      if (params.category) sp.append('category', params.category);
      if (params.lead_faculty_id) sp.append('lead_faculty_id', params.lead_faculty_id);
      if (params.status && params.status !== 'ALL') sp.append('status', params.status);
      if (params.priority && params.priority !== 'ALL') sp.append('priority', params.priority);
      if (params.include_archived) sp.append('include_archived', 'true');
    }
    const qs = sp.toString();
    return client<DepartmentGoalResponse[]>(qs ? `/goals?${qs}` : '/goals');
  },

  getById: (id: string) => client<DepartmentGoalResponse>(`/goals/${id}`),

  create: (data: DepartmentGoalCreate) =>
    client<DepartmentGoalResponse>('/goals', { method: 'POST', data }),

  update: (id: string, data: Partial<DepartmentGoalCreate>) =>
    client<DepartmentGoalResponse>(`/goals/${id}`, { method: 'PATCH', data }),

  delete: (id: string) => client<{ message: string }>(`/goals/${id}`, { method: 'DELETE' }),

  toggleHold: (id: string, on_hold: boolean, reason?: string) =>
    client<DepartmentGoalResponse>(`/goals/${id}/hold`, { method: 'POST', data: { on_hold, reason } }),

  requestCompletion: (id: string, notes?: string) =>
    client<DepartmentGoalResponse>(`/goals/${id}/request-completion`, { method: 'POST', data: { notes } }),

  verifyCompletion: (id: string, decision: 'APPROVE' | 'REJECT', comments?: string) =>
    client<DepartmentGoalResponse>(`/goals/${id}/verify-completion`, {
      method: 'POST',
      data: { decision, comments },
    }),

  archive: (id: string) =>
    client<DepartmentGoalResponse>(`/goals/${id}/archive`, { method: 'POST', data: {} }),

  // Proposals
  getProposals: (params?: { status?: string; department_id?: string }) => {
    const sp = new URLSearchParams();
    if (params?.status && params.status !== 'ALL') sp.append('status', params.status);
    if (params?.department_id) sp.append('department_id', params.department_id);
    const qs = sp.toString();
    return client<GoalProposalResponse[]>(qs ? `/goals/proposals?${qs}` : '/goals/proposals');
  },

  submitProposal: (data: GoalProposalCreate) =>
    client<GoalProposalResponse>('/goals/proposals', { method: 'POST', data }),

  updateProposal: (id: string, data: Partial<GoalProposalCreate>) =>
    client<GoalProposalResponse>(`/goals/proposals/${id}`, { method: 'PATCH', data }),

  reviewProposal: (
    id: string,
    data: {
      decision: 'APPROVE' | 'REJECT' | 'REQUEST_REVISION' | 'UNDER_REVIEW';
      comments?: string;
      lead_faculty_id?: string;
      supporting_faculty_ids?: string[];
      priority?: string;
    }
  ) => client<GoalProposalResponse>(`/goals/proposals/${id}/review`, { method: 'POST', data }),

  // Milestones
  createMilestone: (goalId: string, data: GoalMilestoneCreate) =>
    client<GoalMilestoneResponse>(`/goals/${goalId}/milestones`, { method: 'POST', data }),

  updateMilestone: (goalId: string, milestoneId: string, data: Partial<GoalMilestoneCreate>) =>
    client<GoalMilestoneResponse>(`/goals/${goalId}/milestones/${milestoneId}`, { method: 'PATCH', data }),

  deleteMilestone: (goalId: string, milestoneId: string) =>
    client<{ message: string }>(`/goals/${goalId}/milestones/${milestoneId}`, { method: 'DELETE' }),

  linkTask: (goalId: string, milestoneId: string, taskId: string) =>
    client<GoalMilestoneResponse>(`/goals/${goalId}/milestones/${milestoneId}/link-task`, {
      method: 'POST',
      data: { entity_id: taskId },
    }),

  createMilestoneTask: (
    goalId: string,
    milestoneId: string,
    data: { title: string; description?: string; assigned_id?: string; deadline: string; priority?: string; category?: string }
  ) =>
    client<any>(`/goals/${goalId}/milestones/${milestoneId}/tasks`, { method: 'POST', data }),

  linkEvent: (goalId: string, milestoneId: string, eventId: string) =>
    client<GoalMilestoneResponse>(`/goals/${goalId}/milestones/${milestoneId}/link-event`, {
      method: 'POST',
      data: { entity_id: eventId },
    }),

  createMilestoneEvent: (
    goalId: string,
    milestoneId: string,
    data: {
      title: string;
      description?: string;
      start_date: string;
      end_date?: string;
      start_time?: string;
      end_time?: string;
      location?: string;
      category?: string;
      priority?: string;
      participant_ids?: string[];
    }
  ) =>
    client<any>(`/goals/${goalId}/milestones/${milestoneId}/events`, { method: 'POST', data }),

  // Checkins & Evidence
  addCheckin: (goalId: string, message: string, milestone_id?: string) =>
    client<GoalCheckinResponse>(`/goals/${goalId}/checkins`, {
      method: 'POST',
      data: { message, milestone_id },
    }),

  submitEvidence: (
    goalId: string,
    data: {
      milestone_id?: string;
      evidence_type: string;
      title: string;
      description?: string;
      file_id?: string;
      file_url?: string;
      filename?: string;
      submit_for_verification?: boolean;
    }
  ) => client<GoalEvidenceResponse>(`/goals/${goalId}/evidence`, { method: 'POST', data }),

  reviewEvidence: (
    goalId: string,
    evidenceId: string,
    decision: 'APPROVE' | 'REJECT' | 'REQUEST_DOCUMENTS',
    comments?: string
  ) =>
    client<GoalEvidenceResponse>(`/goals/${goalId}/evidence/${evidenceId}/review`, {
      method: 'POST',
      data: { decision, comments },
    }),

  uploadSupportingFile: async (file: File): Promise<{ id: string; filename: string; url: string }> => {
    const formData = new FormData();
    formData.append('file', file);
    const token = getAuthToken();
    const resp = await fetch(`${API_BASE_URL}/files/upload`, {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: formData,
    });
    if (!resp.ok) {
      const errData = await resp.json().catch(() => null);
      throw new Error(errData?.detail || 'Failed to upload supporting document');
    }
    return resp.json();
  },
};

export type { GoalActivityResponse };

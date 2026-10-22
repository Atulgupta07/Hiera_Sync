import { client } from './client';
import { 
  ApprovalCreate, 
  ApprovalUpdate,
  ApprovalResponse 
} from '../types';

export const approvalsApi = {
  getAll: () => client<ApprovalResponse[]>('/approvals'),
  create: (data: ApprovalCreate) => client<ApprovalResponse>('/approvals', { data }),
  approve: (id: string, data?: ApprovalUpdate) => client<ApprovalResponse>(`/approvals/${id}/approve`, { method: 'PUT', data }),
  reject: (id: string, data?: ApprovalUpdate) => client<ApprovalResponse>(`/approvals/${id}/reject`, { method: 'PUT', data }),
  override: (id: string, data: { decision: 'APPROVE' | 'REJECT'; reason: string }) => 
    client<ApprovalResponse>(`/approvals/${id}/override`, { method: 'PUT', data }),
  delete: (id: string) => client<{ message: string }>(`/approvals/${id}`, { method: 'DELETE' }),
};

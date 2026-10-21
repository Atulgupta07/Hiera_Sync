import { client } from './client';
import { 
  DashboardStatsResponse,
  ReportCreate,
  ReportResponse,
  ReportUpdate,
  ActivityLogResponse,
  DepartmentReportSummary
} from '../types';

export const reportsApi = {
  createTaskReport: (taskId: string, data: ReportCreate) => 
    client<ReportResponse>(`/reports/tasks/${taskId}/reports`, { method: 'POST', data }),
    
  getTaskReports: (taskId: string) => 
    client<ReportResponse[]>(`/reports/tasks/${taskId}/reports`),
    
  updateTaskReport: (reportId: string, data: ReportUpdate) => 
    client<ReportResponse>(`/reports/reports/${reportId}`, { method: 'PATCH', data }),
    
  getLedger: (params?: { department_id?: string; status?: string; faculty_id?: string }) => {
    const q = new URLSearchParams();
    if (params?.department_id) q.append('department_id', params.department_id);
    if (params?.status) q.append('status', params.status);
    if (params?.faculty_id) q.append('faculty_id', params.faculty_id);
    const queryString = q.toString() ? `?${q.toString()}` : '';
    return client<ReportResponse[]>(`/reports/ledger${queryString}`);
  },

  getAuditTrail: (params?: { item_type?: string; item_id?: string; limit?: number }) => {
    const q = new URLSearchParams();
    if (params?.item_type) q.append('item_type', params.item_type);
    if (params?.item_id) q.append('item_id', params.item_id);
    if (params?.limit) q.append('limit', String(params.limit));
    const queryString = q.toString() ? `?${q.toString()}` : '';
    return client<any[]>(`/reports/audit-trail${queryString}`);
  },

  getDashboardStats: () => client<DashboardStatsResponse>('/reports/dashboard-stats'),
  getRecentActivities: () => client<ActivityLogResponse[]>('/reports/recent-activities'),
  getSummary: () => client<DepartmentReportSummary>('/reports/summary'),
  exportReport: () => client<any>('/reports/export'),
};

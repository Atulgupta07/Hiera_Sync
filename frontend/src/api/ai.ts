import { client } from './client';
import { 
  AIChatRequest, 
  AIChatResponse,
  AIChatHistoryItem,
  AIContextSummaryResponse,
  AIDashboardSummaryResponse,
  AIReportResponse,
  AIChecklistResponse
} from '../types';

export const aiApi = {
  getChecklistSuggestions: (title: string, description: string) => client<AIChecklistResponse>('/ai/checklist-suggestions', { method: 'POST', data: { title, description } }),
  chat: (data: AIChatRequest) => client<AIChatResponse>('/ai/chat', { data }),
  getHistory: () => client<AIChatHistoryItem[]>('/ai/history'),
  clearHistory: () => client<{ message: string }>('/ai/history', { method: 'DELETE' }),
  getDashboardSummary: () => client<AIDashboardSummaryResponse>('/ai/dashboard-summary'),
  getContextSummary: () => client<AIContextSummaryResponse>('/ai/context-summary'),
  generateReport: () => client<AIReportResponse>('/ai/generate-report', { data: {} }),
  getCalendarInsights: () => client<any>('/ai/calendar-insights'),
  getApprovalSuggestions: () => client<any>('/ai/approval-suggestions'),
  getNotificationSummary: () => client<any>('/ai/notification-summary', { data: {} }),
};

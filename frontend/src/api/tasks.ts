import { client } from './client';
import {
  TaskCreate,
  TaskUpdate,
  TaskResponse
} from '../types';

export const tasksApi = {
  getAll: (skip = 0, limit = 100) =>
    client<TaskResponse[]>(`/tasks?skip=${skip}&limit=${limit}`),

  getById: (id: string) =>
    client<TaskResponse>(`/tasks/${id}`),

  create: (data: TaskCreate) =>
    client<TaskResponse>('/tasks', { data }),

  update: (id: string, data: TaskUpdate) =>
    client<TaskResponse>(`/tasks/${id}`, { method: 'PUT', data }),

  delete: (id: string) =>
    client<{ message: string }>(`/tasks/${id}`, { method: 'DELETE' }),

  review: (id: string, decision: 'APPROVE' | 'RECHECK' | 'REJECT', remarks?: string, acceptedProgress?: string) =>
    client<TaskResponse>(`/tasks/${id}/review`, {
      method: 'POST',
      data: { decision, remarks, ...(acceptedProgress ? { accepted_progress: acceptedProgress } : {}) },
    }),
    
  getActivity: (id: string) =>
    client<any[]>(`/tasks/${id}/activity`),
    
  getWorkLogs: (id: string) =>
    client<any[]>(`/tasks/${id}/work-log`),
    
  addWorkLog: (id: string, data: { time_spent: string; progress: string; notes: string; document_reference?: string }) =>
    client<any>(`/tasks/${id}/work-log`, { method: 'POST', data }),
    
  getDependencies: (id: string) =>
    client<{
      task_id: string;
      dependency_status: 'READY' | 'BLOCKED' | 'COMPLETED';
      prerequisites: Array<{
        id: string;
        title: string;
        status: string;
        assigned: string;
        verified_progress: string;
        deadline: string;
      }>;
      downstream_blocked: Array<{
        id: string;
        title: string;
        status: string;
        assigned: string;
        dependency_status: string;
        deadline: string;
      }>;
    }>(`/tasks/${id}/dependencies`),
};

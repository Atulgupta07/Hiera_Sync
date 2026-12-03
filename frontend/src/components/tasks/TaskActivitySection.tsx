import React, { useState, useEffect } from 'react';
import { tasksApi } from '../../api';
import { Activity, Clock } from 'lucide-react';

interface TaskActivitySectionProps {
  taskId: string;
  role: string;
  onWorkLogAdded?: () => void;
  canSubmitWorkLog?: boolean;
}

export default function TaskActivitySection({ taskId, role, onWorkLogAdded, canSubmitWorkLog }: TaskActivitySectionProps) {
  const [activities, setActivities] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  // New Work Log State
  const [timeSpent, setTimeSpent] = useState('');
  const [progress, setProgress] = useState('50%');
  const [notes, setNotes] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const isHod = role === 'HOD' || role === 'ADMIN';
  const showWorkLogForm = canSubmitWorkLog !== undefined ? canSubmitWorkLog : !isHod;

  const fetchData = async () => {
    try {
      const actRes = await tasksApi.getActivity(taskId);
      setActivities(actRes || []);
    } catch (err) {
      console.error("Failed to load task activity:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, [taskId]);

  const handleAddWorkLog = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!timeSpent.trim() || !notes.trim()) return;
    setSubmitting(true);
    try {
      await tasksApi.addWorkLog(taskId, {
        time_spent: timeSpent,
        progress: progress,
        notes: notes
      });
      setTimeSpent('');
      setNotes('');
      await fetchData();
      if (onWorkLogAdded) onWorkLogAdded();
    } catch (err: any) {
      alert("Failed to submit work log: " + (err.message || "Unknown error"));
    } finally {
      setSubmitting(false);
    }
  };

  const getEventIcon = (type: string) => {
    switch (type) {
      case 'TASK_CREATED': return '✨';
      case 'TASK_ASSIGNED': return '👤';
      case 'TASK_STARTED': return '▶️';
      case 'TASK_COMPLETED': return '✅';
      case 'PROGRESS_UPDATED': return '📈';
      case 'PROGRESS_REPORTED': return '📝';
      case 'DOCUMENT_UPLOADED': return '📎';
      case 'SUBMITTED_FOR_REVIEW': return '📤';
      case 'APPROVED': return '🎉';
      case 'REJECTED': return '❌';
      case 'REOPENED': return '🔄';
      case 'WORK_LOG_ADDED': return '⏱️';
      default: return '🔹';
    }
  };

  const formatTime = (ts: string) => {
    if (!ts) return '';
    const d = new Date(ts);
    return d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' });
  };

  return (
    <div className="space-y-4">
      {/* Work Log Form - For Assignees (Faculty, Teachers, Students, or HOD on Admin directives) */}
      {showWorkLogForm && (
        <div className="bg-indigo-50/50 p-4 rounded-xl border border-indigo-100 space-y-3">
          <div className="flex justify-between items-center">
            <h4 className="text-xs font-bold uppercase tracking-wider text-indigo-900 flex items-center gap-1.5">
              <Clock className="w-3.5 h-3.5" /> Submit Work Log
            </h4>
            <span className="text-[10px] text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
              Requires HOD Verification
            </span>
          </div>

          <form onSubmit={handleAddWorkLog} className="space-y-2.5">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Time Spent</label>
                <input 
                  type="text" 
                  required
                  value={timeSpent}
                  onChange={e => setTimeSpent(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white focus:ring-2 focus:ring-indigo-500 outline-none" 
                  placeholder="e.g. 2h 30m" 
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-600 mb-1">Reported Progress</label>
                <select 
                  value={progress}
                  onChange={e => setProgress(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white focus:ring-2 focus:ring-indigo-500 outline-none font-medium"
                >
                  <option value="25%">25% - In Progress</option>
                  <option value="50%">50% - Halfway Done</option>
                  <option value="75%">75% - Substantial</option>
                  <option value="100%">100% - Ready for Final Approval</option>
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-medium text-slate-600 mb-1">Work Description & Accomplishments</label>
              <textarea 
                required
                value={notes}
                onChange={e => setNotes(e.target.value)}
                placeholder="What did you complete during this work session?"
                className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white focus:ring-2 focus:ring-indigo-500 outline-none h-16"
              />
            </div>

            <div className="flex justify-end">
              <button 
                type="submit"
                disabled={submitting || !timeSpent.trim() || !notes.trim()}
                className="bg-indigo-600 hover:bg-indigo-700 text-white px-3 py-1.5 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition disabled:opacity-50"
              >
                {submitting ? 'Submitting...' : 'Log Work for Verification'}
              </button>
            </div>
          </form>
        </div>
      )}

      {/* Task Journey Timeline */}
      <div className="bg-slate-50/70 p-4 rounded-xl border border-slate-200">
        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5 mb-3">
          <Activity className="w-3.5 h-3.5 text-indigo-600" /> Task Journey & Verification Log
        </h4>

        <div className="max-h-56 overflow-y-auto space-y-3">
          {loading ? (
            <p className="text-xs text-slate-400 py-2">Loading journey history...</p>
          ) : activities.length === 0 ? (
            <p className="text-xs text-slate-400 italic text-center py-2 m-0">No journey activity recorded yet.</p>
          ) : (
            activities.map((act) => (
              <div key={act.id} className="flex gap-2.5 text-xs">
                <div className="w-6 h-6 rounded-full bg-white border border-slate-200 flex items-center justify-center text-xs shrink-0 shadow-2xs">
                  {getEventIcon(act.event_type)}
                </div>
                <div className="flex-1 pb-1">
                  <div className="flex justify-between items-baseline">
                    <span className="font-bold text-slate-800 text-[11px]">
                      {act.event_type.replace(/_/g, ' ')}
                    </span>
                    <span className="text-[10px] text-slate-400">
                      {formatTime(act.timestamp)}
                    </span>
                  </div>
                  <div className="text-[10px] text-slate-500">
                    by <span className="font-semibold text-slate-700">{act.user_name}</span>
                  </div>
                  {act.description && (
                    <div className="text-[11px] text-slate-600 mt-1 bg-white p-2 rounded border border-slate-200/80">
                      {act.description}
                    </div>
                  )}
                  {(act.previous_value || act.new_value) && (
                    <div className="text-[10px] text-slate-500 mt-0.5 flex gap-1.5 items-center">
                      {act.previous_value && <span className="line-through text-slate-400">{act.previous_value}</span>}
                      {act.previous_value && act.new_value && <span>→</span>}
                      {act.new_value && <span className="font-semibold text-indigo-600">{act.new_value}</span>}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}

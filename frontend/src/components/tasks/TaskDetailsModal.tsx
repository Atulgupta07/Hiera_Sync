import { useState, useEffect } from 'react';
import { useAuth } from '../../contexts/AuthContext';
import { TaskResponse, Subtask, EmployeeResponse } from '../../types';
import { tasksApi, employeesApi } from '../../api';
import TaskComments from './TaskComments';
import TaskAttachments from './TaskAttachments';
import TaskActivitySection from './TaskActivitySection';
import TaskReports from './TaskReports';
import FacultyMultiSelect from './FacultyMultiSelect';
import { getTaskVerificationState } from '../../utils/taskVerification';
import {
  CheckSquare,
  Square,
  X,
  Clock,
  User as UserIcon,
  CheckCircle2,
  ShieldCheck,
  RotateCcw,
  XCircle,
  AlertTriangle,
  Link as LinkIcon,
  Check,
  Pencil,
  Save
} from 'lucide-react';

interface TaskDetailsModalProps {
  task: TaskResponse;
  role: string;
  onClose: () => void;
  onUpdate: (updatedTask?: TaskResponse) => void;
  facultyList?: EmployeeResponse[];
  initialEditMode?: boolean;
  onDelegateTask?: (task: TaskResponse) => void;
}

const toDateInputValue = (val?: string) => {
  if (!val) return "";
  return val.length >= 10 ? val.slice(0, 10) : val;
};

const deriveTaskAssigneeIds = (
  taskObj: TaskResponse,
  members: EmployeeResponse[]
): string[] => {
  if (taskObj.assignee_ids && taskObj.assignee_ids.length > 0) {
    return Array.from(new Set(taskObj.assignee_ids.filter(Boolean)));
  }
  if (taskObj.assigned_id) {
    return [taskObj.assigned_id];
  }
  if (taskObj.assigned && members.length > 0) {
    const names = taskObj.assigned
      .split(",")
      .map((s) => s.trim().toLowerCase())
      .filter(Boolean);
    const matched = members
      .filter((m) => names.includes((m.name || "").trim().toLowerCase()))
      .map((m) => m.id);
    if (matched.length > 0) return Array.from(new Set(matched));
  }
  return [];
};

export default function TaskDetailsModal({
  task,
  role,
  onClose,
  onUpdate,
  facultyList = [],
  initialEditMode = false,
  onDelegateTask
}: TaskDetailsModalProps) {
  const [currentTask, setCurrentTask] = useState<TaskResponse>(task);
  const [subtasks, setSubtasks] = useState<Subtask[]>(task.subtasks || []);
  const [newSubtaskTitle, setNewSubtaskTitle] = useState("");
  const [updating, setUpdating] = useState(false);
  const [adminRemarks, setAdminRemarks] = useState("");
  const [activeTab, setActiveTab] = useState<'OVERVIEW' | 'DEPENDENCIES' | 'REPORTS' | 'FILES' | 'COMMENTS'>('OVERVIEW');
  const [isEditing, setIsEditing] = useState(initialEditMode);
  const [editError, setEditError] = useState("");
  const [editSuccess, setEditSuccess] = useState("");
  const [loadedFaculty, setLoadedFaculty] = useState<EmployeeResponse[]>(facultyList);
  const [editForm, setEditForm] = useState({
    title: task.title || "",
    description: task.description || "",
    start_date: toDateInputValue(task.start_date),
    deadline: toDateInputValue(task.deadline),
    deadline_time: task.deadline_time || "",
    priority: task.priority || "High",
    estimated_effort: task.estimated_effort || "",
    category: task.category || "General",
    reschedule_reason: "",
    assignee_ids: deriveTaskAssigneeIds(task, facultyList),
  });
  const [depData, setDepData] = useState<{
    prerequisites: any[];
    downstream_blocked: any[];
    dependency_status: string;
  }>({
    prerequisites: [],
    downstream_blocked: [],
    dependency_status: task.dependency_status || 'READY'
  });
  const [allDepartmentTasks, setAllDepartmentTasks] = useState<TaskResponse[]>([]);
  const [selectedPrereqId, setSelectedPrereqId] = useState("");

  const { user } = useAuth();
  const normalizedRole = (role || user?.role || "").trim().toUpperCase();
  const isAdmin = normalizedRole === "ADMIN";
  const isHodRole = normalizedRole === "HOD";
  const isHod = isAdmin || isHodRole;
  const isTeacherRole = normalizedRole === "FACULTY" || normalizedRole === "TEACHER";
  const isAssigneeForCurrentUser =
    user?.id === currentTask.assigned_id ||
    Boolean(user?.id && (currentTask.assignee_ids || []).includes(user.id)) ||
    Boolean(user?.name && currentTask.assigned && currentTask.assigned.toLowerCase().includes(user.name.toLowerCase()));
  const isAdminAssignedToHod = isHodRole && (currentTask.creator_role || "").toUpperCase() === "ADMIN" && isAssigneeForCurrentUser;
  const isTeacherCreator = isTeacherRole && currentTask.creator_id === user?.id;
  const isBeforeApproval =
    ["PENDING", "REJECTED", "REVISION_REQUIRED"].includes((currentTask.approval_status || "").toUpperCase()) ||
    currentTask.status === "Pending Approval" ||
    currentTask.is_active === false;
  const canEditTask = isAdmin || (isHodRole && !isAdminAssignedToHod) || (isTeacherCreator && isBeforeApproval);
  const canEditAssignees = isAdmin || (isHodRole && !isAdminAssignedToHod);

  useEffect(() => {
    if (facultyList.length > 0) {
      setLoadedFaculty(facultyList);
    } else if (canEditAssignees) {
      employeesApi.getAll().then(setLoadedFaculty).catch(() => {});
    }
  }, [facultyList, canEditAssignees]);

  const eligibleEditAssignees = loadedFaculty.filter((f, idx, arr) => {
    if (f.status === "DELETED" || f.status === "INACTIVE") return false;
    if (arr.findIndex((item) => item.id === f.id) !== idx) return false;
    if (user?.id && f.id === user.id) return false;
    const fRole = (f.role || "").toUpperCase();
    if (fRole === "ADMIN" || fRole === "STUDENT" || fRole === "STUDENT_REP") return false;
    if (isHodRole && fRole === "HOD") return false;
    if (isHodRole && user?.department_id && f.department_id && f.department_id !== user.department_id) return false;
    return true;
  });

  useEffect(() => {
    setCurrentTask(task);
    setSubtasks(task.subtasks || []);
    setEditForm({
      title: task.title || "",
      description: task.description || "",
      start_date: toDateInputValue(task.start_date),
      deadline: toDateInputValue(task.deadline),
      deadline_time: task.deadline_time || "",
      priority: task.priority || "High",
      estimated_effort: task.estimated_effort || "",
      category: task.category || "General",
      reschedule_reason: "",
      assignee_ids: deriveTaskAssigneeIds(task, loadedFaculty),
    });
  }, [task, loadedFaculty]);

  useEffect(() => {
    // Fetch dependency info
    tasksApi.getDependencies(currentTask.id).then(res => {
      setDepData({
        prerequisites: res.prerequisites || [],
        downstream_blocked: res.downstream_blocked || [],
        dependency_status: res.dependency_status || 'READY'
      });
    }).catch(() => {});

    if (isHod) {
      tasksApi.getAll().then(tasks => {
        setAllDepartmentTasks(tasks.filter(t => t.id !== currentTask.id));
      }).catch(() => {});
    }
  }, [currentTask.id, isHod]);

  const toggleSubtask = async (id: string) => {
    const updated = subtasks.map(s => s.id === id ? { ...s, completed: !s.completed } : s);
    setSubtasks(updated);
    
    setUpdating(true);
    try {
      await tasksApi.update(task.id, { subtasks: updated });
      onUpdate();
    } catch (err) {
      alert("Failed to update checklist.");
      setSubtasks(subtasks);
    } finally {
      setUpdating(false);
    }
  };

  const addSubtask = async () => {
    if (!newSubtaskTitle.trim() || !isHod) return;
    const newSt: Subtask = { id: Date.now().toString(), title: newSubtaskTitle.trim(), completed: false };
    const updated = [...subtasks, newSt];
    setSubtasks(updated);
    setNewSubtaskTitle("");
    
    setUpdating(true);
    try {
      await tasksApi.update(task.id, { subtasks: updated });
      onUpdate();
    } catch (err) {
      alert("Failed to add subtask.");
    } finally {
      setUpdating(false);
    }
  };

  const removeSubtask = async (id: string) => {
    if (!isHod) return;
    const updated = subtasks.filter(s => s.id !== id);
    setSubtasks(updated);
    setUpdating(true);
    try {
      await tasksApi.update(task.id, { subtasks: updated });
      onUpdate();
    } catch (err) {
      alert("Failed to remove subtask.");
    } finally {
      setUpdating(false);
    }
  };

  const handleAddPrerequisite = async () => {
    if (!selectedPrereqId || !isHod) return;
    const current = task.depends_on || [];
    if (current.includes(selectedPrereqId)) return;
    const newDepends = [...current, selectedPrereqId];
    
    setUpdating(true);
    try {
      await tasksApi.update(task.id, { depends_on: newDepends });
      setSelectedPrereqId("");
      const res = await tasksApi.getDependencies(task.id);
      setDepData({
        prerequisites: res.prerequisites || [],
        downstream_blocked: res.downstream_blocked || [],
        dependency_status: res.dependency_status || 'READY'
      });
      onUpdate();
    } catch (err: any) {
      alert("Failed to link prerequisite: " + (err.message || "Unknown error"));
    } finally {
      setUpdating(false);
    }
  };

  const handleRemovePrerequisite = async (prereqId: string) => {
    if (!isHod) return;
    const current = task.depends_on || [];
    const newDepends = current.filter(id => id !== prereqId);
    
    setUpdating(true);
    try {
      await tasksApi.update(task.id, { depends_on: newDepends });
      const res = await tasksApi.getDependencies(task.id);
      setDepData({
        prerequisites: res.prerequisites || [],
        downstream_blocked: res.downstream_blocked || [],
        dependency_status: res.dependency_status || 'READY'
      });
      onUpdate();
    } catch (err: any) {
      alert("Failed to remove prerequisite: " + (err.message || "Unknown error"));
    } finally {
      setUpdating(false);
    }
  };

  const handleReviewDecision = async (decision: 'APPROVE' | 'RECHECK' | 'REJECT', acceptedProgress?: string) => {
    if ((decision === 'RECHECK' || decision === 'REJECT') && !adminRemarks.trim()) {
      alert(`Please enter remarks/reason for ${decision === 'RECHECK' ? 'revision request' : 'rejection'}.`);
      return;
    }

    setUpdating(true);
    try {
      const updated = await tasksApi.review(currentTask.id, decision, adminRemarks, acceptedProgress);
      setCurrentTask(updated);
      setAdminRemarks("");
      onUpdate(updated);
      onClose();
    } catch (err: any) {
      alert("Review action failed: " + (err.message || "Unknown error"));
    } finally {
      setUpdating(false);
    }
  };

  const handleSaveTaskEdits = async () => {
    if (!canEditTask) return;
    setEditError("");
    setEditSuccess("");

    if (!editForm.title.trim()) {
      setEditError("Task title is required.");
      return;
    }
    if (!editForm.deadline) {
      setEditError("Deadline date is required.");
      return;
    }
    if (editForm.start_date && editForm.deadline < editForm.start_date) {
      setEditError("Deadline date cannot be earlier than start date.");
      return;
    }

    const dedupedAssigneeIds = Array.from(new Set((editForm.assignee_ids || []).filter(Boolean)));
    if (canEditAssignees && eligibleEditAssignees.length > 0 && dedupedAssigneeIds.length === 0) {
      setEditError("Please assign at least one faculty member.");
      return;
    }

    const resolvedNames = dedupedAssigneeIds
      .map((id) => loadedFaculty.find((f) => f.id === id)?.name)
      .filter((n): n is string => Boolean(n));

    setUpdating(true);
    try {
      const updated = await tasksApi.update(currentTask.id, {
        title: editForm.title.trim(),
        description: editForm.description,
        start_date: editForm.start_date,
        deadline: editForm.deadline,
        deadline_time: editForm.deadline_time,
        priority: editForm.priority,
        estimated_effort: editForm.estimated_effort,
        category: editForm.category,
        reschedule_reason: editForm.reschedule_reason.trim() || undefined,
        ...(canEditAssignees && dedupedAssigneeIds.length > 0
          ? {
              assignee_ids: dedupedAssigneeIds,
              assigned_id: dedupedAssigneeIds[0],
              ...(resolvedNames.length > 0
                ? {
                    assignees: resolvedNames,
                    assigned: resolvedNames.join(", "),
                  }
                : {}),
            }
          : {}),
      });
      setCurrentTask(updated);
      setIsEditing(false);
      setEditSuccess("Task updated successfully.");
      onUpdate(updated);
    } catch (err: any) {
      setEditError(err?.message || "Failed to update task.");
    } finally {
      setUpdating(false);
    }
  };

  const verState = getTaskVerificationState(currentTask);
  const verifiedProgress = verState.verifiedProgress;
  const reportedProgress = currentTask.reported_progress || currentTask.progress || '0%';
  const isPendingVerification = currentTask.verification_status === 'PENDING' || currentTask.status === 'Awaiting Approval';
  const isVerifiedApproved = verState.isVerifiedWork;
  const isTaskCompleted = verState.isCompleted;
  const isCreationPending = (currentTask.approval_status || '').toUpperCase() === 'PENDING' || currentTask.status === 'Pending Approval';
  const isBlocked = (currentTask.dependency_status === 'BLOCKED' || depData.dependency_status === 'BLOCKED') && !isTaskCompleted;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-6 bg-slate-900/60 backdrop-blur-xs">
      <div 
        className="bg-white rounded-2xl shadow-2xl border border-slate-200 w-full max-w-4xl max-h-[92vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150"
        onClick={(e) => e.stopPropagation()}
      >
        {/* ========================================================
            1. STICKY MODAL HEADER
        ======================================================== */}
        <div className="px-6 py-4 border-b border-slate-100 flex items-start justify-between bg-slate-50/80 shrink-0">
          <div className="space-y-1 max-w-2xl">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200">
                {currentTask.category || "Task"}
              </span>
              <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${
                isTaskCompleted ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                currentTask.status === 'Awaiting Approval' || currentTask.status === 'Pending Approval' ? 'bg-purple-50 text-purple-700 border-purple-200' :
                currentTask.status === 'REVISION_REQUIRED' || currentTask.status === 'REJECTED' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                'bg-blue-50 text-blue-700 border-blue-200'
              }`}>
                {currentTask.status}
              </span>
              {verState.badgeLabel && (
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
                  <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                  {verState.badgeLabel.replace(/^✓\s*/, '')}
                </span>
              )}
              {!isVerifiedApproved && isPendingVerification && (
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-50 text-amber-700 border border-amber-200">
                  Pending Verification
                </span>
              )}
              <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded border ${
                currentTask.priority === 'High' || currentTask.priority === 'HIGH' ? 'bg-red-50 text-red-700 border-red-200' : 'bg-slate-100 text-slate-700 border-slate-200'
              }`}>
                {currentTask.priority} Priority
              </span>

              {/* Dependency readiness badge */}
              {isBlocked ? (
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-rose-50 text-rose-700 border border-rose-200 flex items-center gap-1">
                  <AlertTriangle className="w-3 h-3 text-rose-600" /> BLOCKED
                </span>
              ) : (
                <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-200 flex items-center gap-1">
                  <Check className="w-3 h-3 text-emerald-600" /> READY
                </span>
              )}
            </div>
            <h2 className="text-xl font-bold text-slate-900 leading-snug">
              {currentTask.title}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            {canEditTask && (
              <button
                type="button"
                onClick={() => {
                  setActiveTab('OVERVIEW');
                  setEditError("");
                  setEditSuccess("");
                  setIsEditing(!isEditing);
                }}
                className="px-3 py-1.5 rounded-lg text-xs font-bold bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100 transition flex items-center gap-1.5"
              >
                <Pencil className="w-3.5 h-3.5" />
                {isEditing ? "Cancel Edit" : "Edit Task / Dates"}
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {/* ========================================================
            NAV TABS
        ======================================================== */}
        <div className="px-6 border-b border-slate-200 bg-white flex gap-6 shrink-0 text-xs font-semibold overflow-x-auto">
          <button
            type="button"
            onClick={() => setActiveTab('OVERVIEW')}
            className={`py-3 border-b-2 transition shrink-0 ${
              activeTab === 'OVERVIEW'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            Overview & Checklist
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('DEPENDENCIES')}
            className={`py-3 border-b-2 transition shrink-0 flex items-center gap-1.5 ${
              activeTab === 'DEPENDENCIES'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            <LinkIcon className="w-3.5 h-3.5" /> Dependencies & Blocker
            {(depData.prerequisites.length > 0 || isBlocked) && (
              <span className={`px-1.5 py-0.2 rounded-full text-[10px] font-bold ${isBlocked ? 'bg-rose-100 text-rose-700' : 'bg-slate-100 text-slate-600'}`}>
                {depData.prerequisites.length}
              </span>
            )}
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('REPORTS')}
            className={`py-3 border-b-2 transition shrink-0 ${
              activeTab === 'REPORTS'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            Task Reports
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('FILES')}
            className={`py-3 border-b-2 transition shrink-0 ${
              activeTab === 'FILES'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            Reference Docs & Files
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('COMMENTS')}
            className={`py-3 border-b-2 transition shrink-0 ${
              activeTab === 'COMMENTS'
                ? 'border-indigo-600 text-indigo-600'
                : 'border-transparent text-slate-500 hover:text-slate-800'
            }`}
          >
            Comments & Audit Trail
          </button>
        </div>

        {/* ========================================================
            SCROLLABLE CONTENT BODY
        ======================================================== */}
        <div className="p-6 overflow-y-auto space-y-6 flex-1">
          {activeTab === 'OVERVIEW' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {/* LEFT 2 COLS: Description, Progress Bar, Checklist, Activity */}
              <div className="lg:col-span-2 space-y-6">
                
                {/* EDIT TASK / RESCHEDULE PANEL (Admin, HOD, or Teacher before approval) */}
                {isEditing && canEditTask && (
                  <div className="bg-indigo-50/60 border border-indigo-200 rounded-xl p-4 space-y-3">
                    <div className="flex items-center justify-between">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-indigo-900 flex items-center gap-1.5">
                        <Pencil className="w-3.5 h-3.5 text-indigo-600" />
                        {isTeacherCreator ? "Modify Task Before HOD Approval" : "Edit Task & Reschedule Dates"}
                      </h4>
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="text-xs text-slate-500 hover:text-slate-800 font-semibold"
                      >
                        Cancel
                      </button>
                    </div>

                    {editError && (
                      <div className="text-xs text-rose-700 bg-rose-50 border border-rose-200 rounded-lg px-3 py-2">
                        {editError}
                      </div>
                    )}

                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      <div className="md:col-span-2">
                        <label className="block font-semibold text-slate-700 mb-1">Task Title *</label>
                        <input
                          type="text"
                          value={editForm.title}
                          onChange={(e) => setEditForm({ ...editForm, title: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                      </div>

                      {canEditAssignees && (
                        <div className="md:col-span-2">
                          <label className="block font-semibold text-slate-700 mb-1 flex items-center justify-between">
                            <span>Assigned Faculty *</span>
                            <span className="text-[11px] text-indigo-600 font-semibold">
                              {editForm.assignee_ids.length} Selected
                            </span>
                          </label>
                          <FacultyMultiSelect
                            employees={eligibleEditAssignees}
                            selectedIds={editForm.assignee_ids}
                            placeholder={isHodRole ? "Search and add faculty members..." : "Search and add HOD / faculty members..."}
                            onChange={(nextIds) =>
                              setEditForm({ ...editForm, assignee_ids: nextIds })
                            }
                          />
                        </div>
                      )}

                      <div>
                        <label className="block font-semibold text-slate-700 mb-1">Start Date</label>
                        <input
                          type="date"
                          value={editForm.start_date}
                          onChange={(e) => setEditForm({ ...editForm, start_date: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                      </div>

                      <div className="flex gap-2">
                        <div className="flex-1">
                          <label className="block font-semibold text-slate-700 mb-1">Deadline Date *</label>
                          <input
                            type="date"
                            value={editForm.deadline}
                            onChange={(e) => setEditForm({ ...editForm, deadline: e.target.value })}
                            className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                          />
                        </div>
                        <div className="w-28">
                          <label className="block font-semibold text-slate-700 mb-1">Time</label>
                          <input
                            type="time"
                            value={editForm.deadline_time}
                            onChange={(e) => setEditForm({ ...editForm, deadline_time: e.target.value })}
                            className="w-full border border-slate-300 rounded-lg px-2 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                          />
                        </div>
                      </div>

                      <div>
                        <label className="block font-semibold text-slate-700 mb-1">Priority</label>
                        <select
                          value={editForm.priority}
                          onChange={(e) => setEditForm({ ...editForm, priority: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        >
                          <option value="High">High</option>
                          <option value="Medium">Medium</option>
                          <option value="Low">Low</option>
                        </select>
                      </div>

                      <div>
                        <label className="block font-semibold text-slate-700 mb-1">Estimated Effort</label>
                        <input
                          type="text"
                          placeholder="e.g. 4 hours"
                          value={editForm.estimated_effort}
                          onChange={(e) => setEditForm({ ...editForm, estimated_effort: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <label className="block font-semibold text-slate-700 mb-1">Description</label>
                        <textarea
                          rows={2}
                          value={editForm.description}
                          onChange={(e) => setEditForm({ ...editForm, description: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                      </div>

                      <div className="md:col-span-2">
                        <label className="block font-semibold text-slate-700 mb-1">Reason for Modification / Reschedule (optional)</label>
                        <input
                          type="text"
                          placeholder="e.g. Corrected deadline year from 2005 to 2026"
                          value={editForm.reschedule_reason}
                          onChange={(e) => setEditForm({ ...editForm, reschedule_reason: e.target.value })}
                          className="w-full border border-slate-300 rounded-lg px-2.5 py-1.5 bg-white outline-none focus:ring-2 focus:ring-indigo-500"
                        />
                      </div>
                    </div>

                    <div className="flex justify-end gap-2 pt-1">
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="px-3 py-1.5 rounded-lg text-xs font-semibold text-slate-600 hover:bg-white border border-slate-200 transition"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={handleSaveTaskEdits}
                        disabled={updating}
                        className="px-4 py-1.5 rounded-lg text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white flex items-center gap-1.5 transition disabled:opacity-50"
                      >
                        <Save className="w-3.5 h-3.5" />
                        {updating ? "Saving..." : "Save Changes"}
                      </button>
                    </div>
                  </div>
                )}

                {editSuccess && !isEditing && (
                  <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs rounded-xl px-3.5 py-2.5 font-medium">
                    {editSuccess}
                  </div>
                )}

                {/* BLOCKED ALERT BANNER (If task has unfinished prerequisites) */}
                {isBlocked && (
                  <div className="bg-rose-50 border border-rose-200 rounded-xl p-3.5 flex items-start gap-3">
                    <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0 mt-0.5" />
                    <div>
                      <h4 className="text-xs font-bold text-rose-900">Task Execution Blocked</h4>
                      <p className="text-xs text-rose-700 mt-0.5">
                        This task cannot proceed to completion until all prerequisite tasks reach 100% verified completion.
                      </p>
                      {task.blocked_by && task.blocked_by.length > 0 && (
                        <div className="mt-2 space-y-1">
                          {task.blocked_by.map((b: any, idx: number) => (
                            <div key={idx} className="text-[11px] text-rose-800 font-medium">
                              • <strong>{b.title}</strong> — Verified: {b.verified_progress || "0%"} ({b.status})
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {/* 2. PROGRESS SUMMARY (Verified vs Reported) */}
                <div className="bg-slate-50/80 p-4 rounded-xl border border-slate-200 space-y-3">
                  <div className="flex justify-between items-center">
                    <div>
                      <span className="text-xs font-bold text-slate-700 uppercase tracking-wider">Official Verified Progress</span>
                      <div className="text-2xl font-black text-indigo-700">{verifiedProgress}</div>
                    </div>
                    {isPendingVerification && (
                      <div className="text-right">
                        <span className="text-[10px] font-bold text-amber-700 uppercase tracking-wider block">Reported (Pending HOD)</span>
                        <span className="text-sm font-bold text-amber-600 bg-amber-50 px-2.5 py-0.5 rounded-full border border-amber-200 inline-block">
                          {reportedProgress} claimed
                        </span>
                      </div>
                    )}
                  </div>

                  {/* Progress Bars */}
                  <div className="space-y-1">
                    <div className="w-full bg-slate-200 rounded-full h-3 overflow-hidden relative">
                      {isPendingVerification && (
                        <div 
                          className="bg-amber-300 h-3 absolute top-0 left-0 transition-all duration-300" 
                          style={{ width: reportedProgress }}
                        />
                      )}
                      <div 
                        className="bg-indigo-600 h-3 relative z-10 transition-all duration-300" 
                        style={{ width: verifiedProgress }}
                      />
                    </div>
                    <div className="flex justify-between text-[10px] text-slate-400">
                      <span>0%</span>
                      <span>Verified: {verifiedProgress}</span>
                      <span>100%</span>
                    </div>
                  </div>

                  {task.verified_by && (
                    <div className="text-[11px] text-slate-500 flex items-center gap-1.5 pt-1 border-t border-slate-200/60">
                      <ShieldCheck className="w-3.5 h-3.5 text-emerald-600" />
                      <span>Last verified by <strong>{task.verified_by}</strong> {task.verified_at ? `on ${new Date(task.verified_at).toLocaleDateString()}` : ''}</span>
                    </div>
                  )}

                  {task.rejection_reason && (
                    <div className="text-xs text-rose-700 bg-rose-50 p-2.5 rounded-lg border border-rose-200">
                      <strong>Revision Required / Reason:</strong> {task.rejection_reason}
                    </div>
                  )}
                </div>

                {/* Description */}
                <div>
                  <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 mb-2">Description</h4>
                  <div className="text-xs text-slate-700 bg-white p-3.5 rounded-xl border border-slate-200 leading-relaxed">
                    {currentTask.description || "No specific instructions provided for this task."}
                  </div>
                </div>

                {/* 3. TASK CHECKLIST */}
                <div>
                  <div className="flex justify-between items-center mb-2">
                    <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600 flex items-center gap-1.5">
                      <CheckSquare className="w-3.5 h-3.5 text-indigo-600" /> Subtasks / Checklist
                    </h4>
                    <span className="text-xs font-semibold text-slate-500">
                      {subtasks.filter(s => s.completed).length}/{subtasks.length} Done
                    </span>
                  </div>

                  <div className="bg-slate-50/70 p-3.5 rounded-xl border border-slate-200 space-y-2">
                    {subtasks.length === 0 ? (
                      <p className="text-xs text-slate-400 italic text-center py-2 m-0">No checklist items defined.</p>
                    ) : (
                      subtasks.map((st) => (
                        <div 
                          key={st.id}
                          onClick={() => toggleSubtask(st.id)}
                          className="flex items-center justify-between p-2 rounded-lg bg-white border border-slate-200 shadow-2xs hover:border-indigo-200 cursor-pointer transition select-none"
                        >
                          <div className="flex items-center gap-2.5">
                            {st.completed ? (
                              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                            ) : (
                              <Square className="w-4 h-4 text-slate-400 shrink-0" />
                            )}
                            <span className={`text-xs ${st.completed ? 'line-through text-slate-400' : 'text-slate-700 font-medium'}`}>
                              {st.title}
                            </span>
                          </div>
                          {isHod && (
                            <button
                              type="button"
                              onClick={(e) => {
                                e.stopPropagation();
                                removeSubtask(st.id);
                              }}
                              className="text-slate-300 hover:text-rose-500 p-1"
                            >
                              <X className="w-3.5 h-3.5" />
                            </button>
                          )}
                        </div>
                      ))
                    )}

                    {isHod && (
                      <div className="flex gap-2 pt-2 border-t border-slate-200/80">
                        <input
                          type="text"
                          placeholder="Add new checklist item..."
                          value={newSubtaskTitle}
                          onChange={(e) => setNewSubtaskTitle(e.target.value)}
                          onKeyDown={(e) => e.key === 'Enter' && addSubtask()}
                          className="flex-1 border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white outline-none focus:ring-1 focus:ring-indigo-500"
                        />
                        <button
                          type="button"
                          onClick={addSubtask}
                          disabled={!newSubtaskTitle.trim() || updating}
                          className="bg-indigo-600 text-white px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-indigo-700 transition"
                        >
                          Add
                        </button>
                      </div>
                    )}
                  </div>
                  <p className="text-[10px] text-slate-400 mt-1 italic">
                    Note: Marking checklist items tracks progress evidence; official progress updates upon HOD review.
                  </p>
                </div>

                {/* 4. WORK LOGS & TASK JOURNEY */}
                <TaskActivitySection
                  taskId={currentTask.id}
                  role={role}
                  onWorkLogAdded={onUpdate}
                  canSubmitWorkLog={isAdminAssignedToHod || !isHod}
                />

              </div>

              {/* RIGHT 1 COL: Meta, Risk Intelligence & Review Controls */}
              <div className="space-y-4">
                
                {/* Meta details card */}
                <div className="bg-slate-50/80 p-4 rounded-xl border border-slate-200 space-y-3 text-xs">
                  <div className="flex items-center justify-between">
                    <h4 className="text-[11px] font-bold uppercase tracking-wider text-slate-500">Task Information</h4>
                    {canEditTask && (
                      <button
                        type="button"
                        onClick={() => {
                          setActiveTab('OVERVIEW');
                          setEditError("");
                          setEditSuccess("");
                          setIsEditing(!isEditing);
                        }}
                        className="text-[11px] font-bold text-indigo-600 hover:text-indigo-800 flex items-center gap-1"
                      >
                        <Pencil className="w-3 h-3" /> {isEditing ? "Close" : "Edit"}
                      </button>
                    )}
                  </div>
                  
                  <div>
                    <span className="text-slate-400 block text-[10px]">Assigned To</span>
                    {currentTask.assignees && currentTask.assignees.length > 1 ? (
                      <div className="flex flex-wrap gap-1 mt-1">
                        {currentTask.assignees.map((name, idx) => (
                          <span
                            key={idx}
                            className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-indigo-50 text-indigo-800 border border-indigo-100 text-[11px] font-semibold"
                          >
                            <UserIcon className="w-3 h-3 text-indigo-500" /> {name}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <strong className="text-slate-800 text-xs flex items-center gap-1.5 mt-0.5">
                        <UserIcon className="w-3.5 h-3.5 text-indigo-500" /> {currentTask.assignees?.[0] || currentTask.assigned}
                      </strong>
                    )}
                  </div>

                  <div>
                    <span className="text-slate-400 block text-[10px]">Deadline</span>
                    <strong className="text-slate-800 text-xs flex items-center gap-1.5 mt-0.5">
                      <Clock className="w-3.5 h-3.5 text-rose-500" /> {currentTask.deadline} {currentTask.deadline_time || ""}
                    </strong>
                  </div>

                  {currentTask.start_date && (
                    <div>
                      <span className="text-slate-400 block text-[10px]">Start Date</span>
                      <span className="text-slate-700">{currentTask.start_date}</span>
                    </div>
                  )}

                  {currentTask.estimated_effort && (
                    <div>
                      <span className="text-slate-400 block text-[10px]">Estimated Effort</span>
                      <span className="text-slate-700">{currentTask.estimated_effort}</span>
                    </div>
                  )}

                  {isTeacherCreator && !isBeforeApproval && (
                    <div className="pt-2 border-t border-slate-200 text-[10px] text-slate-500 italic">
                      Task is approved; contact your HOD or Administrator to modify dates.
                    </div>
                  )}

                  {/* Deadline Risk Intelligence Card */}
                  {currentTask.risk_score !== undefined && (
                    <div className="pt-2 border-t border-slate-200">
                      <div className="flex justify-between items-center mb-1">
                        <span className="text-[10px] font-bold text-slate-500 uppercase">Deadline Risk Score</span>
                        <div className="flex items-center gap-1.5">
                          <span className={`text-[10px] font-bold px-1.5 py-0.2 rounded ${
                            currentTask.risk_level === 'HIGH' ? 'bg-rose-100 text-rose-700' :
                            currentTask.risk_level === 'MEDIUM' ? 'bg-amber-100 text-amber-700' :
                            'bg-emerald-100 text-emerald-700'
                          }`}>
                            {currentTask.risk_level || 'LOW'}
                          </span>
                          <span className="font-black text-slate-800">{currentTask.risk_score}%</span>
                        </div>
                      </div>
                      <div className="w-full bg-slate-200 rounded-full h-1.5 overflow-hidden">
                        <div 
                          className={`h-1.5 rounded-full transition-all duration-300 ${
                            currentTask.risk_score >= 70 ? 'bg-rose-500' : currentTask.risk_score >= 40 ? 'bg-amber-500' : 'bg-emerald-500'
                          }`} 
                          style={{ width: `${currentTask.risk_score}%` }} 
                        />
                      </div>
                      {currentTask.risk_factors && currentTask.risk_factors.length > 0 && (
                        <div className="mt-2 space-y-1">
                          {currentTask.risk_factors.map((factor, fIdx) => (
                            <p key={fIdx} className="text-[10px] text-slate-500 leading-tight m-0">
                              • {factor}
                            </p>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>

                {/* Verification Authority Card (With Anti-Self-Approval Enforcement) */}
                {isHod && (
                  (() => {
                    const isSelfAssignee = isAssigneeForCurrentUser && !isAdmin;

                    if (isSelfAssignee) {
                      return (
                        <div className="bg-amber-50/80 p-4 rounded-xl border border-amber-200 shadow-xs space-y-2.5">
                          <h4 className="text-xs font-bold uppercase tracking-wider text-amber-900 flex items-center gap-1.5">
                            🛡️ Independent Verification Required
                          </h4>
                          <p className="text-[11px] text-amber-800 leading-relaxed">
                            You are assigned to this task. To ensure institutional accountability, <strong>self-approval is strictly prohibited</strong>. Your submitted progress and reports will be verified by the Administrator.
                          </p>
                          <div className="flex flex-col gap-2 pt-1">
                            <button
                              type="button"
                              onClick={() => setActiveTab('REPORTS')}
                              className="w-full bg-indigo-600 hover:bg-indigo-700 text-white py-1.5 rounded-lg text-xs font-bold transition shadow-xs"
                            >
                              Submit Work Report to Admin
                            </button>
                            {onDelegateTask && (
                              <button
                                type="button"
                                onClick={() => {
                                  onDelegateTask(currentTask);
                                  onClose();
                                }}
                                className="w-full bg-white hover:bg-amber-100/70 text-amber-900 border border-amber-300 py-1.5 rounded-lg text-xs font-bold transition"
                              >
                                Delegate Execution to Faculty
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    }

                    return (
                      <div className="bg-white p-4 rounded-xl border-2 border-indigo-100 shadow-sm space-y-3">
                        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-800 flex items-center gap-1.5">
                          {isAdmin ? "🏛️ Administrator Verification Action" : "📋 HOD Verification Action"}
                        </h4>

                        {isTaskCompleted ? (
                          <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-semibold flex items-center gap-1.5">
                            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                            <span>
                              Approved & Completed (100%){currentTask.verified_by ? ` by ${currentTask.verified_by}` : ""}.
                            </span>
                          </div>
                        ) : isVerifiedApproved && verState.verifiedProgNum > 0 && !isPendingVerification ? (
                          <div className="p-2.5 rounded-lg bg-emerald-50 border border-emerald-200 text-emerald-800 text-[11px] font-semibold flex items-center gap-1.5">
                            <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                            <span>
                              Milestone Approved ({verifiedProgress} Verified). Click below to approve final 100% completion.
                            </span>
                          </div>
                        ) : (
                          <p className="text-[11px] text-slate-500 leading-snug">
                            Review evidence, reported progress ({reportedProgress}), and submitted reports before sign-off.
                          </p>
                        )}

                        <div>
                          <label className="block text-[11px] font-medium text-slate-600 mb-1">Feedback / Decision Remarks</label>
                          <textarea
                            value={adminRemarks}
                            onChange={(e) => setAdminRemarks(e.target.value)}
                            placeholder="Enter remarks for approval or mandatory reason for revision/rejection..."
                            className="w-full border border-slate-300 rounded-lg p-2 text-xs h-20 outline-none focus:ring-2 focus:ring-indigo-500"
                          />
                        </div>

                        <div className="flex flex-col gap-2 pt-1">
                          {isCreationPending ? (
                            <button
                              type="button"
                              onClick={() => handleReviewDecision('APPROVE')}
                              disabled={updating}
                              className="w-full bg-emerald-600 hover:bg-emerald-700 text-white py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition shadow-sm"
                            >
                              <CheckCircle2 className="w-4 h-4" /> Approve & Activate Task
                            </button>
                          ) : (
                            <>
                              {isPendingVerification && reportedProgress !== '100%' && (
                                <button
                                  type="button"
                                  onClick={() => handleReviewDecision('APPROVE', reportedProgress)}
                                  disabled={updating}
                                  className="w-full bg-indigo-600 hover:bg-indigo-700 text-white py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition shadow-sm"
                                >
                                  <CheckCircle2 className="w-4 h-4" /> Approve Milestone ({reportedProgress})
                                </button>
                              )}
                              {!isTaskCompleted && (
                                <button
                                  type="button"
                                  onClick={() => handleReviewDecision('APPROVE', '100%')}
                                  disabled={updating}
                                  className="w-full bg-emerald-600 hover:bg-emerald-700 text-white py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1.5 transition shadow-sm"
                                >
                                  <CheckCircle2 className="w-4 h-4" /> Approve & Confirm Completed (100%)
                                </button>
                              )}
                            </>
                          )}
                          <div className="grid grid-cols-2 gap-2">
                            <button
                              type="button"
                              onClick={() => handleReviewDecision('RECHECK')}
                              disabled={updating}
                              className="w-full bg-amber-500 hover:bg-amber-600 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                            >
                              <RotateCcw className="w-3.5 h-3.5" /> Request Re-check
                            </button>
                            <button
                              type="button"
                              onClick={() => handleReviewDecision('REJECT')}
                              disabled={updating}
                              className="w-full bg-rose-600 hover:bg-rose-700 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                            >
                              <XCircle className="w-3.5 h-3.5" /> Reject
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })()
                )}

              </div>
            </div>
          )}

          {/* ========================================================
              DEPENDENCIES TAB
          ======================================================== */}
          {activeTab === 'DEPENDENCIES' && (
            <div className="max-w-3xl mx-auto space-y-6">
              {/* Upstream Prerequisites */}
              <div className="bg-slate-50/70 p-4 rounded-xl border border-slate-200 space-y-3">
                <div className="flex justify-between items-center">
                  <div>
                    <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                      <LinkIcon className="w-4 h-4 text-indigo-600" /> Upstream Prerequisites
                    </h3>
                    <p className="text-xs text-slate-500 mt-0.5">
                      Tasks that must be 100% verified complete before this task can be completed.
                    </p>
                  </div>
                  <span className={`text-xs font-bold px-2 py-0.5 rounded border ${
                    isBlocked ? 'bg-rose-50 text-rose-700 border-rose-200' : 'bg-emerald-50 text-emerald-700 border-emerald-200'
                  }`}>
                    {isBlocked ? 'Status: BLOCKED' : 'Status: READY'}
                  </span>
                </div>

                {depData.prerequisites.length === 0 ? (
                  <p className="text-xs text-slate-400 italic py-2">No prerequisite tasks linked. This task is independent.</p>
                ) : (
                  <div className="space-y-2">
                    {depData.prerequisites.map(prereq => {
                      const vProg = prereq.verified_progress || "0%";
                      const isComplete = vProg === "100%" || prereq.status === "Completed" || prereq.status === "COMPLETED";
                      return (
                        <div key={prereq.id} className="p-3 bg-white border border-slate-200 rounded-lg flex items-center justify-between shadow-2xs">
                          <div>
                            <div className="flex items-center gap-2">
                              {isComplete ? (
                                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                              ) : (
                                <AlertTriangle className="w-4 h-4 text-amber-500 shrink-0" />
                              )}
                              <span className="text-xs font-bold text-slate-800">{prereq.title}</span>
                              <span className={`text-[10px] font-bold px-1.5 py-0.2 rounded ${
                                isComplete ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-700'
                              }`}>
                                {isComplete ? 'COMPLETED' : 'IN PROGRESS'}
                              </span>
                            </div>
                            <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-3">
                              <span>Assigned: <strong>{prereq.assigned || 'Unassigned'}</strong></span>
                              <span>Verified: <strong>{vProg}</strong></span>
                              {prereq.deadline && <span>Deadline: {prereq.deadline}</span>}
                            </div>
                          </div>

                          {isHod && (
                            <button
                              type="button"
                              onClick={() => handleRemovePrerequisite(prereq.id)}
                              disabled={updating}
                              className="text-slate-400 hover:text-rose-600 p-1 text-xs font-medium"
                              title="Unlink prerequisite"
                            >
                              <X className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Add prerequisite dropdown for HOD */}
                {isHod && (
                  <div className="pt-3 border-t border-slate-200 flex gap-2">
                    <select
                      value={selectedPrereqId}
                      onChange={(e) => setSelectedPrereqId(e.target.value)}
                      className="flex-1 border border-slate-300 rounded-lg px-2.5 py-1.5 text-xs bg-white outline-none focus:ring-1 focus:ring-indigo-500"
                    >
                      <option value="">+ Link Prerequisite Task...</option>
                      {allDepartmentTasks
                        .filter(t => !(task.depends_on || []).includes(t.id))
                        .map(t => (
                          <option key={t.id} value={t.id}>
                            {t.title} ({t.assigned || 'Unassigned'} - Verified: {t.verified_progress || t.progress || '0%'})
                          </option>
                        ))}
                    </select>
                    <button
                      type="button"
                      onClick={handleAddPrerequisite}
                      disabled={!selectedPrereqId || updating}
                      className="bg-indigo-600 text-white px-3 py-1.5 rounded-lg text-xs font-semibold hover:bg-indigo-700 transition"
                    >
                      Link
                    </button>
                  </div>
                )}
              </div>

              {/* Downstream Blocked Tasks */}
              <div className="bg-slate-50/70 p-4 rounded-xl border border-slate-200 space-y-3">
                <h3 className="text-sm font-bold text-slate-900 flex items-center gap-1.5">
                  <LinkIcon className="w-4 h-4 text-slate-600" /> Downstream Dependent Tasks
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  Tasks in this department waiting for this task to be completed.
                </p>

                {depData.downstream_blocked.length === 0 ? (
                  <p className="text-xs text-slate-400 italic py-2">No other tasks currently depend on this task.</p>
                ) : (
                  <div className="space-y-2">
                    {depData.downstream_blocked.map(down => (
                      <div key={down.id} className="p-3 bg-white border border-slate-200 rounded-lg flex items-center justify-between shadow-2xs">
                        <div>
                          <div className="flex items-center gap-2">
                            <span className="text-xs font-bold text-slate-800">{down.title}</span>
                            <span className="text-[10px] font-bold px-1.5 py-0.2 rounded bg-rose-50 text-rose-700 border border-rose-200">
                              {down.dependency_status}
                            </span>
                          </div>
                          <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-3">
                            <span>Assigned: <strong>{down.assigned || 'Unassigned'}</strong></span>
                            <span>Status: {down.status}</span>
                            {down.deadline && <span>Deadline: {down.deadline}</span>}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 5. TASK REPORTS TAB (Rendered exactly once) */}
          {activeTab === 'REPORTS' && (
            <div className="max-w-3xl mx-auto">
              <TaskReports
                taskId={currentTask.id}
                role={role}
                currentVerifiedProgress={verifiedProgress}
                onReportReviewed={onUpdate}
                canSubmitReport={isAdminAssignedToHod || !isHod}
                canReviewReports={!isAdminAssignedToHod && isHod}
              />
            </div>
          )}

          {/* 6. REFERENCE DOCS & FILES TAB */}
          {activeTab === 'FILES' && (
            <div className="max-w-3xl mx-auto">
              <TaskAttachments taskId={currentTask.id} />
            </div>
          )}

          {/* 7. COMMENTS & AUDIT TRAIL TAB */}
          {activeTab === 'COMMENTS' && (
            <div className="max-w-3xl mx-auto">
              <TaskComments taskId={currentTask.id} />
            </div>
          )}
        </div>

        {/* MODAL FOOTER */}
        <div className="px-6 py-3 border-t border-slate-100 bg-slate-50 flex justify-between items-center shrink-0 text-xs text-slate-500">
          <div>Task ID: <code className="text-slate-600 font-mono text-[10px]">{task.id}</code></div>
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-1.5 bg-slate-200 hover:bg-slate-300 text-slate-700 font-semibold rounded-lg transition"
          >
            Close
          </button>
        </div>

      </div>
    </div>
  );
}

import { FormEvent, useCallback, useEffect, useState } from "react";
import { eventsApi, goalsApi, tasksApi } from "../../api";
import {
  DepartmentGoalResponse,
  EmployeeResponse,
  EventResponse,
  GoalMilestoneResponse,
  TaskResponse,
} from "../../types";
import { useAuth } from "../../contexts/AuthContext";
import {
  AlertTriangle,
  Archive,
  Calendar,
  CheckCircle2,
  FileCheck,
  FileUp,
  History,
  Link2,
  MessageSquare,
  PauseCircle,
  PlayCircle,
  Plus,
  ShieldCheck,
  Trash2,
  Users,
  X,
} from "lucide-react";

type DetailTab =
  | "overview"
  | "milestones"
  | "tasks"
  | "events"
  | "faculty"
  | "checkins"
  | "evidence"
  | "history";

interface GoalDetailModalProps {
  goalId: string;
  employees: EmployeeResponse[];
  onClose: () => void;
  onRefreshList: () => Promise<void>;
  onEditGoal: (goal: DepartmentGoalResponse) => void;
}

const HEALTH_BADGES: Record<string, string> = {
  ON_TRACK: "bg-emerald-50 text-emerald-700 border-emerald-200",
  AT_RISK: "bg-amber-50 text-amber-700 border-amber-200",
  BEHIND_SCHEDULE: "bg-rose-50 text-rose-700 border-rose-200",
  COMPLETED: "bg-emerald-100 text-emerald-800 border-emerald-300",
  NOT_STARTED: "bg-slate-100 text-slate-700 border-slate-200",
  ON_HOLD: "bg-purple-50 text-purple-700 border-purple-200",
};

export function GoalDetailModal({
  goalId,
  employees,
  onClose,
  onRefreshList,
  onEditGoal,
}: GoalDetailModalProps) {
  const { user } = useAuth();
  const [goal, setGoal] = useState<DepartmentGoalResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<DetailTab>("overview");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // Available tasks/events for linking
  const [allTasks, setAllTasks] = useState<TaskResponse[]>([]);
  const [allEvents, setAllEvents] = useState<EventResponse[]>([]);

  // Add Milestone form
  const [showAddMilestone, setShowAddMilestone] = useState(false);
  const [mTitle, setMTitle] = useState("");
  const [mDesc, setMDesc] = useState("");
  const [mDue, setMDue] = useState("");
  const [mWeight, setMWeight] = useState("1");
  const [mAssignee, setMAssignee] = useState("");
  const [mTaskContributes, setMTaskContributes] = useState(false);

  // Milestone link/create action state
  const [activeActionMilestone, setActiveActionMilestone] = useState<{
    milestone: GoalMilestoneResponse;
    kind: "create-task" | "link-task" | "create-event" | "link-event";
  } | null>(null);
  const [selectedLinkId, setSelectedLinkId] = useState("");
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newTaskAssignee, setNewTaskAssignee] = useState("");
  const [newTaskDeadline, setNewTaskDeadline] = useState("");
  const [newEventTitle, setNewEventTitle] = useState("");
  const [newEventDate, setNewEventDate] = useState("");
  const [newEventLocation, setNewEventLocation] = useState("Seminar Hall");

  // Check-in form
  const [checkinMsg, setCheckinMsg] = useState("");
  const [checkinMilestoneId, setCheckinMilestoneId] = useState("");

  // Evidence form
  const [evTitle, setEvTitle] = useState("");
  const [evType, setEvType] = useState("REPORT");
  const [evMilestoneId, setEvMilestoneId] = useState("");
  const [evDesc, setEvDesc] = useState("");
  const [evFile, setEvFile] = useState<{ id: string; url: string; filename: string } | null>(null);
  const [uploadingFile, setUploadingFile] = useState(false);

  // Hold / Completion review forms
  const [holdReason, setHoldReason] = useState("");
  const [showHoldBox, setShowHoldBox] = useState(false);
  const [completionComments, setCompletionComments] = useState("");
  const [evidenceReviewState, setEvidenceReviewState] = useState<{ id: string; comments: string } | null>(null);

  const roleStr = (user?.role || "").toUpperCase();
  const isAdmin = roleStr === "ADMIN" || roleStr === "PRINCIPAL";
  const isHod = roleStr === "HOD";
  const isManager = isAdmin || isHod;

  const loadGoal = useCallback(async () => {
    setError("");
    try {
      const data = await goalsApi.getById(goalId);
      setGoal(data);
    } catch (err: any) {
      setError(err?.message || "Failed to load goal details.");
    } finally {
      setLoading(false);
    }
  }, [goalId]);

  useEffect(() => {
    void loadGoal();
    tasksApi.getAll(0, 100).then((t) => setAllTasks(t || [])).catch(() => {});
    eventsApi.getAll().then((e) => setAllEvents(e || [])).catch(() => {});
  }, [loadGoal]);

  const isLead = Boolean(goal && user && (user.id === goal.lead_faculty_id || user.id === goal.owner_id));
  const isAssigned = Boolean(
    goal && user && (isLead || (goal.supporting_faculty_ids || []).includes(user.id))
  );
  const canEditMilestones = isManager || isLead;

  const refreshBoth = async () => {
    await loadGoal();
    await onRefreshList();
  };

  const handleAddMilestone = async (e: FormEvent) => {
    e.preventDefault();
    if (!goal || !mTitle.trim() || !mDue) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.createMilestone(goal.id, {
        title: mTitle.trim(),
        description: mDesc.trim() || mTitle.trim(),
        due_date: mDue,
        order: (goal.milestones?.length || 0) + 1,
        weight: Number(mWeight) || 1,
        assigned_faculty_id: mAssignee || undefined,
        task_completion_contributes: mTaskContributes,
      });
      setMTitle("");
      setMDesc("");
      setShowAddMilestone(false);
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to create milestone.");
    } finally {
      setBusy(false);
    }
  };

  const handleMilestoneStatus = async (m: GoalMilestoneResponse, nextStatus: string) => {
    if (!goal) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.updateMilestone(goal.id, m.id, { status: nextStatus });
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to update milestone status.");
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteMilestone = async (mId: string) => {
    if (!goal) return;
    setBusy(true);
    try {
      await goalsApi.deleteMilestone(goal.id, mId);
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to delete milestone.");
    } finally {
      setBusy(false);
    }
  };

  const handleMilestoneActionSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!goal || !activeActionMilestone) return;
    const { milestone, kind } = activeActionMilestone;
    setBusy(true);
    setError("");
    try {
      if (kind === "link-task" && selectedLinkId) {
        await goalsApi.linkTask(goal.id, milestone.id, selectedLinkId);
      } else if (kind === "create-task" && newTaskTitle.trim() && newTaskDeadline) {
        await goalsApi.createMilestoneTask(goal.id, milestone.id, {
          title: newTaskTitle.trim(),
          assigned_id: newTaskAssignee || undefined,
          deadline: newTaskDeadline,
          priority: goal.priority || "Medium",
        });
      } else if (kind === "link-event" && selectedLinkId) {
        await goalsApi.linkEvent(goal.id, milestone.id, selectedLinkId);
      } else if (kind === "create-event" && newEventTitle.trim() && newEventDate) {
        await goalsApi.createMilestoneEvent(goal.id, milestone.id, {
          title: newEventTitle.trim(),
          start_date: newEventDate,
          location: newEventLocation,
          category: "Workshop",
        });
      }
      setActiveActionMilestone(null);
      setSelectedLinkId("");
      setNewTaskTitle("");
      setNewEventTitle("");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Operation failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddCheckin = async (e: FormEvent) => {
    e.preventDefault();
    if (!goal || !checkinMsg.trim()) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.addCheckin(goal.id, checkinMsg.trim(), checkinMilestoneId || undefined);
      setCheckinMsg("");
      setCheckinMilestoneId("");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to post progress update.");
    } finally {
      setBusy(false);
    }
  };

  const handleUploadEvidenceFile = async (file?: File | null) => {
    if (!file) return;
    setUploadingFile(true);
    setError("");
    try {
      const res = await goalsApi.uploadSupportingFile(file);
      setEvFile(res);
    } catch (err: any) {
      setError(err?.message || "File upload failed.");
    } finally {
      setUploadingFile(false);
    }
  };

  const handleSubmitEvidence = async (e: FormEvent) => {
    e.preventDefault();
    if (!goal || !evTitle.trim()) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.submitEvidence(goal.id, {
        title: evTitle.trim(),
        evidence_type: evType,
        milestone_id: evMilestoneId || undefined,
        description: evDesc.trim(),
        file_id: evFile?.id,
        file_url: evFile?.url,
        filename: evFile?.filename,
        submit_for_verification: true,
      });
      setEvTitle("");
      setEvDesc("");
      setEvFile(null);
      setEvMilestoneId("");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to submit evidence.");
    } finally {
      setBusy(false);
    }
  };

  const handleReviewEvidence = async (evId: string, decision: "APPROVE" | "REJECT" | "REQUEST_DOCUMENTS") => {
    if (!goal) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.reviewEvidence(goal.id, evId, decision, evidenceReviewState?.comments);
      setEvidenceReviewState(null);
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to review evidence.");
    } finally {
      setBusy(false);
    }
  };

  const handleHoldToggle = async () => {
    if (!goal) return;
    const puttingOnHold = goal.status !== "ON_HOLD";
    if (puttingOnHold && !holdReason.trim()) {
      setError("Please enter a reason to put this goal on hold.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      await goalsApi.toggleHold(goal.id, puttingOnHold, holdReason.trim());
      setShowHoldBox(false);
      setHoldReason("");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to update hold status.");
    } finally {
      setBusy(false);
    }
  };

  const handleRequestCompletion = async () => {
    if (!goal) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.requestCompletion(goal.id, "All deliverables submitted for final verification.");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to request completion verification.");
    } finally {
      setBusy(false);
    }
  };

  const handleVerifyCompletion = async (decision: "APPROVE" | "REJECT") => {
    if (!goal) return;
    setBusy(true);
    setError("");
    try {
      await goalsApi.verifyCompletion(goal.id, decision, completionComments.trim() || undefined);
      setCompletionComments("");
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to verify completion.");
    } finally {
      setBusy(false);
    }
  };

  const handleArchive = async () => {
    if (!goal) return;
    setBusy(true);
    try {
      await goalsApi.archive(goal.id);
      await refreshBoth();
    } catch (err: any) {
      setError(err?.message || "Failed to archive goal.");
    } finally {
      setBusy(false);
    }
  };

  const tabs: Array<{ id: DetailTab; label: string; count?: number }> = [
    { id: "overview", label: "Overview" },
    { id: "milestones", label: "Milestones", count: goal?.milestones?.length || 0 },
    { id: "tasks", label: "Linked Tasks", count: goal?.linked_tasks_count || 0 },
    { id: "events", label: "Calendar Events", count: goal?.linked_events_count || 0 },
    { id: "faculty", label: "Faculty Assignments" },
    { id: "checkins", label: "Progress Updates", count: goal?.checkins?.length || 0 },
    { id: "evidence", label: "Evidence & Docs", count: goal?.evidence?.length || 0 },
    { id: "history", label: "Activity History", count: goal?.activity_history?.length || 0 },
  ];

  return (
    <div className="fixed inset-0 bg-slate-900/65 backdrop-blur-sm z-50 flex items-center justify-center p-3 sm:p-5">
      <div className="bg-white w-full max-w-5xl rounded-3xl shadow-2xl border border-slate-200 flex flex-col max-h-[92vh] overflow-hidden">
        {/* Top Header */}
        <div className="px-6 py-4 bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 text-white flex items-start justify-between gap-4 shrink-0">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-white/15 text-indigo-100">
                {goal?.category || "Department Goal"}
              </span>
              <span className="text-xs font-semibold px-2.5 py-0.5 rounded-full bg-indigo-500/30 text-indigo-100">
                {goal?.academic_year || "2026-2027"} • {goal?.semester || "Odd"}
              </span>
              {goal?.health_status && (
                <span className="text-xs font-bold px-2.5 py-0.5 rounded-full bg-white text-slate-900">
                  {goal.health_status.replace(/_/g, " ")}
                </span>
              )}
            </div>
            <h2 className="text-xl font-bold mt-2">{goal?.title || "Loading Goal..."}</h2>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {isManager && goal && (
              <button
                type="button"
                onClick={() => onEditGoal(goal)}
                className="px-3 py-1.5 rounded-xl bg-white/15 hover:bg-white/25 text-xs font-bold"
              >
                Edit Goal
              </button>
            )}
            <button
              type="button"
              onClick={onClose}
              className="w-8 h-8 rounded-full bg-white/10 hover:bg-white/25 flex items-center justify-center"
            >
              <X size={18} />
            </button>
          </div>
        </div>

        {/* 8 Tabs Bar */}
        <div className="px-6 bg-slate-50 border-b border-slate-200 flex overflow-x-auto gap-1 shrink-0">
          {tabs.map((t) => (
            <button
              key={t.id}
              type="button"
              onClick={() => setTab(t.id)}
              className={`px-3.5 py-3 text-xs font-bold whitespace-nowrap border-b-2 transition flex items-center gap-1.5 ${
                tab === t.id
                  ? "border-indigo-600 text-indigo-700 bg-white"
                  : "border-transparent text-slate-600 hover:text-slate-900"
              }`}
            >
              <span>{t.label}</span>
              {t.count !== undefined && (
                <span className="px-1.5 py-0.5 rounded-full text-[10px] bg-slate-200/80 text-slate-700">
                  {t.count}
                </span>
              )}
            </button>
          ))}
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-5">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center justify-between">
              <span>{error}</span>
              <button onClick={() => setError("")}><X size={14} /></button>
            </div>
          )}

          {loading || !goal ? (
            <div className="py-12 text-center text-sm text-slate-500">Loading goal details...</div>
          ) : (
            <>
              {/* TAB 1: OVERVIEW */}
              {tab === "overview" && (
                <div className="space-y-5">
                  {(goal.health_warnings?.length || 0) > 0 && (
                    <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 space-y-1">
                      <div className="flex items-center gap-2 text-xs font-bold text-amber-900">
                        <AlertTriangle size={15} />
                        <span>Health & Deadline Alerts</span>
                      </div>
                      <ul className="list-disc list-inside text-xs text-amber-800 space-y-0.5">
                        {goal.health_warnings?.map((w, i) => <li key={i}>{w}</li>)}
                      </ul>
                    </div>
                  )}

                  {goal.status === "ON_HOLD" && goal.hold_reason && (
                    <div className="p-3.5 rounded-xl bg-purple-50 border border-purple-200 text-xs text-purple-900">
                      <strong>On Hold Reason:</strong> {goal.hold_reason}
                    </div>
                  )}

                  <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div className="md:col-span-2 p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
                      <h4 className="text-xs font-bold uppercase tracking-wider text-slate-500">Objective & Scope</h4>
                      <p className="text-sm text-slate-700 leading-relaxed">{goal.description}</p>
                      <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 pt-2 text-xs">
                        <div>
                          <span className="text-slate-400 block">Status</span>
                          <span className="font-bold text-slate-800">{(goal.status || "NOT_STARTED").replace(/_/g, " ")}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 block">Start Date</span>
                          <span className="font-bold text-slate-800">{goal.start_date}</span>
                        </div>
                        <div>
                          <span className="text-slate-400 block">Target Date</span>
                          <span className="font-bold text-slate-800">{goal.target_date}</span>
                        </div>
                      </div>
                    </div>

                    <div className="p-4 rounded-2xl bg-indigo-50/60 border border-indigo-100 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-indigo-900">Weighted Progress</span>
                        <span className="text-lg font-extrabold text-indigo-700">{Math.round(goal.progress ?? 0)}%</span>
                      </div>
                      <div className="w-full h-2.5 bg-white rounded-full overflow-hidden border border-indigo-100">
                        <div className="h-full bg-indigo-600 rounded-full" style={{ width: `${Math.min(100, Math.round(goal.progress ?? 0))}%` }} />
                      </div>
                      <span className={`inline-block text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${HEALTH_BADGES[goal.health_status || "NOT_STARTED"] || ""}`}>
                        Health: {(goal.health_status || "NOT_STARTED").replace(/_/g, " ")}
                      </span>
                      {goal.target_metric && (
                        <div className="text-xs text-slate-700 pt-1">
                          <strong>Target:</strong> {goal.target_value ?? ""} {goal.target_unit || ""} ({goal.target_metric})
                        </div>
                      )}
                      {goal.expected_outcome && (
                        <div className="text-xs text-slate-600">
                          <strong>Outcome:</strong> {goal.expected_outcome}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Lifecycle & Completion Verification Controls */}
                  <div className="p-4 rounded-2xl border border-slate-200 bg-white flex flex-wrap items-center justify-between gap-3">
                    <div className="text-xs text-slate-600">
                      {goal.status === "COMPLETED" ? (
                        <span className="text-emerald-700 font-bold inline-flex items-center gap-1.5">
                          <ShieldCheck size={16} /> Verified Completed by {goal.approved_by_name || "Manager"}
                        </span>
                      ) : goal.completion_requested || goal.status === "PENDING_COMPLETION" ? (
                        <span className="text-indigo-700 font-bold">
                          Completion verification requested — awaiting HoD / Admin sign-off.
                        </span>
                      ) : (
                        <span>Final goal completion requires HoD / Admin verification even when milestones reach 100%.</span>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      {(isAssigned || isManager) && goal.status !== "COMPLETED" && goal.status !== "ARCHIVED" && !goal.completion_requested && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={handleRequestCompletion}
                          className="px-3.5 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold"
                        >
                          Request Final Completion
                        </button>
                      )}

                      {isManager && goal.status !== "COMPLETED" && goal.status !== "ARCHIVED" && (
                        <>
                          <button
                            type="button"
                            onClick={() => (goal.status === "ON_HOLD" ? handleHoldToggle() : setShowHoldBox(!showHoldBox))}
                            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50"
                          >
                            {goal.status === "ON_HOLD" ? <PlayCircle size={14} /> : <PauseCircle size={14} />}
                            <span>{goal.status === "ON_HOLD" ? "Resume Goal" : "Put On Hold"}</span>
                          </button>

                          <button
                            type="button"
                            disabled={busy}
                            onClick={() => handleVerifyCompletion("APPROVE")}
                            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold"
                          >
                            <CheckCircle2 size={14} />
                            <span>Verify & Complete</span>
                          </button>
                        </>
                      )}

                      {isManager && goal.status === "COMPLETED" && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={handleArchive}
                          className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50"
                        >
                          <Archive size={14} />
                          <span>Archive Goal</span>
                        </button>
                      )}
                    </div>
                  </div>

                  {showHoldBox && (
                    <div className="p-3.5 rounded-xl bg-purple-50 border border-purple-200 flex flex-col sm:flex-row gap-2">
                      <input
                        type="text"
                        placeholder="Reason for placing goal on hold..."
                        value={holdReason}
                        onChange={(e) => setHoldReason(e.target.value)}
                        className="flex-1 text-xs px-3 py-2 border border-purple-200 rounded-xl bg-white"
                      />
                      <button
                        type="button"
                        disabled={busy}
                        onClick={handleHoldToggle}
                        className="px-4 py-2 rounded-xl bg-purple-700 text-white text-xs font-bold"
                      >
                        Confirm Hold
                      </button>
                    </div>
                  )}

                  {isManager && goal.status === "PENDING_COMPLETION" && (
                    <div className="p-3.5 rounded-xl bg-indigo-50 border border-indigo-200 flex flex-col sm:flex-row gap-2 items-center">
                      <input
                        type="text"
                        placeholder="Rejection comments (required if rejecting completion)..."
                        value={completionComments}
                        onChange={(e) => setCompletionComments(e.target.value)}
                        className="flex-1 text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white w-full"
                      />
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => handleVerifyCompletion("REJECT")}
                        className="px-4 py-2 rounded-xl bg-rose-600 text-white text-xs font-bold shrink-0"
                      >
                        Reject Completion
                      </button>
                    </div>
                  )}
                </div>
              )}

              {/* TAB 2: MILESTONES */}
              {tab === "milestones" && (
                <div className="space-y-4">
                  <div className="flex items-center justify-between">
                    <h4 className="text-sm font-bold text-slate-900">Milestones & Linked Work</h4>
                    {canEditMilestones && (
                      <button
                        type="button"
                        onClick={() => setShowAddMilestone(!showAddMilestone)}
                        className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-indigo-600 text-white text-xs font-bold hover:bg-indigo-700"
                      >
                        <Plus size={14} /> Add Milestone
                      </button>
                    )}
                  </div>

                  {showAddMilestone && (
                    <form onSubmit={handleAddMilestone} className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                        <input
                          type="text"
                          required
                          placeholder="Milestone title *"
                          value={mTitle}
                          onChange={(e) => setMTitle(e.target.value)}
                          className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                        />
                        <input
                          type="date"
                          required
                          value={mDue}
                          onChange={(e) => setMDue(e.target.value)}
                          className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                        />
                        <input
                          type="text"
                          placeholder="Description"
                          value={mDesc}
                          onChange={(e) => setMDesc(e.target.value)}
                          className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white sm:col-span-2"
                        />
                        <select
                          value={mAssignee}
                          onChange={(e) => setMAssignee(e.target.value)}
                          className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                        >
                          <option value="">Assign Faculty (Default: Goal Lead)</option>
                          {employees.map((emp) => (
                            <option key={emp.id} value={emp.id}>{emp.name}</option>
                          ))}
                        </select>
                        <div className="flex items-center gap-3">
                          <input
                            type="number"
                            min="0.5"
                            step="0.5"
                            value={mWeight}
                            onChange={(e) => setMWeight(e.target.value)}
                            className="w-20 text-xs px-2.5 py-2 border border-slate-300 rounded-xl bg-white"
                            title="Milestone weight"
                          />
                          <label className="flex items-center gap-1.5 text-xs text-slate-600">
                            <input
                              type="checkbox"
                              checked={mTaskContributes}
                              onChange={(e) => setMTaskContributes(e.target.checked)}
                            />
                            Tasks track sub-progress
                          </label>
                        </div>
                      </div>
                      <div className="flex justify-end gap-2">
                        <button type="button" onClick={() => setShowAddMilestone(false)} className="px-3 py-1.5 text-xs font-bold text-slate-600">Cancel</button>
                        <button type="submit" disabled={busy} className="px-4 py-1.5 rounded-xl bg-indigo-600 text-white text-xs font-bold">Save Milestone</button>
                      </div>
                    </form>
                  )}

                  {activeActionMilestone && (
                    <form onSubmit={handleMilestoneActionSubmit} className="p-4 rounded-2xl bg-indigo-50 border border-indigo-200 space-y-3">
                      <div className="flex items-center justify-between">
                        <span className="text-xs font-bold text-indigo-950">
                          {activeActionMilestone.kind === "link-task" && `Link Existing Task to "${activeActionMilestone.milestone.title}"`}
                          {activeActionMilestone.kind === "create-task" && `Create Task for "${activeActionMilestone.milestone.title}"`}
                          {activeActionMilestone.kind === "link-event" && `Link Existing Calendar Event to "${activeActionMilestone.milestone.title}"`}
                          {activeActionMilestone.kind === "create-event" && `Create Calendar Event for "${activeActionMilestone.milestone.title}"`}
                        </span>
                        <button type="button" onClick={() => setActiveActionMilestone(null)}><X size={16} /></button>
                      </div>

                      {activeActionMilestone.kind === "link-task" && (
                        <select required value={selectedLinkId} onChange={(e) => setSelectedLinkId(e.target.value)} className="w-full text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white">
                          <option value="">-- Choose an existing task --</option>
                          {allTasks.map((t) => <option key={t.id} value={t.id}>{t.title} ({t.status})</option>)}
                        </select>
                      )}

                      {activeActionMilestone.kind === "create-task" && (
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                          <input type="text" required placeholder="Task title *" value={newTaskTitle} onChange={(e) => setNewTaskTitle(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white" />
                          <select value={newTaskAssignee} onChange={(e) => setNewTaskAssignee(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white">
                            <option value="">Default: Milestone Faculty</option>
                            {employees.map((emp) => <option key={emp.id} value={emp.id}>{emp.name} ({emp.role})</option>)}
                          </select>
                          <input type="date" required value={newTaskDeadline} onChange={(e) => setNewTaskDeadline(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white" />
                        </div>
                      )}

                      {activeActionMilestone.kind === "link-event" && (
                        <select required value={selectedLinkId} onChange={(e) => setSelectedLinkId(e.target.value)} className="w-full text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white">
                          <option value="">-- Choose an existing calendar event --</option>
                          {allEvents.map((ev) => <option key={ev.id} value={ev.id}>{ev.title} ({ev.start_date || ev.date})</option>)}
                        </select>
                      )}

                      {activeActionMilestone.kind === "create-event" && (
                        <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                          <input type="text" required placeholder="Event title *" value={newEventTitle} onChange={(e) => setNewEventTitle(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white" />
                          <input type="date" required value={newEventDate} onChange={(e) => setNewEventDate(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white" />
                          <input type="text" placeholder="Location" value={newEventLocation} onChange={(e) => setNewEventLocation(e.target.value)} className="text-xs px-3 py-2 border border-indigo-200 rounded-xl bg-white" />
                        </div>
                      )}

                      <div className="flex justify-end">
                        <button type="submit" disabled={busy} className="px-4 py-1.5 rounded-xl bg-indigo-600 text-white text-xs font-bold">
                          Confirm
                        </button>
                      </div>
                    </form>
                  )}

                  {goal.milestones?.length ? (
                    <div className="space-y-3">
                      {goal.milestones.map((m) => (
                        <div key={m.id} className="p-4 rounded-2xl border border-slate-200 bg-white space-y-2.5">
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div>
                              <div className="flex flex-wrap items-center gap-2">
                                <span className="font-bold text-sm text-slate-900">{m.order}. {m.title}</span>
                                <span className="text-[11px] font-semibold px-2 py-0.5 rounded-full bg-slate-100 text-slate-700">
                                  Weight: {m.weight ?? 1}
                                </span>
                                <span className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${
                                  m.status === "COMPLETED"
                                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                    : m.status === "OVERDUE"
                                    ? "bg-rose-50 text-rose-700 border-rose-200"
                                    : "bg-indigo-50 text-indigo-700 border-indigo-200"
                                }`}>
                                  {m.status}
                                </span>
                              </div>
                              {m.description && <p className="text-xs text-slate-600 mt-1">{m.description}</p>}
                              <div className="text-[11px] text-slate-500 mt-1 flex flex-wrap gap-3">
                                <span>Due: <strong>{m.due_date}</strong></span>
                                {m.assigned_faculty_name && <span>Assigned: <strong>{m.assigned_faculty_name}</strong></span>}
                                <span>Verification: <strong>{m.verification_status || "NOT_SUBMITTED"}</strong></span>
                              </div>
                            </div>

                            {canEditMilestones && (
                              <div className="flex items-center gap-2">
                                <select
                                  value={m.status}
                                  disabled={busy}
                                  onChange={(e) => handleMilestoneStatus(m, e.target.value)}
                                  className="text-xs px-2.5 py-1.5 border border-slate-300 rounded-xl bg-white"
                                >
                                  <option value="NOT_STARTED">NOT_STARTED</option>
                                  <option value="IN_PROGRESS">IN_PROGRESS</option>
                                  <option value="BLOCKED">BLOCKED</option>
                                  {isManager && <option value="COMPLETED">COMPLETED</option>}
                                </select>
                                <button
                                  type="button"
                                  onClick={() => handleDeleteMilestone(m.id)}
                                  className="p-1.5 text-slate-400 hover:text-rose-600"
                                  title="Delete milestone"
                                >
                                  <Trash2 size={14} />
                                </button>
                              </div>
                            )}
                          </div>

                          {(canEditMilestones || isAssigned) && (
                            <div className="pt-2 border-t border-slate-100 flex flex-wrap gap-2 text-[11px]">
                              <button
                                type="button"
                                onClick={() => {
                                  setNewTaskDeadline(m.due_date);
                                  setActiveActionMilestone({ milestone: m, kind: "create-task" });
                                }}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 font-semibold"
                              >
                                <Plus size={12} /> New Task
                              </button>
                              <button
                                type="button"
                                onClick={() => setActiveActionMilestone({ milestone: m, kind: "link-task" })}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 font-semibold"
                              >
                                <Link2 size={12} /> Link Task
                              </button>
                              <button
                                type="button"
                                onClick={() => {
                                  setNewEventDate(m.due_date);
                                  setActiveActionMilestone({ milestone: m, kind: "create-event" });
                                }}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 font-semibold"
                              >
                                <Calendar size={12} /> New Event
                              </button>
                              <button
                                type="button"
                                onClick={() => setActiveActionMilestone({ milestone: m, kind: "link-event" })}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-slate-100 hover:bg-indigo-50 text-slate-700 hover:text-indigo-700 font-semibold"
                              >
                                <Link2 size={12} /> Link Event
                              </button>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No milestones created yet.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 3: LINKED TASKS */}
              {tab === "tasks" && (
                <div className="space-y-3">
                  <h4 className="text-sm font-bold text-slate-900">Linked Tasks ({goal.linked_tasks?.length || 0})</h4>
                  {goal.linked_tasks?.length ? (
                    <div className="divide-y divide-slate-100 border border-slate-200 rounded-2xl overflow-hidden">
                      {goal.linked_tasks.map((t) => (
                        <div key={t.id} className="p-3.5 bg-white flex items-center justify-between gap-3 text-xs">
                          <div>
                            <div className="font-bold text-slate-900 text-sm">{t.title}</div>
                            <div className="text-slate-500 mt-0.5">
                              Assigned: {t.assigned || "Unassigned"} • Deadline: {t.deadline || "None"}
                            </div>
                          </div>
                          <span className="px-2.5 py-1 rounded-full font-bold bg-indigo-50 text-indigo-700">
                            {t.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No tasks linked yet. Use the Milestones tab to link or create tasks.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 4: CALENDAR EVENTS */}
              {tab === "events" && (
                <div className="space-y-3">
                  <h4 className="text-sm font-bold text-slate-900">Linked Calendar Events ({goal.linked_events?.length || 0})</h4>
                  {goal.linked_events?.length ? (
                    <div className="divide-y divide-slate-100 border border-slate-200 rounded-2xl overflow-hidden">
                      {goal.linked_events.map((ev) => (
                        <div key={ev.id} className="p-3.5 bg-white flex items-center justify-between gap-3 text-xs">
                          <div>
                            <div className="font-bold text-slate-900 text-sm">{ev.title}</div>
                            <div className="text-slate-500 mt-0.5">
                              Date: {ev.start_date} • Location: {ev.location || "Campus"} • Category: {ev.category}
                            </div>
                          </div>
                          <span className="px-2.5 py-1 rounded-full font-bold bg-slate-100 text-slate-700">
                            {ev.status}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No calendar events linked yet. Use the Milestones tab to link or schedule events.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 5: FACULTY ASSIGNMENTS */}
              {tab === "faculty" && (
                <div className="space-y-4">
                  <div className="p-4 rounded-2xl border border-slate-200 bg-slate-50 space-y-2">
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-500">Lead Faculty</div>
                    <div className="text-sm font-bold text-slate-900 flex items-center gap-2">
                      <Users size={16} className="text-indigo-600" />
                      {goal.lead_faculty_name || goal.owner_name || "Unassigned"}
                    </div>
                  </div>
                  <div className="p-4 rounded-2xl border border-slate-200 bg-white space-y-2">
                    <div className="text-xs font-bold uppercase tracking-wider text-slate-500">
                      Supporting Faculty ({goal.supporting_faculty_names?.length || 0})
                    </div>
                    {goal.supporting_faculty_names?.length ? (
                      <div className="flex flex-wrap gap-2">
                        {goal.supporting_faculty_names.map((n, i) => (
                          <span key={i} className="px-3 py-1 rounded-full bg-indigo-50 text-indigo-700 text-xs font-semibold">
                            {n}
                          </span>
                        ))}
                      </div>
                    ) : (
                      <p className="text-xs text-slate-400">No supporting faculty assigned.</p>
                    )}
                  </div>
                </div>
              )}

              {/* TAB 6: PROGRESS UPDATES (CHECK-INS) */}
              {tab === "checkins" && (
                <div className="space-y-4">
                  {(isAssigned || isManager) && (
                    <form onSubmit={handleAddCheckin} className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5">
                      <textarea
                        rows={2}
                        required
                        placeholder="Add a progress update (e.g., Industry speaker confirmed for upcoming workshop)..."
                        value={checkinMsg}
                        onChange={(e) => setCheckinMsg(e.target.value)}
                        className="w-full text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <select
                          value={checkinMilestoneId}
                          onChange={(e) => setCheckinMilestoneId(e.target.value)}
                          className="text-xs px-2.5 py-1.5 border border-slate-300 rounded-xl bg-white"
                        >
                          <option value="">General Goal Update</option>
                          {goal.milestones?.map((m) => <option key={m.id} value={m.id}>Milestone: {m.title}</option>)}
                        </select>
                        <button type="submit" disabled={busy} className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-xl bg-indigo-600 text-white text-xs font-bold">
                          <MessageSquare size={13} /> Post Update
                        </button>
                      </div>
                    </form>
                  )}

                  {goal.checkins?.length ? (
                    <div className="space-y-2.5">
                      {goal.checkins.map((c) => (
                        <div key={c.id} className="p-3.5 rounded-2xl border border-slate-200 bg-white">
                          <div className="flex items-center justify-between text-xs text-slate-500">
                            <span className="font-bold text-slate-900">{c.user_name} ({c.user_role})</span>
                            <span>{new Date(c.created_at).toLocaleString()}</span>
                          </div>
                          <p className="text-sm text-slate-700 mt-1">{c.message}</p>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No progress updates posted yet.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 7: EVIDENCE & DOCUMENTS */}
              {tab === "evidence" && (
                <div className="space-y-4">
                  {(isAssigned || isManager) && (
                    <form onSubmit={handleSubmitEvidence} className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-3">
                      <h5 className="text-xs font-bold uppercase tracking-wider text-slate-600">Submit Completion Evidence</h5>
                      <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                        <input
                          type="text"
                          required
                          placeholder="Evidence title *"
                          value={evTitle}
                          onChange={(e) => setEvTitle(e.target.value)}
                          className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                        />
                        <select value={evType} onChange={(e) => setEvType(e.target.value)} className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white">
                          <option value="REPORT">Completion Report</option>
                          <option value="CERTIFICATE">Certificate</option>
                          <option value="PHOTO">Event Photo</option>
                          <option value="DOCUMENT">Other Document</option>
                        </select>
                        <select value={evMilestoneId} onChange={(e) => setEvMilestoneId(e.target.value)} className="text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white">
                          <option value="">Goal-Level Evidence</option>
                          {goal.milestones?.map((m) => <option key={m.id} value={m.id}>Milestone: {m.title}</option>)}
                        </select>
                      </div>
                      <textarea
                        rows={2}
                        placeholder="Completion notes or verification summary..."
                        value={evDesc}
                        onChange={(e) => setEvDesc(e.target.value)}
                        className="w-full text-xs px-3 py-2 border border-slate-300 rounded-xl bg-white"
                      />
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <label className="inline-flex items-center gap-2 px-3 py-1.5 border border-dashed border-slate-300 rounded-xl bg-white text-xs text-slate-600 cursor-pointer">
                          <FileUp size={14} />
                          <span>{uploadingFile ? "Uploading..." : evFile ? evFile.filename : "Attach file (PDF/Image/Doc)"}</span>
                          <input type="file" className="hidden" onChange={(e) => handleUploadEvidenceFile(e.target.files?.[0])} />
                        </label>
                        <button type="submit" disabled={busy || uploadingFile} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-indigo-600 text-white text-xs font-bold">
                          <FileCheck size={14} /> Submit for Verification
                        </button>
                      </div>
                    </form>
                  )}

                  {goal.evidence?.length ? (
                    <div className="space-y-3">
                      {goal.evidence.map((ev) => (
                        <div key={ev.id} className="p-4 rounded-2xl border border-slate-200 bg-white space-y-2">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <span className="font-bold text-sm text-slate-900">{ev.title}</span>
                              <span className="ml-2 text-[11px] px-2 py-0.5 rounded-full bg-slate-100 text-slate-600 font-semibold">{ev.evidence_type}</span>
                            </div>
                            <span className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full ${
                              ev.status === "APPROVED"
                                ? "bg-emerald-100 text-emerald-800"
                                : ev.status === "REJECTED"
                                ? "bg-rose-100 text-rose-800"
                                : "bg-amber-100 text-amber-800"
                            }`}>
                              {ev.status}
                            </span>
                          </div>
                          {ev.description && <p className="text-xs text-slate-600">{ev.description}</p>}
                          <div className="text-[11px] text-slate-500 flex flex-wrap gap-3">
                            <span>Submitted by <strong>{ev.submitted_by_name}</strong></span>
                            {ev.filename && <span>File: <strong>{ev.filename}</strong></span>}
                            {ev.review_comments && <span className="text-slate-700">Review: {ev.review_comments}</span>}
                          </div>

                          {isManager && ev.status === "PENDING" && (
                            <div className="pt-2 border-t border-slate-100 space-y-2">
                              {evidenceReviewState?.id === ev.id ? (
                                <div className="flex flex-col sm:flex-row gap-2">
                                  <input
                                    type="text"
                                    placeholder="Review comments..."
                                    value={evidenceReviewState.comments}
                                    onChange={(e) => setEvidenceReviewState({ id: ev.id, comments: e.target.value })}
                                    className="flex-1 text-xs px-3 py-1.5 border border-slate-300 rounded-xl"
                                  />
                                  <button type="button" onClick={() => handleReviewEvidence(ev.id, "APPROVE")} className="px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-bold">Approve</button>
                                  <button type="button" onClick={() => handleReviewEvidence(ev.id, "REQUEST_DOCUMENTS")} className="px-3 py-1.5 rounded-xl bg-amber-600 text-white text-xs font-bold">Request Docs</button>
                                  <button type="button" onClick={() => handleReviewEvidence(ev.id, "REJECT")} className="px-3 py-1.5 rounded-xl bg-rose-600 text-white text-xs font-bold">Reject</button>
                                </div>
                              ) : (
                                <button
                                  type="button"
                                  onClick={() => setEvidenceReviewState({ id: ev.id, comments: "" })}
                                  className="text-xs font-bold text-indigo-600 hover:underline"
                                >
                                  Review & Verify Evidence
                                </button>
                              )}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No completion evidence uploaded yet.
                    </div>
                  )}
                </div>
              )}

              {/* TAB 8: ACTIVITY HISTORY */}
              {tab === "history" && (
                <div className="space-y-2.5">
                  {goal.activity_history?.length ? (
                    goal.activity_history.map((act) => (
                      <div key={act.id} className="p-3 rounded-xl border border-slate-200 bg-white flex items-start justify-between gap-3 text-xs">
                        <div className="flex items-start gap-2.5">
                          <History size={14} className="text-indigo-500 mt-0.5 shrink-0" />
                          <div>
                            <div className="font-bold text-slate-800">{act.action_type.replace(/_/g, " ")}</div>
                            <div className="text-slate-600 mt-0.5">{act.description}</div>
                            <div className="text-[11px] text-slate-400 mt-0.5">
                              By {act.user_name || act.user_id} ({act.user_role})
                            </div>
                          </div>
                        </div>
                        <span className="text-[11px] text-slate-400 shrink-0">
                          {new Date(act.timestamp).toLocaleString()}
                        </span>
                      </div>
                    ))
                  ) : (
                    <div className="p-6 text-center text-xs text-slate-500 border border-dashed border-slate-200 rounded-2xl">
                      No activity history recorded yet.
                    </div>
                  )}
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}

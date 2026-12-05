import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { departmentsApi, employeesApi, goalsApi } from "../api";
import { DepartmentResponse } from "../api/departments";
import {
  DepartmentGoalResponse,
  EmployeeResponse,
  GoalMilestoneResponse,
  GoalProposalResponse,
  GoalTemplate,
} from "../types";
import { useAuth } from "../contexts/AuthContext";
import {
  CreateEditGoalModal,
  PROPOSAL_CATEGORIES,
  ProposeGoalModal,
  ReviewProposalModal,
} from "../components/goals/GoalModals";
import { GoalDetailModal } from "../components/goals/GoalDetailModal";
import {
  AlertTriangle,
  Building2,
  Calendar,
  CheckCircle2,
  Clock,
  Eye,
  FileCheck,
  Filter,
  GitBranch,
  LayoutGrid,
  Lightbulb,
  List,
  Pencil,
  Plus,
  Search,
  Sparkles,
  Target,
  Trash2,
  Users,
  X,
} from "lucide-react";

type MainTab = "goals" | "proposals";
type ViewMode = "card" | "list" | "timeline";

const PRIORITY_STYLES: Record<string, string> = {
  High: "bg-rose-50 text-rose-700 border-rose-200",
  Medium: "bg-amber-50 text-amber-700 border-amber-200",
  Low: "bg-slate-100 text-slate-700 border-slate-200",
};

const HEALTH_STYLES: Record<string, string> = {
  ON_TRACK: "bg-emerald-50 text-emerald-700 border-emerald-200",
  AT_RISK: "bg-amber-50 text-amber-700 border-amber-200",
  BEHIND_SCHEDULE: "bg-rose-50 text-rose-700 border-rose-200",
  COMPLETED: "bg-emerald-100 text-emerald-800 border-emerald-300",
  NOT_STARTED: "bg-slate-100 text-slate-700 border-slate-200",
  ON_HOLD: "bg-purple-50 text-purple-700 border-purple-200",
};

const PROPOSAL_STATUS_STYLES: Record<string, string> = {
  PENDING_REVIEW: "bg-amber-50 text-amber-700 border-amber-200",
  UNDER_REVIEW: "bg-indigo-50 text-indigo-700 border-indigo-200",
  REVISION_REQUESTED: "bg-orange-50 text-orange-700 border-orange-200",
  APPROVED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  REJECTED: "bg-rose-50 text-rose-700 border-rose-200",
};

const MILESTONE_STATUS_STYLES: Record<string, string> = {
  NOT_STARTED: "bg-slate-100 text-slate-700 border-slate-200",
  IN_PROGRESS: "bg-indigo-50 text-indigo-700 border-indigo-200",
  BLOCKED: "bg-purple-50 text-purple-700 border-purple-200",
  COMPLETED: "bg-emerald-50 text-emerald-700 border-emerald-200",
  OVERDUE: "bg-rose-50 text-rose-700 border-rose-200",
};

function formatLabel(value: string) {
  return value.replace(/_/g, " ");
}

export default function Goals() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const normalizedRole = (user?.role || "").toUpperCase();
  const isAdmin = normalizedRole === "ADMIN" || normalizedRole === "PRINCIPAL";
  const isHod = normalizedRole === "HOD";
  const canManageGoals = isAdmin || isHod;

  const [goals, setGoals] = useState<DepartmentGoalResponse[]>([]);
  const [proposals, setProposals] = useState<GoalProposalResponse[]>([]);
  const [templates, setTemplates] = useState<GoalTemplate[]>([]);
  const [employees, setEmployees] = useState<EmployeeResponse[]>([]);
  const [departments, setDepartments] = useState<DepartmentResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [pageError, setPageError] = useState("");

  // Navigation & view state
  const [mainTab, setMainTab] = useState<MainTab>("goals");
  const [viewMode, setViewMode] = useState<ViewMode>("card");

  // Filters
  const [searchQuery, setSearchQuery] = useState("");
  const [yearFilter, setYearFilter] = useState("");
  const [semesterFilter, setSemesterFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [leadFilter, setLeadFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [priorityFilter, setPriorityFilter] = useState("");
  const [departmentFilter, setDepartmentFilter] = useState("");
  const [includeArchived, setIncludeArchived] = useState(false);
  const [proposalStatusFilter, setProposalStatusFilter] = useState("ALL");

  // Modals
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [editingGoal, setEditingGoal] = useState<DepartmentGoalResponse | null>(null);
  const [selectedTemplate, setSelectedTemplate] = useState<GoalTemplate | null>(null);
  const [showProposeModal, setShowProposeModal] = useState(false);
  const [editingProposal, setEditingProposal] = useState<GoalProposalResponse | null>(null);
  const [reviewingProposal, setReviewingProposal] = useState<GoalProposalResponse | null>(null);
  const [detailGoalId, setDetailGoalId] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DepartmentGoalResponse | null>(null);
  const [deleting, setDeleting] = useState(false);

  const loadData = useCallback(async () => {
    setPageError("");
    try {
      const [goalsData, proposalsData, templatesData, employeesData, deptsData] = await Promise.all([
        goalsApi.getAll({ include_archived: includeArchived }),
        goalsApi.getProposals(),
        goalsApi.getTemplates(),
        employeesApi.getAll(0, 200).catch(() => [] as EmployeeResponse[]),
        departmentsApi.getAll().catch(() => [] as DepartmentResponse[]),
      ]);
      setGoals(goalsData);
      setProposals(proposalsData);
      setTemplates(templatesData);
      setEmployees(employeesData);
      setDepartments(deptsData);
    } catch (err: any) {
      setPageError(err?.message || "Failed to load Department Goals.");
    } finally {
      setLoading(false);
    }
  }, [includeArchived]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (loading) return;
    const tab = searchParams.get("tab");
    const goalId = searchParams.get("goalId");
    const proposalId = searchParams.get("proposalId");
    const q = searchParams.get("q");
    if (!tab && !goalId && !proposalId && !q) return;

    if (tab === "proposals" || proposalId) {
      setMainTab("proposals");
      const pMatch = proposalId
        ? proposals.find((p) => p.id === proposalId)
        : q
        ? proposals.find((p) => (p.title || "").toLowerCase().includes(q.toLowerCase()))
        : undefined;
      if (pMatch) {
        if (canManageGoals && ["PENDING_REVIEW", "UNDER_REVIEW"].includes((pMatch.status || "").toUpperCase())) {
          setReviewingProposal(pMatch);
        } else {
          setSearchQuery(pMatch.title || "");
        }
      } else if (q) {
        setSearchQuery(q);
      }
      setSearchParams({}, { replace: true });
      return;
    }

    const gMatch = goalId
      ? goals.find((g) => g.id === goalId)
      : q
      ? goals.find((g) => (g.title || "").toLowerCase() === q.toLowerCase()) ||
        goals.find((g) => (g.title || "").toLowerCase().includes(q.toLowerCase()))
      : undefined;

    if (gMatch) {
      setMainTab("goals");
      setDetailGoalId(gMatch.id);
    } else if (q) {
      setSearchQuery(q);
    }
    setSearchParams({}, { replace: true });
  }, [loading, goals, proposals, searchParams, setSearchParams, canManageGoals]);

  const deptNameById = useMemo(() => {
    const map: Record<string, string> = {};
    for (const d of departments) {
      map[d.id] = d.name;
    }
    return map;
  }, [departments]);

  const academicYearOptions = useMemo(() => {
    const years = new Set(["2025-2026", "2026-2027", "2027-2028"]);
    for (const g of goals) {
      if (g.academic_year) years.add(g.academic_year);
    }
    return Array.from(years).sort();
  }, [goals]);

  const categoryOptions = useMemo(() => {
    const cats = new Set<string>(PROPOSAL_CATEGORIES);
    for (const g of goals) {
      if (g.category) cats.add(g.category);
    }
    return Array.from(cats);
  }, [goals]);

  const filteredGoals = useMemo(() => {
    return goals.filter((goal) => {
      if (!includeArchived && goal.is_archived) return false;
      if (yearFilter && goal.academic_year !== yearFilter) return false;
      if (semesterFilter && goal.semester !== semesterFilter) return false;
      if (categoryFilter && goal.category !== categoryFilter) return false;
      if (leadFilter && goal.lead_faculty_id !== leadFilter) return false;
      if (priorityFilter && goal.priority !== priorityFilter) return false;
      if (departmentFilter && goal.department_id !== departmentFilter) return false;

      if (statusFilter !== "ALL") {
        if (statusFilter === "PENDING_VERIFICATION") {
          if (!goal.completion_requested || goal.status === "COMPLETED") return false;
        } else if (statusFilter === "ARCHIVED") {
          if (!goal.is_archived && goal.status !== "ARCHIVED") return false;
        } else if (
          ["ON_TRACK", "AT_RISK", "BEHIND_SCHEDULE"].includes(statusFilter)
        ) {
          if (goal.health_status !== statusFilter && goal.status !== statusFilter) {
            return false;
          }
        } else if (goal.status !== statusFilter) {
          return false;
        }
      }

      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        const hay = [
          goal.title,
          goal.description,
          goal.category,
          goal.lead_faculty_name,
          goal.target_metric,
          goal.academic_year,
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }

      return true;
    });
  }, [
    goals,
    includeArchived,
    yearFilter,
    semesterFilter,
    categoryFilter,
    leadFilter,
    priorityFilter,
    departmentFilter,
    statusFilter,
    searchQuery,
  ]);

  const filteredProposals = useMemo(() => {
    return proposals.filter((p) => {
      if (proposalStatusFilter !== "ALL" && p.status !== proposalStatusFilter) {
        return false;
      }
      if (departmentFilter && p.department_id !== departmentFilter) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        const hay = [p.title, p.description, p.category, p.proposer_name]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [proposals, proposalStatusFilter, departmentFilter, searchQuery]);

  // KPI Metrics (based on non-archived goals)
  const kpis = useMemo(() => {
    const visibleNonArchived = goals.filter((g) => !g.is_archived);
    const activeGoals = visibleNonArchived.filter((g) => g.status !== "COMPLETED");
    const onTrack = activeGoals.filter(
      (g) => (g.health_status || g.status || "NOT_STARTED") === "ON_TRACK"
    ).length;
    const atRiskOrBehind = activeGoals.filter((g) =>
      ["AT_RISK", "BEHIND_SCHEDULE"].includes(g.health_status || g.status || "NOT_STARTED")
    ).length;
    const completed = visibleNonArchived.filter((g) => g.status === "COMPLETED").length;
    const avgProgress =
      visibleNonArchived.length > 0
        ? Math.round(
            visibleNonArchived.reduce((sum, g) => sum + (Number(g.progress) || 0), 0) /
              visibleNonArchived.length
          )
        : 0;
    const pendingProposals = proposals.filter((p) =>
      ["PENDING_REVIEW", "UNDER_REVIEW", "REVISION_REQUESTED"].includes(p.status)
    ).length;

    return {
      totalActive: activeGoals.length,
      onTrack,
      atRiskOrBehind,
      completed,
      avgProgress,
      pendingProposals,
    };
  }, [goals, proposals]);

  // Flattened milestones for Timeline View
  const timelineMilestones = useMemo(() => {
    const rows: Array<{
      goal: DepartmentGoalResponse;
      milestone: GoalMilestoneResponse;
    }> = [];
    for (const goal of filteredGoals) {
      for (const milestone of goal.milestones || []) {
        rows.push({ goal, milestone });
      }
    }
    return rows.sort((a, b) =>
      (a.milestone.due_date || "9999-12-31").localeCompare(
        b.milestone.due_date || "9999-12-31"
      )
    );
  }, [filteredGoals]);

  const hasActiveFilters = Boolean(
    searchQuery.trim() ||
      yearFilter ||
      semesterFilter ||
      categoryFilter ||
      leadFilter ||
      statusFilter !== "ALL" ||
      priorityFilter ||
      departmentFilter ||
      includeArchived
  );

  const clearFilters = () => {
    setSearchQuery("");
    setYearFilter("");
    setSemesterFilter("");
    setCategoryFilter("");
    setLeadFilter("");
    setStatusFilter("ALL");
    setPriorityFilter("");
    setDepartmentFilter("");
    setIncludeArchived(false);
  };

  const handleOpenCreateScratch = () => {
    if (!canManageGoals) return;
    setEditingGoal(null);
    setSelectedTemplate(null);
    setShowCreateModal(true);
  };

  const handleUseTemplate = (tpl: GoalTemplate) => {
    if (!canManageGoals) return;
    setEditingGoal(null);
    setSelectedTemplate(tpl);
    setShowCreateModal(true);
  };

  const handleDeleteGoal = async () => {
    if (!deleteTarget) return;
    setDeleting(true);
    try {
      await goalsApi.delete(deleteTarget.id);
      setDeleteTarget(null);
      await loadData();
    } catch (err: any) {
      setPageError(err?.message || "Failed to delete goal.");
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-slate-900 flex items-center gap-2.5">
            <span className="p-2 rounded-xl bg-indigo-50 text-indigo-600">
              <Target size={22} />
            </span>
            Department Goals
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Set department objectives, assign responsibilities, and track academic and operational progress throughout the semester.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={() => {
              setEditingProposal(null);
              setShowProposeModal(true);
            }}
            className="inline-flex items-center gap-2 px-4 py-2.5 bg-white hover:bg-slate-50 text-slate-800 border border-slate-200 rounded-xl text-sm font-bold shadow-sm transition-colors"
          >
            <Lightbulb size={16} className="text-amber-500" /> Suggest a Goal
          </button>

          {canManageGoals && (
            <button
              type="button"
              onClick={handleOpenCreateScratch}
              className="inline-flex items-center gap-2 px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-sm font-bold shadow-sm transition-colors"
            >
              <Plus size={16} /> Create Goal
            </button>
          )}
        </div>
      </div>

      {pageError && (
        <div className="p-3.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-sm flex items-center justify-between gap-3">
          <span className="flex items-center gap-2">
            <AlertTriangle size={16} />
            {pageError}
          </span>
          <button
            type="button"
            onClick={() => setPageError("")}
            className="text-rose-500 hover:text-rose-700"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {/* 6 KPI Summary Cards */}
      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3.5">
        <button
          type="button"
          onClick={() => {
            setMainTab("goals");
            setStatusFilter("ALL");
          }}
          className="text-left bg-white border border-slate-200 hover:border-indigo-300 rounded-2xl p-4 shadow-sm transition-all"
        >
          <div className="text-xs font-semibold text-slate-500">Total Active Goals</div>
          <div className="mt-1.5 text-2xl font-black text-slate-900">{kpis.totalActive}</div>
        </button>

        <button
          type="button"
          onClick={() => {
            setMainTab("goals");
            setStatusFilter("ON_TRACK");
          }}
          className="text-left bg-white border border-slate-200 hover:border-emerald-300 rounded-2xl p-4 shadow-sm transition-all"
        >
          <div className="text-xs font-semibold text-slate-500">On Track</div>
          <div className="mt-1.5 text-2xl font-black text-emerald-600">{kpis.onTrack}</div>
        </button>

        <button
          type="button"
          onClick={() => {
            setMainTab("goals");
            setStatusFilter("AT_RISK");
          }}
          className="text-left bg-white border border-slate-200 hover:border-amber-300 rounded-2xl p-4 shadow-sm transition-all"
        >
          <div className="text-xs font-semibold text-slate-500">At Risk / Behind</div>
          <div className="mt-1.5 text-2xl font-black text-amber-600">{kpis.atRiskOrBehind}</div>
        </button>

        <button
          type="button"
          onClick={() => {
            setMainTab("goals");
            setStatusFilter("COMPLETED");
          }}
          className="text-left bg-white border border-slate-200 hover:border-emerald-300 rounded-2xl p-4 shadow-sm transition-all"
        >
          <div className="text-xs font-semibold text-slate-500">Completed Goals</div>
          <div className="mt-1.5 text-2xl font-black text-emerald-700">{kpis.completed}</div>
        </button>

        <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm">
          <div className="text-xs font-semibold text-slate-500">Average Completion</div>
          <div className="mt-1.5 text-2xl font-black text-indigo-600">{kpis.avgProgress}%</div>
        </div>

        <button
          type="button"
          onClick={() => setMainTab("proposals")}
          className="text-left bg-white border border-slate-200 hover:border-amber-300 rounded-2xl p-4 shadow-sm transition-all"
        >
          <div className="text-xs font-semibold text-slate-500">
            {canManageGoals ? "Pending Proposals" : "Open Proposals"}
          </div>
          <div className="mt-1.5 text-2xl font-black text-slate-900 flex items-center gap-2">
            {kpis.pendingProposals}
            {kpis.pendingProposals > 0 && (
              <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-amber-100 text-amber-800">
                Review
              </span>
            )}
          </div>
        </button>
      </div>

      {/* Main Tabs + View Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-200 pb-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMainTab("goals")}
            className={`px-4 py-2 rounded-xl text-sm font-bold transition-colors ${
              mainTab === "goals"
                ? "bg-indigo-600 text-white shadow-sm"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            Official Goals ({filteredGoals.length})
          </button>
          <button
            type="button"
            onClick={() => setMainTab("proposals")}
            className={`px-4 py-2 rounded-xl text-sm font-bold inline-flex items-center gap-2 transition-colors ${
              mainTab === "proposals"
                ? "bg-indigo-600 text-white shadow-sm"
                : "bg-white text-slate-600 border border-slate-200 hover:bg-slate-50"
            }`}
          >
            Faculty Proposals ({proposals.length})
            {kpis.pendingProposals > 0 && (
              <span
                className={`text-[10px] px-1.5 py-0.5 rounded-full font-extrabold ${
                  mainTab === "proposals"
                    ? "bg-white text-indigo-700"
                    : "bg-amber-100 text-amber-800"
                }`}
              >
                {kpis.pendingProposals}
              </span>
            )}
          </button>
        </div>

        {mainTab === "goals" && (
          <div className="inline-flex items-center bg-white border border-slate-200 rounded-xl p-1 shadow-sm">
            <button
              type="button"
              onClick={() => setViewMode("card")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                viewMode === "card"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <LayoutGrid size={14} /> Card View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("list")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                viewMode === "list"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <List size={14} /> List View
            </button>
            <button
              type="button"
              onClick={() => setViewMode("timeline")}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-bold transition-colors ${
                viewMode === "timeline"
                  ? "bg-indigo-50 text-indigo-700"
                  : "text-slate-500 hover:text-slate-800"
              }`}
            >
              <GitBranch size={14} /> Milestone Timeline
            </button>
          </div>
        )}
      </div>

      {/* Filters Toolbar */}
      <div className="bg-white border border-slate-200 rounded-2xl p-4 shadow-sm space-y-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 min-w-[220px]">
            <Search size={15} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder={
                mainTab === "goals"
                  ? "Search goals, lead faculty, metrics..."
                  : "Search proposals by title, proposer, category..."
              }
              className="w-full pl-9 pr-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          {mainTab === "goals" ? (
            <>
              <select
                value={yearFilter}
                onChange={(e) => setYearFilter(e.target.value)}
                aria-label="Academic Year"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                <option value="">All Academic Years</option>
                {academicYearOptions.map((y) => (
                  <option key={y} value={y}>
                    {y}
                  </option>
                ))}
              </select>

              <select
                value={semesterFilter}
                onChange={(e) => setSemesterFilter(e.target.value)}
                aria-label="Semester"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                <option value="">All Semesters</option>
                <option value="Odd">Odd</option>
                <option value="Even">Even</option>
                <option value="Annual">Annual</option>
              </select>

              <select
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
                aria-label="Category"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                <option value="">All Categories</option>
                {categoryOptions.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>

              <select
                value={leadFilter}
                onChange={(e) => setLeadFilter(e.target.value)}
                aria-label="Lead Faculty"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium max-w-[180px]"
              >
                <option value="">All Lead Faculty</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>
                    {emp.name}
                  </option>
                ))}
              </select>

              <select
                value={statusFilter}
                onChange={(e) => setStatusFilter(e.target.value)}
                aria-label="Status"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                <option value="ALL">All Statuses</option>
                <option value="NOT_STARTED">Not Started</option>
                <option value="IN_PROGRESS">In Progress</option>
                <option value="ON_TRACK">On Track</option>
                <option value="AT_RISK">At Risk</option>
                <option value="BEHIND_SCHEDULE">Behind Schedule</option>
                <option value="ON_HOLD">On Hold</option>
                <option value="PENDING_VERIFICATION">Pending Verification</option>
                <option value="COMPLETED">Completed</option>
                <option value="ARCHIVED">Archived</option>
              </select>

              <select
                value={priorityFilter}
                onChange={(e) => setPriorityFilter(e.target.value)}
                aria-label="Priority"
                className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
              >
                <option value="">All Priorities</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>

              {isAdmin && departments.length > 0 && (
                <select
                  value={departmentFilter}
                  onChange={(e) => setDepartmentFilter(e.target.value)}
                  aria-label="Department"
                  className="px-3 py-2 text-xs bg-slate-50 border border-slate-200 rounded-xl font-medium"
                >
                  <option value="">All Departments</option>
                  {departments.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.name}
                    </option>
                  ))}
                </select>
              )}

              <label className="inline-flex items-center gap-1.5 text-xs text-slate-600 px-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={includeArchived}
                  onChange={(e) => setIncludeArchived(e.target.checked)}
                />
                Include Archived
              </label>
            </>
          ) : (
            <div className="flex flex-wrap items-center gap-1.5">
              {[
                "ALL",
                "PENDING_REVIEW",
                "UNDER_REVIEW",
                "REVISION_REQUESTED",
                "APPROVED",
                "REJECTED",
              ].map((st) => (
                <button
                  key={st}
                  type="button"
                  onClick={() => setProposalStatusFilter(st)}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition-colors ${
                    proposalStatusFilter === st
                      ? "bg-indigo-600 text-white border-indigo-600"
                      : "bg-slate-50 text-slate-600 border-slate-200 hover:bg-slate-100"
                  }`}
                >
                  {st === "ALL" ? "All" : formatLabel(st)}
                </button>
              ))}
            </div>
          )}

          {hasActiveFilters && mainTab === "goals" && (
            <button
              type="button"
              onClick={clearFilters}
              className="inline-flex items-center gap-1 px-2.5 py-2 text-xs font-bold text-slate-500 hover:text-slate-800"
            >
              <Filter size={13} /> Clear
            </button>
          )}
        </div>
      </div>

      {/* Main Content */}
      {loading ? (
        <div className="bg-white border border-slate-200 rounded-2xl p-12 text-center text-slate-500 text-sm">
          Loading Department Goals & Proposals...
        </div>
      ) : mainTab === "goals" ? (
        filteredGoals.length === 0 ? (
          <div className="bg-white border border-slate-200 rounded-2xl p-8 text-center space-y-6 shadow-sm">
            <div className="max-w-xl mx-auto space-y-2">
              <div className="w-12 h-12 rounded-2xl bg-indigo-50 text-indigo-600 flex items-center justify-center mx-auto">
                <Target size={24} />
              </div>
              <h3 className="text-lg font-bold text-slate-900">
                {goals.length === 0 ? "No Department Goals Yet" : "No Matching Goals"}
              </h3>
              <p className="text-sm text-slate-500">
                Set department objectives, assign responsibilities, and track academic and operational progress throughout the semester.
              </p>
              <div className="pt-2 flex flex-wrap justify-center gap-2.5">
                {canManageGoals && (
                  <button
                    type="button"
                    onClick={handleOpenCreateScratch}
                    className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-xl"
                  >
                    <Plus size={14} /> Create Official Goal
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    setEditingProposal(null);
                    setShowProposeModal(true);
                  }}
                  className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold rounded-xl"
                >
                  <Lightbulb size={14} className="text-amber-500" /> Suggest a Goal
                </button>
              </div>
            </div>

            {canManageGoals && templates.length > 0 && (
              <div className="pt-4 border-t border-slate-100 text-left">
                <div className="text-xs font-bold uppercase tracking-wider text-slate-500 flex items-center gap-1.5 mb-3">
                  <Sparkles size={14} className="text-indigo-500" /> Quick-Start Goal Templates
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                  {templates.map((tpl) => (
                    <button
                      key={tpl.id}
                      type="button"
                      onClick={() => handleUseTemplate(tpl)}
                      className="text-left p-4 rounded-xl border border-slate-200 hover:border-indigo-400 hover:bg-indigo-50/40 transition-all space-y-2"
                    >
                      <div className="text-xs font-bold text-indigo-700">{tpl.category}</div>
                      <div className="font-bold text-sm text-slate-900">{tpl.name}</div>
                      <p className="text-xs text-slate-500 line-clamp-2">{tpl.description}</p>
                      <div className="text-[11px] font-semibold text-slate-600 pt-1">
                        Target: {tpl.target_value} {tpl.target_unit} •{" "}
                        {tpl.milestones.length} milestones
                      </div>
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>
        ) : viewMode === "card" ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {filteredGoals.map((goal) => {
              const health = goal.health_status || goal.status || "NOT_STARTED";
              const totalMs = goal.milestones?.length || 0;
              const completedMs =
                goal.milestones?.filter((m) => m.status === "COMPLETED").length || 0;
              const deptLabel = goal.department_id
                ? deptNameById[goal.department_id] || goal.department_id
                : null;

              return (
                <div
                  key={goal.id}
                  onClick={() => setDetailGoalId(goal.id)}
                  className="bg-white border border-slate-200 hover:border-indigo-300 rounded-2xl p-5 shadow-sm hover:shadow-md transition-all cursor-pointer flex flex-col justify-between gap-4"
                >
                  <div className="space-y-3">
                    <div className="flex items-start justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span
                          className={`text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${
                            HEALTH_STYLES[health] || HEALTH_STYLES.NOT_STARTED
                          }`}
                        >
                          {formatLabel(health)}
                        </span>
                        <span
                          className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${
                            PRIORITY_STYLES[goal.priority || "Medium"] || PRIORITY_STYLES.Medium
                          }`}
                        >
                          {goal.priority || "Medium"}
                        </span>
                        {goal.completion_requested && goal.status !== "COMPLETED" && (
                          <span className="text-[11px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 inline-flex items-center gap-1">
                            <FileCheck size={11} /> Verification Pending
                          </span>
                        )}
                      </div>

                      {canManageGoals && (
                        <div
                          className="flex items-center gap-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <button
                            type="button"
                            onClick={() => {
                              setEditingGoal(goal);
                              setSelectedTemplate(null);
                              setShowCreateModal(true);
                            }}
                            title="Edit Goal"
                            className="p-1.5 rounded-lg text-slate-400 hover:text-indigo-600 hover:bg-indigo-50"
                          >
                            <Pencil size={14} />
                          </button>
                          <button
                            type="button"
                            onClick={() => setDeleteTarget(goal)}
                            title="Delete Goal"
                            className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50"
                          >
                            <Trash2 size={14} />
                          </button>
                        </div>
                      )}
                    </div>

                    <div>
                      <div className="text-[11px] font-semibold text-indigo-600">
                        {goal.category} • {goal.academic_year || "2026-2027"} ({goal.semester || "Odd"})
                      </div>
                      <h3 className="text-base font-bold text-slate-900 mt-0.5 line-clamp-2">
                        {goal.title}
                      </h3>
                      {goal.description && (
                        <p className="text-xs text-slate-500 mt-1 line-clamp-2">
                          {goal.description}
                        </p>
                      )}
                    </div>

                    {goal.target_metric && (
                      <div className="text-xs bg-slate-50 border border-slate-100 rounded-xl px-3 py-2 text-slate-700">
                        <span className="font-semibold">Target:</span> {goal.target_metric}
                        {goal.target_value != null &&
                          ` (${goal.target_value} ${goal.target_unit || ""})`}
                      </div>
                    )}

                    {goal.health_warnings && goal.health_warnings.length > 0 && (
                      <div className="text-[11px] bg-amber-50 border border-amber-200 text-amber-800 rounded-xl px-3 py-2 flex items-start gap-1.5">
                        <AlertTriangle size={13} className="shrink-0 mt-0.5" />
                        <span className="line-clamp-2">{goal.health_warnings[0]}</span>
                      </div>
                    )}
                  </div>

                  <div className="space-y-3 pt-2 border-t border-slate-100">
                    <div>
                      <div className="flex items-center justify-between text-xs mb-1">
                        <span className="text-slate-500 font-medium">
                          Progress ({completedMs}/{totalMs} milestones)
                        </span>
                        <span className="font-bold text-slate-900">
                          {Math.round(goal.progress || 0)}%
                        </span>
                      </div>
                      <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all ${
                            health === "BEHIND_SCHEDULE"
                              ? "bg-rose-500"
                              : health === "AT_RISK"
                              ? "bg-amber-500"
                              : "bg-indigo-600"
                          }`}
                          style={{ width: `${Math.min(100, Math.round(goal.progress || 0))}%` }}
                        />
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500">
                      <span className="inline-flex items-center gap-1">
                        <Users size={12} />
                        Lead:{" "}
                        <strong className="text-slate-700">
                          {goal.lead_faculty_name || "Unassigned"}
                        </strong>
                        {(goal.supporting_faculty_ids?.length || 0) > 0 &&
                          ` +${goal.supporting_faculty_ids!.length}`}
                      </span>
                      <span className="inline-flex items-center gap-1">
                        <Calendar size={12} /> {goal.target_date?.slice(0, 10) || "No target"}
                      </span>
                    </div>

                    {deptLabel && isAdmin && (
                      <div className="text-[11px] text-slate-400 flex items-center gap-1">
                        <Building2 size={11} /> {deptLabel}
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        ) : viewMode === "list" ? (
          <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50 text-[11px] font-bold uppercase tracking-wider text-slate-500">
                  <th className="py-3 px-4">Goal</th>
                  <th className="py-3 px-3">Term</th>
                  <th className="py-3 px-3">Lead Faculty</th>
                  <th className="py-3 px-3">Health</th>
                  <th className="py-3 px-3">Progress</th>
                  <th className="py-3 px-3">Target Date</th>
                  <th className="py-3 px-4 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 text-xs">
                {filteredGoals.map((goal) => {
                  const health = goal.health_status || goal.status || "NOT_STARTED";
                  return (
                    <tr
                      key={goal.id}
                      onClick={() => setDetailGoalId(goal.id)}
                      className="hover:bg-slate-50 cursor-pointer transition-colors"
                    >
                      <td className="py-3.5 px-4">
                        <div className="font-bold text-slate-900">{goal.title}</div>
                        <div className="text-[11px] text-slate-500">
                          {goal.category} • {goal.priority} Priority
                        </div>
                      </td>
                      <td className="py-3.5 px-3 text-slate-600 whitespace-nowrap">
                        {goal.academic_year || "2026-2027"} ({goal.semester || "Odd"})
                      </td>
                      <td className="py-3.5 px-3 text-slate-700">
                        {goal.lead_faculty_name || "Unassigned"}
                      </td>
                      <td className="py-3.5 px-3">
                        <span
                          className={`text-[11px] font-bold px-2 py-0.5 rounded-full border ${
                            HEALTH_STYLES[health] || HEALTH_STYLES.NOT_STARTED
                          }`}
                        >
                          {formatLabel(health)}
                        </span>
                      </td>
                      <td className="py-3.5 px-3 min-w-[140px]">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-1.5 bg-slate-100 rounded-full overflow-hidden">
                            <div
                              className="h-full bg-indigo-600 rounded-full"
                              style={{ width: `${Math.min(100, Math.round(goal.progress || 0))}%` }}
                            />
                          </div>
                          <span className="font-bold text-slate-800">
                            {Math.round(goal.progress || 0)}%
                          </span>
                        </div>
                      </td>
                      <td className="py-3.5 px-3 text-slate-600 whitespace-nowrap">
                        {goal.target_date?.slice(0, 10)}
                      </td>
                      <td
                        className="py-3.5 px-4 text-right whitespace-nowrap"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <button
                          type="button"
                          onClick={() => setDetailGoalId(goal.id)}
                          title="Open Goal"
                          className="p-1.5 text-slate-500 hover:text-indigo-600 rounded-lg"
                        >
                          <Eye size={14} />
                        </button>
                        {canManageGoals && (
                          <>
                            <button
                              type="button"
                              onClick={() => {
                                setEditingGoal(goal);
                                setSelectedTemplate(null);
                                setShowCreateModal(true);
                              }}
                              title="Edit Goal"
                              className="p-1.5 text-slate-500 hover:text-indigo-600 rounded-lg"
                            >
                              <Pencil size={14} />
                            </button>
                            <button
                              type="button"
                              onClick={() => setDeleteTarget(goal)}
                              title="Delete Goal"
                              className="p-1.5 text-slate-500 hover:text-rose-600 rounded-lg"
                            >
                              <Trash2 size={14} />
                            </button>
                          </>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          /* Milestone Timeline View */
          <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">
                Chronological Milestone Timeline ({timelineMilestones.length} milestones)
              </h3>
            </div>
            {timelineMilestones.length === 0 ? (
              <div className="text-center py-8 text-xs text-slate-500">
                No milestones added to the matching goals yet. Open any goal to add milestones.
              </div>
            ) : (
              <div className="space-y-3">
                {timelineMilestones.map(({ goal, milestone }) => {
                  const msStatus = milestone.status || "NOT_STARTED";
                  const msTaskIds = milestone.linked_task_ids || [];
                  const msCompletedTasks = (goal.linked_tasks || []).filter(
                    (t) =>
                      msTaskIds.includes(t.id) &&
                      (t.status || "").toUpperCase() === "COMPLETED"
                  ).length;

                  return (
                    <div
                      key={milestone.id}
                      onClick={() => setDetailGoalId(goal.id)}
                      className="p-4 rounded-xl border border-slate-200 hover:border-indigo-300 hover:bg-indigo-50/20 cursor-pointer flex flex-col sm:flex-row sm:items-center justify-between gap-3 transition-all"
                    >
                      <div className="space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                              MILESTONE_STATUS_STYLES[msStatus] ||
                              MILESTONE_STATUS_STYLES.NOT_STARTED
                            }`}
                          >
                            {formatLabel(msStatus)}
                          </span>
                          <span className="text-xs font-bold text-slate-900">
                            {milestone.title}
                          </span>
                        </div>
                        <div className="text-xs text-slate-500">
                          Goal: <span className="font-semibold text-indigo-700">{goal.title}</span>{" "}
                          • Assigned: {milestone.assigned_faculty_name || goal.lead_faculty_name || "Unassigned"}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-3 text-xs text-slate-600 shrink-0">
                        <span className="inline-flex items-center gap-1">
                          <Clock size={13} /> Due {milestone.due_date?.slice(0, 10) || "TBD"}
                        </span>
                        <span>Weight: {milestone.weight ?? 1}</span>
                        <span>
                          Tasks: {msCompletedTasks}/{msTaskIds.length}
                        </span>
                        <span>Events: {(milestone.linked_event_ids || []).length}</span>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        )
      ) : (
        /* Faculty Proposals Tab */
        <div className="space-y-4">
          {filteredProposals.length === 0 ? (
            <div className="bg-white border border-slate-200 rounded-2xl p-10 text-center space-y-3">
              <Lightbulb size={28} className="mx-auto text-amber-500" />
              <div className="text-base font-bold text-slate-900">No Goal Proposals Found</div>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                Faculty members can propose department initiatives for HoD or Admin review before converting them into official goals.
              </p>
              <button
                type="button"
                onClick={() => {
                  setEditingProposal(null);
                  setShowProposeModal(true);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-xl"
              >
                <Plus size={14} /> Suggest a Goal
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {filteredProposals.map((prop) => {
                const isOwner = prop.proposer_id === user?.id;
                const canEditOwn =
                  isOwner &&
                  ["PENDING_REVIEW", "REVISION_REQUESTED"].includes(prop.status);
                const canReview =
                  canManageGoals &&
                  ["PENDING_REVIEW", "UNDER_REVIEW", "REVISION_REQUESTED"].includes(
                    prop.status
                  );

                return (
                  <div
                    key={prop.id}
                    className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm flex flex-col justify-between gap-4"
                  >
                    <div className="space-y-3">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <span
                            className={`inline-block text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${
                              PROPOSAL_STATUS_STYLES[prop.status] ||
                              PROPOSAL_STATUS_STYLES.PENDING_REVIEW
                            }`}
                          >
                            {formatLabel(prop.status)}
                          </span>
                          <div className="text-[11px] font-semibold text-indigo-600 mt-1.5">
                            {prop.category} • {prop.academic_year} ({prop.semester})
                          </div>
                          <h3 className="text-base font-bold text-slate-900 mt-0.5">
                            {prop.title}
                          </h3>
                        </div>
                      </div>

                      <p className="text-xs text-slate-600">{prop.description}</p>

                      <div className="grid grid-cols-2 gap-2 text-xs bg-slate-50 border border-slate-100 rounded-xl p-3">
                        <div>
                          <span className="text-slate-400">Proposed By:</span>{" "}
                          <strong className="text-slate-800">{prop.proposer_name || prop.proposer_id}</strong>
                        </div>
                        <div>
                          <span className="text-slate-400">Timeline:</span>{" "}
                          <span className="text-slate-700">
                            {prop.proposed_start_date} → {prop.proposed_target_date}
                          </span>
                        </div>
                        {prop.target_metric && (
                          <div className="col-span-2">
                            <span className="text-slate-400">Target Metric:</span>{" "}
                            <span className="text-slate-700">
                              {prop.target_metric}
                              {prop.target_value != null &&
                                ` (${prop.target_value} ${prop.target_unit || ""})`}
                            </span>
                          </div>
                        )}
                        {prop.expected_outcome && (
                          <div className="col-span-2">
                            <span className="text-slate-400">Expected Outcome:</span>{" "}
                            <span className="text-slate-700">{prop.expected_outcome}</span>
                          </div>
                        )}
                      </div>

                      {prop.review_history && prop.review_history.length > 0 && (
                        <div className="space-y-1.5 border-t border-slate-100 pt-2">
                          <div className="text-[11px] font-bold text-slate-500">
                            Review History ({prop.review_history.length})
                          </div>
                          {prop.review_history.slice(-2).map((rev, idx) => (
                            <div
                              key={idx}
                              className="text-xs bg-amber-50/70 border border-amber-100 rounded-lg px-2.5 py-1.5"
                            >
                              <span className="font-bold text-slate-800">
                                {rev.actor_name || "Reviewer"} ({rev.action}):
                              </span>{" "}
                              <span className="text-slate-700">{rev.comments || "No comment"}</span>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-slate-100">
                      {canEditOwn && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingProposal(prop);
                            setShowProposeModal(true);
                          }}
                          className="px-3 py-1.5 text-xs font-bold bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-200 rounded-xl"
                        >
                          Edit & Resubmit
                        </button>
                      )}
                      {canReview && (
                        <button
                          type="button"
                          onClick={() => setReviewingProposal(prop)}
                          className="px-3 py-1.5 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl"
                        >
                          Review Proposal
                        </button>
                      )}
                      {prop.status === "APPROVED" && prop.converted_goal_id && (
                        <button
                          type="button"
                          onClick={() => setDetailGoalId(prop.converted_goal_id!)}
                          className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-bold bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-200 rounded-xl"
                        >
                          <CheckCircle2 size={13} /> View Official Goal
                        </button>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Modals */}
      {canManageGoals && showCreateModal && (
        <CreateEditGoalModal
          editingGoal={editingGoal}
          templates={templates}
          initialTemplate={selectedTemplate}
          employees={employees}
          departments={departments}
          isAdmin={isAdmin}
          defaultDepartmentId={user?.department_id}
          defaultLeadId={user?.id}
          onClose={() => {
            setShowCreateModal(false);
            setEditingGoal(null);
            setSelectedTemplate(null);
          }}
          onSaved={loadData}
        />
      )}

      {showProposeModal && (
        <ProposeGoalModal
          editingProposal={editingProposal}
          employees={employees}
          defaultDepartmentId={user?.department_id}
          onClose={() => {
            setShowProposeModal(false);
            setEditingProposal(null);
          }}
          onSubmitted={async () => {
            await loadData();
            setMainTab("proposals");
          }}
        />
      )}

      {reviewingProposal && (
        <ReviewProposalModal
          proposal={reviewingProposal}
          employees={employees}
          onClose={() => setReviewingProposal(null)}
          onReviewed={loadData}
        />
      )}

      {detailGoalId && (
        <GoalDetailModal
          goalId={detailGoalId}
          employees={employees}
          onClose={() => setDetailGoalId(null)}
          onRefreshList={loadData}
          onEditGoal={(goal) => {
            setDetailGoalId(null);
            setEditingGoal(goal);
            setSelectedTemplate(null);
            setShowCreateModal(true);
          }}
        />
      )}

      {deleteTarget && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-100 space-y-4">
            <h3 className="text-lg font-bold text-slate-900">Delete Department Goal?</h3>
            <p className="text-xs text-slate-600">
              This will permanently remove <strong>{deleteTarget.title}</strong> along with its milestones, check-ins, and evidence logs. Linked Tasks and Calendar events remain intact.
            </p>
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setDeleteTarget(null)}
                className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={deleting}
                onClick={handleDeleteGoal}
                className="px-4 py-2 text-xs font-bold bg-rose-600 hover:bg-rose-700 text-white rounded-xl disabled:opacity-50"
              >
                {deleting ? "Deleting..." : "Delete Goal"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

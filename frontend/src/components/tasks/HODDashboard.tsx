import { useState, useEffect, useRef } from "react";
import { useSearchParams } from "react-router-dom";
import { tasksApi, employeesApi, aiApi, attachmentsApi } from "../../api";
import { TaskResponse, EmployeeResponse, TaskCreate, HODActionItem, FacultyPerformance } from "../../types";
import { CheckCircle, Clock, AlertCircle, PlayCircle, Plus, Search, Calendar as CalendarIcon, AlignJustify, GitCommit, ChevronRight, Activity, Users, FileText, Paperclip, X, Pencil, ShieldAlert, Send } from "lucide-react";
import TaskDetailsModal from "./TaskDetailsModal";
import FacultyMultiSelect from "./FacultyMultiSelect";
import { TaskCalendarView, TaskTimelineView } from "./TaskViews";
import { analyticsApi } from "../../api/analytics";
import { useAuth } from "../../contexts/AuthContext";
import { getTaskVerificationState } from "../../utils/taskVerification";

export default function HODDashboard() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [facultyList, setFacultyList] = useState<EmployeeResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [hodActions, setHodActions] = useState<HODActionItem[]>([]);
  const [facultyPerformance, setFacultyPerformance] = useState<FacultyPerformance[]>([]);
  const [showForm, setShowForm] = useState(false);
  const [attachedFile, setAttachedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  
  const [taskForm, setTaskForm] = useState<TaskCreate>({
    title: "", description: "", category: "General", assigned: "", assigned_id: "", assignees: [], assignee_ids: [],
    start_date: "", deadline: "", deadline_time: "", priority: "High",
    estimated_effort: "", reminder: "1 day before", require_approval: false,
    status: "Pending", progress: "0%", subtasks: []
  });

  const [searchTerm, setSearchTerm] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [currentView, setCurrentView] = useState<"LIST" | "CALENDAR" | "TIMELINE">("LIST");
  const [taskScopeTab, setTaskScopeTab] = useState<"ALL" | "ASSIGN_FACULTY" | "FROM_ADMIN">("ALL");
  const [delegatedFromTask, setDelegatedFromTask] = useState<TaskResponse | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskResponse | null>(null);
  const [openInEditMode, setOpenInEditMode] = useState(false);

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    if (loading || tasks.length === 0) return;
    const taskId = searchParams.get("taskId");
    const q = searchParams.get("q");
    if (!taskId && !q) return;

    const match = taskId
      ? tasks.find((t) => t.id === taskId)
      : tasks.find((t) => (t.title || "").toLowerCase() === (q || "").toLowerCase()) ||
        tasks.find((t) => (t.title || "").toLowerCase().includes((q || "").toLowerCase()));

    if (match) {
      const fromAdmin = (match.creator_role || "").toUpperCase() === "ADMIN" || Boolean(match.is_admin_assigned);
      if (fromAdmin && taskScopeTab === "ASSIGN_FACULTY") {
        setTaskScopeTab("ALL");
      } else if (!fromAdmin && taskScopeTab === "FROM_ADMIN") {
        setTaskScopeTab("ALL");
      }
      setOpenInEditMode(false);
      setSelectedTask(match);
      setSearchParams({}, { replace: true });
    } else if (q) {
      setSearchTerm(q);
      setSearchParams({}, { replace: true });
    }
  }, [loading, tasks, searchParams, setSearchParams, taskScopeTab]);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [tasksData, facultyData] = await Promise.all([
        tasksApi.getAll(),
        employeesApi.getAll()
      ]);
      setTasks(tasksData);
      setFacultyList(facultyData);
      
      try {
         const [aiData, perfData] = await Promise.all([
            aiApi.getDashboardSummary(),
            analyticsApi.getFacultyPerformance()
         ]);
         
         if(aiData?.hod_actions) {
            setHodActions(aiData.hod_actions);
         }
         
         if(perfData) {
            setFacultyPerformance(perfData);
         }
      } catch (e) {}
    } catch (err: any) {
      setError(err.message || "Failed to load dashboard data");
    } finally {
      setLoading(false);
    }
  };

  const handleCreateTask = async () => {
    const selectedIds = Array.from(
      new Set(
        (taskForm.assignee_ids && taskForm.assignee_ids.length > 0
          ? taskForm.assignee_ids
          : taskForm.assigned_id
          ? [taskForm.assigned_id]
          : []
        ).filter(Boolean)
      )
    );
    if(!taskForm.title || selectedIds.length === 0 || !taskForm.deadline) {
      alert("Please fill required fields: Title, Assigned Faculty, and Deadline Date");
      return;
    }
    const selectedUsers = selectedIds
      .map(id => facultyList.find(f => f.id === id))
      .filter((f): f is EmployeeResponse => Boolean(f));
    const selectedNames = selectedUsers.map(f => f.name);
    const payload: TaskCreate = {
      ...taskForm,
      assigned_id: selectedIds[0],
      assigned: selectedNames.join(", "),
      assignee_ids: selectedIds,
      assignees: selectedNames,
      department_id: selectedUsers[0]?.department_id || user?.department_id,
    };
    try {
      const createdTask = await tasksApi.create(payload);
      if (attachedFile && createdTask?.id) {
        try {
          await attachmentsApi.upload(createdTask.id, attachedFile);
        } catch (uploadErr: any) {
          console.error("Document upload failed:", uploadErr);
          alert("Task was created, but failed to attach document: " + (uploadErr.message || "Upload failed"));
        }
      }
      setShowForm(false);
      setDelegatedFromTask(null);
      setAttachedFile(null);
      if (fileInputRef.current) fileInputRef.current.value = "";
      setTaskForm({
        title: "", description: "", category: "General", assigned: "", assigned_id: "", assignees: [], assignee_ids: [],
        start_date: "", deadline: "", deadline_time: "", priority: "High",
        estimated_effort: "", reminder: "1 day before", require_approval: false,
        status: "Pending", progress: "0%", subtasks: []
      });
      if ((user?.role || "").toUpperCase() === "HOD") {
        setTaskScopeTab("ASSIGN_FACULTY");
      }
      await fetchData();
    } catch(err: any) {
      alert("Error creating task: " + err.message);
    }
  };
  
  const handleApproval = async (task: TaskResponse, approved: boolean) => {
    try {
      await tasksApi.review(
        task.id,
        approved ? "APPROVE" : "REJECT",
        approved ? "Approved by HOD" : "Rejected by HOD",
        approved ? "100%" : undefined
      );
      await fetchData();
    } catch (e: any) {
      alert("Failed to update approval: " + e.message);
    }
  };

  const handleDelegateFromAdmin = (adminTask: TaskResponse) => {
    setDelegatedFromTask(adminTask);
    setTaskForm({
      title: adminTask.title.startsWith("[Admin Directive]") ? adminTask.title : `${adminTask.title} (Department Execution)`,
      description: adminTask.description ? `Delegated from Admin task '${adminTask.title}':\n${adminTask.description}` : `Delegated from Admin task '${adminTask.title}'`,
      category: adminTask.category || "General",
      assigned: "",
      assigned_id: "",
      assignees: [],
      assignee_ids: [],
      start_date: adminTask.start_date ? adminTask.start_date.slice(0, 10) : "",
      deadline: adminTask.deadline ? adminTask.deadline.slice(0, 10) : "",
      deadline_time: adminTask.deadline_time || "",
      priority: adminTask.priority || "High",
      estimated_effort: adminTask.estimated_effort || "",
      reminder: adminTask.reminder || "1 day before",
      require_approval: true,
      status: "Pending",
      progress: "0%",
      subtasks: [],
    });
    setShowForm(true);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  if (loading) return <div className="p-8 text-center text-slate-500">Loading HOD Dashboard...</div>;

  const isHodUser = (user?.role || "").toUpperCase() === "HOD";
  const isFromAdminTask = (t: TaskResponse) =>
    (t.creator_role || "").toUpperCase() === "ADMIN" || Boolean(t.is_admin_assigned);
  const isAssignedToCurrentUser = (t: TaskResponse) =>
    t.assigned_id === user?.id ||
    Boolean(user?.id && (t.assignee_ids || []).includes(user.id)) ||
    Boolean(user?.name && t.assigned && t.assigned.toLowerCase().includes(user.name.toLowerCase()));

  const normalizeStatusGroup = (rawStatus?: string) => {
    const s = (rawStatus || "PENDING").trim().toUpperCase();
    if (["COMPLETED", "COMPLETE"].includes(s)) return "COMPLETED";
    if (["AWAITING APPROVAL", "AWAITING_APPROVAL"].includes(s)) return "AWAITING_APPROVAL";
    if (["IN PROGRESS", "IN_PROGRESS", "REVISION_REQUIRED"].includes(s)) return "IN_PROGRESS";
    return "PENDING";
  };

  const adminTasksList = tasks.filter(isFromAdminTask);
  const facultyAssignedTasksList = tasks.filter(t => !isFromAdminTask(t));

  const totalTasks = tasks.length;
  const pendingCount = tasks.filter(t => normalizeStatusGroup(t.status) === "PENDING").length;
  const inProgressCount = tasks.filter(t => normalizeStatusGroup(t.status) === "IN_PROGRESS").length;
  const completedCount = tasks.filter(t => normalizeStatusGroup(t.status) === "COMPLETED").length;
  const overdueCount = tasks.filter(t => {
    const grp = normalizeStatusGroup(t.status);
    return t.risk_level === "HIGH" && grp !== "COMPLETED" && grp !== "AWAITING_APPROVAL";
  }).length;

  const eligibleAssignees = facultyList.filter((f, idx, arr) => {
    if (f.status === "DELETED" || f.status === "INACTIVE") return false;
    if (arr.findIndex(item => item.id === f.id) !== idx) return false;
    if (user?.id && f.id === user.id) return false;
    const fRole = (f.role || "").toUpperCase();
    if (fRole === "ADMIN" || fRole === "STUDENT" || fRole === "STUDENT_REP") return false;
    if (isHodUser && fRole === "HOD") return false;
    if (isHodUser && user?.department_id && f.department_id && f.department_id !== user.department_id) return false;
    return true;
  });

  const filteredTasks = tasks.filter(t => {
    if (taskScopeTab === "FROM_ADMIN" && !isFromAdminTask(t)) return false;
    if (taskScopeTab === "ASSIGN_FACULTY" && isFromAdminTask(t)) return false;
    if (statusFilter && normalizeStatusGroup(t.status) !== statusFilter) return false;
    const assignedText = [t.assigned || "", ...(t.assignees || [])].join(" ").toLowerCase();
    if (searchTerm && !t.title.toLowerCase().includes(searchTerm.toLowerCase()) && !assignedText.includes(searchTerm.toLowerCase())) return false;
    return true;
  });

  return (
    <div className="p-8 font-sans bg-slate-50 min-h-screen">
      <div className="flex flex-col sm:flex-row justify-between items-start gap-4 mb-8">
        <div>
          <h1 className="text-3xl font-bold text-slate-800">Department Task Management</h1>
          <p className="text-slate-500 mt-1">
            {isHodUser
              ? "View tasks assigned from Admin, delegate execution to faculty, and manage approvals"
              : "Manage department activities, deadlines and approvals"}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2.5">
          {isHodUser && (
            <button
              type="button"
              onClick={() => {
                setShowForm(false);
                setTaskScopeTab(taskScopeTab === "FROM_ADMIN" ? "ALL" : "FROM_ADMIN");
              }}
              className={`px-4 py-2.5 rounded-lg font-medium border flex items-center gap-2 transition ${
                taskScopeTab === "FROM_ADMIN"
                  ? "bg-amber-50 text-amber-800 border-amber-300 shadow-xs"
                  : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
              }`}
            >
              <ShieldAlert className="w-4 h-4 text-amber-600" />
              <span>View Tasks from Admin</span>
              <span className="px-2 py-0.5 rounded-full text-xs font-bold bg-amber-100 text-amber-800">
                {adminTasksList.length}
              </span>
            </button>
          )}
          <button
            type="button"
            onClick={() => {
              if (showForm) {
                setAttachedFile(null);
                setDelegatedFromTask(null);
                if (fileInputRef.current) fileInputRef.current.value = "";
              }
              setShowForm(!showForm);
            }}
            className="bg-indigo-600 text-white px-5 py-2.5 rounded-lg font-medium shadow-sm hover:bg-indigo-700 flex items-center gap-2"
          >
            <Plus className="w-5 h-5" />
            {showForm ? "Cancel Creation" : isHodUser ? "Assign New Task" : "Add New Task"}
          </button>
        </div>
      </div>

      {error && <div className="bg-red-50 text-red-600 p-4 rounded-xl mb-6">{error}</div>}

      <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-8">
        <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-100">
          <div className="text-sm font-semibold text-slate-400 mb-1">Total Tasks</div>
          <div className="text-3xl font-bold text-indigo-600">{totalTasks}</div>
        </div>
        <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-100">
          <div className="text-sm font-semibold text-slate-400 mb-1 flex items-center gap-2"><Clock className="w-4 h-4"/> Pending</div>
          <div className="text-3xl font-bold text-slate-700">{pendingCount}</div>
        </div>
        <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-100">
          <div className="text-sm font-semibold text-slate-400 mb-1 flex items-center gap-2"><PlayCircle className="w-4 h-4"/> In Progress</div>
          <div className="text-3xl font-bold text-blue-600">{inProgressCount}</div>
        </div>
        <div className="bg-white p-5 rounded-2xl shadow-sm border border-slate-100">
          <div className="text-sm font-semibold text-slate-400 mb-1 flex items-center gap-2"><CheckCircle className="w-4 h-4"/> Completed</div>
          <div className="text-3xl font-bold text-emerald-500">{completedCount}</div>
        </div>
        <div className="bg-white p-5 rounded-2xl shadow-sm border border-red-100">
          <div className="text-sm font-semibold text-red-400 mb-1 flex items-center gap-2"><AlertCircle className="w-4 h-4"/> High Risk</div>
          <div className="text-3xl font-bold text-red-500">{overdueCount}</div>
        </div>
      </div>

      {showForm && (
        <div className="bg-white rounded-2xl shadow-md border border-indigo-100 p-6 mb-8">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 mb-4 border-b pb-3">
            <div>
              <h2 className="text-xl font-bold text-indigo-900">
                {delegatedFromTask
                  ? "Delegate Admin Directive to Faculty"
                  : isHodUser
                  ? "Assign New Task to Faculty"
                  : "Create New Task"}
              </h2>
              {delegatedFromTask && (
                <p className="text-xs text-amber-700 mt-0.5">
                  Linked to Admin task: <strong>{delegatedFromTask.title}</strong>
                </p>
              )}
            </div>
            {delegatedFromTask && (
              <span className="text-xs font-semibold px-2.5 py-1 rounded-full bg-amber-50 text-amber-800 border border-amber-200 self-start">
                From Admin Directive
              </span>
            )}
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Task Name *</label>
              <input type="text" className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white" value={taskForm.title} onChange={e => setTaskForm({...taskForm, title: e.target.value})} />
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1 flex items-center justify-between">
                <span>Assign To *</span>
                <span className="text-xs font-semibold text-indigo-600">
                  {(taskForm.assignee_ids || []).length} Selected
                </span>
              </label>
              <FacultyMultiSelect
                employees={eligibleAssignees}
                selectedIds={taskForm.assignee_ids || []}
                placeholder={isHodUser ? "Search and select faculty members..." : "Search and select HOD / faculty members..."}
                onChange={(nextIds) => {
                  const names = nextIds
                    .map(id => eligibleAssignees.find(f => f.id === id)?.name)
                    .filter((n): n is string => Boolean(n));
                  setTaskForm({
                    ...taskForm,
                    assignee_ids: nextIds,
                    assigned_id: nextIds[0] || "",
                    assignees: names,
                    assigned: names.join(", "),
                  });
                }}
              />
            </div>
            <div className="md:col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1">Description</label>
              <textarea className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white" rows={2} value={taskForm.description} onChange={e => setTaskForm({...taskForm, description: e.target.value})}></textarea>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Start Date</label>
              <input type="date" className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white" value={taskForm.start_date} onChange={e => setTaskForm({...taskForm, start_date: e.target.value})} />
            </div>
            <div className="flex gap-2">
               <div className="flex-1">
                 <label className="block text-sm font-medium text-slate-700 mb-1">Deadline Date *</label>
                 <input type="date" className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white" value={taskForm.deadline} onChange={e => setTaskForm({...taskForm, deadline: e.target.value})} />
               </div>
               <div className="flex-1">
                 <label className="block text-sm font-medium text-slate-700 mb-1">Deadline Time</label>
                 <input type="time" className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white" value={taskForm.deadline_time} onChange={e => setTaskForm({...taskForm, deadline_time: e.target.value})} />
               </div>
            </div>
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Priority & Estimated Effort</label>
              <div className="flex gap-2">
                 <select className="flex-1 border p-2.5 rounded-lg bg-slate-50" value={taskForm.priority} onChange={e => setTaskForm({...taskForm, priority: e.target.value})}>
                    <option>High</option><option>Medium</option><option>Low</option>
                 </select>
                 <input type="text" placeholder="e.g. 4 hours" className="flex-1 border p-2.5 rounded-lg bg-slate-50" value={taskForm.estimated_effort} onChange={e => setTaskForm({...taskForm, estimated_effort: e.target.value})} />
              </div>
            </div>
            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" className="w-5 h-5 rounded text-indigo-600 focus:ring-indigo-500" checked={taskForm.require_approval} onChange={e => setTaskForm({...taskForm, require_approval: e.target.checked})} />
                <span className="text-sm font-medium text-slate-700">Require HOD Approval to Complete</span>
              </label>
            </div>
            <div className="md:col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1">Attach Document</label>
              <input
                type="file"
                ref={fileInputRef}
                className="hidden"
                onChange={(e) => {
                  if (e.target.files && e.target.files[0]) {
                    setAttachedFile(e.target.files[0]);
                  }
                }}
                accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.csv,.txt,.png,.jpg,.jpeg"
              />
              {!attachedFile ? (
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex items-center gap-2 px-4 py-2 border border-slate-300 rounded-lg bg-slate-50 hover:bg-slate-100 text-sm font-medium text-slate-700 transition"
                >
                  <Paperclip className="w-4 h-4 text-indigo-600" />
                  <span>Upload Document</span>
                </button>
              ) : (
                <div className="inline-flex items-center gap-2 bg-indigo-50 border border-indigo-200 px-3.5 py-2 rounded-lg">
                  <Paperclip className="w-4 h-4 text-indigo-600 shrink-0" />
                  <span className="text-sm font-semibold text-indigo-950 truncate max-w-xs">{attachedFile.name}</span>
                  <span className="text-xs text-slate-500 font-medium">({(attachedFile.size / 1024).toFixed(1)} KB)</span>
                  <button
                    type="button"
                    onClick={() => {
                      setAttachedFile(null);
                      if (fileInputRef.current) fileInputRef.current.value = "";
                    }}
                    className="text-slate-400 hover:text-red-500 p-0.5 ml-1 transition"
                    title="Remove file"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              )}
            </div>
          </div>
          <div className="mt-6 flex justify-end gap-3">
             <button onClick={() => {
               setShowForm(false);
               setDelegatedFromTask(null);
               setAttachedFile(null);
               if (fileInputRef.current) fileInputRef.current.value = "";
             }} className="px-5 py-2 text-slate-600 hover:bg-slate-100 rounded-lg font-medium">Cancel</button>
             <button onClick={handleCreateTask} className="px-6 py-2 bg-indigo-600 text-white rounded-lg font-medium hover:bg-indigo-700">Create Task</button>
          </div>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex flex-col lg:flex-row gap-6">
        
        {/* Left Side: Task List */}
        <div className="flex-1">
          <div className="bg-white rounded-2xl shadow-sm border border-slate-100 overflow-hidden mb-6">
            {/* Role-Aware Scope Switcher: All / Assign to Faculty / Tasks from Admin */}
            <div className="px-6 pt-4 pb-2 border-b border-slate-100 bg-white flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={() => setTaskScopeTab("ALL")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                    taskScopeTab === "ALL"
                      ? "bg-indigo-600 text-white shadow-xs"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  All Tasks ({tasks.length})
                </button>
                <button
                  type="button"
                  onClick={() => setTaskScopeTab("ASSIGN_FACULTY")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition ${
                    taskScopeTab === "ASSIGN_FACULTY"
                      ? "bg-indigo-600 text-white shadow-xs"
                      : "bg-slate-100 text-slate-600 hover:bg-slate-200"
                  }`}
                >
                  {isHodUser ? "Assigned to Faculty" : "Department Tasks"} ({facultyAssignedTasksList.length})
                </button>
                <button
                  type="button"
                  onClick={() => setTaskScopeTab("FROM_ADMIN")}
                  className={`px-3 py-1.5 rounded-lg text-xs font-bold transition flex items-center gap-1.5 ${
                    taskScopeTab === "FROM_ADMIN"
                      ? "bg-amber-600 text-white shadow-xs"
                      : "bg-amber-50 text-amber-800 border border-amber-200 hover:bg-amber-100"
                  }`}
                >
                  <ShieldAlert className="w-3.5 h-3.5" />
                  <span>From Admin ({adminTasksList.length})</span>
                </button>
              </div>
              {taskScopeTab === "FROM_ADMIN" && (
                <span className="text-[11px] text-amber-700 font-medium">
                  Directives assigned by Admin — open to report progress or delegate to faculty
                </span>
              )}
            </div>

            <div className="px-6 py-4 border-b border-slate-100 bg-slate-50/50 flex flex-col md:flex-row justify-between items-start md:items-center gap-4">
              <div className="flex items-center gap-2 bg-slate-200/50 p-1 rounded-lg">
                 <button onClick={() => setCurrentView("LIST")} className={`p-1.5 rounded-md flex items-center gap-1.5 text-xs font-bold transition ${currentView === 'LIST' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-500 hover:text-slate-700'}`}>
                    <AlignJustify className="w-4 h-4"/> List
                 </button>
                 <button onClick={() => setCurrentView("CALENDAR")} className={`p-1.5 rounded-md flex items-center gap-1.5 text-xs font-bold transition ${currentView === 'CALENDAR' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-500 hover:text-slate-700'}`}>
                    <CalendarIcon className="w-4 h-4"/> Calendar
                 </button>
                 <button onClick={() => setCurrentView("TIMELINE")} className={`p-1.5 rounded-md flex items-center gap-1.5 text-xs font-bold transition ${currentView === 'TIMELINE' ? 'bg-white shadow-sm text-indigo-700' : 'text-slate-500 hover:text-slate-700'}`}>
                    <GitCommit className="w-4 h-4"/> Timeline
                 </button>
              </div>

              <div className="flex gap-2 w-full md:w-auto">
                 <div className="relative flex-1 md:w-48">
                   <Search className="w-4 h-4 absolute left-3 top-2.5 text-slate-400" />
                   <input type="text" placeholder="Search tasks..." className="pl-9 pr-3 py-1.5 border rounded-lg text-sm bg-white w-full" value={searchTerm} onChange={e => setSearchTerm(e.target.value)} />
                 </div>
                 <select className="border rounded-lg text-sm px-3 py-1.5 bg-white text-slate-600" value={statusFilter} onChange={e => setStatusFilter(e.target.value)}>
                   <option value="">All Status</option>
                   <option value="PENDING">Pending</option>
                   <option value="IN_PROGRESS">In Progress</option>
                   <option value="AWAITING_APPROVAL">Awaiting Approval</option>
                   <option value="COMPLETED">Completed</option>
                 </select>
              </div>
            </div>
            
            {currentView === "LIST" && (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm text-slate-600">
                <thead className="bg-slate-50 text-slate-500 text-xs uppercase font-semibold border-b border-slate-200">
                  <tr>
                    <th className="px-5 py-3">Task</th>
                    <th className="px-5 py-3">Assigned To</th>
                    <th className="px-5 py-3">Priority</th>
                    <th className="px-5 py-3">Deadline</th>
                    <th className="px-5 py-3">Risk</th>
                    <th className="px-5 py-3">Progress</th>
                    <th className="px-5 py-3">Status</th>
                    <th className="px-5 py-3">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {filteredTasks.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="px-5 py-8 text-center text-sm text-slate-500">
                        {taskScopeTab === "FROM_ADMIN"
                          ? "No tasks have been assigned from Admin yet."
                          : "No tasks match the current filter."}
                      </td>
                    </tr>
                  ) : filteredTasks.map(task => {
                    const fromAdmin = isFromAdminTask(task);
                    const assignedToMe = isAssignedToCurrentUser(task);
                    const statusGrp = normalizeStatusGroup(task.status);
                    const verState = getTaskVerificationState(task);
                    const canEditRow =
                      (user?.role || "").toUpperCase() === "ADMIN" ||
                      (isHodUser && !(fromAdmin && assignedToMe));

                    return (
                    <tr key={task.id} className="hover:bg-slate-50/50 cursor-pointer" onClick={() => {
                      setOpenInEditMode(false);
                      setSelectedTask(task);
                    }}>
                      <td className="px-5 py-3 font-medium text-slate-800">
                        <div>{task.title}</div>
                        <div className="flex flex-wrap items-center gap-1.5 mt-1">
                          {fromAdmin && (
                            <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200">
                              From Admin{task.creator_name ? ` (${task.creator_name})` : ""}
                            </span>
                          )}
                          {isHodUser && fromAdmin && assignedToMe && (
                            <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                              Assigned to You
                            </span>
                          )}
                        </div>
                      </td>
                      <td className="px-5 py-3">
                        {task.assignees && task.assignees.length > 1 ? (
                          <div className="flex flex-wrap gap-1">
                            {task.assignees.map((name, idx) => (
                              <span
                                key={idx}
                                className="inline-flex items-center px-2 py-0.5 rounded-md text-xs font-medium bg-indigo-50 text-indigo-700 border border-indigo-100"
                              >
                                {name}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span>{task.assignees?.[0] || task.assigned}</span>
                        )}
                      </td>
                      <td className="px-5 py-3">
                        <span className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold uppercase tracking-wider ${
                          (task.priority || "").toUpperCase() === 'HIGH' ? 'bg-red-100 text-red-700' : (task.priority || "").toUpperCase() === 'MEDIUM' ? 'bg-amber-100 text-amber-700' : 'bg-blue-100 text-blue-700'
                        }`}>{task.priority || "Medium"}</span>
                      </td>
                      <td className="px-5 py-3 text-xs">{task.deadline}</td>
                      <td className="px-5 py-3">
                        {task.risk_level === 'HIGH' && <span className="text-xs font-bold text-red-600">HIGH ({(task.risk_score||0)}%)</span>}
                        {task.risk_level === 'MEDIUM' && <span className="text-xs font-bold text-orange-500">MED ({(task.risk_score||0)}%)</span>}
                        {task.risk_level === 'LOW' && <span className="text-xs font-bold text-green-600">LOW</span>}
                      </td>
                      <td className="px-5 py-3 text-xs font-semibold">{task.verified_progress || task.progress}</td>
                      <td className="px-5 py-3">
                         <div className="flex flex-col items-start gap-1">
                           <span className={`inline-flex items-center px-2 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider ${
                            statusGrp === 'COMPLETED' ? 'bg-emerald-100 text-emerald-700' : statusGrp === 'AWAITING_APPROVAL' ? 'bg-purple-100 text-purple-700' : statusGrp === 'IN_PROGRESS' ? 'bg-blue-100 text-blue-700' : 'bg-slate-100 text-slate-700'
                          }`}>{task.status || "Pending"}</span>
                           {verState.badgeLabel && (
                             <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-emerald-50 text-emerald-700 border border-emerald-200">
                               {verState.badgeLabel}
                             </span>
                           )}
                           {verState.isPendingReview && task.status !== "Pending Approval" && (
                             <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-700 border border-amber-200">
                               Pending Review
                             </span>
                           )}
                         </div>
                      </td>
                      <td className="px-5 py-3" onClick={(e) => e.stopPropagation()}>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {isHodUser && fromAdmin && (
                            <button
                              type="button"
                              onClick={() => handleDelegateFromAdmin(task)}
                              className="px-2 py-1 bg-amber-50 text-amber-800 border border-amber-200 rounded text-xs font-medium hover:bg-amber-100 inline-flex items-center gap-1"
                              title="Assign a follow-up task to faculty based on this Admin directive"
                            >
                              <Send className="w-3 h-3" /> Delegate
                            </button>
                          )}
                          {isHodUser && fromAdmin && assignedToMe && (
                            <button
                              type="button"
                              onClick={() => {
                                setOpenInEditMode(false);
                                setSelectedTask(task);
                              }}
                              className="px-2 py-1 bg-indigo-600 text-white rounded text-xs font-medium hover:bg-indigo-700 inline-flex items-center gap-1"
                              title="Open task to submit work log or report to Admin"
                            >
                              Report
                            </button>
                          )}
                          {canEditRow && (
                            <button
                              type="button"
                              onClick={() => {
                                setOpenInEditMode(true);
                                setSelectedTask(task);
                              }}
                              className="px-2 py-1 bg-indigo-50 text-indigo-700 border border-indigo-200 rounded text-xs font-medium hover:bg-indigo-100 inline-flex items-center gap-1"
                              title="Edit task or reschedule dates"
                            >
                              <Pencil className="w-3 h-3" /> Edit
                            </button>
                          )}
                          {task.status === "Awaiting Approval" && !(isHodUser && assignedToMe) && (
                            <div className="flex gap-1">
                              <button onClick={() => handleApproval(task, true)} className="px-2 py-1 bg-green-100 text-green-700 rounded text-xs font-medium hover:bg-green-200">Approve</button>
                              <button onClick={() => handleApproval(task, false)} className="px-2 py-1 bg-red-100 text-red-700 rounded text-xs font-medium hover:bg-red-200">Reject</button>
                            </div>
                          )}
                        </div>
                      </td>
                    </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            )}

            {currentView === "CALENDAR" && <TaskCalendarView tasks={filteredTasks} onTaskClick={setSelectedTask} />}
            {currentView === "TIMELINE" && <TaskTimelineView tasks={filteredTasks} onTaskClick={setSelectedTask} />}

          </div>
        </div>

         {/* Right Side: Faculty Workload & AI */}
         <div className="w-full lg:w-80 flex flex-col gap-6 shrink-0">
            {/* Action Center */}
            <div className="bg-indigo-50 border border-indigo-100 rounded-2xl p-5 shadow-sm">
               <h3 className="text-sm font-bold text-indigo-900 mb-3 flex items-center gap-2">⚡ HOD Action Center</h3>
               <ul className="space-y-3">
                 {hodActions.length === 0 && (
                   <li className="text-xs text-indigo-700">No actions required.</li>
                 )}
                 {hodActions.map((action, idx) => (
                   <li key={idx} className="bg-white rounded-xl shadow-sm border border-indigo-100 overflow-hidden flex flex-col">
                     <div className="p-3 border-b border-gray-100 bg-gray-50/50">
                        <div className="text-[10px] uppercase font-bold tracking-wider mb-1 flex items-center gap-1.5">
                          {action.type === 'CRITICAL' && <span className="text-red-600"><AlertCircle className="w-3 h-3 inline"/> CRITICAL</span>}
                          {action.type === 'HIGH RISK' && <span className="text-orange-500"><Activity className="w-3 h-3 inline"/> HIGH RISK</span>}
                          {action.type === 'APPROVAL' && <span className="text-purple-600"><FileText className="w-3 h-3 inline"/> APPROVAL</span>}
                          {action.type === 'WORKLOAD' && <span className="text-blue-600"><Users className="w-3 h-3 inline"/> WORKLOAD</span>}
                        </div>
                        <div className="font-bold text-gray-800 text-sm leading-tight">{action.title}</div>
                     </div>
                     <div className="p-3 bg-white">
                        <p className="text-xs text-gray-600 leading-relaxed mb-3">{action.description}</p>
                        <button 
                          onClick={() => {
                            if (action.target_id && (action.type === 'CRITICAL' || action.type === 'HIGH RISK' || action.type === 'APPROVAL')) {
                               const matched = tasks.find(t => t.id === action.target_id);
                               if (matched) setSelectedTask(matched);
                            }
                          }}
                          className="text-xs font-semibold text-indigo-600 hover:text-indigo-700 flex items-center gap-1"
                        >
                          Take Action <ChevronRight className="w-3 h-3" />
                        </button>
                     </div>
                   </li>
                 ))}
               </ul>
            </div>

            {/* Faculty Performance & Score */}
            <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-sm">
              <h3 className="text-sm font-bold text-slate-800 mb-4 border-b pb-2 flex items-center gap-2"><Activity className="w-4 h-4 text-emerald-500" /> Faculty Performance</h3>
              <div className="space-y-6">
                {facultyPerformance.length === 0 && (
                  <div className="text-xs text-slate-500 text-center py-4">Loading performance data...</div>
                )}
                {facultyPerformance.map(perf => (
                  <div key={perf.faculty_id} className="block group">
                    <div className="flex justify-between items-start mb-2">
                      <div>
                        <span className="text-sm font-bold text-slate-700 block">{perf.faculty_name}</span>
                        <span className="text-[10px] font-semibold text-slate-400 uppercase tracking-wider">{perf.pending} Active • {perf.overdue} Overdue</span>
                      </div>
                      <div className="text-right">
                        <span className={`text-sm font-black ${perf.productivity_score >= 80 ? 'text-emerald-500' : perf.productivity_score >= 60 ? 'text-amber-500' : 'text-red-500'}`}>
                          {perf.productivity_score}
                        </span>
                        <div className="text-[10px] text-slate-400 font-bold">SCORE</div>
                      </div>
                    </div>
                    
                    {/* Tiny stats bar */}
                    <div className="flex gap-1 h-1.5 w-full rounded-full overflow-hidden mb-2">
                       <div className="bg-emerald-400" style={{width: `${perf.on_time_rate}%`}}></div>
                       <div className="bg-slate-200 flex-1"></div>
                    </div>
                    
                    {/* Expandable Explanation */}
                    <div className="hidden group-hover:block mt-3 bg-slate-50 p-3 rounded-lg border border-slate-100 transition-all">
                       <p className="text-xs text-slate-600 whitespace-pre-wrap font-medium leading-relaxed">{perf.productivity_explanation}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
         </div>
      </div>

      {selectedTask && (
        <TaskDetailsModal 
          task={selectedTask} 
          role={user?.role || "HOD"} 
          initialEditMode={openInEditMode}
          onDelegateTask={isHodUser ? handleDelegateFromAdmin : undefined}
          onClose={() => {
            setSelectedTask(null);
            setOpenInEditMode(false);
          }} 
          onUpdate={(updatedTask) => {
            if (updatedTask) {
              setSelectedTask(updatedTask);
              setTasks(prev => prev.map(t => t.id === updatedTask.id ? updatedTask : t));
            }
            fetchData();
          }} 
          facultyList={facultyList}
        />
      )}
    </div>
  );
}

import { useState, useEffect } from "react";
import { tasksApi, employeesApi } from "../../api";
import { TaskCreate, EmployeeResponse, TaskResponse } from "../../types";
import { useAuth } from "../../contexts/AuthContext";
import { ShieldAlert } from "lucide-react";

export default function CreateTaskModal({ onClose, onSuccess, initialData = {} }: any) {
  const { user } = useAuth();
  const isAdmin = user?.role === 'ADMIN';

  const [facultyList, setFacultyList] = useState<EmployeeResponse[]>([]);
  const [availableTasks, setAvailableTasks] = useState<TaskResponse[]>([]);
  const [assignmentTarget, setAssignmentTarget] = useState<'FACULTY' | 'HOD'>(isAdmin ? 'HOD' : 'FACULTY');
  const [loading, setLoading] = useState(false);

  const [taskForm, setTaskForm] = useState<TaskCreate>({
    title: initialData.title || "", 
    description: initialData.description || "", 
    category: "General", assigned: "", assigned_id: "", assignees: [], assignee_ids: [],
    start_date: "", 
    deadline: initialData.deadline || "", 
    deadline_time: "", priority: "High",
    estimated_effort: "", reminder: "1 day before", require_approval: false,
    status: "Pending", progress: "0%", subtasks: [],
    depends_on: []
  });

  useEffect(() => {
    employeesApi.getAll().then(setFacultyList).catch(() => {});
    tasksApi.getAll().then(tasks => {
      setAvailableTasks(tasks || []);
    }).catch(() => {});
  }, []);

  // Filter assignable users based on assignment target and strict hierarchy rules
  const eligibleAssignees = facultyList.filter((f, idx, arr) => {
    // 1. Exclude inactive and deleted members
    if (f.status === "DELETED" || f.status === "INACTIVE") return false;

    // 2. Deduplicate by user ID
    if (arr.findIndex(item => item.id === f.id) !== idx) return false;

    // 3. Disallow self-assignment
    if (user?.id && f.id === user.id) return false;

    const role = (f.role || "").toUpperCase();
    const myRole = (user?.role || "").toUpperCase();

    // 4. Admin cannot assign tasks to another Admin
    if (role === 'ADMIN') return false;

    if (myRole === 'ADMIN') {
      if (assignmentTarget === 'HOD') {
        return role === 'HOD';
      } else {
        // Admin assigns to Faculty/Teachers
        return role === 'FACULTY' || role === 'TEACHER' || role === 'TA' || role === 'STAFF';
      }
    }

    if (myRole === 'HOD') {
      // HOD cannot assign to other HODs or Admins; assigns to departmental Faculty
      return role !== 'HOD' && role !== 'ADMIN' && role !== 'STUDENT' && role !== 'STUDENT_REP';
    }

    if (myRole === 'TEACHER' || myRole === 'FACULTY') {
      // Teachers cannot assign to other Teachers or HODs/Admins; assigns to Students only
      return role === 'STUDENT' || role === 'STUDENT_REP';
    }

    return false;
  });

  const handleCreateTask = async () => {
    if (!taskForm.title || !taskForm.assignee_ids?.length || !taskForm.deadline) {
      alert("Please fill required fields: Task Name, Assignee, and Deadline Date");
      return;
    }
    
    const selectedUsers = taskForm.assignee_ids!.map(id => facultyList.find(f => f.id === id)).filter(Boolean);
    const selectedNames = selectedUsers.map(u => u?.name || "");
    const primaryId = taskForm.assignee_ids![0];
    const primaryUser = selectedUsers[0];
    const primaryName = selectedNames[0];
    
    const payload: TaskCreate = { 
      ...taskForm, 
      assigned_id: primaryId,
      assigned: primaryName,
      assignees: selectedNames,
      department_id: primaryUser?.department_id || user?.department_id
    };

    setLoading(true);
    try {
      const createdTask = await tasksApi.create(payload);
      onSuccess(createdTask);
    } catch (err: any) {
      alert("Error creating task: " + err.message);
    } finally {
      setLoading(false);
    }
  };

  const toggleDependency = (taskId: string) => {
    const current = taskForm.depends_on || [];
    if (current.includes(taskId)) {
      setTaskForm({ ...taskForm, depends_on: current.filter(id => id !== taskId) });
    } else {
      setTaskForm({ ...taskForm, depends_on: [...current, taskId] });
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/50 flex items-center justify-center p-4">
        <div className="bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] overflow-y-auto p-6 animate-in fade-in zoom-in-95 duration-150">
          <div className="flex justify-between items-center mb-4 border-b pb-3">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-600 block">SBJIT Institutional Governance</span>
              <h2 className="text-xl font-bold text-slate-900">
                {isAdmin ? "Create Institutional Task" : "Create Department Task"}
              </h2>
            </div>
            {isAdmin && (
              <span className="px-2.5 py-1 rounded-full text-xs font-bold bg-indigo-50 text-indigo-700 border border-indigo-200">
                Admin Assignment Mode
              </span>
            )}
          </div>

          {/* ADMIN TARGET SWITCHER: ASSIGN TO HOD vs FACULTY */}
          {isAdmin && (
            <div className="mb-5 bg-indigo-50/70 p-3 rounded-xl border border-indigo-100 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <ShieldAlert className="w-5 h-5 text-indigo-600 shrink-0" />
                <div>
                  <span className="text-xs font-bold text-indigo-950 block">Target Assignment Role</span>
                  <p className="text-[11px] text-indigo-700 m-0">Select whether this task is an institutional directive to an HOD or faculty.</p>
                </div>
              </div>
              <div className="flex gap-1.5 bg-white p-1 rounded-lg border border-indigo-200">
                <button
                  type="button"
                  onClick={() => {
                    setAssignmentTarget('HOD');
                    setTaskForm(prev => ({ ...prev, assignee_ids: [], assignees: [], assigned: "", assigned_id: "" }));
                  }}
                  className={`px-3 py-1 text-xs font-bold rounded-md transition ${
                    assignmentTarget === 'HOD' ? 'bg-indigo-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  Direct to HOD
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setAssignmentTarget('FACULTY');
                    setTaskForm(prev => ({ ...prev, assignee_ids: [], assignees: [], assigned: "", assigned_id: "" }));
                  }}
                  className={`px-3 py-1 text-xs font-bold rounded-md transition ${
                    assignmentTarget === 'FACULTY' ? 'bg-indigo-600 text-white shadow-xs' : 'text-slate-600 hover:text-slate-900'
                  }`}
                >
                  To Faculty
                </button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Task Name *</label>
              <input 
                type="text" 
                placeholder="e.g. Conduct NBA Compliance Audit"
                className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white text-sm" 
                value={taskForm.title} 
                onChange={e => setTaskForm({...taskForm, title: e.target.value})} 
              />
            </div>

            {/* ASSIGNEE SELECTOR */}
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1 flex justify-between items-center">
                <span>{isAdmin && assignmentTarget === 'HOD' ? "Assigned HOD *" : "Assigned Faculty *"}</span>
                <span className="text-xs text-slate-500 font-normal">
                  {(taskForm.assignee_ids || []).length} / 2 Selected
                </span>
              </label>
              
              <div className="w-full border p-2.5 rounded-lg bg-slate-50 flex flex-col gap-2 min-h-[46px]">
                {(taskForm.assignee_ids || []).map(id => {
                  const fac = facultyList.find(f => f.id === id);
                  return (
                    <div key={id} className="flex justify-between items-center bg-white border border-slate-200 rounded px-3 py-1.5 shadow-xs">
                      <div>
                        <span className="text-sm font-medium text-slate-800">{fac?.name}</span>
                        <span className="text-[10px] text-slate-400 block">{fac?.designation || fac?.role}</span>
                      </div>
                      <button 
                        type="button" 
                        onClick={() => setTaskForm({...taskForm, assignee_ids: (taskForm.assignee_ids || []).filter(aid => aid !== id)})} 
                        className="text-slate-400 hover:text-red-500 text-xs font-bold px-1"
                      >
                        ✕
                      </button>
                    </div>
                  );
                })}
                
                {(taskForm.assignee_ids || []).length < 2 && (
                  <select 
                    className="w-full mt-0.5 border-none bg-transparent text-xs text-indigo-600 font-semibold focus:outline-none cursor-pointer" 
                    value="" 
                    onChange={e => {
                      if (e.target.value && !(taskForm.assignee_ids || []).includes(e.target.value)) {
                        setTaskForm({...taskForm, assignee_ids: [...(taskForm.assignee_ids || []), e.target.value]});
                      }
                    }}
                  >
                    <option value="">+ Select {isAdmin && assignmentTarget === 'HOD' ? "HOD" : "Faculty"}...</option>
                    {eligibleAssignees.filter(f => !(taskForm.assignee_ids || []).includes(f.id)).map(f => {
                      const isCurrentHod = f.role === "HOD" || f.id === "zPxG680Zqnb28XW3iM7asW93JPX2" || f.name.toLowerCase().includes("rajesh");
                      return (
                        <option key={f.id} value={f.id}>
                          {f.name} {isCurrentHod ? "(Current HOD)" : ""}
                        </option>
                      );
                    })}
                  </select>
                )}
              </div>
            </div>

            <div className="md:col-span-2">
              <label className="block text-sm font-medium text-slate-700 mb-1">Detailed Description & Directive Instructions</label>
              <textarea 
                className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white text-xs" 
                rows={3} 
                placeholder="Provide comprehensive execution guidance, evidence requirements, and reporting expectations..."
                value={taskForm.description} 
                onChange={e => setTaskForm({...taskForm, description: e.target.value})}
              />
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Start Date</label>
              <input 
                type="date" 
                className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white text-sm" 
                value={taskForm.start_date} 
                onChange={e => setTaskForm({...taskForm, start_date: e.target.value})} 
              />
            </div>

            <div className="flex gap-2">
               <div className="flex-1">
                 <label className="block text-sm font-medium text-slate-700 mb-1">Deadline Date *</label>
                 <input 
                  type="date" 
                  className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white text-sm" 
                  value={taskForm.deadline} 
                  onChange={e => setTaskForm({...taskForm, deadline: e.target.value})} 
                 />
               </div>
               <div className="flex-1">
                 <label className="block text-sm font-medium text-slate-700 mb-1">Deadline Time</label>
                 <input 
                  type="time" 
                  className="w-full border p-2.5 rounded-lg bg-slate-50 focus:bg-white text-sm" 
                  value={taskForm.deadline_time} 
                  onChange={e => setTaskForm({...taskForm, deadline_time: e.target.value})} 
                 />
               </div>
            </div>

            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">Priority & Estimated Effort</label>
              <div className="flex gap-2">
                 <select 
                  className="flex-1 border p-2.5 rounded-lg bg-slate-50 text-sm" 
                  value={taskForm.priority} 
                  onChange={e => setTaskForm({...taskForm, priority: e.target.value})}
                 >
                    <option>High</option><option>Medium</option><option>Low</option>
                 </select>
                 <input 
                  type="text" 
                  placeholder="e.g. 12 hours" 
                  className="flex-1 border p-2.5 rounded-lg bg-slate-50 text-sm" 
                  value={taskForm.estimated_effort} 
                  onChange={e => setTaskForm({...taskForm, estimated_effort: e.target.value})} 
                 />
              </div>
            </div>

            {/* Task Prerequisites / Dependencies */}
            <div className="md:col-span-2 bg-slate-50 p-3 rounded-xl border border-slate-200">
              <label className="block text-xs font-bold uppercase tracking-wider text-slate-600 mb-1.5 flex items-center justify-between">
                <span>🔗 Task Prerequisites (Must complete before this task can start)</span>
                <span className="text-[11px] font-normal text-slate-400">{(taskForm.depends_on || []).length} selected</span>
              </label>
              {availableTasks.length === 0 ? (
                <p className="text-xs text-slate-400 italic">No existing department tasks available to set as prerequisite.</p>
              ) : (
                <div className="max-h-36 overflow-y-auto space-y-1.5 pr-1">
                  {availableTasks.map(t => {
                    const isChecked = (taskForm.depends_on || []).includes(t.id);
                    return (
                      <label 
                        key={t.id} 
                        className={`flex items-center justify-between p-2 rounded-lg border text-xs cursor-pointer transition ${
                          isChecked ? 'bg-indigo-50 border-indigo-300 text-indigo-900 font-medium' : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-100'
                        }`}
                      >
                        <div className="flex items-center gap-2">
                          <input 
                            type="checkbox" 
                            checked={isChecked} 
                            onChange={() => toggleDependency(t.id)}
                            className="w-4 h-4 rounded text-indigo-600 focus:ring-indigo-500"
                          />
                          <span>{t.title}</span>
                        </div>
                        <span className="text-[10px] text-slate-400 font-normal">
                          {t.assigned || "Unassigned"} ({t.verified_progress || t.progress || "0%"})
                        </span>
                      </label>
                    );
                  })}
                </div>
              )}
            </div>

            <div className="flex items-end pb-2">
              <label className="flex items-center gap-2 cursor-pointer">
                <input 
                  type="checkbox" 
                  className="w-5 h-5 rounded text-indigo-600 focus:ring-indigo-500" 
                  checked={taskForm.require_approval} 
                  onChange={e => setTaskForm({...taskForm, require_approval: e.target.checked})} 
                />
                <span className="text-sm font-medium text-slate-700">Require Administrator/HOD Formal Verification to Complete</span>
              </label>
            </div>
          </div>

          <div className="mt-6 flex justify-end gap-3 border-t pt-4">
             <button onClick={onClose} disabled={loading} className="px-5 py-2 text-slate-600 hover:bg-slate-100 rounded-lg font-medium text-sm">Cancel</button>
             <button onClick={handleCreateTask} disabled={loading} className="px-6 py-2 bg-indigo-600 text-white rounded-lg font-medium hover:bg-indigo-700 text-sm shadow-sm disabled:opacity-50">
               {loading ? "Creating..." : "Create & Assign Task"}
             </button>
          </div>
        </div>
    </div>
  );
}

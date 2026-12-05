import { useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { employeesApi } from "../api";
import { joinApi, JoinRequestResponse } from "../api/join";
import { departmentsApi, DepartmentResponse } from "../api/departments";
import { EmployeeResponse } from "../types";
import { useAuth } from "../contexts/AuthContext";
import { CheckCircle, XCircle, RefreshCw, Copy, Users, UserPlus, KeyRound, Shield, Edit3, Trash2 } from "lucide-react";

export default function Employees() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [search, setSearch] = useState("");
  const [selectedFaculty, setSelectedFaculty] = useState<EmployeeResponse | null>(null);

  const [facultyList, setFacultyList] = useState<EmployeeResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [department, setDepartment] = useState<DepartmentResponse | null>(null);
  const [departmentsList, setDepartmentsList] = useState<DepartmentResponse[]>([]);
  const [pendingRequests, setPendingRequests] = useState<JoinRequestResponse[]>([]);
  const [approvedRequests, setApprovedRequests] = useState<JoinRequestResponse[]>([]);
  const [rejectedRequests, setRejectedRequests] = useState<JoinRequestResponse[]>([]);

  // Admin and HOD management modals
  const isSuperAdmin = (user?.role || "").toUpperCase() === "ADMIN";
  const isHodUser = (user?.role || "").toUpperCase() === "HOD";
  const isHodOrAdmin = isSuperAdmin || isHodUser;

  const canManageMember = (emp: EmployeeResponse): boolean => {
    if (isSuperAdmin) return true;
    if (!isHodUser) return false;
    const targetRole = (emp.role || "").toUpperCase();
    if (targetRole === "ADMIN" || targetRole === "HOD") return false;
    if (emp.department_id && user?.department_id && emp.department_id !== user.department_id) {
      return false;
    }
    return true;
  };

  const [showAddModal, setShowAddModal] = useState(false);
  const [showEditModal, setShowEditModal] = useState(false);
  const [editingEmployee, setEditingEmployee] = useState<EmployeeResponse | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const handleDeleteEmployee = async (emp: EmployeeResponse) => {
    if (emp.id === user?.id) {
      alert("You cannot delete your own account.");
      return;
    }
    const confirmed = window.confirm(
      `Are you sure you want to delete member "${emp.name}" (${emp.email})?\n\nThis will remove them from active directories and unassign/reassign their open tasks while preserving completed task history.`
    );
    if (!confirmed) return;

    try {
      setDeletingId(emp.id);
      await employeesApi.delete(emp.id);
      alert(`Member "${emp.name}" has been successfully deleted.`);
      await fetchData();
    } catch (err: any) {
      alert("Failed to delete member: " + (err.message || "Unknown error"));
    } finally {
      setDeletingId(null);
    }
  };

  // Form states
  const [addForm, setAddForm] = useState({
    name: "",
    email: "",
    password: "",
    role: "FACULTY",
    department_id: "",
    designation: "Assistant Professor",
    area_of_interest: ""
  });
  const [addingLoading, setAddingLoading] = useState(false);

  const [editForm, setEditForm] = useState({
    name: "",
    role: "FACULTY",
    department_id: "",
    designation: "",
    new_password: ""
  });
  const [editingLoading, setEditingLoading] = useState(false);

  const fetchData = async () => {
    try {
      setLoading(true);
      const data = await employeesApi.getAll();
      setFacultyList(data);

      if (isHodOrAdmin) {
        const [dept, pending, approved, rejected, allDepts] = await Promise.all([
          departmentsApi.getMine(),
          joinApi.getPending(),
          joinApi.getApproved(),
          joinApi.getRejected(),
          departmentsApi.getAll().catch(() => [])
        ]);
        setDepartment(dept);
        setPendingRequests(pending);
        setApprovedRequests(approved);
        setRejectedRequests(rejected);
        setDepartmentsList(allDepts || []);
      }
    } catch (err: any) {
      setError(err.message || "Failed to load data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  useEffect(() => {
    if (loading || facultyList.length === 0) return;
    const employeeId = searchParams.get("employeeId");
    const q = searchParams.get("q");
    if (!employeeId && !q) return;

    if (employeeId) {
      const match = facultyList.find((e) => e.id === employeeId);
      if (match) setSelectedFaculty(match);
    } else if (q) {
      setSearch(q);
    }
    setSearchParams({}, { replace: true });
  }, [loading, facultyList, searchParams, setSearchParams]);

  const handleRegenerateCode = async () => {
    try {
      const res = await departmentsApi.regenerateCode();
      setDepartment(res);
      alert("Code regenerated successfully!");
    } catch (err: any) {
      alert("Failed to regenerate code: " + err.message);
    }
  };

  const handleApprove = async (id: string) => {
    try {
      await joinApi.approve(id);
      fetchData();
    } catch (err: any) {
      alert("Failed to approve: " + err.message);
    }
  };

  const handleReject = async (id: string) => {
    try {
      await joinApi.reject(id);
      fetchData();
    } catch (err: any) {
      alert("Failed to reject: " + err.message);
    }
  };

  const handleCreateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!addForm.name || !addForm.email) {
      alert("Please provide full name and email address.");
      return;
    }
    try {
      setAddingLoading(true);
      await employeesApi.create({
        name: addForm.name,
        email: addForm.email,
        password: addForm.password || "Sbjit@123",
        role: addForm.role as any,
        department_id: addForm.department_id || (department?.id || undefined),
        designation: addForm.designation,
        area_of_interest: addForm.area_of_interest,
        joining_date: new Date().toISOString().slice(0, 10),
        association: "Regular"
      });
      alert(`User ${addForm.name} created successfully with role ${addForm.role}!`);
      setShowAddModal(false);
      setAddForm({
        name: "",
        email: "",
        password: "",
        role: "FACULTY",
        department_id: "",
        designation: "Assistant Professor",
        area_of_interest: ""
      });
      await fetchData();
    } catch (err: any) {
      alert("Failed to create user: " + (err.message || "Unknown error"));
    } finally {
      setAddingLoading(false);
    }
  };

  const openEditModal = (emp: EmployeeResponse) => {
    setEditingEmployee(emp);
    setEditForm({
      name: emp.name || "",
      role: emp.role || "FACULTY",
      department_id: emp.department_id || (department?.id || ""),
      designation: emp.designation || "",
      new_password: ""
    });
    setShowEditModal(true);
  };

  const handleUpdateEmployee = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingEmployee) return;
    try {
      setEditingLoading(true);
      const payload: any = {
        name: editForm.name,
        role: editForm.role,
        department_id: editForm.department_id,
        designation: editForm.designation
      };
      if (editForm.new_password) {
        payload.password = editForm.new_password;
      }
      await employeesApi.update(editingEmployee.id, payload);
      alert(`User profile ${editForm.name} updated successfully!`);
      setShowEditModal(false);
      setEditingEmployee(null);
      await fetchData();
    } catch (err: any) {
      alert("Failed to update user: " + (err.message || "Unknown error"));
    } finally {
      setEditingLoading(false);
    }
  };

  const filteredFaculty = facultyList.filter((faculty) =>
    faculty.name.toLowerCase().includes(search.toLowerCase()) ||
    faculty.email.toLowerCase().includes(search.toLowerCase()) ||
    (faculty.role || "").toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="p-8 bg-blue-50 min-h-screen space-y-8">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-4xl font-bold text-gray-800">
            Faculty & Member Management
          </h1>
          <p className="text-gray-500 mt-2">
            {department ? `${department.name} Department` : "Institution Members Directory"}
          </p>
        </div>

        {/* ADMIN ACTION: Add Faculty / Assign HOD */}
        {isHodOrAdmin && (
          <button
            onClick={() => setShowAddModal(true)}
            className="flex items-center gap-2 bg-indigo-600 hover:bg-indigo-700 text-white font-bold px-6 py-3 rounded-2xl shadow-lg shadow-indigo-600/20 transition transform hover:-translate-y-0.5"
          >
            <UserPlus size={20} />
            <span>+ Add Member / HOD</span>
          </button>
        )}
      </div>

      {isHodOrAdmin && department && (
        <div className="bg-white p-6 rounded-3xl shadow-sm border border-blue-100 flex flex-col md:flex-row items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-blue-800 flex items-center gap-2">
              <Users size={24} /> Department Invitation Code
            </h2>
            <p className="text-sm text-gray-500 mt-1">Share this code with teachers or representatives to join {department.name}.</p>
          </div>
          <div className="flex items-center gap-4">
            <div className="bg-blue-50 text-blue-700 font-mono font-bold px-6 py-3 rounded-xl text-2xl tracking-widest border border-blue-200">
              {department.code}
            </div>
            <button
              onClick={() => { navigator.clipboard.writeText(department.code); alert("Copied!"); }}
              className="p-3 bg-gray-100 text-gray-600 rounded-xl hover:bg-gray-200 transition"
              title="Copy Code"
            >
              <Copy size={20} />
            </button>
            <button
              onClick={handleRegenerateCode}
              className="p-3 bg-red-50 text-red-600 rounded-xl hover:bg-red-100 transition"
              title="Regenerate Code"
            >
              <RefreshCw size={20} />
            </button>
          </div>
        </div>
      )}

      {isHodOrAdmin && (
        <div className="grid md:grid-cols-3 gap-6">
          <div className="bg-white rounded-3xl p-6 shadow border-t-4 border-yellow-400">
            <h3 className="text-lg font-bold mb-4">Pending Requests ({pendingRequests.length})</h3>
            <div className="space-y-4 max-h-80 overflow-y-auto">
              {pendingRequests.length === 0 && <p className="text-sm text-gray-500">No pending requests.</p>}
              {pendingRequests.map(req => (
                <div key={req.id} className="p-4 bg-gray-50 rounded-xl border">
                  <p className="font-bold">{req.faculty_name}</p>
                  <p className="text-xs text-gray-500">{req.faculty_email}</p>
                  <p className="text-xs mt-1">Requested: {new Date(req.requested_at).toLocaleDateString()}</p>
                  <div className="flex gap-2 mt-3">
                    <button onClick={() => handleApprove(req.id)} className="flex-1 bg-green-600 text-white py-1.5 rounded-lg text-sm font-semibold flex items-center justify-center gap-1">
                      <CheckCircle size={16} /> Approve
                    </button>
                    <button onClick={() => handleReject(req.id)} className="flex-1 bg-red-100 text-red-700 py-1.5 rounded-lg text-sm font-semibold flex items-center justify-center gap-1">
                      <XCircle size={16} /> Reject
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-3xl p-6 shadow border-t-4 border-green-500">
            <h3 className="text-lg font-bold mb-4">Approved ({approvedRequests.length})</h3>
            <div className="space-y-3 max-h-80 overflow-y-auto">
              {approvedRequests.length === 0 && <p className="text-sm text-gray-500">No approved requests.</p>}
              {approvedRequests.map(req => (
                <div key={req.id} className="p-3 bg-green-50 rounded-xl border border-green-100 flex justify-between items-center">
                  <div>
                    <p className="font-bold text-sm">{req.faculty_name}</p>
                    <p className="text-xs text-gray-500">{req.faculty_email}</p>
                  </div>
                  <CheckCircle className="text-green-500" size={20} />
                </div>
              ))}
            </div>
          </div>

          <div className="bg-white rounded-3xl p-6 shadow border-t-4 border-red-500">
            <h3 className="text-lg font-bold mb-4">Rejected ({rejectedRequests.length})</h3>
            <div className="space-y-3 max-h-80 overflow-y-auto">
              {rejectedRequests.length === 0 && <p className="text-sm text-gray-500">No rejected requests.</p>}
              {rejectedRequests.map(req => (
                <div key={req.id} className="p-3 bg-red-50 rounded-xl border border-red-100 flex justify-between items-center">
                  <div>
                    <p className="font-bold text-sm">{req.faculty_name}</p>
                    <p className="text-xs text-gray-500">{req.faculty_email}</p>
                  </div>
                  <XCircle className="text-red-500" size={20} />
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      <div className="bg-white p-4 rounded-2xl shadow mb-8">
        <input
          className="w-full p-3 rounded-xl border outline-none focus:ring-2 focus:ring-blue-400"
          placeholder="🔍 Search by Name, Email, or Role..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {loading && <div className="col-span-3 text-center text-lg text-gray-500 py-10">Loading...</div>}
        {error && <div className="col-span-3 text-center text-lg text-red-500 py-10">{error}</div>}

        {!loading && !error && filteredFaculty.length === 0 && (
          <div className="col-span-3 text-center text-lg text-gray-500 py-10">No employees found.</div>
        )}

        {!loading && !error && filteredFaculty.map((faculty) => (
          <div
            key={faculty.id}
            className="bg-white rounded-3xl shadow-md p-6 hover:shadow-xl hover:-translate-y-1 transition border border-gray-100 flex flex-col justify-between overflow-hidden"
          >
            <div className="min-w-0">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-3 min-w-0 flex-1">
                  <div className="w-12 h-12 shrink-0 rounded-2xl bg-gradient-to-tr from-blue-600 to-indigo-500 text-white flex items-center justify-center text-xl font-bold uppercase shadow-md shadow-blue-500/20">
                    {faculty.name.charAt(0)}
                  </div>
                  <div className="min-w-0 flex-1">
                    <h2 className="font-bold text-gray-800 text-base truncate" title={faculty.name}>
                      {faculty.name}
                    </h2>
                    <p className="text-xs text-gray-500 truncate" title={faculty.email}>
                      {faculty.email}
                    </p>
                  </div>
                </div>
                <span className={`shrink-0 text-[11px] px-2.5 py-1 rounded-full font-bold uppercase tracking-wide ${
                  faculty.role === "ADMIN" ? "bg-purple-100 text-purple-700" :
                  faculty.role === "HOD" ? "bg-amber-100 text-amber-700" :
                  faculty.role === "STUDENT" || faculty.role === "STUDENT_REP" ? "bg-emerald-100 text-emerald-700" :
                  "bg-blue-100 text-blue-700"
                }`}>
                  {faculty.role}
                </span>
              </div>

              <div className="mt-4 pt-4 border-t border-gray-100 space-y-1.5 text-xs text-gray-600">
                <p className="truncate" title={faculty.designation || "Not Available"}>
                  <b>Designation:</b> {faculty.designation || "Not Available"}
                </p>
                <p className="truncate" title={faculty.area_of_interest || "Not Available"}>
                  <b>Expertise:</b> {faculty.area_of_interest || "Not Available"}
                </p>
              </div>
            </div>

            <div className="mt-5 pt-3 border-t border-gray-100 flex flex-wrap gap-2">
              <button
                onClick={() => setSelectedFaculty(faculty)}
                className="flex-1 min-w-[96px] bg-gray-100 hover:bg-gray-200 text-gray-700 py-2.5 px-3 rounded-xl font-semibold text-xs transition"
              >
                View Profile
              </button>

              {canManageMember(faculty) && (
                <>
                  <button
                    onClick={() => openEditModal(faculty)}
                    className="shrink-0 px-3 bg-indigo-50 hover:bg-indigo-100 text-indigo-700 py-2.5 rounded-xl font-semibold text-xs transition flex items-center gap-1"
                    title="Edit Name, Role, Department, or Password"
                  >
                    <Edit3 size={14} />
                    <span>Manage</span>
                  </button>

                  {faculty.id !== user?.id && (
                    <button
                      onClick={() => handleDeleteEmployee(faculty)}
                      disabled={deletingId === faculty.id}
                      className="shrink-0 px-3 bg-red-50 hover:bg-red-100 text-red-600 py-2.5 rounded-xl font-semibold text-xs transition flex items-center gap-1 disabled:opacity-50"
                      title="Delete Member (Reassigns/unassigns open tasks and preserves completed history)"
                    >
                      <Trash2 size={14} />
                      <span>{deletingId === faculty.id ? "..." : "Delete"}</span>
                    </button>
                  )}
                </>
              )}
            </div>
          </div>
        ))}
      </div>

      {/* VIEW PROFILE MODAL */}
      {selectedFaculty && (
        <div className="fixed inset-0 bg-black/40 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white w-full max-w-md rounded-3xl p-8 shadow-2xl border border-gray-100">
            <div className="flex justify-between items-center pb-4 border-b">
              <h2 className="text-xl font-bold text-gray-800">Member Profile</h2>
              <button
                onClick={() => setSelectedFaculty(null)}
                className="text-gray-400 hover:text-gray-600 text-xl font-bold w-8 h-8 rounded-full flex items-center justify-center hover:bg-gray-100"
              >
                ✕
              </button>
            </div>
            
            <div className="mt-6 space-y-3 text-sm text-gray-700">
              <p><b>Name:</b> {selectedFaculty.name}</p>
              <p><b>Email:</b> {selectedFaculty.email}</p>
              <p><b>Role:</b> <span className="font-semibold text-indigo-600">{selectedFaculty.role}</span></p>
              <p><b>Designation:</b> {selectedFaculty.designation || "N/A"}</p>
              <p><b>Area of Interest:</b> {selectedFaculty.area_of_interest || "Not Available"}</p>
              <p><b>Joining Date:</b> {selectedFaculty.joining_date || "Not Available"}</p>
              <p><b>Association:</b> {selectedFaculty.association || "Regular"}</p>
            </div>

            <button
              onClick={() => setSelectedFaculty(null)}
              className="mt-6 w-full bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-3 rounded-xl transition"
            >
              Close
            </button>
          </div>
        </div>
      )}

      {/* ADD MEMBER / HOD MODAL */}
      {showAddModal && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white w-full max-w-lg rounded-3xl p-8 shadow-2xl border border-gray-100">
            <div className="flex justify-between items-center pb-4 border-b">
              <div>
                <h2 className="text-xl font-bold text-gray-800 flex items-center gap-2">
                  <UserPlus className="text-indigo-600" size={24} />
                  Add Member / Assign HOD
                </h2>
                <p className="text-xs text-gray-500 mt-0.5">Admin control to create accounts and assign roles & passwords</p>
              </div>
              <button
                onClick={() => setShowAddModal(false)}
                className="text-gray-400 hover:text-gray-600 text-xl font-bold w-8 h-8 rounded-full flex items-center justify-center hover:bg-gray-100"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleCreateEmployee} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. Dr. Rajesh Sharma"
                  value={addForm.name}
                  onChange={(e) => setAddForm({ ...addForm, name: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Email Address</label>
                <input
                  type="email"
                  required
                  placeholder="e.g. hod.cse@sbjit.edu.in"
                  value={addForm.email}
                  onChange={(e) => setAddForm({ ...addForm, email: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Role</label>
                  <select
                    value={addForm.role}
                    onChange={(e) => setAddForm({ ...addForm, role: e.target.value })}
                    className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none bg-white font-semibold text-indigo-700"
                  >
                    {isSuperAdmin && <option value="HOD">HOD (Department Head)</option>}
                    <option value="FACULTY">Faculty Member</option>
                    <option value="STUDENT">Student</option>
                    <option value="STUDENT_REP">Student Representative</option>
                    {isSuperAdmin && <option value="ADMIN">Administrator</option>}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Department</label>
                  <select
                    disabled={!isSuperAdmin}
                    value={addForm.department_id}
                    onChange={(e) => setAddForm({ ...addForm, department_id: e.target.value })}
                    className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none bg-white disabled:bg-gray-100 disabled:text-gray-500"
                  >
                    <option value="">{department ? `${department.name} (Current)` : "Select Department"}</option>
                    {departmentsList.map(d => (
                      <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Account Password</label>
                <input
                  type="text"
                  placeholder="Leave empty for default (Sbjit@123)"
                  value={addForm.password}
                  onChange={(e) => setAddForm({ ...addForm, password: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none font-mono"
                />
                <p className="text-[11px] text-gray-500 mt-1">Admin sets the password. If the user forgets, Admin can reset it anytime.</p>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Designation</label>
                <input
                  type="text"
                  placeholder="e.g. Professor & Head of Department"
                  value={addForm.designation}
                  onChange={(e) => setAddForm({ ...addForm, designation: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none"
                />
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  className="flex-1 bg-gray-100 hover:bg-gray-200 text-gray-700 font-bold py-3 rounded-xl text-sm transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={addingLoading}
                  className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-3 rounded-xl text-sm transition shadow-lg shadow-indigo-600/20 disabled:opacity-50"
                >
                  {addingLoading ? "Creating..." : "Create & Assign"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* EDIT ROLE / DEPARTMENT / PASSWORD MODAL */}
      {showEditModal && editingEmployee && (
        <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-center justify-center z-50 p-4">
          <div className="bg-white w-full max-w-lg rounded-3xl p-8 shadow-2xl border border-gray-100">
            <div className="flex justify-between items-center pb-4 border-b">
              <div>
                <h2 className="text-xl font-bold text-gray-800 flex items-center gap-2">
                  <Shield className="text-indigo-600" size={24} />
                  Manage User Account
                </h2>
                <p className="text-xs text-gray-500 mt-0.5">Admin control over {editingEmployee.name} ({editingEmployee.email})</p>
              </div>
              <button
                onClick={() => setShowEditModal(false)}
                className="text-gray-400 hover:text-gray-600 text-xl font-bold w-8 h-8 rounded-full flex items-center justify-center hover:bg-gray-100"
              >
                ✕
              </button>
            </div>

            <form onSubmit={handleUpdateEmployee} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Full Name</label>
                <input
                  type="text"
                  required
                  value={editForm.name}
                  onChange={(e) => setEditForm({ ...editForm, name: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none"
                />
              </div>

              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Role Position</label>
                  <select
                    value={editForm.role}
                    onChange={(e) => setEditForm({ ...editForm, role: e.target.value })}
                    className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none bg-white font-semibold text-indigo-700"
                  >
                    {isSuperAdmin && <option value="HOD">HOD (Department Head)</option>}
                    <option value="FACULTY">Faculty Member</option>
                    <option value="STUDENT">Student</option>
                    <option value="STUDENT_REP">Student Representative</option>
                    {isSuperAdmin && <option value="ADMIN">Administrator</option>}
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Assign Department</label>
                  <select
                    disabled={!isSuperAdmin}
                    value={editForm.department_id}
                    onChange={(e) => setEditForm({ ...editForm, department_id: e.target.value })}
                    className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none bg-white disabled:bg-gray-100 disabled:text-gray-500"
                  >
                    <option value="">No Department Assigned</option>
                    {departmentsList.map(d => (
                      <option key={d.id} value={d.id}>{d.name} ({d.code})</option>
                    ))}
                  </select>
                </div>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1 flex items-center gap-1.5">
                  <KeyRound size={14} className="text-amber-600" />
                  <span>Admin Reset Password</span>
                </label>
                <input
                  type="text"
                  placeholder="Enter new password (leave blank to keep current)"
                  value={editForm.new_password}
                  onChange={(e) => setEditForm({ ...editForm, new_password: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none font-mono"
                />
                <p className="text-[11px] text-gray-500 mt-1">
                  Typing a new password here directly overrides the password in Firebase Auth and Firestore.
                </p>
              </div>

              <div>
                <label className="block text-xs font-bold text-gray-700 uppercase mb-1">Designation</label>
                <input
                  type="text"
                  value={editForm.designation}
                  onChange={(e) => setEditForm({ ...editForm, designation: e.target.value })}
                  className="w-full p-3 border rounded-xl text-sm focus:ring-2 focus:ring-indigo-400 outline-none"
                />
              </div>

              <div className="pt-4 flex gap-3">
                <button
                  type="button"
                  onClick={() => setShowEditModal(false)}
                  className="flex-1 bg-gray-100 hover:bg-gray-200 text-gray-700 font-bold py-3 rounded-xl text-sm transition"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={editingLoading}
                  className="flex-1 bg-indigo-600 hover:bg-indigo-700 text-white font-bold py-3 rounded-xl text-sm transition shadow-lg shadow-indigo-600/20 disabled:opacity-50"
                >
                  {editingLoading ? "Saving..." : "Save Changes"}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}

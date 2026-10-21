import { useState, useEffect } from "react";
import { reportsApi, tasksApi, approvalsApi } from "../api";
import { 
  ReportResponse
} from "../types";
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip
} from "recharts";
import { 
  FileText, 
  RefreshCw, 
  ShieldCheck, 
  Download, 
  Clock, 
  CheckCircle2, 
  History,
  Layers
} from "lucide-react";

export default function Reports() {
  const [activeTab, setActiveTab] = useState<'LEDGER' | 'AUDIT_TRAIL' | 'METRICS'>('LEDGER');
  
  const [ledger, setLedger] = useState<ReportResponse[]>([]);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  
  const [refreshing, setRefreshing] = useState(false);
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [searchQuery, setSearchQuery] = useState<string>("");

  const fetchData = async () => {
    try {
      setRefreshing(true);
      const [, , , ledgerData, auditData] = await Promise.all([
        reportsApi.getSummary().catch(() => null),
        tasksApi.getAll().catch(() => []),
        approvalsApi.getAll().catch(() => []),
        reportsApi.getLedger().catch(() => []),
        reportsApi.getAuditTrail({ limit: 100 }).catch(() => [])
      ]);

      if (ledgerData) setLedger(ledgerData);
      if (auditData) setAuditLogs(auditData);
    } catch (err: any) {
      console.error("Failed to load reports data:", err);
    } finally {
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Filtered Ledger Entries
  const filteredLedger = ledger.filter(report => {
    if (statusFilter !== "ALL" && (report.status || "").toUpperCase() !== statusFilter) return false;
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchTitle = (report.title || "").toLowerCase().includes(q);
      const matchFaculty = (report.faculty_name || "").toLowerCase().includes(q);
      const matchDesc = (report.description || "").toLowerCase().includes(q);
      return matchTitle || matchFaculty || matchDesc;
    }
    return true;
  });

  // Filtered Audit Logs
  const filteredAudit = auditLogs.filter(log => {
    if (searchQuery.trim()) {
      const q = searchQuery.toLowerCase();
      const matchItem = (log.item_id || "").toLowerCase().includes(q);
      const matchActor = (log.actor_name || "").toLowerCase().includes(q);
      const matchAction = (log.action || "").toLowerCase().includes(q);
      return matchItem || matchActor || matchAction;
    }
    return true;
  });

  // KPI Metrics
  const totalReports = ledger.length;
  const approvedReports = ledger.filter(r => (r.status || "").toUpperCase() === "APPROVED" || (r.status || "").toUpperCase() === "PARTIALLY_APPROVED").length;
  const pendingReports = ledger.filter(r => (r.status || "").toUpperCase() === "SUBMITTED" || (r.status || "").toUpperCase() === "PENDING").length;
  const rejectedReports = ledger.filter(r => (r.status || "").toUpperCase() === "REJECTED" || (r.status || "").toUpperCase() === "REVISION_REQUIRED").length;

  const chartData = [
    { name: "Approved", value: approvedReports, color: "#10B981" },
    { name: "Pending", value: pendingReports, color: "#F59E0B" },
    { name: "Rejected / Revision", value: rejectedReports, color: "#EF4444" }
  ];

  const handleExportCSV = () => {
    if (filteredLedger.length === 0) return alert("No ledger entries to export.");
    const headers = ["ID", "Title", "Faculty / Student", "Department", "Claimed Progress", "Verified Progress", "Status", "Reviewed By", "Submission Date"];
    const rows = filteredLedger.map(r => [
      r.id,
      `"${r.title.replace(/"/g, '""')}"`,
      `"${r.faculty_name}"`,
      r.department_id || "",
      r.reported_progress || "",
      r.accepted_progress || "",
      r.status,
      r.reviewed_by || "Unassigned",
      new Date(r.created_at).toLocaleDateString()
    ]);
    const csvContent = "data:text/csv;charset=utf-8," + [headers.join(","), ...rows.map(e => e.join(","))].join("\n");
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement("a");
    link.setAttribute("href", encodedUri);
    link.setAttribute("download", `HieraSync_Academic_Ledger_${new Date().toISOString().slice(0, 10)}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 p-6 sm:p-8 space-y-6 font-sans">
      {/* 1. HEADER & TOP TOOLBAR */}
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-6 border-b border-slate-200">
        <div>
          <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 text-xs font-bold uppercase tracking-wider mb-2">
            <ShieldCheck className="w-3.5 h-3.5" /> Immutable Academic Governance
          </div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900 tracking-tight">
            Verified Academic Work Ledger & Audit Trail
          </h1>
          <p className="text-sm text-slate-500 mt-1">
            Institutional ledger of submitted work evidence and verified progress. Reported progress remains separated from verified progress.
          </p>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={fetchData}
            disabled={refreshing}
            className="px-3.5 py-2 bg-white border border-slate-300 hover:border-slate-400 text-slate-700 text-xs font-semibold rounded-lg shadow-xs flex items-center gap-1.5 transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin" : ""}`} />
            <span>Refresh</span>
          </button>
          <button
            onClick={handleExportCSV}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold rounded-lg shadow-sm flex items-center gap-2 transition"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Export CSV</span>
          </button>
        </div>
      </div>

      {/* 2. KPI SUMMARY METRICS */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
          <div>
            <span className="text-xs font-bold text-slate-500 uppercase tracking-wider">Total Ledger Reports</span>
            <div className="text-2xl font-black text-slate-900 mt-1">{totalReports}</div>
            <span className="text-[11px] text-slate-400">Institutional Submissions</span>
          </div>
          <div className="w-11 h-11 rounded-xl bg-indigo-50 flex items-center justify-center text-indigo-600">
            <FileText className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
          <div>
            <span className="text-xs font-bold text-emerald-700 uppercase tracking-wider">Verified & Approved</span>
            <div className="text-2xl font-black text-emerald-600 mt-1">{approvedReports}</div>
            <span className="text-[11px] text-slate-400">Official Progress Set</span>
          </div>
          <div className="w-11 h-11 rounded-xl bg-emerald-50 flex items-center justify-center text-emerald-600">
            <CheckCircle2 className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
          <div>
            <span className="text-xs font-bold text-amber-700 uppercase tracking-wider">Awaiting HOD Review</span>
            <div className="text-2xl font-black text-amber-600 mt-1">{pendingReports}</div>
            <span className="text-[11px] text-slate-400">Action Required</span>
          </div>
          <div className="w-11 h-11 rounded-xl bg-amber-50 flex items-center justify-center text-amber-600">
            <Clock className="w-5 h-5" />
          </div>
        </div>

        <div className="bg-white p-5 rounded-xl border border-slate-200 shadow-xs flex items-center justify-between">
          <div>
            <span className="text-xs font-bold text-rose-700 uppercase tracking-wider">Audit Trail Records</span>
            <div className="text-2xl font-black text-slate-900 mt-1">{auditLogs.length}</div>
            <span className="text-[11px] text-slate-400">Immutable State Changes</span>
          </div>
          <div className="w-11 h-11 rounded-xl bg-purple-50 flex items-center justify-center text-purple-600">
            <History className="w-5 h-5" />
          </div>
        </div>
      </div>

      {/* 3. TAB SELECTOR */}
      <div className="flex border-b border-slate-200 gap-6 text-sm font-semibold">
        <button
          onClick={() => setActiveTab('LEDGER')}
          className={`pb-3 border-b-2 flex items-center gap-2 transition ${
            activeTab === 'LEDGER'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <FileText className="w-4 h-4" />
          <span>Academic Work Ledger ({filteredLedger.length})</span>
        </button>
        <button
          onClick={() => setActiveTab('AUDIT_TRAIL')}
          className={`pb-3 border-b-2 flex items-center gap-2 transition ${
            activeTab === 'AUDIT_TRAIL'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <History className="w-4 h-4" />
          <span>Workflow Change Audit Trail ({filteredAudit.length})</span>
        </button>
        <button
          onClick={() => setActiveTab('METRICS')}
          className={`pb-3 border-b-2 flex items-center gap-2 transition ${
            activeTab === 'METRICS'
              ? 'border-indigo-600 text-indigo-600'
              : 'border-transparent text-slate-500 hover:text-slate-800'
          }`}
        >
          <Layers className="w-4 h-4" />
          <span>Verification Distribution & Analytics</span>
        </button>
      </div>

      {/* 4. TAB A: ACADEMIC WORK LEDGER TABLE */}
      {activeTab === 'LEDGER' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden space-y-4 p-5">
          {/* Filter Bar */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-3">
            <div className="w-full sm:w-72">
              <input
                type="text"
                placeholder="Search ledger by title, author..."
                value={searchQuery}
                onChange={e => setSearchQuery(e.target.value)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs focus:ring-2 focus:ring-indigo-500 outline-none"
              />
            </div>
            <div className="flex items-center gap-2 w-full sm:w-auto">
              <span className="text-xs font-semibold text-slate-500">Status:</span>
              <select
                value={statusFilter}
                onChange={e => setStatusFilter(e.target.value)}
                className="border border-slate-300 rounded-lg px-3 py-1.5 text-xs bg-white text-slate-700 font-medium outline-none"
              >
                <option value="ALL">All Statuses</option>
                <option value="SUBMITTED">Pending Review</option>
                <option value="APPROVED">Approved</option>
                <option value="PARTIALLY_APPROVED">Partially Approved</option>
                <option value="REVISION_REQUIRED">Revision Required</option>
                <option value="REJECTED">Rejected</option>
              </select>
            </div>
          </div>

          {/* Table */}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 text-slate-600 font-bold uppercase tracking-wider border-y border-slate-200">
                  <th className="py-3 px-4">Report Details</th>
                  <th className="py-3 px-4">Submitted By</th>
                  <th className="py-3 px-4">Claimed Progress</th>
                  <th className="py-3 px-4">Verified Progress</th>
                  <th className="py-3 px-4">Review Decision</th>
                  <th className="py-3 px-4">Date</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredLedger.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="py-8 text-center text-slate-400 italic">
                      No matching records found in academic ledger.
                    </td>
                  </tr>
                ) : (
                  filteredLedger.map(entry => (
                    <tr key={entry.id} className="hover:bg-slate-50/70 transition">
                      <td className="py-3.5 px-4 font-semibold text-slate-800">
                        <div className="font-bold text-slate-900 text-sm">{entry.title}</div>
                        <div className="text-slate-500 text-[11px] line-clamp-1 mt-0.5">{entry.description}</div>
                        {entry.review_notes && (
                          <div className="text-[11px] text-amber-800 mt-1 bg-amber-50 px-2 py-0.5 rounded border border-amber-200 inline-block">
                            Reviewer: {entry.review_notes}
                          </div>
                        )}
                      </td>
                      <td className="py-3.5 px-4 text-slate-700 font-medium">
                        {entry.faculty_name}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className="font-bold text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded border border-indigo-100">
                          {entry.reported_progress || "N/A"}
                        </span>
                      </td>
                      <td className="py-3.5 px-4">
                        {entry.accepted_progress ? (
                          <span className="font-bold text-emerald-800 bg-emerald-50 px-2.5 py-1 rounded border border-emerald-200 flex items-center gap-1 w-fit">
                            <ShieldCheck className="w-3.5 h-3.5" /> {entry.accepted_progress}
                          </span>
                        ) : (
                          <span className="text-slate-400 italic">Pending review</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4">
                        <span className={`px-2.5 py-1 rounded-md text-[10px] font-bold uppercase tracking-wider border ${
                          entry.status === 'APPROVED' ? 'bg-emerald-50 text-emerald-700 border-emerald-200' :
                          entry.status === 'PARTIALLY_APPROVED' ? 'bg-blue-50 text-blue-700 border-blue-200' :
                          entry.status === 'REJECTED' || entry.status === 'REVISION_REQUIRED' ? 'bg-rose-50 text-rose-700 border-rose-200' :
                          'bg-amber-50 text-amber-700 border-amber-200'
                        }`}>
                          {entry.status === 'SUBMITTED' ? 'PENDING REVIEW' : entry.status.replace('_', ' ')}
                        </span>
                      </td>
                      <td className="py-3.5 px-4 text-slate-500 font-medium whitespace-nowrap">
                        {new Date(entry.created_at).toLocaleDateString()}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 5. TAB B: AUDIT TRAIL LOGS */}
      {activeTab === 'AUDIT_TRAIL' && (
        <div className="bg-white rounded-xl border border-slate-200 shadow-xs p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-100 pb-3">
            <div>
              <h3 className="text-sm font-bold text-slate-800 flex items-center gap-2">
                <History className="w-4 h-4 text-purple-600" /> Immutable Academic Audit Trail
              </h3>
              <p className="text-xs text-slate-500 mt-0.5">
                Every workflow change, report verification, deadline shift, and approval decision is recorded with actor ID, previous/new values, and timestamps.
              </p>
            </div>
            <span className="text-xs font-semibold px-2.5 py-1 bg-purple-50 text-purple-700 rounded-md border border-purple-200">
              {filteredAudit.length} Logged Events
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead>
                <tr className="bg-slate-50 text-slate-600 font-bold uppercase tracking-wider border-y border-slate-200">
                  <th className="py-3 px-4">Event Type</th>
                  <th className="py-3 px-4">Actor</th>
                  <th className="py-3 px-4">Action</th>
                  <th className="py-3 px-4">Previous Value</th>
                  <th className="py-3 px-4">New Value</th>
                  <th className="py-3 px-4">Reason / Notes</th>
                  <th className="py-3 px-4">Timestamp</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {filteredAudit.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-slate-400 italic">
                      No audit events recorded yet.
                    </td>
                  </tr>
                ) : (
                  filteredAudit.map((log, idx) => (
                    <tr key={idx} className="hover:bg-slate-50/70 transition">
                      <td className="py-3 px-4">
                        <span className="font-bold text-[10px] uppercase tracking-wider px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200">
                          {log.item_type || "WORKFLOW"}
                        </span>
                      </td>
                      <td className="py-3 px-4 text-slate-800 font-semibold">
                        {log.actor_name}
                        <span className="text-[10px] text-slate-400 font-normal block">({log.role_scope || log.actor_role})</span>
                      </td>
                      <td className="py-3 px-4 font-bold text-slate-900">
                        {log.action}
                      </td>
                      <td className="py-3 px-4 text-slate-500 font-mono text-[11px]">
                        {log.previous_start || log.previous_deadline || "—"}
                      </td>
                      <td className="py-3 px-4 text-indigo-700 font-mono font-bold text-[11px]">
                        {log.new_start || log.new_deadline || "—"}
                      </td>
                      <td className="py-3 px-4 text-slate-600 max-w-xs truncate" title={log.reason}>
                        {log.reason || "Automatic workflow update"}
                      </td>
                      <td className="py-3 px-4 text-slate-400 text-[11px] whitespace-nowrap">
                        {log.timestamp ? new Date(log.timestamp).toLocaleString() : "Recently"}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* 6. TAB C: DISTRIBUTION METRICS & ANALYTICS */}
      {activeTab === 'METRICS' && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Verification Decision Breakdown</h3>
            <div className="h-64 flex items-center justify-center">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={chartData}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={85}
                    paddingAngle={4}
                    dataKey="value"
                  >
                    {chartData.map((entry, index) => (
                      <Cell key={`cell-${index}`} fill={entry.color} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="flex justify-center gap-6 text-xs font-semibold text-slate-600">
              <span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-full bg-emerald-500" /> Approved ({approvedReports})</span>
              <span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-full bg-amber-500" /> Pending ({pendingReports})</span>
              <span className="flex items-center gap-1.5"><i className="w-3 h-3 rounded-full bg-rose-500" /> Revision / Rejected ({rejectedReports})</span>
            </div>
          </div>

          <div className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-4">
            <h3 className="text-sm font-bold text-slate-900">Audit Compliance & System Integrity</h3>
            <div className="space-y-3 text-xs text-slate-700">
              <div className="p-3.5 rounded-lg bg-emerald-50 border border-emerald-200 flex items-start gap-2.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="text-emerald-950 block">Two-Tier Progress Enforcement</strong>
                  <span>Reported progress claimed by faculty or student reps strictly cannot modify official verified progress without an explicit HOD approval decision.</span>
                </div>
              </div>
              <div className="p-3.5 rounded-lg bg-indigo-50 border border-indigo-200 flex items-start gap-2.5">
                <ShieldCheck className="w-4 h-4 text-indigo-600 shrink-0 mt-0.5" />
                <div>
                  <strong className="text-indigo-950 block">Immutable State Auditing</strong>
                  <span>All report decisions, date rescheduling, and deadline shifts are immutably registered in Firestore `calendar_history` and `activity_logs`.</span>
                </div>
              </div>
              <div className="p-3.5 rounded-lg bg-amber-50 border border-amber-200 flex items-start gap-2.5">
                <Clock className="w-4 h-4 text-amber-700 shrink-0 mt-0.5" />
                <div>
                  <strong className="text-amber-950 block">Audit Log Scoping</strong>
                  <span>Faculty and classroom student representatives see only their own history. HODs see department-wide activity, and Administrators see institution-wide audit events.</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

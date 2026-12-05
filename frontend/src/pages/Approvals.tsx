import { useState, useEffect } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { approvalsApi, aiApi } from "../api";
import { ApprovalResponse } from "../types";
import { useAuth } from "../contexts/AuthContext";
import {
  CheckCircle2,
  XCircle,
  Clock,
  User,
  Calendar,
  Sparkles,
  Building2,
  FileCheck,
  ShieldAlert,
  Scale
} from "lucide-react";

export default function Approvals() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [approvals, setApprovals] = useState<ApprovalResponse[]>([]);
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<"ALL" | "PENDING" | "APPROVED" | "REJECTED">("ALL");
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [rejectionReason, setRejectionReason] = useState("");
  const [rejectModalId, setRejectModalId] = useState<string | null>(null);
  
  // Admin Override Modal State
  const [overrideModalItem, setOverrideModalItem] = useState<{ id: string; decision: 'APPROVE' | 'REJECT'; title: string } | null>(null);
  const [overrideReason, setOverrideReason] = useState("");

  const [aiInsight, setAiInsight] = useState<string>(
    "HiéraSync AI monitors faculty workflow and approval queues to avoid administrative delays."
  );

  const normalizedRole = (user?.role || "").toUpperCase();
  const isHodOrAdmin = normalizedRole === "HOD" || normalizedRole === "ADMIN";
  const isAdmin = normalizedRole === "ADMIN";
  const isHod = normalizedRole === "HOD";

  useEffect(() => {
    fetchApprovals();
    fetchAIInsight();
  }, []);

  useEffect(() => {
    if (loading) return;
    const approvalId = searchParams.get("approvalId");
    const taskId = searchParams.get("taskId");
    const eventId = searchParams.get("eventId");
    const q = searchParams.get("q");
    if (!approvalId && !taskId && !eventId && !q) return;

    const match = approvals.find((item) => {
      if (approvalId && item.id === approvalId) return true;
      if (taskId && item.task_id === taskId) return true;
      if (eventId && item.event_id === eventId) return true;
      if (q) {
        const ql = q.toLowerCase();
        return (
          (item.title || "").toLowerCase().includes(ql) ||
          (item.comments || "").toLowerCase().includes(ql) ||
          (item.requested || "").toLowerCase().includes(ql)
        );
      }
      return false;
    });

    if (match) {
      setFilter("ALL");
      setHighlightedId(match.id);
      setTimeout(() => {
        const el = document.getElementById(`approval-card-${match.id}`);
        el?.scrollIntoView({ behavior: "smooth", block: "center" });
      }, 100);
    }
    setSearchParams({}, { replace: true });
  }, [loading, approvals, searchParams, setSearchParams]);

  const fetchApprovals = async () => {
    try {
      setLoading(true);
      const data = await approvalsApi.getAll();
      setApprovals(data || []);
    } catch (err: any) {
      console.error("Failed to load approvals", err);
    } finally {
      setLoading(false);
    }
  };

  const fetchAIInsight = async () => {
    try {
      const summary = await aiApi.getDashboardSummary();
      if (summary?.risk_summary) {
        setAiInsight(summary.risk_summary);
      }
    } catch {
      // Gracefully retain default insight
    }
  };

  const handleApprove = async (id: string) => {
    try {
      setProcessingId(id);
      const updated = await approvalsApi.approve(id);
      setApprovals((prev) =>
        prev.map((a) => (a.id === id ? { ...a, status: updated.status || "Approved", reviewed_at: updated.reviewed_at } : a))
      );
    } catch (err: any) {
      alert("Failed to approve request: " + (err.message || "Unknown error"));
    } finally {
      setProcessingId(null);
    }
  };

  const handleRejectConfirm = async () => {
    if (!rejectModalId) return;
    try {
      setProcessingId(rejectModalId);
      const updated = await approvalsApi.reject(rejectModalId, { comments: rejectionReason });
      setApprovals((prev) =>
        prev.map((a) =>
          a.id === rejectModalId
            ? { ...a, status: updated.status || "Rejected", comments: rejectionReason, reviewed_at: updated.reviewed_at }
            : a
        )
      );
      setRejectModalId(null);
      setRejectionReason("");
    } catch (err: any) {
      alert("Failed to reject request: " + (err.message || "Unknown error"));
    } finally {
      setProcessingId(null);
    }
  };

  const handleAdminOverrideConfirm = async () => {
    if (!overrideModalItem || !overrideReason.trim()) {
      alert("A non-empty justification reason is required for an Administrator Override.");
      return;
    }
    try {
      setProcessingId(overrideModalItem.id);
      const updated = await approvalsApi.override(overrideModalItem.id, {
        decision: overrideModalItem.decision,
        reason: overrideReason.trim()
      });
      setApprovals((prev) =>
        prev.map((a) => (a.id === overrideModalItem.id ? { ...a, status: updated.status || (overrideModalItem.decision === 'APPROVE' ? "Approved" : "Rejected"), reviewed_at: updated.reviewed_at } : a))
      );
      setOverrideModalItem(null);
      setOverrideReason("");
    } catch (err: any) {
      alert("Admin override failed: " + (err.message || "Unknown error"));
    } finally {
      setProcessingId(null);
    }
  };

  const filteredApprovals = approvals.filter((item) => {
    const s = (item.status || "Pending").toUpperCase();
    if (filter === "PENDING") return s === "PENDING";
    if (filter === "APPROVED") return s === "APPROVED";
    if (filter === "REJECTED") return s === "REJECTED";
    return true;
  });

  const pendingCount = approvals.filter((a) => (a.status || "Pending").toUpperCase() === "PENDING").length;
  const approvedCount = approvals.filter((a) => (a.status || "").toUpperCase() === "APPROVED").length;
  const rejectedCount = approvals.filter((a) => (a.status || "").toUpperCase() === "REJECTED").length;

  return (
    <div className="p-8 bg-slate-50 min-h-screen font-sans">
      {/* HEADER */}
      <div className="flex flex-col md:flex-row md:items-center justify-between pb-6 mb-8 border-b border-slate-200">
        <div>
          <div className="text-xs font-bold uppercase tracking-wider text-indigo-600 mb-1 flex items-center gap-1.5">
            <Building2 className="w-4 h-4" /> SBJIT NAGPUR • DEPARTMENT APPROVAL PIPELINE
          </div>
          <h1 className="text-3xl font-extrabold text-slate-800">
            {isAdmin ? "Institutional Governance & Approval Pipeline" : isHodOrAdmin ? "Department Approvals & Sign-Offs" : "My Submitted Approvals"}
          </h1>
          <p className="text-xs text-slate-500 mt-1">
            {isAdmin
              ? "Institution-wide monitoring: Routine approvals belong to designated HODs. Administrator intervention available via audited override."
              : isHodOrAdmin
              ? "Review routine department event requests, resource allocations, and student submissions."
              : "Track the real-time review status and feedback of your academic submissions."}
          </p>
        </div>
        {isAdmin && (
          <div className="mt-4 md:mt-0 flex items-center gap-2 bg-indigo-50 border border-indigo-200 px-3.5 py-2 rounded-xl text-xs font-bold text-indigo-800">
            <Scale className="w-4 h-4 text-indigo-600" />
            <span>Administrator Governance Oversight Active</span>
          </div>
        )}
      </div>

      {/* FILTER TABS */}
      <div className="flex gap-2 mb-6">
        <button
          onClick={() => setFilter("ALL")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "ALL" ? "bg-indigo-600 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
          }`}
        >
          All Requests ({approvals.length})
        </button>
        <button
          onClick={() => setFilter("PENDING")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "PENDING" ? "bg-amber-600 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
          }`}
        >
          Pending ({pendingCount})
        </button>
        <button
          onClick={() => setFilter("APPROVED")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "APPROVED" ? "bg-emerald-600 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
          }`}
        >
          Approved ({approvedCount})
        </button>
        <button
          onClick={() => setFilter("REJECTED")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "REJECTED" ? "bg-red-600 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
          }`}
        >
          Rejected ({rejectedCount})
        </button>
      </div>

      {/* APPROVALS GRID */}
      {loading ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center text-slate-400">
          <Clock className="w-8 h-8 animate-spin mx-auto mb-2 text-indigo-500" />
          <p>Loading pending approvals...</p>
        </div>
      ) : filteredApprovals.length === 0 ? (
        <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center">
          <FileCheck className="w-12 h-12 text-slate-300 mx-auto mb-3" />
          <h3 className="text-lg font-bold text-slate-700">No approval requests found</h3>
          <p className="text-sm text-slate-400 mt-1">
            {filter === "PENDING"
              ? "All caught up! No requests currently require sign-off."
              : "No requests match the selected criteria."}
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6 mb-8">
          {filteredApprovals.map((item) => {
            const isPending = (item.status || "Pending").toUpperCase() === "PENDING";
            const isApproved = (item.status || "").toUpperCase() === "APPROVED";
            const isRejected = (item.status || "").toUpperCase() === "REJECTED";

            return (
              <div
                key={item.id}
                id={`approval-card-${item.id}`}
                className={`bg-white rounded-2xl border shadow-sm p-6 hover:shadow-md transition-all flex flex-col justify-between ${
                  highlightedId === item.id
                    ? "border-indigo-500 ring-2 ring-indigo-500/40 shadow-md"
                    : "border-slate-200"
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2 mb-3">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span
                        className={`text-xs font-bold px-2.5 py-1 rounded-full uppercase tracking-wider ${
                          item.priority === "High"
                            ? "bg-red-50 text-red-600 border border-red-200"
                            : item.priority === "Medium"
                            ? "bg-orange-50 text-orange-600 border border-orange-200"
                            : "bg-blue-50 text-blue-600 border border-blue-200"
                        }`}
                      >
                        {item.priority || "Medium"} Priority
                      </span>
                      {item.item_type && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-700 border border-indigo-200 uppercase tracking-wider">
                          {item.item_type === "EVENT"
                            ? "Calendar Event"
                            : item.item_type === "TASK"
                            ? "New Task"
                            : item.item_type === "TASK_COMPLETION"
                            ? "Task Completion"
                            : item.item_type === "REPORT"
                            ? "Work Report"
                            : item.item_type === "JOIN_REQUEST"
                            ? "Department Join"
                            : item.item_type}
                        </span>
                      )}
                    </div>

                    <span
                      className={`text-xs font-bold px-3 py-1 rounded-full flex items-center gap-1.5 ${
                        isPending
                          ? "bg-amber-100 text-amber-800"
                          : isApproved
                          ? "bg-emerald-100 text-emerald-800"
                          : "bg-red-100 text-red-800"
                      }`}
                    >
                      {isPending && <Clock className="w-3.5 h-3.5" />}
                      {isApproved && <CheckCircle2 className="w-3.5 h-3.5" />}
                      {isRejected && <XCircle className="w-3.5 h-3.5" />}
                      {item.status || "Pending"}
                    </span>
                  </div>

                  <h3 className="text-lg font-bold text-slate-800 mb-4 line-clamp-2">
                    {item.title}
                  </h3>

                  <div className="space-y-2.5 text-xs text-slate-600 bg-slate-50 p-3.5 rounded-xl border border-slate-100 mb-4">
                    <div className="flex items-start gap-2">
                      <User className="w-3.5 h-3.5 text-indigo-500 mt-0.5 shrink-0" />
                      <div>
                        <span className="text-slate-400 font-medium">Submitted by:</span>{" "}
                        <strong className="text-slate-700">{item.requested}</strong>
                      </div>
                    </div>
                    <div className="flex items-start gap-2">
                      <Calendar className="w-3.5 h-3.5 text-indigo-500 mt-0.5 shrink-0" />
                      <div>
                        <span className="text-slate-400 font-medium">Responsible Approver (HOD):</span>{" "}
                        <strong className="text-slate-700">{item.assigned}</strong>
                      </div>
                    </div>
                    {item.comments && (
                      <div className="pt-2 border-t border-slate-200/60 text-slate-500 italic">
                        "{item.comments}"
                      </div>
                    )}
                    {item.target_route && item.target_route !== "/approvals" && (
                      <div className="pt-2 border-t border-slate-200/60">
                        <button
                          type="button"
                          onClick={() => navigate(item.target_route!)}
                          className="text-[11px] font-bold text-indigo-600 hover:text-indigo-800 hover:underline"
                        >
                          Open in {item.target_route.replace("/", "").replace("-", " ")} →
                        </button>
                      </div>
                    )}
                  </div>
                </div>

                {/* DECISION / OVERRIDE CONTROLS */}
                {isPending && (
                  <div className="pt-3 border-t border-slate-100">
                    {isAdmin ? (
                      /* ADMINISTRATOR CONTROLS: Clear Distinction Between Normal Review and Governed Override */
                      <div className="space-y-2">
                        <div className="flex items-center justify-between text-[11px] text-slate-500">
                          <span className="flex items-center gap-1 font-semibold text-indigo-700">
                            <ShieldAlert className="w-3.5 h-3.5" /> Institutional Escalation / Override:
                          </span>
                        </div>
                        <div className="grid grid-cols-2 gap-2">
                          <button
                            disabled={processingId === item.id}
                            onClick={() => {
                              setOverrideModalItem({ id: item.id, decision: 'APPROVE', title: item.title });
                              setOverrideReason("");
                            }}
                            className="bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold py-2 px-2.5 rounded-xl transition shadow-xs disabled:opacity-50 flex items-center justify-center gap-1"
                          >
                            <Scale className="w-3.5 h-3.5" /> Override: Approve
                          </button>
                          <button
                            disabled={processingId === item.id}
                            onClick={() => {
                              setOverrideModalItem({ id: item.id, decision: 'REJECT', title: item.title });
                              setOverrideReason("");
                            }}
                            className="bg-rose-700 hover:bg-rose-800 text-white text-xs font-bold py-2 px-2.5 rounded-xl transition shadow-xs disabled:opacity-50 flex items-center justify-center gap-1"
                          >
                            <XCircle className="w-3.5 h-3.5" /> Override: Reject
                          </button>
                        </div>
                      </div>
                    ) : isHod ? (
                      /* ROUTINE HOD ACTION BUTTONS */
                      <div className="flex gap-2">
                        <button
                          disabled={processingId === item.id}
                          onClick={() => handleApprove(item.id)}
                          className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold py-2.5 px-3 rounded-xl transition-colors shadow-sm disabled:opacity-50 flex items-center justify-center gap-1.5"
                        >
                          <CheckCircle2 className="w-4 h-4" /> Approve
                        </button>
                        <button
                          disabled={processingId === item.id}
                          onClick={() => {
                            setRejectModalId(item.id);
                            setRejectionReason("");
                          }}
                          className="flex-1 bg-red-600 hover:bg-red-700 text-white text-xs font-bold py-2.5 px-3 rounded-xl transition-colors shadow-sm disabled:opacity-50 flex items-center justify-center gap-1.5"
                        >
                          <XCircle className="w-4 h-4" /> Reject
                        </button>
                      </div>
                    ) : null}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* AI SUGGESTIONS BANNER */}
      <div className="bg-gradient-to-r from-indigo-700 via-indigo-600 to-purple-600 text-white rounded-2xl shadow-lg p-6 flex items-start gap-4">
        <div className="w-10 h-10 rounded-xl bg-white/10 flex items-center justify-center shrink-0 border border-white/20">
          <Sparkles className="w-5 h-5 text-amber-300" />
        </div>
        <div>
          <h2 className="text-base font-bold flex items-center gap-2">
            HiéraSync AI Workflow Insights
          </h2>
          <p className="text-sm text-indigo-100 mt-1 leading-relaxed">
            {aiInsight}
          </p>
        </div>
      </div>

      {/* REJECT REASON MODAL (FOR HOD) */}
      {rejectModalId && (
        <div className="fixed inset-0 bg-slate-900/50 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-xl border border-slate-200">
            <h3 className="text-lg font-bold text-slate-800 mb-2">Reject Request</h3>
            <p className="text-xs text-slate-500 mb-4">
              Please specify a reason for rejecting this event/request. The submitting faculty member will be notified.
            </p>
            <textarea
              rows={3}
              value={rejectionReason}
              onChange={(e) => setRejectionReason(e.target.value)}
              placeholder="e.g. Conflicts with scheduled semester examinations or budget allocation required..."
              className="w-full text-sm border border-slate-300 rounded-xl p-3 focus:outline-none focus:ring-2 focus:ring-indigo-500 mb-4"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setRejectModalId(null)}
                className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                disabled={processingId === rejectModalId}
                onClick={handleRejectConfirm}
                className="px-4 py-2 text-xs font-bold bg-red-600 hover:bg-red-700 text-white rounded-lg disabled:opacity-50"
              >
                Confirm Rejection
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ADMIN OVERRIDE JUSTIFICATION MODAL */}
      {overrideModalItem && (
        <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200">
            <div className="flex items-center gap-2 text-indigo-700 font-bold text-xs uppercase tracking-wider mb-2">
              <Scale className="w-4 h-4" /> Administrator Institutional Governance
            </div>
            <h3 className="text-lg font-bold text-slate-900 mb-1">
              Admin Override: {overrideModalItem.decision === 'APPROVE' ? "Approve Event" : "Reject Event"}
            </h3>
            <p className="text-xs text-slate-600 mb-3">
              Task/Event: <strong>{overrideModalItem.title}</strong>
            </p>
            <p className="text-xs text-amber-800 bg-amber-50 p-2.5 rounded-lg border border-amber-200 mb-3">
              <strong>Audit Policy:</strong> Administrator overrides bypass routine HOD review. A mandatory, non-empty justification must be provided and will be permanently recorded in the institution's audit ledger.
            </p>
            <textarea
              rows={3}
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Mandatory justification reason (e.g., Authorized per Dean circular on university accreditation or urgent schedule resolution)..."
              className="w-full text-xs border border-slate-300 rounded-xl p-3 focus:outline-none focus:ring-2 focus:ring-indigo-500 mb-4"
            />
            <div className="flex justify-end gap-2">
              <button
                onClick={() => setOverrideModalItem(null)}
                className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-lg"
              >
                Cancel
              </button>
              <button
                disabled={!overrideReason.trim() || processingId === overrideModalItem.id}
                onClick={handleAdminOverrideConfirm}
                className={`px-4 py-2 text-xs font-bold text-white rounded-lg shadow-sm disabled:opacity-50 ${
                  overrideModalItem.decision === 'APPROVE' ? 'bg-indigo-600 hover:bg-indigo-700' : 'bg-rose-700 hover:bg-rose-800'
                }`}
              >
                Confirm Override
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

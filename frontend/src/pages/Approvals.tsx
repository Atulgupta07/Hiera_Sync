import { useState, useEffect } from "react";
import { approvalsApi, aiApi } from "../api";
import { ApprovalResponse } from "../types";
import { useAuth } from "../contexts/AuthContext";
import { 
  CheckCircle2, 
  XCircle, 
  Clock, 
  AlertCircle, 
  Filter, 
  Sparkles, 
  Calendar, 
  User, 
  Building2,
  FileCheck
} from "lucide-react";

export default function Approvals() {
  const { user } = useAuth();
  const [approvals, setApprovals] = useState<ApprovalResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [aiInsight, setAiInsight] = useState(
    "AI recommends reviewing high priority event and budget approvals first to keep academic schedules on track."
  );
  const [filter, setFilter] = useState<"ALL" | "PENDING" | "APPROVED" | "REJECTED">("ALL");
  const [processingId, setProcessingId] = useState<string | null>(null);
  const [rejectModalId, setRejectModalId] = useState<string | null>(null);
  const [rejectionReason, setRejectionReason] = useState("");

  const isHodOrAdmin = user?.role === "HOD" || user?.role === "ADMIN";

  useEffect(() => {
    fetchApprovals();

    aiApi.getApprovalSuggestions().then((res) => {
      if (res && res.message) setAiInsight(res.message);
    }).catch(() => {});
  }, []);

  const fetchApprovals = async () => {
    try {
      setLoading(true);
      setError("");
      const data = await approvalsApi.getAll();
      setApprovals(data);
    } catch (err: any) {
      setError(err.message || "Failed to load approval requests");
    } finally {
      setLoading(false);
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
            {isHodOrAdmin ? "Department Approvals & Sign-Offs" : "My Submitted Approvals"}
          </h1>
          <p className="text-slate-500 mt-1 text-sm">
            {isHodOrAdmin
              ? "Review, verify, and approve academic events, lab requisitions, and faculty proposals."
              : "Track the review status of your submitted activities and requests."}
          </p>
        </div>

        {/* METRICS */}
        <div className="flex gap-3 mt-4 md:mt-0">
          <div className="bg-white border border-slate-200 px-4 py-2.5 rounded-xl shadow-sm flex items-center gap-3">
            <Clock className="w-5 h-5 text-amber-500" />
            <div>
              <div className="text-xs text-slate-400 font-medium">Pending Review</div>
              <div className="text-lg font-bold text-slate-800">{pendingCount}</div>
            </div>
          </div>
          <div className="bg-white border border-slate-200 px-4 py-2.5 rounded-xl shadow-sm flex items-center gap-3">
            <CheckCircle2 className="w-5 h-5 text-emerald-500" />
            <div>
              <div className="text-xs text-slate-400 font-medium">Approved</div>
              <div className="text-lg font-bold text-slate-800">{approvedCount}</div>
            </div>
          </div>
        </div>
      </div>

      {/* ERROR */}
      {error && (
        <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-xl mb-6 flex items-center gap-2">
          <AlertCircle className="w-5 h-5" />
          <span>{error}</span>
        </div>
      )}

      {/* FILTER TABS */}
      <div className="flex items-center gap-2 mb-6">
        <Filter className="w-4 h-4 text-slate-400 ml-1" />
        <span className="text-xs font-semibold text-slate-500 uppercase tracking-wider mr-2">Filter:</span>
        <button
          onClick={() => setFilter("ALL")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "ALL" ? "bg-indigo-600 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
          }`}
        >
          All ({approvals.length})
        </button>
        <button
          onClick={() => setFilter("PENDING")}
          className={`px-3.5 py-1.5 rounded-lg text-xs font-bold transition-colors ${
            filter === "PENDING" ? "bg-amber-500 text-white shadow-sm" : "bg-white text-slate-600 hover:bg-slate-100 border border-slate-200"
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
              ? "All caught up! No requests currently require your sign-off."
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
                className="bg-white rounded-2xl border border-slate-200 shadow-sm p-6 hover:shadow-md transition-shadow flex flex-col justify-between"
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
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
                        <span className="text-slate-400 font-medium">Assigned HOD:</span>{" "}
                        <strong className="text-slate-700">{item.assigned}</strong>
                      </div>
                    </div>
                    {item.comments && (
                      <div className="pt-2 border-t border-slate-200/60 text-slate-500 italic">
                        "{item.comments}"
                      </div>
                    )}
                  </div>
                </div>

                {/* HOD ACTION BUTTONS */}
                {isHodOrAdmin && isPending && (
                  <div className="flex gap-2 pt-3 border-t border-slate-100">
                    <button
                      disabled={processingId === item.id}
                      onClick={() => handleApprove(item.id)}
                      className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold py-2.5 px-3 rounded-xl transition-colors shadow-sm disabled:opacity-50 flex items-center justify-center gap-1.5"
                    >
                      <CheckCircle2 className="w-4 h-4" />
                      Approve
                    </button>
                    <button
                      disabled={processingId === item.id}
                      onClick={() => {
                        setRejectModalId(item.id);
                        setRejectionReason("");
                      }}
                      className="flex-1 bg-red-600 hover:bg-red-700 text-white text-xs font-bold py-2.5 px-3 rounded-xl transition-colors shadow-sm disabled:opacity-50 flex items-center justify-center gap-1.5"
                    >
                      <XCircle className="w-4 h-4" />
                      Reject
                    </button>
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

      {/* REJECT REASON MODAL */}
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
    </div>
  );
}

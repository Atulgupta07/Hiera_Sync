import React, { useState, useEffect, useRef } from 'react';
import { ReportResponse, ReportCreate, TaskAttachmentResponse } from '../../types';
import { reportsApi } from '../../api/reports';
import { attachmentsApi } from '../../api/attachments';
import { 
  CheckCircle2, 
  XCircle, 
  Clock, 
  Save, 
  FileText, 
  AlertTriangle, 
  ShieldCheck, 
  CheckCheck,
  RotateCcw,
  Upload,
  Paperclip,
  Download,
  X
} from 'lucide-react';

function formatReportDateTime(raw?: string): string {
  if (!raw) return '';
  const normalized = raw.endsWith('Z') || raw.includes('+') ? raw : `${raw}Z`;
  const parsed = new Date(normalized);
  return isNaN(parsed.getTime()) ? raw : parsed.toLocaleString();
}

interface TaskReportsProps {
  taskId: string;
  role: string;
  currentVerifiedProgress?: string;
  onReportReviewed?: () => void;
  canSubmitReport?: boolean;
  canReviewReports?: boolean;
}

export default function TaskReports({ 
  taskId, 
  role, 
  currentVerifiedProgress = "0%",
  onReportReviewed,
  canSubmitReport,
  canReviewReports
}: TaskReportsProps) {
  const [reports, setReports] = useState<ReportResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [resubmitTarget, setResubmitTarget] = useState<ReportResponse | null>(null);
  const [newReport, setNewReport] = useState<ReportCreate>({ title: '', description: '', reported_progress: '50%', attachments: [] });
  const [proofFiles, setProofFiles] = useState<TaskAttachmentResponse[]>([]);
  const [uploadingProof, setUploadingProof] = useState(false);
  const proofInputRef = useRef<HTMLInputElement>(null);
  const [updating, setUpdating] = useState(false);

  // Review modal state for HOD/Admin
  const [reviewingReport, setReviewingReport] = useState<ReportResponse | null>(null);
  const [reviewDecision, setReviewDecision] = useState<'APPROVED' | 'PARTIALLY_APPROVED' | 'REJECTED' | 'REVISION_REQUIRED'>('APPROVED');
  const [acceptedProgress, setAcceptedProgress] = useState<string>('50%');
  const [reviewNotes, setReviewNotes] = useState<string>('');

  const isHod = role === 'HOD' || role === 'ADMIN';
  const allowSubmit = canSubmitReport !== undefined ? canSubmitReport : !isHod;
  const allowReview = canReviewReports !== undefined ? canReviewReports : isHod;

  useEffect(() => {
    fetchReports();
  }, [taskId]);

  const fetchReports = async () => {
    try {
      const data = await reportsApi.getTaskReports(taskId);
      setReports(data || []);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  const handleOpenSubmit = (reportToResubmit?: ReportResponse) => {
    if (reportToResubmit) {
      setResubmitTarget(reportToResubmit);
      const existingAtts = reportToResubmit.attachments || [];
      setProofFiles(existingAtts);
      setNewReport({
        title: `Resubmission: ${reportToResubmit.title.replace(/^Resubmission:\s*/, '')}`,
        description: reportToResubmit.description,
        reported_progress: reportToResubmit.reported_progress || '50%',
        attachments: existingAtts
      });
    } else {
      setResubmitTarget(null);
      setProofFiles([]);
      setNewReport({ title: '', description: '', reported_progress: '50%', attachments: [] });
    }
    setShowForm(true);
  };

  const handleProofFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      alert("Proof file size exceeds 10MB limit.");
      return;
    }
    try {
      setUploadingProof(true);
      const uploaded = await attachmentsApi.upload(taskId, file);
      setProofFiles(prev => [...prev, uploaded]);
    } catch (err: any) {
      alert("Proof file upload failed: " + (err.message || "Unknown error"));
    } finally {
      setUploadingProof(false);
      if (proofInputRef.current) proofInputRef.current.value = '';
    }
  };

  const removeProofChip = async (attId: string) => {
    setProofFiles(prev => prev.filter(a => a.id !== attId));
    try {
      await attachmentsApi.delete(taskId, attId);
    } catch {
      // Ignore cleanup failures if already referenced by an earlier submission
    }
  };

  const submitReport = async () => {
    if (!newReport.title.trim() || !newReport.description.trim()) {
      return alert("Title and Description are required");
    }
    setUpdating(true);
    try {
      await reportsApi.createTaskReport(taskId, {
        ...newReport,
        attachments: proofFiles
      });
      setShowForm(false);
      setResubmitTarget(null);
      setProofFiles([]);
      setNewReport({ title: '', description: '', reported_progress: '50%', attachments: [] });
      await fetchReports();
      if (onReportReviewed) onReportReviewed();
      alert("Work report submitted successfully! It is now pending official verification by your HOD.");
    } catch (err: any) {
      alert("Failed to submit report: " + (err.message || "Unknown error"));
    } finally {
      setUpdating(false);
    }
  };

  const openReviewModal = (report: ReportResponse, defaultDecision: 'APPROVED' | 'PARTIALLY_APPROVED' | 'REJECTED' | 'REVISION_REQUIRED') => {
    setReviewingReport(report);
    setReviewDecision(defaultDecision);
    setAcceptedProgress(report.reported_progress || '50%');
    setReviewNotes('');
  };

  const submitReviewDecision = async () => {
    if (!reviewingReport) return;

    if ((reviewDecision === 'REJECTED' || reviewDecision === 'REVISION_REQUIRED') && !reviewNotes.trim()) {
      alert("A review reason/feedback is required when rejecting or requesting revisions.");
      return;
    }

    if (reviewDecision === 'PARTIALLY_APPROVED' && !acceptedProgress) {
      alert("Please select the accepted verified progress percentage.");
      return;
    }

    const confirmed = window.confirm(
      `Confirm Review Decision?\n\nAction: ${reviewDecision}\nAccepted Progress: ${reviewDecision === 'REJECTED' ? currentVerifiedProgress : acceptedProgress}\n\nThis will update official verified progress across the department.`
    );
    if (!confirmed) return;

    setUpdating(true);
    try {
      await reportsApi.updateTaskReport(reviewingReport.id, {
        status: reviewDecision,
        review_notes: reviewNotes.trim(),
        accepted_progress: reviewDecision === 'REJECTED' ? currentVerifiedProgress : acceptedProgress
      });
      setReviewingReport(null);
      await fetchReports();
      if (onReportReviewed) onReportReviewed();
      alert(`Report decision '${reviewDecision}' confirmed successfully!`);
    } catch (err: any) {
      alert("Failed to confirm review: " + (err.message || "Unknown error"));
    } finally {
      setUpdating(false);
    }
  };

  if (loading) return <div className="text-sm text-slate-500 py-3">Loading task reports...</div>;

  return (
    <div className="space-y-4">
      {/* Top Ledger Header */}
      <div className="flex justify-between items-center bg-slate-50 p-3.5 rounded-xl border border-slate-200">
        <div>
          <h3 className="text-sm font-bold text-slate-900 flex items-center gap-2">
            <FileText className="w-4 h-4 text-indigo-600" /> Verified Academic Work Ledger
          </h3>
          <p className="text-xs text-slate-500 mt-0.5">
            Official Verified Progress: <strong className="text-emerald-700">{currentVerifiedProgress}</strong> • Claimed progress requires HOD verification before taking effect.
          </p>
        </div>
        {allowSubmit && (
          <button 
            type="button"
            onClick={() => handleOpenSubmit()}
            className="text-xs bg-indigo-600 text-white font-semibold px-3.5 py-1.5 rounded-lg hover:bg-indigo-700 transition shadow-sm flex items-center gap-1.5"
          >
            <span>＋</span> Submit Work Report
          </button>
        )}
      </div>

      {/* Submission Form */}
      {showForm && allowSubmit && (
        <div className="bg-white p-4 rounded-xl border-2 border-indigo-200 space-y-3 shadow-md">
          <div className="flex items-center justify-between border-b border-slate-100 pb-2">
            <h4 className="text-xs font-bold uppercase tracking-wider text-indigo-700 flex items-center gap-1.5">
              {resubmitTarget ? <RotateCcw className="w-4 h-4" /> : <FileText className="w-4 h-4" />}
              {resubmitTarget ? "Resubmit Revised Report" : "New Academic Work Submission"}
            </h4>
            <button 
              type="button"
              onClick={() => { setShowForm(false); setResubmitTarget(null); setProofFiles([]); }}
              className="text-xs text-slate-400 hover:text-slate-600 font-bold"
            >
              ✕ Cancel
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2">
              <label className="block text-xs font-semibold text-slate-700 mb-1">Report Title *</label>
              <input 
                type="text" 
                placeholder="e.g. Lab Assessment & Feedback Completion" 
                value={newReport.title}
                onChange={e => setNewReport({...newReport, title: e.target.value})}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">Claimed Completion % *</label>
              <select
                value={newReport.reported_progress || '50%'}
                onChange={e => setNewReport({...newReport, reported_progress: e.target.value})}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm bg-white focus:ring-2 focus:ring-indigo-500 outline-none font-medium"
              >
                <option value="25%">25% - Milestone 1</option>
                <option value="50%">50% - Halfway Done</option>
                <option value="75%">75% - Substantially Done</option>
                <option value="90%">90% - Final Review Stage</option>
                <option value="100%">100% - Ready for Final Approval</option>
              </select>
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">Detailed Work Notes & Evidence References *</label>
            <textarea 
              placeholder="Describe evidence of work completed, syllabus modules covered, or files submitted..."
              value={newReport.description}
              onChange={e => setNewReport({...newReport, description: e.target.value})}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-sm h-24 focus:ring-2 focus:ring-indigo-500 outline-none"
            />
          </div>
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label className="block text-xs font-semibold text-slate-700">Attach Proof File(s)</label>
              <input
                type="file"
                ref={proofInputRef}
                onChange={handleProofFileUpload}
                className="hidden"
                accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.csv,.txt,.png,.jpg,.jpeg"
              />
              <button
                type="button"
                onClick={() => proofInputRef.current?.click()}
                disabled={uploadingProof}
                className="text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold px-3 py-1 rounded-lg border border-slate-300 transition flex items-center gap-1.5"
              >
                <Upload className="w-3.5 h-3.5 text-indigo-600" />
                {uploadingProof ? 'Uploading...' : 'Upload Proof File'}
              </button>
            </div>
            {proofFiles.length > 0 && (
              <div className="flex flex-wrap gap-2 p-2.5 bg-slate-50 rounded-lg border border-slate-200">
                {proofFiles.map(att => (
                  <div key={att.id} className="inline-flex items-center gap-1.5 bg-white border border-indigo-200 text-xs px-2.5 py-1 rounded-md shadow-2xs">
                    <Paperclip className="w-3 h-3 text-indigo-600 shrink-0" />
                    <span className="font-medium text-slate-800 max-w-[180px] truncate" title={att.file_name}>{att.file_name}</span>
                    <button
                      type="button"
                      onClick={() => removeProofChip(att.id)}
                      className="text-slate-400 hover:text-rose-500 p-0.5"
                      title="Remove proof file"
                    >
                      <X className="w-3 h-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="flex justify-between items-center pt-1 border-t border-slate-100">
            <span className="text-[11px] text-amber-800 bg-amber-50 px-2.5 py-1 rounded-md flex items-center gap-1 border border-amber-200">
              <ShieldCheck className="w-3.5 h-3.5 text-amber-600" /> Official verified progress ({currentVerifiedProgress}) stays protected until HOD accepts.
            </span>
            <button 
              type="button"
              onClick={submitReport}
              disabled={updating || uploadingProof}
              className="bg-indigo-600 hover:bg-indigo-700 text-white px-4 py-2 rounded-lg text-sm font-semibold flex items-center gap-2 shadow-sm transition disabled:opacity-50"
            >
              <Save className="w-4 h-4" /> {resubmitTarget ? "Resubmit to HOD" : "Submit for Verification"}
            </button>
          </div>
        </div>
      )}

      {/* Review Modal for HOD/Admin */}
      {reviewingReport && (
        <div className="bg-indigo-50/70 p-4 rounded-xl border border-indigo-200 space-y-3">
          <div className="flex justify-between items-center">
            <h4 className="text-xs font-bold uppercase tracking-wider text-indigo-900 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-indigo-600" />
              Reviewing: {reviewingReport.title}
            </h4>
            <button 
              type="button"
              onClick={() => setReviewingReport(null)}
              className="text-xs text-slate-500 hover:text-slate-800 font-bold"
            >
              ✕ Cancel
            </button>
          </div>

          <div className="p-3 bg-white rounded-lg border border-slate-200 text-xs text-slate-700 space-y-1">
            <p><strong>Worker:</strong> {reviewingReport.faculty_name}</p>
            <p><strong>Claimed Progress:</strong> <span className="text-indigo-600 font-bold">{reviewingReport.reported_progress}</span></p>
            <p><strong>Current Official Verified:</strong> <span className="text-emerald-700 font-bold">{currentVerifiedProgress}</span></p>
            <p className="italic text-slate-600 mt-1">"{reviewingReport.description}"</p>
            {reviewingReport.attachments && reviewingReport.attachments.length > 0 && (
              <div className="pt-2 flex flex-wrap gap-1.5">
                {reviewingReport.attachments.map((att) => (
                  <a
                    key={att.id}
                    href={attachmentsApi.getDownloadUrl(taskId, att.id)}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 bg-indigo-50 text-indigo-800 border border-indigo-200 px-2 py-0.5 rounded font-medium hover:bg-indigo-100"
                  >
                    <Paperclip className="w-3 h-3" />
                    <span>{att.file_name}</span>
                    <Download className="w-3 h-3" />
                  </a>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-slate-800 mb-1">Decision Type *</label>
              <select
                value={reviewDecision}
                onChange={e => setReviewDecision(e.target.value as any)}
                className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white font-semibold"
              >
                <option value="APPROVED">✅ Full Approval (Accept Claimed Progress)</option>
                <option value="PARTIALLY_APPROVED">⚠️ Partial Approval (Adjust Verified Value)</option>
                <option value="REVISION_REQUIRED">🔄 Request Revision (Send Back)</option>
                <option value="REJECTED">❌ Reject Report</option>
              </select>
            </div>

            {(reviewDecision === 'APPROVED' || reviewDecision === 'PARTIALLY_APPROVED') && (
              <div>
                <label className="block text-xs font-semibold text-slate-800 mb-1">Official Verified Progress to Apply *</label>
                <select
                  value={acceptedProgress}
                  onChange={e => setAcceptedProgress(e.target.value)}
                  className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs bg-white font-semibold text-emerald-800"
                >
                  <option value="25%">25%</option>
                  <option value="50%">50%</option>
                  <option value="60%">60%</option>
                  <option value="75%">75%</option>
                  <option value="90%">90%</option>
                  <option value="100%">100% (Complete)</option>
                </select>
              </div>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-800 mb-1">
              Reviewer Feedback / Comments {reviewDecision === 'REJECTED' || reviewDecision === 'REVISION_REQUIRED' ? '*' : '(Optional)'}
            </label>
            <textarea
              placeholder={reviewDecision === 'REJECTED' || reviewDecision === 'REVISION_REQUIRED' ? "Provide specific feedback on why this report requires revision..." : "Optional remarks on evidence accepted..."}
              value={reviewNotes}
              onChange={e => setReviewNotes(e.target.value)}
              className="w-full border border-slate-300 rounded-lg px-3 py-2 text-xs h-20 bg-white"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2 border-t border-indigo-100">
            <button
              type="button"
              onClick={() => setReviewingReport(null)}
              className="px-3 py-1.5 rounded-lg border border-slate-300 text-xs font-semibold text-slate-600 bg-white"
            >
              Cancel
            </button>
            <button
              type="button"
              disabled={updating}
              onClick={submitReviewDecision}
              className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm"
            >
              {updating ? "Saving..." : "Confirm Review Decision"}
            </button>
          </div>
        </div>
      )}

      {/* Reports List */}
      {reports.length === 0 ? (
        <div className="text-xs text-slate-500 italic bg-slate-50/70 p-5 rounded-xl border border-dashed border-slate-200 text-center">
          No verification reports in this ledger yet.
        </div>
      ) : (
        <div className="space-y-3">
          {reports.map(report => (
            <div key={report.id} className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm hover:border-slate-300 transition">
              <div className="flex justify-between items-start mb-2">
                <div>
                  <div className="flex items-center gap-2">
                    <h4 className="font-bold text-slate-900 text-sm">{report.title}</h4>
                    {report.reported_progress && (
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-100">
                        Claimed: {report.reported_progress}
                      </span>
                    )}
                    {report.accepted_progress && (report.status === 'APPROVED' || report.status === 'PARTIALLY_APPROVED') && (
                      <span className="text-xs font-semibold px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 border border-emerald-100 flex items-center gap-1">
                        <CheckCheck className="w-3.5 h-3.5" /> Verified: {report.accepted_progress}
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-slate-500 mt-0.5">
                    By <strong>{report.faculty_name}</strong> • Submitted {formatReportDateTime(report.created_at)}
                  </p>
                </div>
                <span className={`text-[10px] font-bold uppercase tracking-wider px-2 py-1 rounded-md ${
                  report.status === 'APPROVED' ? 'bg-emerald-100 text-emerald-800 border border-emerald-200' :
                  report.status === 'PARTIALLY_APPROVED' ? 'bg-blue-100 text-blue-800 border border-blue-200' :
                  report.status === 'REJECTED' || report.status === 'RECHECK' || report.status === 'REVISION_REQUIRED' ? 'bg-rose-100 text-rose-800 border border-rose-200' :
                  'bg-amber-100 text-amber-800 border border-amber-200'
                }`}>
                  {report.status === 'SUBMITTED' ? 'PENDING REVIEW' : report.status.replace('_', ' ')}
                </span>
              </div>

              <p className="text-xs text-slate-700 bg-slate-50 p-3 rounded-lg border border-slate-100 leading-relaxed whitespace-pre-wrap">
                {report.description}
              </p>

              {report.attachments && report.attachments.length > 0 && (
                <div className="mt-2.5 flex flex-wrap gap-2">
                  {report.attachments.map((att) => (
                    <a
                      key={att.id}
                      href={attachmentsApi.getDownloadUrl(taskId, att.id)}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-flex items-center gap-1.5 text-xs bg-indigo-50/80 hover:bg-indigo-100 text-indigo-800 border border-indigo-200 px-2.5 py-1 rounded-md font-medium transition"
                    >
                      <Paperclip className="w-3 h-3 shrink-0" />
                      <span className="max-w-[180px] truncate">{att.file_name}</span>
                      <Download className="w-3 h-3 shrink-0" />
                    </a>
                  ))}
                </div>
              )}
              
              {/* Review notes and feedback */}
              {report.review_notes && (
                <div className={`mt-3 p-3 rounded-lg border text-xs ${
                  report.status === 'REJECTED' || report.status === 'REVISION_REQUIRED' 
                    ? 'bg-rose-50/80 border-rose-200 text-rose-900' 
                    : 'bg-emerald-50/80 border-emerald-200 text-emerald-900'
                }`}>
                  <div className="flex items-center gap-1 font-bold mb-1">
                    <AlertTriangle className="w-3.5 h-3.5" />
                    <span>Reviewer Feedback ({report.reviewed_by || 'HOD'} - {report.reviewed_at ? new Date(report.reviewed_at).toLocaleDateString() : ''}):</span>
                  </div>
                  <p className="m-0">{report.review_notes}</p>
                </div>
              )}

              {/* Action buttons */}
              <div className="mt-3 flex items-center justify-between border-t border-slate-100 pt-3">
                {/* Worker resubmit option for rejected/revision reports */}
                {allowSubmit && (report.status === 'REJECTED' || report.status === 'REVISION_REQUIRED' || report.status === 'RECHECK') && (
                  <button
                    type="button"
                    onClick={() => handleOpenSubmit(report)}
                    className="text-xs bg-indigo-50 text-indigo-700 hover:bg-indigo-100 font-semibold px-3 py-1.5 rounded-lg border border-indigo-200 flex items-center gap-1 transition"
                  >
                    <RotateCcw className="w-3.5 h-3.5" /> Resubmit Revised Report
                  </button>
                )}

                {/* HOD/Admin review buttons */}
                {allowReview && report.status === 'SUBMITTED' && (
                  <div className="flex gap-2 w-full">
                    <button 
                      type="button"
                      onClick={() => openReviewModal(report, 'APPROVED')} 
                      disabled={updating} 
                      className="flex-1 bg-emerald-600 hover:bg-emerald-700 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                    >
                      <CheckCircle2 className="w-4 h-4" /> Full Approval
                    </button>
                    <button 
                      type="button"
                      onClick={() => openReviewModal(report, 'PARTIALLY_APPROVED')} 
                      disabled={updating} 
                      className="flex-1 bg-blue-600 hover:bg-blue-700 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                    >
                      <CheckCheck className="w-4 h-4" /> Partial Approval
                    </button>
                    <button 
                      type="button"
                      onClick={() => openReviewModal(report, 'REVISION_REQUIRED')} 
                      disabled={updating} 
                      className="flex-1 bg-amber-500 hover:bg-amber-600 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                    >
                      <Clock className="w-4 h-4" /> Request Revision
                    </button>
                    <button 
                      type="button"
                      onClick={() => openReviewModal(report, 'REJECTED')} 
                      disabled={updating} 
                      className="flex-1 bg-rose-600 hover:bg-rose-700 text-white py-1.5 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition shadow-sm"
                    >
                      <XCircle className="w-4 h-4" /> Reject
                    </button>
                  </div>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

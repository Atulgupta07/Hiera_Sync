import React, { useState, useEffect, useRef } from 'react';
import { attachmentsApi } from '../../api';
import { TaskAttachmentResponse } from '../../types';
import { useAuth } from '../../contexts/AuthContext';
import { Paperclip, FileText, Download, Trash2, Upload } from 'lucide-react';
import { getAuthToken } from '../../api/client';

export default function TaskAttachments({ taskId }: { taskId: string }) {
  const { user } = useAuth();
  const [attachments, setAttachments] = useState<TaskAttachmentResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [, setUploadType] = useState<'HOD_REFERENCE' | 'TASK_ATTACHMENT'>('TASK_ATTACHMENT');

  const isAdminOrHod = user?.role === "ADMIN" || user?.role === "HOD";

  useEffect(() => {
    fetchAttachments();
  }, [taskId]);

  const fetchAttachments = async () => {
    try {
      const data = await attachmentsApi.getForTask(taskId);
      setAttachments(data || []);
    } catch (e) {
      console.error("Failed to load attachments");
      setAttachments([]);
    } finally {
      setLoading(false);
    }
  };

  const triggerUpload = (type: 'HOD_REFERENCE' | 'TASK_ATTACHMENT') => {
    setUploadType(type);
    fileInputRef.current?.click();
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    if (file.size > 10 * 1024 * 1024) {
      alert("File size exceeds 10MB limit.");
      return;
    }

    try {
      setUploading(true);
      await attachmentsApi.upload(taskId, file);
      await fetchAttachments();
    } catch (err: any) {
      alert("Upload failed: " + (err.message || "Unknown error"));
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm("Are you sure you want to delete this file?")) return;
    try {
      await attachmentsApi.delete(taskId, id);
      fetchAttachments();
    } catch (err: any) {
      alert("Failed to delete attachment: " + (err.message || "Permission denied"));
    }
  };

  const openFile = (att: TaskAttachmentResponse) => {
    const token = getAuthToken();
    const url = `http://localhost:8000/api/v1/attachments/${taskId}/${att.id}/download?token=${encodeURIComponent(token || "")}`;
    window.open(url, '_blank');
  };

  const hodReferences = attachments.filter(a => a.attachment_type === "HOD_REFERENCE" || a.uploaded_by_role === "HOD" || a.uploaded_by_role === "ADMIN");
  const taskAttachments = attachments.filter(a => a.attachment_type !== "HOD_REFERENCE" && a.uploaded_by_role !== "HOD" && a.uploaded_by_role !== "ADMIN");

  if (loading) {
    return <div className="text-sm text-slate-500 py-2">Loading documents and attachments...</div>;
  }

  return (
    <div className="space-y-6">
      {/* 1. HOD REFERENCE DOCUMENTS */}
      <div className="bg-slate-50/80 p-4 rounded-xl border border-slate-200">
        <div className="flex justify-between items-center mb-3">
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              📚 HOD Reference Documents
            </h4>
            <p className="text-xs text-slate-500">Official templates, guidelines, and reference files from leadership</p>
          </div>
          {isAdminOrHod && (
            <button
              type="button"
              onClick={() => triggerUpload('HOD_REFERENCE')}
              disabled={uploading}
              className="text-xs bg-indigo-50 text-indigo-700 hover:bg-indigo-100 font-semibold px-3 py-1.5 rounded-lg border border-indigo-200 transition flex items-center gap-1.5"
            >
              <Paperclip className="w-3.5 h-3.5" />
              {uploading ? 'Uploading...' : 'Add Reference Document'}
            </button>
          )}
        </div>

        {hodReferences.length === 0 ? (
          <div className="text-xs text-slate-400 italic bg-white p-3 rounded-lg border border-slate-100 text-center">
            No reference documents provided by HOD yet.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {hodReferences.map((att) => (
              <div key={att.id} className="bg-white p-2.5 rounded-lg border border-slate-200 flex items-center justify-between shadow-2xs hover:border-slate-300 transition">
                <div className="flex items-center gap-2 overflow-hidden pr-2">
                  <div className="w-8 h-8 rounded-lg bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
                    <FileText className="w-4 h-4" />
                  </div>
                  <div className="truncate">
                    <div className="text-xs font-semibold text-slate-800 truncate" title={att.file_name}>{att.file_name}</div>
                    <div className="text-[10px] text-slate-400">
                      {(att.file_size / 1024).toFixed(1)} KB • {att.uploaded_by} ({att.uploaded_by_role || 'HOD'})
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button type="button" onClick={() => openFile(att)} className="p-1.5 text-slate-500 hover:text-indigo-600 rounded hover:bg-slate-50" title="View / Download">
                    <Download className="w-3.5 h-3.5" />
                  </button>
                  {isAdminOrHod && (
                    <button type="button" onClick={() => handleDelete(att.id)} className="p-1.5 text-slate-400 hover:text-rose-600 rounded hover:bg-rose-50" title="Delete">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 2. TASK ATTACHMENTS (Assignee & Submissions) */}
      <div className="bg-slate-50/80 p-4 rounded-xl border border-slate-200">
        <div className="flex justify-between items-center mb-3">
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
              📎 Task Attachments & Supporting Files
            </h4>
            <p className="text-xs text-slate-500">Evidence files, spreadsheets, and documents submitted for this task</p>
          </div>
          <button
            type="button"
            onClick={() => triggerUpload('TASK_ATTACHMENT')}
            disabled={uploading}
            className="text-xs bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold px-3 py-1.5 rounded-lg border border-slate-300 transition flex items-center gap-1.5"
          >
            <Upload className="w-3.5 h-3.5" />
            {uploading ? 'Uploading...' : 'Upload File'}
          </button>
        </div>

        {taskAttachments.length === 0 ? (
          <div className="text-xs text-slate-400 italic bg-white p-3 rounded-lg border border-slate-100 text-center">
            No supporting attachments uploaded yet.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
            {taskAttachments.map((att) => (
              <div key={att.id} className="bg-white p-2.5 rounded-lg border border-slate-200 flex items-center justify-between shadow-2xs hover:border-slate-300 transition">
                <div className="flex items-center gap-2 overflow-hidden pr-2">
                  <div className="w-8 h-8 rounded-lg bg-emerald-50 text-emerald-600 flex items-center justify-center shrink-0">
                    <FileText className="w-4 h-4" />
                  </div>
                  <div className="truncate">
                    <div className="text-xs font-semibold text-slate-800 truncate" title={att.file_name}>{att.file_name}</div>
                    <div className="text-[10px] text-slate-400">
                      {(att.file_size / 1024).toFixed(1)} KB • {att.uploaded_by}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1 shrink-0">
                  <button type="button" onClick={() => openFile(att)} className="p-1.5 text-slate-500 hover:text-indigo-600 rounded hover:bg-slate-50" title="View / Download">
                    <Download className="w-3.5 h-3.5" />
                  </button>
                  {((!isAdminOrHod && att.uploaded_by === user?.name) || isAdminOrHod) && (
                    <button type="button" onClick={() => handleDelete(att.id)} className="p-1.5 text-slate-400 hover:text-rose-600 rounded hover:bg-rose-50" title="Delete">
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <input
        type="file"
        ref={fileInputRef}
        onChange={handleFileChange}
        className="hidden"
        accept=".pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.csv,.txt,.png,.jpg,.jpeg"
      />
    </div>
  );
}

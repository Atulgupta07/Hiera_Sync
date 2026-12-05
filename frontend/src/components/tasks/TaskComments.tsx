import { useState, useEffect, useRef } from 'react';
import { commentsApi } from '../../api';
import { TaskCommentResponse } from '../../types';
import { useAuth } from '../../contexts/AuthContext';
import { MessageSquare, Send, RefreshCw, Trash2 } from 'lucide-react';

function formatCommentTime(raw?: string): string {
  if (!raw) return '';
  const normalized = raw.endsWith('Z') || raw.includes('+') ? raw : `${raw}Z`;
  const parsed = new Date(normalized);
  if (isNaN(parsed.getTime())) return raw;
  return parsed.toLocaleString([], {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export default function TaskComments({ taskId }: { taskId: string }) {
  const { user } = useAuth();
  const [comments, setComments] = useState<TaskCommentResponse[]>([]);
  const [newComment, setNewComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const listEndRef = useRef<HTMLDivElement>(null);

  const normalizedRole = (user?.role || '').toUpperCase();
  const canDeleteAny = normalizedRole === 'HOD' || normalizedRole === 'ADMIN';

  useEffect(() => {
    fetchComments();
  }, [taskId]);

  const fetchComments = async (silent = false) => {
    try {
      if (silent) setRefreshing(true);
      const data = await commentsApi.getForTask(taskId);
      setComments(data || []);
    } catch {
      console.error("Failed to load comments");
      setComments([]);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    listEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [comments.length]);

  const handlePost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newComment.trim() || submitting) return;
    try {
      setSubmitting(true);
      const mentions = newComment.match(/@([A-Za-z0-9_.-]+)/g)?.map(m => m.substring(1)) || [];
      await commentsApi.create(taskId, { content: newComment.trim(), mentions });
      setNewComment("");
      await fetchComments(true);
    } catch (e: any) {
      alert("Failed to post message: " + (e.message || "Unknown error"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeleteComment = async (commentId: string) => {
    if (!confirm("Delete this message?")) return;
    try {
      await commentsApi.delete(taskId, commentId);
      setComments(prev => prev.filter(c => c.id !== commentId));
    } catch (e: any) {
      alert("Failed to delete message: " + (e.message || "Permission denied"));
    }
  };

  if (loading) return <div className="text-sm text-slate-500 py-2">Loading discussion...</div>;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
            <MessageSquare className="w-4 h-4 text-indigo-600" /> Task Discussion & Messages
          </h4>
          <p className="text-xs text-slate-500 mt-0.5">Direct messages, @HOD / @name mentions, and task updates</p>
        </div>
        <button
          type="button"
          onClick={() => fetchComments(true)}
          disabled={refreshing}
          className="text-xs text-slate-600 hover:text-indigo-700 bg-slate-100 hover:bg-indigo-50 px-2.5 py-1 rounded-lg border border-slate-200 flex items-center gap-1 transition"
          title="Refresh messages"
        >
          <RefreshCw className={`w-3 h-3 ${refreshing ? 'animate-spin' : ''}`} />
          <span>Refresh</span>
        </button>
      </div>

      <div className="space-y-2.5 max-h-64 overflow-y-auto p-3 bg-slate-50/70 rounded-xl border border-slate-200">
        {comments.length === 0 ? (
          <p className="text-xs text-slate-400 italic text-center py-3 m-0">No messages posted yet. Start the conversation below.</p>
        ) : (
          comments.map(c => {
            const isOwn = Boolean(user?.id && c.author_id === user.id);
            return (
              <div
                key={c.id}
                className={`p-3 rounded-lg border shadow-2xs ${
                  isOwn
                    ? 'bg-indigo-50/70 border-indigo-200'
                    : 'bg-white border-slate-200'
                }`}
              >
                <div className="flex justify-between items-center mb-1 gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className={`w-5 h-5 rounded-full flex items-center justify-center text-[10px] font-bold shrink-0 ${
                      isOwn ? 'bg-indigo-600 text-white' : 'bg-indigo-100 text-indigo-700'
                    }`}>
                      {(c.author_name || "U").charAt(0).toUpperCase()}
                    </div>
                    <strong className="text-xs text-slate-800 truncate">
                      {c.author_name}{isOwn ? ' (You)' : ''}
                    </strong>
                    <span className="text-[10px] font-medium text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded shrink-0">
                      {c.author_role || "FACULTY"}
                    </span>
                  </div>
                  <div className="flex items-center gap-2 shrink-0">
                    <span className="text-[10px] text-slate-400">
                      {formatCommentTime(c.created_at)}
                    </span>
                    {(isOwn || canDeleteAny) && (
                      <button
                        type="button"
                        onClick={() => handleDeleteComment(c.id)}
                        className="text-slate-300 hover:text-rose-500 transition p-0.5"
                        title="Delete message"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    )}
                  </div>
                </div>
                <p className="text-xs text-slate-700 m-0 leading-relaxed pl-7 whitespace-pre-wrap break-words">
                  {c.content}
                </p>
              </div>
            );
          })
        )}
        <div ref={listEndRef} />
      </div>

      <div className="space-y-2">
        <div className="flex items-center gap-1.5 text-[11px] text-slate-500">
          <span>Quick mention:</span>
          <button
            type="button"
            onClick={() => setNewComment(prev => (prev ? `${prev.trimEnd()} @HOD ` : '@HOD '))}
            className="px-2 py-0.5 rounded bg-indigo-50 text-indigo-700 border border-indigo-200 hover:bg-indigo-100 font-semibold"
          >
            @HOD
          </button>
          <button
            type="button"
            onClick={() => setNewComment(prev => (prev ? `${prev.trimEnd()} @Admin ` : '@Admin '))}
            className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 border border-slate-200 hover:bg-slate-200 font-semibold"
          >
            @Admin
          </button>
        </div>
        <form onSubmit={handlePost} className="flex gap-2">
          <input
            type="text"
            value={newComment}
            onChange={(e) => setNewComment(e.target.value)}
            placeholder="Write a message or mention @HOD / @name..."
            className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-xs focus:ring-2 focus:ring-indigo-500 outline-none bg-white"
          />
          <button
            type="submit"
            disabled={!newComment.trim() || submitting}
            className="bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition disabled:opacity-50"
          >
            <Send className="w-3.5 h-3.5" /> {submitting ? 'Sending...' : 'Send'}
          </button>
        </form>
      </div>
    </div>
  );
}

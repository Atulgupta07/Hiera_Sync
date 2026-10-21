import { useState, useEffect } from 'react';
import { commentsApi } from '../../api';
import { TaskCommentResponse } from '../../types';
import { MessageSquare, Send } from 'lucide-react';

export default function TaskComments({ taskId }: { taskId: string }) {
  const [comments, setComments] = useState<TaskCommentResponse[]>([]);
  const [newComment, setNewComment] = useState("");
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    fetchComments();
  }, [taskId]);

  const fetchComments = async () => {
    try {
      const data = await commentsApi.getForTask(taskId);
      setComments(data || []);
    } catch (e) {
      console.error("Failed to load comments");
      setComments([]);
    } finally {
      setLoading(false);
    }
  };

  const handlePost = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newComment.trim() || submitting) return;
    try {
      setSubmitting(true);
      const mentions = newComment.match(/@(\w+)/g)?.map(m => m.substring(1)) || [];
      await commentsApi.create(taskId, { content: newComment.trim(), mentions });
      setNewComment("");
      await fetchComments();
    } catch (e: any) {
      alert("Failed to post comment: " + (e.message || "Unknown error"));
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <div className="text-sm text-slate-500 py-2">Loading discussion...</div>;

  return (
    <div className="space-y-4">
      <div>
        <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700 flex items-center gap-1.5">
          <MessageSquare className="w-4 h-4 text-indigo-600" /> Comments & Discussion History
        </h4>
        <p className="text-xs text-slate-500 mt-0.5">Auditable notes, coordinator directives, and reviewer comments</p>
      </div>

      <div className="space-y-2.5 max-h-56 overflow-y-auto p-3 bg-slate-50/70 rounded-xl border border-slate-200">
        {comments.length === 0 ? (
          <p className="text-xs text-slate-400 italic text-center py-3 m-0">No comments posted yet.</p>
        ) : (
          comments.map(c => (
            <div key={c.id} className="bg-white p-3 rounded-lg border border-slate-200 shadow-2xs">
              <div className="flex justify-between items-center mb-1">
                <div className="flex items-center gap-2">
                  <div className="w-5 h-5 rounded-full bg-indigo-100 text-indigo-700 flex items-center justify-center text-[10px] font-bold">
                    {(c.author_name || "U").charAt(0).toUpperCase()}
                  </div>
                  <strong className="text-xs text-slate-800">{c.author_name}</strong>
                  <span className="text-[10px] font-medium text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded">
                    {c.author_role || "FACULTY"}
                  </span>
                </div>
                <span className="text-[10px] text-slate-400">
                  {new Date(c.created_at).toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })}
                </span>
              </div>
              <p className="text-xs text-slate-700 m-0 leading-relaxed pl-7 whitespace-pre-wrap">
                {c.content}
              </p>
            </div>
          ))
        )}
      </div>

      <form onSubmit={handlePost} className="flex gap-2">
        <input
          type="text"
          value={newComment}
          onChange={(e) => setNewComment(e.target.value)}
          placeholder="Write a comment or mention @HOD..."
          className="flex-1 border border-slate-300 rounded-lg px-3 py-2 text-xs focus:ring-2 focus:ring-indigo-500 outline-none"
        />
        <button
          type="submit"
          disabled={!newComment.trim() || submitting}
          className="bg-indigo-600 hover:bg-indigo-700 text-white px-3.5 py-2 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition disabled:opacity-50"
        >
          <Send className="w-3.5 h-3.5" /> Send
        </button>
      </form>
    </div>
  );
}

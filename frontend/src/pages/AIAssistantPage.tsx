import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { aiApi } from "../api";
import {
  AIChatHistoryItem,
  AIChatResponse,
  AIContextSummaryResponse,
} from "../types";
import { useAuth } from "../contexts/AuthContext";
import MarkdownRenderer from "../components/MarkdownRenderer";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  Bell,
  Bot,
  Calendar,
  Check,
  CheckCircle2,
  Copy,
  FileBarChart2,
  Lightbulb,
  RefreshCw,
  Send,
  ShieldCheck,
  Sparkles,
  Target,
  Trash2,
  Zap,
} from "lucide-react";

interface ChatMessage extends AIChatResponse {
  id?: string;
  timestamp?: string;
}

const formatTimestamp = (rawTs?: string) => {
  if (!rawTs) return "";
  try {
    const clean =
      rawTs.includes("T") || rawTs.includes("Z")
        ? rawTs
        : rawTs.replace(" ", "T");
    const d = new Date(clean);
    if (isNaN(d.getTime())) return rawTs;
    return (
      d.toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        year: "numeric",
      }) +
      " • " +
      d.toLocaleTimeString("en-US", { hour: "2-digit", minute: "2-digit" })
    );
  } catch {
    return rawTs;
  }
};

export default function AIAssistantPage() {
  const { user } = useAuth();
  const normalizedRole = (user?.role || "FACULTY").toUpperCase();
  const isManager =
    normalizedRole === "ADMIN" ||
    normalizedRole === "PRINCIPAL" ||
    normalizedRole === "HOD";

  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [copiedIndex, setCopiedIndex] = useState<number | null>(null);
  const [contextSummary, setContextSummary] =
    useState<AIContextSummaryResponse | null>(null);
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null);
  const [lastEngine, setLastEngine] = useState<string | null>(null);

  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      user: "",
      ai: `Hello **${user?.name || "Faculty"}**! I am **HiéraSync AI**, connected to your live tasks, department goals, milestones, approvals, and academic calendar. How can I help you today?`,
      timestamp: formatTimestamp(new Date().toISOString()),
    },
  ]);

  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  const refreshContextSummary = useCallback(async () => {
    try {
      const summary = await aiApi.getContextSummary();
      setContextSummary(summary);
      if (!lastEngine && summary.active_engine) {
        setLastEngine(summary.active_engine);
      }
    } catch {
      // Context panel degrades gracefully if offline
    }
  }, [lastEngine]);

  useEffect(() => {
    const init = async () => {
      try {
        const [historyList] = await Promise.all([
          aiApi.getHistory(),
          refreshContextSummary(),
        ]);
        if (historyList && historyList.length > 0) {
          const mapped: ChatMessage[] = historyList.map(
            (item: AIChatHistoryItem) => ({
              id: item.id,
              user: item.message,
              ai: item.response,
              engine: item.engine,
              latency_ms: item.latency_ms,
              timestamp: formatTimestamp(
                item.created_at || item.timestamp_readable
              ),
            })
          );
          setMessages(mapped);
          const latestWithLatency = [...mapped]
            .reverse()
            .find((m) => m.latency_ms != null);
          if (latestWithLatency?.latency_ms) {
            setLastLatencyMs(latestWithLatency.latency_ms);
          }
          if (latestWithLatency?.engine) {
            setLastEngine(latestWithLatency.engine);
          }
        }
      } catch (err) {
        console.error("Failed to initialize AI assistant:", err);
      }
    };
    void init();
  }, [refreshContextSummary]);

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  const handleSend = async (messageText?: string) => {
    const textToSend = (messageText || input).trim();
    if (!textToSend || loading) return;

    if (!messageText) setInput("");
    const nowTs = formatTimestamp(new Date().toISOString());

    setMessages((prev) => [
      ...prev,
      { user: textToSend, ai: "...", timestamp: nowTs },
    ]);
    setLoading(true);

    try {
      const response = await aiApi.chat({ message: textToSend });
      if (response.latency_ms != null) setLastLatencyMs(response.latency_ms);
      if (response.engine) setLastEngine(response.engine);

      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = {
          user: response.user,
          ai: response.ai,
          engine: response.engine,
          latency_ms: response.latency_ms,
          suggested_followups: response.suggested_followups,
          timestamp: nowTs,
        };
        return next;
      });
      void refreshContextSummary();
    } catch (error: any) {
      const errorMsg =
        error?.message ||
        "Encountered an issue processing your request. Please try again.";
      setMessages((prev) => {
        const next = [...prev];
        next[next.length - 1] = {
          user: textToSend,
          ai: `⚠️ ${errorMsg}`,
          timestamp: nowTs,
        };
        return next;
      });
    } finally {
      setLoading(false);
    }
  };

  const handleGenerateReport = async () => {
    if (loading || reportLoading) return;
    setReportLoading(true);
    const nowTs = formatTimestamp(new Date().toISOString());
    try {
      const report = await aiApi.generateReport();
      const markdown = [
        `### 📊 ${report.title || "Department Performance Report"}`,
        "",
        report.summary,
        "",
        "#### Key Recommendations",
        ...report.recommendations.map((rec, i) => `${i + 1}. ${rec}`),
      ].join("\n");
      setMessages((prev) => [
        ...prev,
        {
          user: "Generate live department performance report",
          ai: markdown,
          engine: "Live Analytics Engine",
          timestamp: nowTs,
          suggested_followups: [
            "Which goals are at risk or behind schedule?",
            "Show all overdue tasks and milestones",
          ],
        },
      ]);
      void refreshContextSummary();
    } catch (error: any) {
      setMessages((prev) => [
        ...prev,
        {
          user: "Generate live department performance report",
          ai: `⚠️ ${error?.message || "Could not generate live report."}`,
          timestamp: nowTs,
        },
      ]);
    } finally {
      setReportLoading(false);
    }
  };

  const handleClear = async () => {
    try {
      await aiApi.clearHistory();
    } catch (err) {
      console.error("Failed to clear chat history from backend:", err);
    }
    setMessages([
      {
        user: "",
        ai: "Conversation cleared. Ready for new queries across your tasks, department goals, approvals, and calendar.",
        timestamp: formatTimestamp(new Date().toISOString()),
      },
    ]);
  };

  const handleCopy = async (content: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedIndex(idx);
      setTimeout(() => setCopiedIndex(null), 1500);
    } catch {
      // Clipboard blocked in non-HTTPS contexts
    }
  };

  const quickPrompts = useMemo(() => {
    if (isManager) {
      return [
        {
          label: "Daily Executive Brief",
          query: "Give me my daily briefing across tasks, goals, and approvals.",
        },
        {
          label: "At-Risk Goals & Milestones",
          query: "Which department goals are at risk or have overdue milestones?",
        },
        {
          label: "Faculty Workload Balance",
          query: "Show faculty workload distribution and capacity.",
        },
        {
          label: "Pending Approvals & Proposals",
          query: "What approvals and faculty goal proposals need review?",
        },
        {
          label: "Upcoming Calendar & Deadlines",
          query: "What upcoming events and deadlines are scheduled?",
        },
      ];
    }
    return [
      {
        label: "Daily Briefing",
        query: "Give me my daily briefing for today.",
      },
      {
        label: "Tasks Due Today & Tomorrow",
        query: "Show my tasks due today and tomorrow.",
      },
      {
        label: "My Assigned Goals",
        query: "Show department goals and milestones assigned to me.",
      },
      {
        label: "Draft a Goal Proposal",
        query: "Help me draft a goal proposal with 4 milestones for a student technical workshop.",
      },
      {
        label: "Unread Notifications",
        query: "Summarize my unread notifications.",
      },
    ];
  }, [isManager]);

  const deptDisplay = contextSummary?.department_name || "Department Portal";
  const engineDisplay =
    lastEngine ||
    contextSummary?.active_engine ||
    "Local Context Intelligence Engine";

  return (
    <div className="p-4 sm:p-6 max-w-7xl mx-auto space-y-6 font-sans">
      {/* HEADER BANNER */}
      <div className="bg-gradient-to-r from-[#1E1B4B] via-[#312E81] to-[#4338CA] rounded-2xl p-6 text-white shadow-xl flex flex-col md:flex-row justify-between items-start md:items-center gap-4 relative overflow-hidden">
        <div className="absolute top-0 right-0 w-96 h-96 bg-purple-500/10 rounded-full filter blur-3xl pointer-events-none" />

        <div className="z-10 flex items-center gap-4">
          <div className="w-14 h-14 rounded-2xl bg-white/10 backdrop-blur-md border border-white/20 flex items-center justify-center text-white shadow-inner shrink-0">
            <Bot size={26} />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight">
                HiéraSync AI Assistant
              </h1>
              <span className="bg-emerald-500/20 text-emerald-200 text-xs font-semibold px-2.5 py-0.5 rounded-full border border-emerald-400/30 flex items-center gap-1.5">
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                {engineDisplay}
              </span>
            </div>
            <p className="text-indigo-200 text-sm mt-1">
              Live Department Intelligence across Tasks, Goals, Proposals & Calendar •{" "}
              <span className="font-semibold text-white">{deptDisplay}</span>
            </p>
          </div>
        </div>

        <div className="z-10 flex flex-wrap items-center gap-2.5">
          <button
            type="button"
            onClick={handleGenerateReport}
            disabled={loading || reportLoading}
            className="flex items-center gap-2 bg-white/15 hover:bg-white/25 text-white text-xs font-semibold px-4 py-2 rounded-xl transition border border-white/20 backdrop-blur-sm disabled:opacity-50"
          >
            <FileBarChart2 size={14} />
            <span>{reportLoading ? "Generating..." : "Live Report"}</span>
          </button>
          <button
            type="button"
            onClick={handleClear}
            className="flex items-center gap-2 bg-white/10 hover:bg-white/20 text-white text-xs font-semibold px-4 py-2 rounded-xl transition border border-white/15 backdrop-blur-sm"
          >
            <Trash2 size={14} />
            <span>Clear Chat</span>
          </button>
        </div>
      </div>

      {/* MAIN LAYOUT GRID */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* LEFT/CENTER CHAT AREA (3 COLS) */}
        <div className="lg:col-span-3 flex flex-col bg-white rounded-2xl border border-gray-200 shadow-sm overflow-hidden h-[700px]">
          {/* QUICK PROMPT CHIPS BANNER */}
          <div className="p-3.5 bg-slate-50 border-b border-gray-100 flex items-center gap-2 overflow-x-auto">
            <span className="text-xs font-bold text-gray-500 flex items-center gap-1 shrink-0 uppercase tracking-wider">
              <Lightbulb size={13} className="text-amber-500" /> Quick Prompts:
            </span>
            <div className="flex items-center gap-2">
              {quickPrompts.map((chip, index) => (
                <button
                  key={index}
                  type="button"
                  onClick={() => handleSend(chip.query)}
                  disabled={loading}
                  className="whitespace-nowrap text-xs font-medium bg-white hover:bg-indigo-50 hover:text-indigo-600 hover:border-indigo-200 text-gray-700 px-3.5 py-1.5 rounded-full border border-gray-200 transition shadow-2xs flex items-center gap-1.5 disabled:opacity-50"
                >
                  <span>{chip.label}</span>
                  <ArrowRight size={11} className="text-gray-400" />
                </button>
              ))}
            </div>
          </div>

          {/* MESSAGES STREAM */}
          <div className="flex-1 p-5 sm:p-6 overflow-y-auto space-y-5 bg-[#FAFBFD]">
            {messages.map((msg, index) => {
              const isLast = index === messages.length - 1;
              return (
                <div key={index} className="space-y-3">
                  {/* User Message */}
                  {msg.user && (
                    <div className="flex flex-col items-end">
                      <div className="bg-[#4338CA] text-white rounded-2xl rounded-tr-xs px-5 py-3 max-w-[80%] shadow-sm text-sm font-medium leading-relaxed whitespace-pre-wrap">
                        {msg.user}
                      </div>
                      {msg.timestamp && (
                        <span className="text-[10px] text-gray-400 mt-1 mr-1">
                          {msg.timestamp}
                        </span>
                      )}
                    </div>
                  )}

                  {/* AI Message */}
                  <div className="flex justify-start items-start gap-3">
                    <div className="w-8 h-8 rounded-xl bg-gradient-to-tr from-indigo-600 to-purple-600 text-white flex items-center justify-center text-xs shadow-xs shrink-0 mt-0.5">
                      <Sparkles className="w-4 h-4" />
                    </div>
                    <div className="flex flex-col max-w-[88%] flex-1">
                      <div className="bg-white border border-gray-200/80 text-gray-800 rounded-2xl rounded-tl-xs p-4 shadow-xs text-sm leading-relaxed">
                        {msg.ai === "..." ? (
                          <div className="flex items-center gap-2 text-indigo-600 py-1 font-medium">
                            <span className="w-2 h-2 rounded-full bg-indigo-600 animate-bounce" />
                            <span className="w-2 h-2 rounded-full bg-indigo-600 animate-bounce [animation-delay:0.2s]" />
                            <span className="w-2 h-2 rounded-full bg-indigo-600 animate-bounce [animation-delay:0.4s]" />
                            <span className="text-xs text-gray-500 ml-2">
                              Analyzing live tasks, department goals & calendar...
                            </span>
                          </div>
                        ) : (
                          <MarkdownRenderer content={msg.ai} />
                        )}
                      </div>

                      {msg.ai !== "..." && (
                        <div className="flex flex-wrap items-center justify-between gap-2 mt-1.5 ml-1">
                          <div className="flex flex-wrap items-center gap-2 text-[10px] text-gray-400">
                            {msg.timestamp && <span>{msg.timestamp}</span>}
                            {msg.engine && (
                              <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 font-semibold">
                                {msg.engine}
                              </span>
                            )}
                            {msg.latency_ms != null && (
                              <span>{msg.latency_ms} ms</span>
                            )}
                          </div>

                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleCopy(msg.ai, index)}
                              className="inline-flex items-center gap-1 text-[11px] font-semibold text-gray-500 hover:text-indigo-600 px-2 py-0.5 rounded hover:bg-slate-100"
                            >
                              {copiedIndex === index ? (
                                <>
                                  <Check size={12} className="text-emerald-600" />
                                  Copied
                                </>
                              ) : (
                                <>
                                  <Copy size={12} /> Copy
                                </>
                              )}
                            </button>
                            {msg.user && (
                              <button
                                type="button"
                                disabled={loading}
                                onClick={() => handleSend(msg.user)}
                                className="inline-flex items-center gap-1 text-[11px] font-semibold text-gray-500 hover:text-indigo-600 px-2 py-0.5 rounded hover:bg-slate-100 disabled:opacity-40"
                              >
                                <RefreshCw size={11} /> Retry
                              </button>
                            )}
                          </div>
                        </div>
                      )}

                      {/* Clickable Follow-up Suggestions */}
                      {isLast &&
                        msg.ai !== "..." &&
                        msg.suggested_followups &&
                        msg.suggested_followups.length > 0 && (
                          <div className="mt-2.5 flex flex-wrap gap-1.5">
                            {msg.suggested_followups.map((followup, fIdx) => (
                              <button
                                key={fIdx}
                                type="button"
                                disabled={loading}
                                onClick={() => handleSend(followup)}
                                className="text-xs font-medium px-3 py-1 rounded-full bg-indigo-50/80 hover:bg-indigo-100 text-indigo-700 border border-indigo-200/80 transition disabled:opacity-50"
                              >
                                {followup}
                              </button>
                            ))}
                          </div>
                        )}
                    </div>
                  </div>
                </div>
              );
            })}
            <div ref={messagesEndRef} />
          </div>

          {/* MULTI-LINE COMPOSER BAR */}
          <div className="p-4 bg-white border-t border-gray-100 flex items-end gap-3">
            <textarea
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && !e.shiftKey) {
                  e.preventDefault();
                  void handleSend();
                }
              }}
              placeholder="Ask HiéraSync AI about goals, milestones, tasks, faculty workload, approvals, or schedule... (Shift+Enter for newline)"
              disabled={loading}
              className="flex-1 bg-gray-50 hover:bg-gray-100/70 focus:bg-white border border-gray-200 focus:border-indigo-500 rounded-xl px-4 py-3 text-sm outline-none transition focus:ring-4 focus:ring-indigo-500/10 text-gray-800 placeholder-gray-400 font-medium resize-none max-h-32"
            />
            <button
              type="button"
              onClick={() => handleSend()}
              disabled={loading || !input.trim()}
              className="bg-[#4338CA] hover:bg-[#3730A3] disabled:opacity-50 text-white p-3.5 rounded-xl shadow-md shadow-indigo-500/20 transition flex items-center justify-center shrink-0 cursor-pointer"
            >
              <Send size={16} />
            </button>
          </div>
        </div>

        {/* RIGHT SIDEBAR: LIVE PULSE, TELEMETRY & CONTEXT (1 COL) */}
        <div className="space-y-5">
          {/* LIVE WORKSPACE PULSE */}
          <div className="bg-white rounded-2xl border border-gray-200 p-5 shadow-xs space-y-3.5">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold text-gray-400 uppercase tracking-wider flex items-center gap-2">
                <Activity size={14} className="text-indigo-600" /> Live Workspace Pulse
              </h3>
              <button
                type="button"
                onClick={() => void refreshContextSummary()}
                title="Refresh metrics"
                className="text-gray-400 hover:text-indigo-600 p-1 rounded"
              >
                <RefreshCw size={12} />
              </button>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <button
                type="button"
                onClick={() => handleSend("Show my pending tasks")}
                className="text-left p-2.5 rounded-xl bg-slate-50 hover:bg-indigo-50 border border-slate-200/80 transition"
              >
                <div className="text-[11px] text-slate-500">My Open Tasks</div>
                <div className="text-lg font-extrabold text-slate-900">
                  {contextSummary?.my_open_tasks ?? "—"}
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleSend("Show all overdue tasks and high risk items")}
                className="text-left p-2.5 rounded-xl bg-rose-50/60 hover:bg-rose-50 border border-rose-200/70 transition"
              >
                <div className="text-[11px] text-rose-700 flex items-center gap-1">
                  <AlertTriangle size={11} /> Overdue Tasks
                </div>
                <div className="text-lg font-extrabold text-rose-700">
                  {contextSummary?.overdue_tasks ?? "—"}
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleSend("Show department goals and milestone progress")}
                className="text-left p-2.5 rounded-xl bg-indigo-50/50 hover:bg-indigo-50 border border-indigo-200/70 transition"
              >
                <div className="text-[11px] text-indigo-700 flex items-center gap-1">
                  <Target size={11} /> Active Goals
                </div>
                <div className="text-lg font-extrabold text-indigo-700">
                  {contextSummary?.active_goals ?? "—"}
                  {(contextSummary?.at_risk_goals ?? 0) > 0 && (
                    <span className="ml-1.5 text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800">
                      {contextSummary?.at_risk_goals} risk
                    </span>
                  )}
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleSend("What approvals and proposals are pending review?")}
                className="text-left p-2.5 rounded-xl bg-amber-50/60 hover:bg-amber-50 border border-amber-200/70 transition"
              >
                <div className="text-[11px] text-amber-800">Pending Reviews</div>
                <div className="text-lg font-extrabold text-amber-800">
                  {(contextSummary?.pending_approvals ?? 0) +
                    (contextSummary?.pending_proposals ?? 0)}
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleSend("What upcoming events and deadlines are scheduled?")}
                className="text-left p-2.5 rounded-xl bg-slate-50 hover:bg-indigo-50 border border-slate-200/80 transition"
              >
                <div className="text-[11px] text-slate-500 flex items-center gap-1">
                  <Calendar size={11} /> Upcoming Events
                </div>
                <div className="text-lg font-extrabold text-slate-900">
                  {contextSummary?.upcoming_events ?? "—"}
                </div>
              </button>

              <button
                type="button"
                onClick={() => handleSend("Summarize my unread notifications")}
                className="text-left p-2.5 rounded-xl bg-slate-50 hover:bg-indigo-50 border border-slate-200/80 transition"
              >
                <div className="text-[11px] text-slate-500 flex items-center gap-1">
                  <Bell size={11} /> Unread Alerts
                </div>
                <div className="text-lg font-extrabold text-slate-900">
                  {contextSummary?.unread_notifications ?? "—"}
                </div>
              </button>
            </div>
          </div>

          {/* MODEL STATUS CARD */}
          <div className="bg-white rounded-2xl border border-gray-200 p-5 shadow-xs space-y-3.5">
            <h3 className="text-xs font-bold text-gray-400 uppercase tracking-wider flex items-center gap-2">
              <Zap size={14} className="text-amber-500" /> System Telemetry
            </h3>

            <div className="space-y-3">
              <div className="flex items-center justify-between text-xs gap-2">
                <span className="text-gray-500">AI Engine</span>
                <span className="font-semibold text-gray-800 text-right truncate">
                  {engineDisplay}
                </span>
              </div>

              <div className="flex items-center justify-between text-xs">
                <span className="text-gray-500 flex items-center gap-1.5">
                  <CheckCircle2 size={13} className="text-emerald-500" /> Data Sync
                </span>
                <span className="font-semibold text-emerald-600 bg-emerald-50 px-2 py-0.5 rounded-md">
                  Live Scoped
                </span>
              </div>

              <div className="flex items-center justify-between text-xs">
                <span className="text-gray-500">Last Response</span>
                <span className="font-semibold text-gray-800">
                  {lastLatencyMs != null ? `${lastLatencyMs} ms` : "Ready"}
                </span>
              </div>

              <div className="flex items-center justify-between text-xs">
                <span className="text-gray-500 flex items-center gap-1.5">
                  <ShieldCheck size={13} className="text-purple-500" /> Access Scope
                </span>
                <span className="font-semibold text-gray-800">{normalizedRole}</span>
              </div>
            </div>
          </div>

          {/* ACTIVE USER CONTEXT CARD */}
          <div className="bg-gradient-to-br from-indigo-50 to-purple-50 rounded-2xl border border-indigo-100 p-5 shadow-xs space-y-2.5">
            <h3 className="text-xs font-bold text-indigo-900 uppercase tracking-wider flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-indigo-600" /> User Context
            </h3>

            <div className="text-xs space-y-1.5 text-indigo-950">
              <p>
                <strong>Name:</strong> {user?.name || "Member"}
              </p>
              <p>
                <strong>Role:</strong>{" "}
                <span className="bg-indigo-200/60 text-indigo-900 px-2 py-0.5 rounded-md font-semibold">
                  {normalizedRole}
                </span>
              </p>
              <p>
                <strong>Department:</strong> {deptDisplay}
              </p>
              <p>
                <strong>Status:</strong> {user?.status || "ACTIVE"}
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

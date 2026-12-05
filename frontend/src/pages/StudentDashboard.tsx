import React, { useEffect, useState, useMemo } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";
import { eventsApi, tasksApi, notificationsApi } from "../api";
import {
  Calendar,
  CheckSquare,
  Bell,
  Megaphone,
  UserCheck,
  Building,
  GraduationCap,
  Clock,
  MapPin,
  RefreshCw,
  AlertCircle,
  ChevronRight,
  ShieldCheck,
  CheckCircle2,
  CalendarDays,
  ListTodo
} from "lucide-react";
import { EventResponse, TaskResponse, NotificationResponse } from "../types";
import { getNotificationTargetUrl } from "../utils/notificationNavigation";
import "./Dashboard.css";

export default function StudentDashboard() {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [events, setEvents] = useState<EventResponse[]>([]);
  const [tasks, setTasks] = useState<TaskResponse[]>([]);
  const [notifications, setNotifications] = useState<NotificationResponse[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [selectedEvent, setSelectedEvent] = useState<EventResponse | null>(null);
  const [selectedTask, setSelectedTask] = useState<TaskResponse | null>(null);

  const fetchData = async () => {
    try {
      setRefreshing(true);
      const [eventsRes, tasksRes, notifsRes] = await Promise.allSettled([
        eventsApi.getAll(),
        tasksApi.getAll(),
        notificationsApi.getAll()
      ]);

      if (eventsRes.status === "fulfilled" && Array.isArray(eventsRes.value)) {
        setEvents(eventsRes.value);
      }
      if (tasksRes.status === "fulfilled" && Array.isArray(tasksRes.value)) {
        setTasks(tasksRes.value);
      }
      if (notifsRes.status === "fulfilled" && Array.isArray(notifsRes.value)) {
        setNotifications(notifsRes.value);
      }
    } catch (err) {
      console.error("Error fetching student dashboard data:", err);
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => {
    fetchData();
  }, []);

  // Filter published upcoming events relevant to department or classroom
  const upcomingEvents = useMemo(() => {
    return events
      .filter((e) => {
        const s = (e.status || "UPCOMING").toUpperCase();
        return s !== "PENDING" && s !== "REJECTED" && s !== "CANCELLED";
      })
      .slice(0, 6);
  }, [events]);

  // Classroom activities (assigned to this student rep or classroom-scoped)
  const classroomActivities = useMemo(() => {
    return tasks.slice(0, 6);
  }, [tasks]);

  // Announcements: Events categorized as Academic/Notice or notifications marked as SYSTEM_ALERT
  const announcements = useMemo(() => {
    return notifications.filter(
      (n) => n.type === "SYSTEM_ALERT" || n.type === "EVENT_ALERT" || (n.title && n.title.toLowerCase().includes("announc"))
    );
  }, [notifications]);

  // Unread notifications count
  const unreadCount = useMemo(() => {
    return notifications.filter((n) => !n.is_read).length;
  }, [notifications]);

  const handleMarkAsRead = async (id: string, e?: React.MouseEvent) => {
    e?.stopPropagation();
    try {
      await notificationsApi.markAsRead(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
    } catch (err) {
      console.error("Failed to mark notification as read", err);
    }
  };

  const handleViewNotification = async (notif: NotificationResponse, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!notif.is_read) {
      await handleMarkAsRead(notif.id);
    }
    navigate(getNotificationTargetUrl(notif, user?.role));
  };

  const handleMarkAllRead = async () => {
    try {
      await notificationsApi.markAllAsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
    } catch (err) {
      console.error("Failed to mark all as read", err);
    }
  };

  if (loading) {
    return (
      <div className="dashboard-loading" style={{ display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", minHeight: "60vh", gap: "1rem" }}>
        <RefreshCw className="animate-spin text-indigo-600" size={36} />
        <p className="text-gray-600 font-medium">Loading Student Representative Dashboard...</p>
      </div>
    );
  }

  return (
    <div className="admin-dashboard student-dashboard">
      {/* ========================================================
          HERO BANNER
      ======================================================== */}
      <section className="dashboard-hero" style={{ background: "linear-gradient(135deg, #1e1b4b 0%, #312e81 50%, #4338ca 100%)" }}>
        <div className="hero-content">
          <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "0.5rem" }}>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", padding: "0.25rem 0.75rem", borderRadius: "9999px", background: "rgba(255, 255, 255, 0.15)", fontSize: "0.75rem", fontWeight: 600, color: "#e0e7ff", textTransform: "uppercase", letterSpacing: "0.05em" }}>
              <ShieldCheck size={14} /> Classroom Representative
            </span>
            <span style={{ display: "inline-flex", alignItems: "center", gap: "0.35rem", padding: "0.25rem 0.75rem", borderRadius: "9999px", background: "rgba(255, 255, 255, 0.1)", fontSize: "0.75rem", color: "#c7d2fe" }}>
              <GraduationCap size={14} /> {user?.classroom || "AIML-3A"} • {user?.section || "Section A"}
            </span>
          </div>

          <h1 style={{ fontSize: "1.875rem", fontWeight: 700, color: "#ffffff", margin: "0.25rem 0" }}>
            Welcome back, <strong>{user?.name || "Student Representative"}</strong>
          </h1>
          <p style={{ color: "#c7d2fe", fontSize: "0.95rem", maxWidth: "600px" }}>
            Classroom activities, published department events, and official announcements synced with faculty coordinators.
          </p>

          <div className="hero-actions" style={{ display: "flex", gap: "0.75rem", marginTop: "1rem" }}>
            <button
              className="primary-action"
              onClick={() => navigate("/calendar")}
              style={{ display: "flex", alignItems: "center", gap: "0.5rem", padding: "0.6rem 1.25rem", borderRadius: "8px", fontWeight: 600, background: "#ffffff", color: "#312e81", border: "none", cursor: "pointer" }}
            >
              <Calendar size={16} /> View Events Calendar
            </button>
            <button
              className="secondary-action"
              onClick={fetchData}
              disabled={refreshing}
              style={{ display: "flex", alignItems: "center", gap: "0.5rem", padding: "0.6rem 1.25rem", borderRadius: "8px", fontWeight: 600, background: "rgba(255, 255, 255, 0.15)", color: "#ffffff", border: "1px solid rgba(255, 255, 255, 0.2)", cursor: "pointer" }}
            >
              <RefreshCw size={16} className={refreshing ? "animate-spin" : ""} /> Refresh Data
            </button>
          </div>
        </div>
      </section>

      {/* ========================================================
          SECTION 1: KPI CARDS (Real backend metrics)
      ======================================================== */}
      <section className="kpi-grid" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))", gap: "1rem", margin: "1.5rem 0" }}>
        <div className="kpi-card kpi-indigo" onClick={() => navigate("/calendar")} style={{ cursor: "pointer" }}>
          <div className="kpi-top" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <span style={{ fontSize: "0.85rem", color: "#6b7280", fontWeight: 500 }}>Upcoming Events</span>
              <strong style={{ fontSize: "1.75rem", color: "#111827", display: "block", marginTop: "0.25rem" }}>
                {upcomingEvents.length}
              </strong>
            </div>
            <div className="kpi-icon" style={{ background: "#e0e7ff", color: "#4338ca", padding: "0.5rem", borderRadius: "8px" }}>
              <CalendarDays size={22} />
            </div>
          </div>
        </div>

        <div className="kpi-card kpi-purple" onClick={() => navigate("/tasks")} style={{ cursor: "pointer" }}>
          <div className="kpi-top" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <span style={{ fontSize: "0.85rem", color: "#6b7280", fontWeight: 500 }}>Classroom Activities</span>
              <strong style={{ fontSize: "1.75rem", color: "#111827", display: "block", marginTop: "0.25rem" }}>
                {classroomActivities.length}
              </strong>
            </div>
            <div className="kpi-icon" style={{ background: "#f3e8ff", color: "#7e22ce", padding: "0.5rem", borderRadius: "8px" }}>
              <ListTodo size={22} />
            </div>
          </div>
        </div>

        <div className="kpi-card kpi-emerald" onClick={() => navigate("/notifications")} style={{ cursor: "pointer" }}>
          <div className="kpi-top" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <span style={{ fontSize: "0.85rem", color: "#6b7280", fontWeight: 500 }}>Unread Notifications</span>
              <strong style={{ fontSize: "1.75rem", color: "#111827", display: "block", marginTop: "0.25rem" }}>
                {unreadCount}
              </strong>
            </div>
            <div className="kpi-icon" style={{ background: "#d1fae5", color: "#059669", padding: "0.5rem", borderRadius: "8px" }}>
              <Bell size={22} />
            </div>
          </div>
        </div>

        <div className="kpi-card kpi-amber">
          <div className="kpi-top" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start" }}>
            <div>
              <span style={{ fontSize: "0.85rem", color: "#6b7280", fontWeight: 500 }}>Assigned Classroom</span>
              <strong style={{ fontSize: "1.25rem", color: "#111827", display: "block", marginTop: "0.25rem" }}>
                {user?.classroom || "AIML-3A"}
              </strong>
            </div>
            <div className="kpi-icon" style={{ background: "#fef3c7", color: "#d97706", padding: "0.5rem", borderRadius: "8px" }}>
              <Building size={22} />
            </div>
          </div>
        </div>
      </section>

      {/* ========================================================
          TWO-COLUMN MAIN GRID
      ======================================================== */}
      <div style={{ display: "grid", gridTemplateColumns: "2fr 1fr", gap: "1.5rem" }}>
        
        {/* LEFT COLUMN: EVENTS & CLASSROOM ACTIVITIES */}
        <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
          
          {/* SECTION 2: EVENTS CALENDAR HIGHLIGHTS */}
          <div className="dashboard-panel" style={{ background: "#ffffff", borderRadius: "12px", border: "1px solid #e5e7eb", padding: "1.25rem" }}>
            <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <div style={{ background: "#e0e7ff", color: "#4338ca", padding: "0.4rem", borderRadius: "6px" }}>
                  <Calendar size={18} />
                </div>
                <div>
                  <h2 style={{ fontSize: "1.1rem", fontWeight: 600, color: "#111827", margin: 0 }}>Upcoming Published Events</h2>
                  <p style={{ fontSize: "0.8rem", color: "#6b7280", margin: 0 }}>Approved department and classroom calendar items</p>
                </div>
              </div>
              <button
                onClick={() => navigate("/calendar")}
                style={{ display: "flex", alignItems: "center", gap: "0.25rem", fontSize: "0.85rem", color: "#4f46e5", background: "none", border: "none", cursor: "pointer", fontWeight: 500 }}
              >
                Full Calendar <ChevronRight size={14} />
              </button>
            </div>

            {upcomingEvents.length === 0 ? (
              <div style={{ padding: "2rem", textAlign: "center", color: "#6b7280", background: "#f9fafb", borderRadius: "8px" }}>
                <Calendar size={32} style={{ margin: "0 auto 0.5rem", color: "#9ca3af" }} />
                <p style={{ fontSize: "0.9rem", margin: 0 }}>No upcoming published events at this time.</p>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {upcomingEvents.map((evt) => (
                  <div
                    key={evt.id}
                    onClick={() => setSelectedEvent(evt)}
                    style={{
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "space-between",
                      padding: "0.85rem 1rem",
                      background: "#f9fafb",
                      border: "1px solid #f3f4f6",
                      borderRadius: "8px",
                      cursor: "pointer",
                      transition: "all 0.15s ease"
                    }}
                    onMouseEnter={(e) => (e.currentTarget.style.borderColor = "#c7d2fe")}
                    onMouseLeave={(e) => (e.currentTarget.style.borderColor = "#f3f4f6")}
                  >
                    <div style={{ display: "flex", alignItems: "flex-start", gap: "0.75rem" }}>
                      <div style={{ background: "#eef2ff", color: "#4338ca", padding: "0.5rem 0.75rem", borderRadius: "6px", textAlign: "center", minWidth: "55px" }}>
                        <span style={{ fontSize: "0.7rem", fontWeight: 700, display: "block", textTransform: "uppercase" }}>
                          {evt.date ? new Date(evt.date).toLocaleString("en-US", { month: "short" }) : "EVENT"}
                        </span>
                        <span style={{ fontSize: "1.1rem", fontWeight: 800, display: "block" }}>
                          {evt.date ? new Date(evt.date).getDate() : "—"}
                        </span>
                      </div>
                      <div>
                        <h4 style={{ fontSize: "0.95rem", fontWeight: 600, color: "#1f2937", margin: "0 0 0.25rem 0" }}>
                          {evt.title}
                        </h4>
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", fontSize: "0.78rem", color: "#6b7280" }}>
                          {evt.start_time && (
                            <span style={{ display: "flex", alignItems: "center", gap: "0.25rem" }}>
                              <Clock size={12} /> {evt.start_time} {evt.end_time ? `- ${evt.end_time}` : ""}
                            </span>
                          )}
                          {evt.location && (
                            <span style={{ display: "flex", alignItems: "center", gap: "0.25rem" }}>
                              <MapPin size={12} /> {evt.location}
                            </span>
                          )}
                          <span style={{ display: "flex", alignItems: "center", gap: "0.25rem" }}>
                            <UserCheck size={12} /> {evt.person || (evt as any).organizer_name || "Faculty Coordinator"}
                          </span>
                        </div>
                      </div>
                    </div>
                    <span style={{ padding: "0.2rem 0.6rem", borderRadius: "9999px", fontSize: "0.75rem", fontWeight: 600, background: "#ecfdf5", color: "#065f46" }}>
                      {evt.status || "CONFIRMED"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* SECTION 3: CLASSROOM ACTIVITIES & TASKS */}
          <div className="dashboard-panel" style={{ background: "#ffffff", borderRadius: "12px", border: "1px solid #e5e7eb", padding: "1.25rem" }}>
            <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "1rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.6rem" }}>
                <div style={{ background: "#f3e8ff", color: "#7e22ce", padding: "0.4rem", borderRadius: "6px" }}>
                  <CheckSquare size={18} />
                </div>
                <div>
                  <h2 style={{ fontSize: "1.1rem", fontWeight: 600, color: "#111827", margin: 0 }}>Classroom Activities & Responsibilities</h2>
                  <p style={{ fontSize: "0.8rem", color: "#6b7280", margin: 0 }}>Tasks assigned to you by Faculty or HOD</p>
                </div>
              </div>
              <button
                onClick={() => navigate("/tasks")}
                style={{ display: "flex", alignItems: "center", gap: "0.25rem", fontSize: "0.85rem", color: "#7e22ce", background: "none", border: "none", cursor: "pointer", fontWeight: 500 }}
              >
                All Tasks <ChevronRight size={14} />
              </button>
            </div>

            {classroomActivities.length === 0 ? (
              <div style={{ padding: "2rem", textAlign: "center", color: "#6b7280", background: "#f9fafb", borderRadius: "8px" }}>
                <CheckSquare size={32} style={{ margin: "0 auto 0.5rem", color: "#9ca3af" }} />
                <p style={{ fontSize: "0.9rem", margin: 0 }}>No active classroom tasks assigned currently.</p>
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
                {classroomActivities.map((task) => (
                  <div
                    key={task.id}
                    onClick={() => setSelectedTask(task)}
                    style={{
                      padding: "0.85rem 1rem",
                      background: "#fafafa",
                      border: "1px solid #e5e7eb",
                      borderRadius: "8px",
                      cursor: "pointer"
                    }}
                  >
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "0.35rem" }}>
                      <h4 style={{ fontSize: "0.95rem", fontWeight: 600, color: "#111827", margin: 0 }}>
                        {task.title}
                      </h4>
                      <span style={{ fontSize: "0.75rem", fontWeight: 600, padding: "0.15rem 0.5rem", borderRadius: "9999px", background: task.status === "Completed" ? "#d1fae5" : "#fef3c7", color: task.status === "Completed" ? "#065f46" : "#92400e" }}>
                        {task.status} ({task.progress || "0%"})
                      </span>
                    </div>
                    {task.description && (
                      <p style={{ fontSize: "0.82rem", color: "#4b5563", margin: "0 0 0.5rem 0", lineHeight: "1.4" }}>
                        {task.description}
                      </p>
                    )}
                    <div style={{ display: "flex", flexWrap: "wrap", gap: "0.75rem", fontSize: "0.78rem", color: "#6b7280" }}>
                      <span><strong>Deadline:</strong> {task.deadline || "None"}</span>
                      <span><strong>Priority:</strong> {task.priority}</span>
                      {task.subtasks && task.subtasks.length > 0 && (
                        <span>
                          <strong>Subtasks:</strong> {task.subtasks.filter((st) => st.completed).length}/{task.subtasks.length}
                        </span>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* RIGHT COLUMN: PROFILE, ANNOUNCEMENTS, NOTIFICATIONS */}
        <div style={{ display: "flex", flexDirection: "column", gap: "1.5rem" }}>
          
          {/* SECTION 6: REPRESENTATIVE PROFILE & CLASSROOM DETAILS */}
          <div className="dashboard-panel" style={{ background: "#ffffff", borderRadius: "12px", border: "1px solid #e5e7eb", padding: "1.25rem" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.75rem", marginBottom: "1rem" }}>
              <div style={{ width: "48px", height: "48px", borderRadius: "50%", background: "#e0e7ff", color: "#4338ca", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 700, fontSize: "1.1rem" }}>
                {user?.name ? user.name[0].toUpperCase() : "S"}
              </div>
              <div>
                <h3 style={{ fontSize: "1rem", fontWeight: 700, color: "#111827", margin: 0 }}>{user?.name}</h3>
                <p style={{ fontSize: "0.8rem", color: "#6b7280", margin: 0 }}>{user?.email}</p>
              </div>
            </div>

            <div style={{ borderTop: "1px solid #f3f4f6", paddingTop: "0.75rem", display: "flex", flexDirection: "column", gap: "0.5rem", fontSize: "0.82rem" }}>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Role:</span>
                <span style={{ fontWeight: 600, color: "#4338ca" }}>{user?.designation || "Class Representative"}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Classroom:</span>
                <span style={{ fontWeight: 600, color: "#111827" }}>{user?.classroom || "AIML-3A"}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Section:</span>
                <span style={{ fontWeight: 600, color: "#111827" }}>{user?.section || "Section A"}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Semester:</span>
                <span style={{ fontWeight: 600, color: "#111827" }}>{user?.semester || "6th Semester"}</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Department:</span>
                <span style={{ fontWeight: 600, color: "#111827" }}>AI & Machine Learning</span>
              </div>
              <div style={{ display: "flex", justifyContent: "space-between" }}>
                <span style={{ color: "#6b7280" }}>Status:</span>
                <span style={{ fontWeight: 600, color: "#059669" }}>{user?.status || "ACTIVE"}</span>
              </div>
            </div>
          </div>

          {/* SECTION 4: ANNOUNCEMENTS */}
          <div className="dashboard-panel" style={{ background: "#ffffff", borderRadius: "12px", border: "1px solid #e5e7eb", padding: "1.25rem" }}>
            <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <Megaphone size={18} style={{ color: "#d97706" }} />
                <h3 style={{ fontSize: "1rem", fontWeight: 600, color: "#111827", margin: 0 }}>Announcements</h3>
              </div>
              <span style={{ fontSize: "0.75rem", background: "#fef3c7", color: "#b45309", padding: "0.15rem 0.5rem", borderRadius: "9999px", fontWeight: 600 }}>
                {announcements.length}
              </span>
            </div>

            {announcements.length === 0 ? (
              <p style={{ fontSize: "0.82rem", color: "#6b7280", margin: "0.5rem 0" }}>No official announcements posted.</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem" }}>
                {announcements.slice(0, 4).map((ann) => (
                  <div key={ann.id} style={{ padding: "0.65rem", background: "#fffbeb", borderRadius: "6px", border: "1px solid #fef3c7" }}>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.35rem", marginBottom: "0.2rem" }}>
                      <AlertCircle size={13} style={{ color: "#d97706" }} />
                      <strong style={{ fontSize: "0.82rem", color: "#92400e" }}>{ann.title}</strong>
                    </div>
                    <p style={{ fontSize: "0.78rem", color: "#78350f", margin: 0 }}>{ann.message}</p>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* SECTION 5: NOTIFICATIONS */}
          <div className="dashboard-panel" style={{ background: "#ffffff", borderRadius: "12px", border: "1px solid #e5e7eb", padding: "1.25rem" }}>
            <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: "0.75rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
                <Bell size={18} style={{ color: "#4f46e5" }} />
                <h3 style={{ fontSize: "1rem", fontWeight: 600, color: "#111827", margin: 0 }}>Notifications</h3>
              </div>
              <div style={{ display: "flex", alignItems: "center", gap: "0.75rem" }}>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={handleMarkAllRead}
                    style={{ fontSize: "0.75rem", color: "#4f46e5", background: "none", border: "none", cursor: "pointer", fontWeight: 600 }}
                  >
                    Mark all read
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => navigate("/notifications")}
                  style={{ fontSize: "0.75rem", color: "#6b7280", background: "none", border: "none", cursor: "pointer", fontWeight: 600 }}
                >
                  View All
                </button>
              </div>
            </div>

            {notifications.length === 0 ? (
              <p style={{ fontSize: "0.82rem", color: "#6b7280", margin: "0.5rem 0" }}>No notifications at this time.</p>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: "0.5rem", maxHeight: "280px", overflowY: "auto" }}>
                {notifications.slice(0, 6).map((notif) => (
                  <div
                    key={notif.id}
                    onClick={(e) => handleViewNotification(notif, e)}
                    style={{
                      padding: "0.65rem",
                      borderRadius: "6px",
                      background: notif.is_read ? "#f9fafb" : "#eef2ff",
                      border: notif.is_read ? "1px solid #f3f4f6" : "1px solid #c7d2fe",
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "flex-start",
                      gap: "0.5rem",
                      cursor: "pointer"
                    }}
                  >
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <strong style={{ fontSize: "0.82rem", color: "#111827", display: "block" }}>{notif.title}</strong>
                      <p style={{ fontSize: "0.78rem", color: "#4b5563", margin: "0.15rem 0 0 0" }}>{notif.message}</p>
                    </div>
                    <div style={{ display: "flex", alignItems: "center", gap: "0.25rem", flexShrink: 0 }}>
                      <button
                        type="button"
                        onClick={(e) => handleViewNotification(notif, e)}
                        style={{ fontSize: "0.72rem", color: "#4338ca", background: "#ffffff", border: "1px solid #c7d2fe", borderRadius: "6px", cursor: "pointer", padding: "0.2rem 0.5rem", fontWeight: 600 }}
                      >
                        View
                      </button>
                      {!notif.is_read && (
                        <button
                          type="button"
                          title="Mark as read"
                          onClick={(e) => handleMarkAsRead(notif.id, e)}
                          style={{ background: "none", border: "none", color: "#4f46e5", cursor: "pointer", padding: "0.2rem" }}
                        >
                          <CheckCircle2 size={16} />
                        </button>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

        </div>
      </div>

      {/* ========================================================
          MODALS FOR EVENT & TASK DETAILS
      ======================================================== */}
      {selectedEvent && (
        <div
          style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 9999 }}
          onClick={() => setSelectedEvent(null)}
        >
          <div
            style={{ background: "#ffffff", borderRadius: "12px", maxWidth: "520px", width: "90%", padding: "1.5rem", boxShadow: "0 20px 25px -5px rgba(0,0,0,0.2)" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1rem" }}>
              <div>
                <span style={{ fontSize: "0.75rem", fontWeight: 700, color: "#4338ca", textTransform: "uppercase" }}>
                  {selectedEvent.type || "Event"}
                </span>
                <h3 style={{ fontSize: "1.25rem", fontWeight: 700, color: "#111827", margin: "0.25rem 0 0 0" }}>
                  {selectedEvent.title}
                </h3>
              </div>
              <button
                onClick={() => setSelectedEvent(null)}
                style={{ background: "#f3f4f6", border: "none", borderRadius: "6px", padding: "0.35rem 0.65rem", cursor: "pointer", fontWeight: 600 }}
              >
                ✕
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", fontSize: "0.875rem", color: "#374151", marginBottom: "1.25rem" }}>
              <div><strong>Date:</strong> {selectedEvent.date || selectedEvent.start_date || "To be announced"}</div>
              {selectedEvent.start_time && (
                <div><strong>Time:</strong> {selectedEvent.start_time} {selectedEvent.end_time ? `- ${selectedEvent.end_time}` : ""}</div>
              )}
              {selectedEvent.location && <div><strong>Venue:</strong> {selectedEvent.location}</div>}
              <div><strong>Organizer:</strong> {selectedEvent.person || (selectedEvent as any).organizer_name || "Department Faculty"}</div>
              {selectedEvent.description && (
                <div style={{ marginTop: "0.5rem", padding: "0.75rem", background: "#f9fafb", borderRadius: "6px", border: "1px solid #f3f4f6" }}>
                  <p style={{ margin: 0, lineHeight: 1.5 }}>{selectedEvent.description}</p>
                </div>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
              <button
                onClick={() => setSelectedEvent(null)}
                style={{ padding: "0.5rem 1rem", borderRadius: "6px", background: "#f3f4f6", border: "none", cursor: "pointer", fontWeight: 500 }}
              >
                Close
              </button>
              <button
                onClick={() => {
                  setSelectedEvent(null);
                  navigate("/calendar");
                }}
                style={{ padding: "0.5rem 1rem", borderRadius: "6px", background: "#4f46e5", color: "#ffffff", border: "none", cursor: "pointer", fontWeight: 600 }}
              >
                Open in Calendar
              </button>
            </div>
          </div>
        </div>
      )}

      {selectedTask && (
        <div
          style={{ position: "fixed", inset: 0, background: "rgba(0,0,0,0.5)", display: "flex", alignItems: "center", justifyContent: "center", zIndex: 9999 }}
          onClick={() => setSelectedTask(null)}
        >
          <div
            style={{ background: "#ffffff", borderRadius: "12px", maxWidth: "520px", width: "90%", padding: "1.5rem", boxShadow: "0 20px 25px -5px rgba(0,0,0,0.2)" }}
            onClick={(e) => e.stopPropagation()}
          >
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", marginBottom: "1rem" }}>
              <div>
                <span style={{ fontSize: "0.75rem", fontWeight: 700, color: "#7e22ce", textTransform: "uppercase" }}>
                  Classroom Activity
                </span>
                <h3 style={{ fontSize: "1.25rem", fontWeight: 700, color: "#111827", margin: "0.25rem 0 0 0" }}>
                  {selectedTask.title}
                </h3>
              </div>
              <button
                onClick={() => setSelectedTask(null)}
                style={{ background: "#f3f4f6", border: "none", borderRadius: "6px", padding: "0.35rem 0.65rem", cursor: "pointer", fontWeight: 600 }}
              >
                ✕
              </button>
            </div>

            <div style={{ display: "flex", flexDirection: "column", gap: "0.6rem", fontSize: "0.875rem", color: "#374151", marginBottom: "1.25rem" }}>
              <div><strong>Status:</strong> {selectedTask.status} ({selectedTask.progress || "0%"})</div>
              <div><strong>Deadline:</strong> {selectedTask.deadline} {selectedTask.deadline_time || ""}</div>
              <div><strong>Assigned To:</strong> {selectedTask.assigned}</div>
              {selectedTask.description && (
                <div style={{ marginTop: "0.5rem", padding: "0.75rem", background: "#f9fafb", borderRadius: "6px", border: "1px solid #f3f4f6" }}>
                  <p style={{ margin: 0, lineHeight: 1.5 }}>{selectedTask.description}</p>
                </div>
              )}
              {selectedTask.subtasks && selectedTask.subtasks.length > 0 && (
                <div style={{ marginTop: "0.5rem" }}>
                  <strong>Checklist:</strong>
                  <ul style={{ margin: "0.35rem 0 0 1.25rem", padding: 0 }}>
                    {selectedTask.subtasks.map((st) => (
                      <li key={st.id} style={{ color: st.completed ? "#059669" : "#4b5563" }}>
                        {st.completed ? "✓ " : "○ "} {st.title}
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>

            <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.75rem" }}>
              <button
                onClick={() => setSelectedTask(null)}
                style={{ padding: "0.5rem 1rem", borderRadius: "6px", background: "#f3f4f6", border: "none", cursor: "pointer", fontWeight: 500 }}
              >
                Close
              </button>
              <button
                onClick={() => {
                  setSelectedTask(null);
                  navigate("/tasks");
                }}
                style={{ padding: "0.5rem 1rem", borderRadius: "6px", background: "#7e22ce", color: "#ffffff", border: "none", cursor: "pointer", fontWeight: 600 }}
              >
                Open in Tasks
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { eventsApi, employeesApi, aiApi } from "../api";
import { EventResponse, EmployeeResponse, InstitutionalCalendarUploadResponse } from "../types";
import { institutionalCalendarApi } from "../api/institutionalCalendar";
import { CalendarReviewModal } from "../components/calendar/CalendarReviewModal";
import { useAuth } from "../contexts/AuthContext";

import FullCalendar from "@fullcalendar/react";
import dayGridPlugin from "@fullcalendar/daygrid";
import timeGridPlugin from "@fullcalendar/timegrid";
import interactionPlugin from "@fullcalendar/interaction";

import "./CalendarPage.css";

type ActivityType =
  | "Academic"
  | "Meeting"
  | "Workshop"
  | "Department Activity"
  | "Research";

interface FormState {
  title: string;
  date: string;
  type: ActivityType;
  person: string;
  description: string;
  location: string;
}

const emptyForm: FormState = {
  title: "",
  date: "",
  type: "Academic",
  person: "",
  description: "",
  location: "",
};

const typeIcons: Record<ActivityType, string> = {
  Academic: "📚",
  Meeting: "👥",
  Workshop: "🎓",
  "Department Activity": "🏫",
  Research: "🔬",
};

const typeClass: Record<ActivityType, string> = {
  Academic: "academic",
  Meeting: "meeting",
  Workshop: "workshop",
  "Department Activity": "department",
  Research: "research",
};

export default function CalendarPage() {
  const { user } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();
  const [events, setEvents] = useState<EventResponse[]>([]);
  const [facultyList, setFacultyList] = useState<EmployeeResponse[]>([]);

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const [showCreate, setShowCreate] = useState(false);
  const [uploadingPdf, setUploadingPdf] = useState(false);
  const [draftData, setDraftData] = useState<InstitutionalCalendarUploadResponse | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [selectedEvent, setSelectedEvent] = useState<EventResponse | null>(null);

  const [, setSelectedDate] = useState("");
  const [deleting, setDeleting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [, setAiMessage] = useState(
    "Your academic schedule is organized. I can help identify upcoming deadlines and overloaded days."
  );

  const [form, setForm] = useState<FormState>(emptyForm);
  const [editEventId, setEditEventId] = useState<string | null>(null);

  const isHodOrAdmin = useMemo(() => {
    const role = (user?.role || localStorage.getItem("role") || "").toUpperCase();
    return role.includes("ADMIN") || role.includes("HOD") || role.includes("HEAD");
  }, [user?.role]);

  // Check if current user has permission to edit or drag a specific event
  const canUserManageEvent = (evt: EventResponse): boolean => {
    if (!user) return false;
    if (isHodOrAdmin) return true;
    // Original creator/owner
    if (evt.creator_id && evt.creator_id === user.id) return true;
    return false;
  };

  useEffect(() => {
    loadCalendar();
  }, []);

  useEffect(() => {
    if (loading || events.length === 0) return;
    const eventId = searchParams.get("eventId");
    const q = searchParams.get("q");
    if (!eventId && !q) return;

    const match = eventId
      ? events.find((e) => String(e.id) === String(eventId))
      : events.find((e) => (e.title || "").toLowerCase() === (q || "").toLowerCase()) ||
        events.find((e) => (e.title || "").toLowerCase().includes((q || "").toLowerCase()));

    if (match) {
      setSelectedEvent(match);
    }
    setSearchParams({}, { replace: true });
  }, [loading, events, searchParams, setSearchParams]);

  /* =========================================================
     LOAD CALENDAR
  ========================================================= */

  const loadCalendar = async () => {
    try {
      setLoading(true);
      setError("");

      const [eventData, facultyData] = await Promise.all([
        eventsApi.getAll(),
        employeesApi.getAll(),
      ]);

      setEvents(eventData);
      setFacultyList(facultyData);

      try {
        const insight = await aiApi.getCalendarInsights();
        if (insight?.message) {
          setAiMessage(insight.message);
        }
      } catch {
        // AI is optional
      }
    } catch (err: any) {
      setError(err?.message || "Unable to load calendar data.");
    } finally {
      setLoading(false);
    }
  };

  /* =========================================================
     CREATE / EDIT MODAL
  ========================================================= */

  const openCreateModal = (date = "") => {
    setSelectedDate(date);
    setIsEditing(false);
    setEditEventId(null);
    setForm({
      ...emptyForm,
      date,
      person: (!isHodOrAdmin && user?.name) ? user.name : "",
    });
    setShowCreate(true);
  };

  const openEditModal = (event: EventResponse) => {
    if (!canUserManageEvent(event)) {
      alert("You are not authorized to edit this activity.");
      return;
    }
    setIsEditing(true);
    setEditEventId(event.id);
    setForm({
      title: event.title || "",
      date: (event.date || event.start_date || "").slice(0, 10),
      type: (event.type as ActivityType) || "Academic",
      person: event.person || "",
      description: event.description || "",
      location: event.location || "",
    });
    setSelectedEvent(null);
    setShowCreate(true);
  };

  const handleDateClick = (info: any) => {
    openCreateModal(info.dateStr);
  };

  /* =========================================================
     EVENT CLICK
  ========================================================= */

  const handleEventClick = (info: any) => {
    const id = String(info.event.id);
    const event = events.find((item) => String(item.id) === id);
    if (event) {
      setSelectedEvent(event);
    }
  };

  /* =========================================================
     DRAG-AND-DROP RESCHEDULING
  ========================================================= */

  const handleEventDrop = async (info: any) => {
    const eventId = String(info.event.id);
    const targetEvent = events.find((e) => String(e.id) === eventId);

    if (!targetEvent) {
      info.revert();
      return;
    }

    if (!canUserManageEvent(targetEvent)) {
      alert("Permission denied: You can only reschedule activities you created, or activities within your department scope.");
      info.revert();
      return;
    }

    const newDateStr = info.event.startStr.slice(0, 10);
    const oldDateStr = (targetEvent.date || targetEvent.start_date || "").slice(0, 10);

    if (newDateStr === oldDateStr) return;

    try {
      // Backend automatically computes shifted end_date/deadline by the exact day delta,
      // handles HOD re-approval workflow if non-HOD/Admin creator reschedules an approved event,
      // and records the audit log with previous/new dates.
      const updated = await eventsApi.update(eventId, {
        date: newDateStr,
        start_date: newDateStr,
        reschedule_reason: `Rescheduled via calendar drag-and-drop from ${oldDateStr} to ${newDateStr}`,
      });

      setEvents((prev) =>
        prev.map((evt) => (String(evt.id) === eventId ? updated : evt))
      );

      const isPending = (updated.status || "").toUpperCase() === "PENDING";
      if (!isHodOrAdmin && isPending) {
        alert(`Activity rescheduled to ${newDateStr}. As this activity was previously published, the date change has been submitted to your HOD for review.`);
      }
    } catch (err: any) {
      info.revert();
      alert("Failed to reschedule activity: " + (err?.message || "Unknown error"));
    }
  };

  /* =========================================================
     CREATE / UPDATE SUBMISSION
  ========================================================= */

  const handleSave = async () => {
    if (!form.title.trim()) {
      alert("Please enter activity title.");
      return;
    }

    if (!form.date) {
      alert("Please select activity date.");
      return;
    }

    if (!form.person) {
      alert("Please select responsible faculty.");
      return;
    }

    setSaving(true);
    try {
      if (isEditing && editEventId) {
        const updated = await eventsApi.update(editEventId, {
          title: form.title.trim(),
          date: form.date,
          start_date: form.date,
          type: form.type,
          person: form.person,
          description: form.description.trim(),
          location: form.location.trim(),
          reschedule_reason: "Manual edit via activity modal",
        });

        setEvents((prev) =>
          prev.map((evt) => (String(evt.id) === editEventId ? updated : evt))
        );

        setShowCreate(false);
        setIsEditing(false);
        setEditEventId(null);
        setForm(emptyForm);

        alert("Activity updated successfully!");
      } else {
        const created = await eventsApi.create({
          title: form.title.trim(),
          date: form.date,
          type: form.type,
          person: form.person,
          description: form.description.trim(),
          location: form.location.trim(),
        });

        setEvents((previous) => [...previous, created]);
        setShowCreate(false);
        setForm(emptyForm);

        if (!isHodOrAdmin) {
          alert("Activity request submitted! It has been sent to your HOD for approval.");
        } else {
          alert("Activity created successfully.");
        }
      }
    } catch (err: any) {
      alert("Failed to save activity: " + (err?.message || "Unknown error"));
    } finally {
      setSaving(false);
    }
  };

  /* =========================================================
     DELETE ACTIVITY
  ========================================================= */

  const handleDelete = async () => {
    if (!selectedEvent) return;

    if (!canUserManageEvent(selectedEvent)) {
      alert("You are not authorized to delete this activity.");
      return;
    }

    const confirmed = window.confirm(
      `Are you sure you want to delete "${selectedEvent.title}"?\n\nThis action cannot be undone.`
    );

    if (!confirmed) return;

    try {
      setDeleting(true);
      await eventsApi.delete(selectedEvent.id);

      setEvents((previous) =>
        previous.filter((event) => String(event.id) !== String(selectedEvent.id))
      );

      setSelectedEvent(null);
      alert("Activity deleted successfully.");
    } catch (err: any) {
      alert("Failed to delete activity: " + (err?.message || "Unknown error"));
    } finally {
      setDeleting(false);
    }
  };

  /* =========================================================
     FORMAT DATE HELPER
  ========================================================= */

  const formatDate = (dateStr?: string) => {
    if (!dateStr) return "";
    try {
      const parsed = new Date(dateStr);
      return parsed.toLocaleDateString("en-IN", {
        weekday: "short",
        day: "2-digit",
        month: "short",
        year: "numeric",
      });
    } catch {
      return dateStr;
    }
  };

  return (
    <div className="calendar-page">
      {/* HEADER */}
      <section className="calendar-header">
        <div>
          <div className="calendar-eyebrow">
            🏫 SBJIT NAGPUR • CSE AIML DEPARTMENT
          </div>

          <h1>Academic Workflow Calendar</h1>

          <p>
            Plan, coordinate, review and manage department activities. Drag and drop authorized items to reschedule.
          </p>
        </div>

        <div className="header-actions flex items-center gap-3">
          {isHodOrAdmin && (
            <label className="flex items-center gap-2 px-4 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl text-sm font-semibold cursor-pointer shadow transition">
              <span>??</span>
              <span>{uploadingPdf ? "Analyzing Calendar PDF..." : "Upload Academic Calendar PDF"}</span>
              <input
                type="file"
                accept=".pdf,.docx,.xlsx"
                className="hidden"
                disabled={uploadingPdf}
                onChange={async (e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  try {
                    setUploadingPdf(true);
                    const res = await institutionalCalendarApi.upload(file);
                    setDraftData(res);
                  } catch (err: any) {
                    alert("PDF extraction failed: " + (err.message || "Unknown error"));
                  } finally {
                    setUploadingPdf(false);
                    e.target.value = "";
                  }
                }}
              />
            </label>
          )}

          <button
            className="create-event-button"
            onClick={() => openCreateModal("")}
          >
            <span>+</span>
            {isHodOrAdmin ? "Create Activity" : "Submit Activity Request"}
          </button>
        </div>
      </section>

      {/* ERROR */}
      {error && (
        <div className="calendar-error">
          ⚠️ {error}
        </div>
      )}

      {/* CALENDAR BODY */}
      {loading ? (
        <div className="calendar-loading">
          <div className="loading-spinner"></div>
          <p>Loading academic calendar...</p>
        </div>
      ) : (
        <section className="calendar-panel">
          <div className="calendar-panel-header">
            <div>
              <h2>Department Calendar</h2>
              <p>
                Click a date to plan an activity • Drag authorized activities to reschedule with automatic deadline adjustment
              </p>
            </div>

            <div className="calendar-legend">
              <span>
                <i className="legend-dot academic-dot"></i>
                Academic
              </span>
              <span>
                <i className="legend-dot meeting-dot"></i>
                Meeting
              </span>
              <span>
                <i className="legend-dot workshop-dot"></i>
                Workshop
              </span>
              <span>
                <i className="legend-dot research-dot"></i>
                Research
              </span>
            </div>
          </div>

          <div className="calendar-wrapper">
            <FullCalendar
              plugins={[dayGridPlugin, timeGridPlugin, interactionPlugin]}
              initialView="dayGridMonth"
              editable={true}
              eventDurationEditable={false}
              eventStartEditable={true}
              headerToolbar={{
                left: "prev,next today",
                center: "title",
                right: "dayGridMonth,timeGridWeek,timeGridDay",
              }}
              events={events.map((evt) => {
                const isPending = (evt.status || "").toUpperCase() === "PENDING";
                const isDraggable = canUserManageEvent(evt);
                return {
                  id: String(evt.id),
                  title: isPending ? `⏳ [PENDING] ${evt.title}` : evt.title,
                  date: evt.date || evt.start_date,
                  allDay: true,
                  editable: isDraggable,
                  startEditable: isDraggable,
                  className: `fc-event-${(evt.type || "academic").toLowerCase().replace(/\s+/g, "-")} ${isPending ? "fc-event-pending" : ""} ${isDraggable ? "fc-event-draggable cursor-grab" : "fc-event-readonly cursor-default"}`,
                };
              })}
              dateClick={handleDateClick}
              eventClick={handleEventClick}
              eventDrop={handleEventDrop}
              height="auto"
            />
          </div>
        </section>
      )}

      {/* CREATE / EDIT MODAL */}
      {showCreate && (
        <div
          className="modal-overlay"
          onClick={() => setShowCreate(false)}
        >
          <div
            className="create-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="modal-header">
              <h3>
                {isEditing
                  ? "Edit Department Activity"
                  : isHodOrAdmin
                  ? "Create Department Activity"
                  : "Submit Activity for HOD Approval"}
              </h3>
              <button
                className="close-modal"
                onClick={() => setShowCreate(false)}
              >
                ×
              </button>
            </div>

            {!isHodOrAdmin && !isEditing && (
              <div className="p-3 mb-4 mx-5 bg-amber-50 border border-amber-200 rounded-lg text-amber-800 text-sm flex items-center gap-2">
                <span>ℹ️</span>
                <span>This activity will be submitted to your department HOD for review and approval before publication.</span>
              </div>
            )}

            <div className="form-group">
              <label>Activity Title *</label>
              <input
                type="text"
                placeholder="e.g. AI Workshop or Guest Lecture"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
              />
            </div>

            <div className="form-grid">
              <div className="form-group">
                <label>Date *</label>
                <input
                  type="date"
                  value={form.date}
                  onChange={(e) => setForm({ ...form, date: e.target.value })}
                />
              </div>

              <div className="form-group">
                <label>Activity Type *</label>
                <select
                  value={form.type}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      type: e.target.value as ActivityType,
                    })
                  }
                >
                  <option value="Academic">📚 Academic</option>
                  <option value="Meeting">👥 Meeting</option>
                  <option value="Workshop">🎓 Workshop</option>
                  <option value="Department Activity">🏫 Department Activity</option>
                  <option value="Research">🔬 Research</option>
                </select>
              </div>
            </div>

            <div className="form-grid">
              <div className="form-group">
                <label>Responsible Faculty *</label>
                <select
                  value={form.person}
                  onChange={(e) => setForm({ ...form, person: e.target.value })}
                >
                  <option value="">Select Faculty</option>
                  {facultyList.map((fac) => (
                    <option key={fac.id} value={fac.name}>
                      {fac.name} {fac.designation ? `(${fac.designation})` : ""}
                    </option>
                  ))}
                  {form.person && !facultyList.some((f) => f.name === form.person) && (
                    <option value={form.person}>{form.person}</option>
                  )}
                </select>
              </div>

              <div className="form-group">
                <label>Location / Room</label>
                <input
                  type="text"
                  placeholder="e.g. Lab 4 or Auditorium"
                  value={form.location}
                  onChange={(e) => setForm({ ...form, location: e.target.value })}
                />
              </div>
            </div>

            <div className="form-group">
              <label>Description / Agenda</label>
              <textarea
                rows={3}
                placeholder="Briefly describe the objective or agenda..."
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
              />
            </div>

            <div className="modal-actions">
              <button
                className="cancel-btn"
                onClick={() => setShowCreate(false)}
              >
                Cancel
              </button>
              <button
                className="submit-btn"
                disabled={saving}
                onClick={handleSave}
              >
                {saving
                  ? "Saving..."
                  : isEditing
                  ? "Save Changes"
                  : isHodOrAdmin
                  ? "Publish Activity"
                  : "Submit for Approval"}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* DETAILS MODAL */}
      {selectedEvent && (
        <div
          className="modal-overlay"
          onClick={() => setSelectedEvent(null)}
        >
          <div
            className="details-modal"
            onClick={(e) => e.stopPropagation()}
          >
            <div className={`details-banner ${typeClass[(selectedEvent.type as ActivityType) || "Academic"]}`}>
              <span>{typeIcons[(selectedEvent.type as ActivityType) || "Academic"]}</span>
              <button
                className="close-btn"
                onClick={() => setSelectedEvent(null)}
              >
                ×
              </button>
            </div>

            <div className="details-body">
              <div className="flex items-center gap-2 mb-2">
                <span className="activity-type">{selectedEvent.type || "Academic"}</span>
                {(selectedEvent.status || "").toUpperCase() === "PENDING" && (
                  <span className="bg-amber-100 text-amber-800 text-xs px-2.5 py-1 rounded-full font-semibold">
                    ⏳ Awaiting HOD Approval
                  </span>
                )}
                {(selectedEvent.status || "").toUpperCase() === "REJECTED" && (
                  <span className="bg-red-100 text-red-800 text-xs px-2.5 py-1 rounded-full font-semibold">
                    ❌ Rejected
                  </span>
                )}
              </div>

              <h2>{selectedEvent.title}</h2>

              <div className="detail-row">
                <span>📅</span>
                <div>
                  <small>Date</small>
                  <strong>{formatDate(selectedEvent.date || selectedEvent.start_date)}</strong>
                </div>
              </div>

              <div className="detail-row">
                <span>👤</span>
                <div>
                  <small>Responsible Faculty</small>
                  <strong>{selectedEvent.person}</strong>
                </div>
              </div>

              {selectedEvent.location && (
                <div className="detail-row">
                  <span>📍</span>
                  <div>
                    <small>Location</small>
                    <strong>{selectedEvent.location}</strong>
                  </div>
                </div>
              )}

              {selectedEvent.description && (
                <div className="description-box">
                  <small>Description</small>
                  <p>{selectedEvent.description}</p>
                </div>
              )}

              {/* Action buttons based on ownership and role */}
              <div className="flex items-center justify-between mt-5 pt-4 border-t border-slate-100">
                {canUserManageEvent(selectedEvent) ? (
                  <button
                    className="px-3.5 py-2 bg-indigo-50 text-indigo-700 hover:bg-indigo-100 rounded-lg text-xs font-semibold flex items-center gap-1.5 transition-colors"
                    onClick={() => openEditModal(selectedEvent)}
                  >
                    ✏️ Edit / Reschedule
                  </button>
                ) : (
                  <span className="text-xs text-slate-400 italic">Read-only view</span>
                )}

                {canUserManageEvent(selectedEvent) && (
                  <button
                    className="delete-task-btn"
                    disabled={deleting}
                    onClick={handleDelete}
                  >
                    {deleting ? "Deleting..." : "🗑 Delete"}
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    
      {/* Institutional Calendar PDF Review Modal */}
      {draftData && (
        <CalendarReviewModal
          draftData={draftData}
          onClose={() => setDraftData(null)}
          onPublished={async () => {
            setDraftData(null);
            await loadCalendar();
          }}
        />
      )}
</div>
  );
}

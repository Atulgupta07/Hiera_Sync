import React, { useState } from "react";
import { InstitutionalCalendarUploadResponse, InstitutionalEventItem } from "../../types";
import { institutionalCalendarApi } from "../../api/institutionalCalendar";

interface Props {
  draftData: InstitutionalCalendarUploadResponse;
  onClose: () => void;
  onPublished: () => void;
}

export const CalendarReviewModal: React.FC<Props> = ({ draftData, onClose, onPublished }) => {
  const [reviewedEvents, setReviewedEvents] = useState<InstitutionalEventItem[]>(draftData.events || []);
  const [selectedIndices, setSelectedIndices] = useState<Set<number>>(
    new Set((draftData.events || []).map((_, i) => i))
  );
  const [publishing, setPublishing] = useState(false);

  const toggleSelectAll = () => {
    if (selectedIndices.size === reviewedEvents.length) {
      setSelectedIndices(new Set());
    } else {
      setSelectedIndices(new Set(reviewedEvents.map((_, i) => i)));
    }
  };

  const handlePublish = async () => {
    if (selectedIndices.size === 0) {
      alert("Please select at least one event to publish.");
      return;
    }
    try {
      setPublishing(true);
      const toPublish = reviewedEvents.filter((_, idx) => selectedIndices.has(idx));
      await institutionalCalendarApi.publish(draftData.draft_id, {
        draft_id: draftData.draft_id,
        academic_year: draftData.academic_year || "2026-2027",
        semester: draftData.semester || "Odd Semester",
        events: toPublish,
      });
      alert(`Successfully published ${toPublish.length} verified activities into the department calendar!`);
      onPublished();
    } catch (err: any) {
      alert("Failed to publish verified calendar: " + (err.message || "Unknown error"));
    } finally {
      setPublishing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/60 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto">
      <div className="bg-white w-full max-w-6xl rounded-3xl shadow-2xl flex flex-col max-h-[92vh] overflow-hidden border border-gray-100">
        {/* Header */}
        <div className="p-6 bg-gradient-to-r from-indigo-900 via-indigo-800 to-slate-900 text-white flex justify-between items-center shrink-0">
          <div>
            <div className="flex items-center gap-2">
              <span className="text-xl">📅</span>
              <h2 className="text-xl font-bold">Academic Calendar PDF Review & Publication Pipeline</h2>
              <span className="px-2.5 py-0.5 rounded-full text-xs font-semibold bg-indigo-500/30 text-indigo-200 border border-indigo-400/30">
                Draft Preview
              </span>
            </div>
            <p className="text-sm text-indigo-200 mt-1">
              Document: <span className="font-semibold text-white">{draftData.filename}</span> • {draftData.pages_processed || 1} Pages Processed • {reviewedEvents.length} Activities Extracted
            </p>
          </div>
          <button
            onClick={onClose}
            className="w-9 h-9 rounded-full bg-white/10 hover:bg-white/20 flex items-center justify-center text-white transition text-lg"
          >
            ✕
          </button>
        </div>

        {/* Diagnostics Bar */}
        <div className="px-6 py-3 bg-indigo-50/50 border-b border-indigo-100 flex flex-wrap items-center gap-3 text-xs shrink-0">
          <span className="px-3 py-1 rounded-lg bg-green-100 text-green-800 font-semibold flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-green-500"></span>
            High Confidence: {draftData.high_confidence_count ?? reviewedEvents.filter(e => (e.confidence ?? 0.95) >= 0.9).length}
          </span>
          <span className="px-3 py-1 rounded-lg bg-amber-100 text-amber-800 font-semibold flex items-center gap-1.5">
            <span className="w-2 h-2 rounded-full bg-amber-500"></span>
            Needs Review: {draftData.medium_confidence_count ?? reviewedEvents.filter(e => (e.confidence ?? 0.95) < 0.9 && (e.confidence ?? 0.95) >= 0.7).length}
          </span>
          {(draftData.duplicate_count ?? reviewedEvents.filter(e => e.is_duplicate).length) > 0 && (
            <span className="px-3 py-1 rounded-lg bg-purple-100 text-purple-800 font-semibold flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-purple-500"></span>
              Potential Duplicates: {draftData.duplicate_count ?? reviewedEvents.filter(e => e.is_duplicate).length}
            </span>
          )}
          {(draftData.tentative_count ?? reviewedEvents.filter(e => e.is_tentative).length) > 0 && (
            <span className="px-3 py-1 rounded-lg bg-blue-100 text-blue-800 font-semibold flex items-center gap-1.5">
              <span className="w-2 h-2 rounded-full bg-blue-500"></span>
              Tentative Entries: {draftData.tentative_count ?? reviewedEvents.filter(e => e.is_tentative).length}
            </span>
          )}
          <div className="ml-auto">
            <button
              type="button"
              onClick={toggleSelectAll}
              className="px-3 py-1 bg-white border border-gray-300 hover:bg-gray-50 rounded-lg text-gray-700 font-medium transition"
            >
              {selectedIndices.size === reviewedEvents.length ? "Deselect All" : "Select All"}
            </button>
          </div>
        </div>

        {/* Editable Table */}
        <div className="flex-1 overflow-y-auto p-6">
          <div className="border border-gray-200 rounded-2xl overflow-hidden shadow-sm">
            <table className="w-full text-left text-sm border-collapse">
              <thead className="bg-gray-50 text-gray-600 font-semibold border-b border-gray-200">
                <tr>
                  <th className="p-3 text-center w-10">Select</th>
                  <th className="p-3 w-48">Activity Title</th>
                  <th className="p-3 w-36">Category</th>
                  <th className="p-3 w-32">Start Date</th>
                  <th className="p-3 w-32">End Date</th>
                  <th className="p-3 w-44">Original Date Text</th>
                  <th className="p-3 w-28 text-center">Confidence</th>
                  <th className="p-3">Source & Diagnostics</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100">
                {reviewedEvents.map((ev, idx) => {
                  const isSelected = selectedIndices.has(idx);
                  const conf = ev.confidence ?? 0.95;
                  const confClass = conf >= 0.9 ? "bg-green-100 text-green-800" : conf >= 0.7 ? "bg-amber-100 text-amber-800" : "bg-red-100 text-red-800";

                  return (
                    <tr key={idx} className={isSelected ? "bg-indigo-50/20 hover:bg-indigo-50/40" : "opacity-60 bg-gray-50 hover:bg-gray-100"}>
                      <td className="p-3 text-center">
                        <input
                          type="checkbox"
                          checked={isSelected}
                          onChange={(e) => {
                            const next = new Set(selectedIndices);
                            if (e.target.checked) next.add(idx);
                            else next.delete(idx);
                            setSelectedIndices(next);
                          }}
                          className="w-4 h-4 text-indigo-600 rounded cursor-pointer"
                        />
                      </td>
                      <td className="p-3">
                        <input
                          type="text"
                          value={ev.title}
                          onChange={(e) => {
                            const copy = [...reviewedEvents];
                            copy[idx].title = e.target.value;
                            setReviewedEvents(copy);
                          }}
                          className="w-full p-2 bg-white border border-gray-200 rounded-lg text-sm font-medium focus:ring-2 focus:ring-indigo-400 outline-none"
                        />
                      </td>
                      <td className="p-3">
                        <select
                          value={ev.category}
                          onChange={(e) => {
                            const copy = [...reviewedEvents];
                            copy[idx].category = e.target.value;
                            setReviewedEvents(copy);
                          }}
                          className="w-full p-2 bg-white border border-gray-200 rounded-lg text-sm font-medium focus:ring-2 focus:ring-indigo-400 outline-none"
                        >
                          <option value="Teaching & Learning">Teaching & Learning</option>
                          <option value="Examination">Examination</option>
                          <option value="Internal Assessment">Internal Assessment</option>
                          <option value="Academic Deadline">Academic Deadline</option>
                          <option value="Holiday">Holiday</option>
                          <option value="Workshop">Workshop</option>
                          <option value="Seminar">Seminar</option>
                          <option value="Meeting">Meeting</option>
                          <option value="Student Activity">Student Activity</option>
                          <option value="Faculty Development">Faculty Development</option>
                          <option value="Other">Other</option>
                        </select>
                      </td>
                      <td className="p-3">
                        <input
                          type="date"
                          value={(ev.start_date || "").slice(0, 10)}
                          onChange={(e) => {
                            const copy = [...reviewedEvents];
                            copy[idx].start_date = e.target.value;
                            copy[idx].date = e.target.value;
                            setReviewedEvents(copy);
                          }}
                          className="w-full p-2 bg-white border border-gray-200 rounded-lg text-xs font-medium focus:ring-2 focus:ring-indigo-400 outline-none"
                        />
                      </td>
                      <td className="p-3">
                        <input
                          type="date"
                          value={(ev.end_date || ev.start_date || "").slice(0, 10)}
                          onChange={(e) => {
                            const copy = [...reviewedEvents];
                            copy[idx].end_date = e.target.value;
                            setReviewedEvents(copy);
                          }}
                          className="w-full p-2 bg-white border border-gray-200 rounded-lg text-xs font-medium focus:ring-2 focus:ring-indigo-400 outline-none"
                        />
                      </td>
                      <td className="p-3">
                        <span className="text-xs text-gray-600 font-mono bg-gray-100 px-2 py-1 rounded block truncate max-w-[170px]" title={ev.original_date_text || ev.date}>
                          {ev.original_date_text || ev.date || "-"}
                        </span>
                      </td>
                      <td className="p-3 text-center">
                        <span className={`px-2 py-0.5 rounded-full text-xs font-bold ${confClass}`}>
                          {Math.round(conf * 100)}%
                        </span>
                      </td>
                      <td className="p-3">
                        <div className="space-y-1">
                          {ev.is_duplicate && (
                            <p className="text-xs font-semibold text-purple-700 bg-purple-50 px-2 py-0.5 rounded border border-purple-200">
                              ⚠️ Duplicate: {ev.duplicate_reason || "Matches existing event"}
                            </p>
                          )}
                          {ev.is_tentative && (
                            <p className="text-xs font-semibold text-blue-700 bg-blue-50 px-2 py-0.5 rounded border border-blue-200">
                              ℹ️ Tentative schedule in source
                            </p>
                          )}
                          {ev.uncertainty_reason && !ev.is_duplicate && (
                            <p className="text-xs text-amber-700 bg-amber-50 px-2 py-0.5 rounded border border-amber-200">
                              ⚠️ {ev.uncertainty_reason}
                            </p>
                          )}
                          <p className="text-[11px] text-gray-500 truncate max-w-[200px]" title={ev.source_text || ""}>
                            Page {ev.source_page || 1} • {ev.extraction_method || "DIGITAL_TEXT"}
                          </p>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Footer */}
        <div className="p-6 bg-gray-50 border-t border-gray-200 flex items-center justify-between shrink-0">
          <div className="text-sm text-gray-600">
            <span className="font-bold text-gray-900">{selectedIndices.size}</span> of {reviewedEvents.length} events selected.
          </div>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={onClose}
              className="px-5 py-2.5 bg-white border border-gray-300 hover:bg-gray-100 text-gray-700 font-semibold rounded-xl text-sm transition"
            >
              Discard / Close
            </button>
            <button
              type="button"
              disabled={publishing || selectedIndices.size === 0}
              onClick={handlePublish}
              className="px-6 py-2.5 bg-green-600 hover:bg-green-700 text-white font-bold rounded-xl text-sm shadow transition flex items-center gap-2 disabled:opacity-50"
            >
              <span>✓</span>
              <span>{publishing ? "Publishing Official Calendar..." : `Approve & Publish Selected (${selectedIndices.size})`}</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

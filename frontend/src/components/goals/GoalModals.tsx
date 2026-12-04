import { FormEvent, useState } from "react";
import { goalsApi } from "../../api";
import { DepartmentResponse } from "../../api/departments";
import {
  DepartmentGoalResponse,
  EmployeeResponse,
  GoalMilestoneCreate,
  GoalProposalResponse,
  GoalTemplate,
} from "../../types";
import {
  AlertTriangle,
  FileUp,
  Lightbulb,
  Plus,
  Sparkles,
  Target,
  Trash2,
  X,
} from "lucide-react";

export const PROPOSAL_CATEGORIES = [
  "Academic Performance",
  "Events and Workshops",
  "Faculty Development",
  "Research and Publications",
  "Student Activities",
  "Placement and Career Development",
  "Department Development",
  "Other",
];

interface CreateEditGoalModalProps {
  editingGoal: DepartmentGoalResponse | null;
  templates: GoalTemplate[];
  initialTemplate?: GoalTemplate | null;
  employees: EmployeeResponse[];
  departments: DepartmentResponse[];
  isAdmin: boolean;
  defaultDepartmentId?: string | null;
  defaultLeadId?: string;
  onClose: () => void;
  onSaved: () => Promise<void>;
}

export function CreateEditGoalModal({
  editingGoal,
  templates,
  initialTemplate,
  employees,
  departments,
  isAdmin,
  defaultDepartmentId,
  defaultLeadId,
  onClose,
  onSaved,
}: CreateEditGoalModalProps) {
  const today = new Date().toISOString().split("T")[0];
  const plus90 = new Date(Date.now() + 90 * 86400000).toISOString().split("T")[0];

  const [mode, setMode] = useState<"scratch" | "template">(initialTemplate ? "template" : "scratch");
  const [selectedTemplateId, setSelectedTemplateId] = useState(initialTemplate?.id || "");
  const [title, setTitle] = useState(editingGoal?.title || initialTemplate?.name || "");
  const [description, setDescription] = useState(editingGoal?.description || initialTemplate?.description || "");
  const [category, setCategory] = useState(editingGoal?.category || initialTemplate?.category || "Academic Performance");
  const [academicYear, setAcademicYear] = useState(editingGoal?.academic_year || "2026-2027");
  const [semester, setSemester] = useState(editingGoal?.semester || "Odd");
  const [priority, setPriority] = useState(editingGoal?.priority || initialTemplate?.priority || "Medium");
  const [startDate, setStartDate] = useState((editingGoal?.start_date || today).slice(0, 10));
  const [targetDate, setTargetDate] = useState((editingGoal?.target_date || plus90).slice(0, 10));
  const [departmentId, setDepartmentId] = useState(editingGoal?.department_id || defaultDepartmentId || "");
  const [leadFacultyId, setLeadFacultyId] = useState(editingGoal?.lead_faculty_id || defaultLeadId || "");
  const [supportingIds, setSupportingIds] = useState<string[]>(editingGoal?.supporting_faculty_ids || []);
  const [targetMetric, setTargetMetric] = useState(editingGoal?.target_metric || initialTemplate?.target_metric || "");
  const [targetValue, setTargetValue] = useState<string>(
    editingGoal?.target_value != null
      ? String(editingGoal.target_value)
      : initialTemplate?.target_value != null
      ? String(initialTemplate.target_value)
      : ""
  );
  const [targetUnit, setTargetUnit] = useState(editingGoal?.target_unit || initialTemplate?.target_unit || "");
  const [measurementMethod, setMeasurementMethod] = useState(
    editingGoal?.measurement_method || initialTemplate?.measurement_method || ""
  );
  const [expectedOutcome, setExpectedOutcome] = useState(
    editingGoal?.expected_outcome || initialTemplate?.expected_outcome || ""
  );
  const [initialMilestones, setInitialMilestones] = useState<GoalMilestoneCreate[]>(() =>
    initialTemplate
      ? initialTemplate.milestones.map((m) => ({
          title: m.title,
          description: m.description,
          order: m.order,
          weight: m.weight,
          due_date: new Date(Date.now() + m.offset_days * 86400000).toISOString().split("T")[0],
          status: "NOT_STARTED",
        }))
      : []
  );
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const eligibleFaculty = employees.filter(
    (emp) => !departmentId || !emp.department_id || emp.department_id === departmentId || isAdmin
  );

  const applyTemplate = (tplId: string) => {
    setSelectedTemplateId(tplId);
    const tpl = templates.find((t) => t.id === tplId);
    if (!tpl) return;
    setTitle(tpl.name);
    setDescription(tpl.description);
    setCategory(tpl.category);
    setPriority(tpl.priority);
    setTargetMetric(tpl.target_metric);
    setTargetValue(String(tpl.target_value));
    setTargetUnit(tpl.target_unit);
    setMeasurementMethod(tpl.measurement_method);
    setExpectedOutcome(tpl.expected_outcome);
    setInitialMilestones(
      tpl.milestones.map((m) => ({
        title: m.title,
        description: m.description,
        order: m.order,
        weight: m.weight,
        due_date: new Date(Date.now() + m.offset_days * 86400000).toISOString().split("T")[0],
        status: "NOT_STARTED",
      }))
    );
  };

  const toggleSupporting = (uid: string) => {
    setSupportingIds((prev) => (prev.includes(uid) ? prev.filter((id) => id !== uid) : [...prev, uid]));
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !description.trim() || !targetDate) {
      setError("Title, description, and target completion date are required.");
      return;
    }
    if (startDate && targetDate < startDate) {
      setError("Target completion date cannot be earlier than start date.");
      return;
    }

    setSaving(true);
    setError("");
    try {
      const payload = {
        title: title.trim(),
        description: description.trim(),
        category,
        academic_year: academicYear,
        semester,
        priority,
        start_date: startDate,
        target_date: targetDate,
        lead_faculty_id: leadFacultyId || undefined,
        supporting_faculty_ids: supportingIds.filter((id) => id !== leadFacultyId),
        target_metric: targetMetric.trim() || undefined,
        target_value: targetValue ? Number(targetValue) : undefined,
        target_unit: targetUnit.trim() || undefined,
        measurement_method: measurementMethod.trim() || undefined,
        expected_outcome: expectedOutcome.trim() || undefined,
        ...(isAdmin ? { department_id: departmentId || null } : {}),
      };

      if (editingGoal) {
        await goalsApi.update(editingGoal.id, payload);
      } else {
        await goalsApi.create({
          ...payload,
          template_id: mode === "template" ? selectedTemplateId || undefined : undefined,
          initial_milestones: initialMilestones.filter((m) => m.title.trim()),
        });
      }
      await onSaved();
      onClose();
    } catch (err: any) {
      setError(err?.message || "Failed to save goal.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-2xl w-full p-6 shadow-2xl border border-slate-100 relative max-h-[92vh] overflow-y-auto">
        <button type="button" onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-slate-600">
          <X size={20} />
        </button>

        <div className="flex items-center gap-2.5 mb-4">
          <div className="w-9 h-9 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center">
            <Target size={18} />
          </div>
          <div>
            <h3 className="text-lg font-bold text-slate-900">
              {editingGoal ? "Edit Official Department Goal" : "Create Official Department Goal"}
            </h3>
            <p className="text-xs text-slate-500">Define ownership, measurable targets, and milestones.</p>
          </div>
        </div>

        {!editingGoal && (
          <div className="flex gap-2 mb-4 p-1 bg-slate-100 rounded-xl">
            <button
              type="button"
              onClick={() => setMode("scratch")}
              className={`flex-1 py-2 text-xs font-bold rounded-lg transition ${
                mode === "scratch" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600"
              }`}
            >
              Create from Scratch
            </button>
            <button
              type="button"
              onClick={() => setMode("template")}
              className={`flex-1 py-2 text-xs font-bold rounded-lg transition inline-flex items-center justify-center gap-1.5 ${
                mode === "template" ? "bg-white text-indigo-600 shadow-sm" : "text-slate-600"
              }`}
            >
              <Sparkles size={13} />
              Use Predefined Template
            </button>
          </div>
        )}

        {!editingGoal && mode === "template" && (
          <div className="mb-4 p-3 bg-indigo-50/70 border border-indigo-100 rounded-xl">
            <label className="block text-xs font-bold text-indigo-900 mb-1.5">Choose Quick-Start Template</label>
            <select
              value={selectedTemplateId}
              onChange={(e) => applyTemplate(e.target.value)}
              className="w-full text-sm px-3 py-2 border border-indigo-200 rounded-xl bg-white"
            >
              <option value="">-- Select a template --</option>
              {templates.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.milestones.length} milestones)
                </option>
              ))}
            </select>
          </div>
        )}

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs flex items-center gap-2">
            <AlertTriangle size={14} className="shrink-0" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="sm:col-span-2">
              <label className="block text-xs font-bold text-slate-700 mb-1">Goal Title *</label>
              <input
                type="text"
                required
                placeholder="e.g., Conduct 4 Technical Workshops"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl focus:ring-2 focus:ring-indigo-500 outline-none"
              />
            </div>

            <div className="sm:col-span-2">
              <label className="block text-xs font-bold text-slate-700 mb-1">Description *</label>
              <textarea
                required
                rows={2}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl focus:ring-2 focus:ring-indigo-500 outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Category</label>
              <select
                value={category}
                onChange={(e) => setCategory(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white"
              >
                {PROPOSAL_CATEGORIES.map((c) => (
                  <option key={c} value={c}>{c}</option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Priority</label>
              <select
                value={priority}
                onChange={(e) => setPriority(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white"
              >
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Academic Year</label>
              <input
                type="text"
                value={academicYear}
                onChange={(e) => setAcademicYear(e.target.value)}
                placeholder="2026-2027"
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Semester</label>
              <select
                value={semester}
                onChange={(e) => setSemester(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white"
              >
                <option value="Odd">Odd</option>
                <option value="Even">Even</option>
                <option value="Annual">Annual</option>
              </select>
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Start Date *</label>
              <input
                type="date"
                required
                value={startDate}
                onChange={(e) => setStartDate(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
              />
            </div>

            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Target Completion Date *</label>
              <input
                type="date"
                required
                value={targetDate}
                onChange={(e) => setTargetDate(e.target.value)}
                className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
              />
            </div>
          </div>

          {/* Ownership */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">Ownership & Assignment</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              {isAdmin && departments.length > 0 && (
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">Department</label>
                  <select
                    value={departmentId}
                    onChange={(e) => setDepartmentId(e.target.value)}
                    className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white"
                  >
                    <option value="">Institution-Wide / Default</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>{d.name}</option>
                    ))}
                  </select>
                </div>
              )}

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Lead Faculty</label>
                <select
                  value={leadFacultyId}
                  onChange={(e) => setLeadFacultyId(e.target.value)}
                  className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white"
                >
                  <option value="">Goal Creator (Self)</option>
                  {eligibleFaculty.map((f) => (
                    <option key={f.id} value={f.id}>
                      {f.name} ({f.role})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Supporting Faculty ({supportingIds.filter((id) => id !== leadFacultyId).length} selected)
              </label>
              <div className="max-h-28 overflow-y-auto grid grid-cols-1 sm:grid-cols-2 gap-1.5 bg-white p-2 rounded-xl border border-slate-200">
                {eligibleFaculty
                  .filter((f) => f.id !== leadFacultyId)
                  .map((f) => (
                    <label key={f.id} className="flex items-center gap-2 text-xs text-slate-700 px-1.5 py-1 rounded hover:bg-slate-50 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={supportingIds.includes(f.id)}
                        onChange={() => toggleSupporting(f.id)}
                        className="rounded text-indigo-600"
                      />
                      <span className="truncate">{f.name} ({f.role})</span>
                    </label>
                  ))}
              </div>
            </div>
          </div>

          {/* Measurement */}
          <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">Measurement & Outcomes</h4>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Target Metric</label>
                <input
                  type="text"
                  placeholder="e.g., Workshops"
                  value={targetMetric}
                  onChange={(e) => setTargetMetric(e.target.value)}
                  className="w-full text-sm px-3 py-1.5 border border-slate-300 rounded-xl bg-white"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Target Value</label>
                <input
                  type="number"
                  step="any"
                  placeholder="e.g., 4"
                  value={targetValue}
                  onChange={(e) => setTargetValue(e.target.value)}
                  className="w-full text-sm px-3 py-1.5 border border-slate-300 rounded-xl bg-white"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Unit</label>
                <input
                  type="text"
                  placeholder="papers / % / events"
                  value={targetUnit}
                  onChange={(e) => setTargetUnit(e.target.value)}
                  className="w-full text-sm px-3 py-1.5 border border-slate-300 rounded-xl bg-white"
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Measurement Method</label>
                <input
                  type="text"
                  placeholder="How achievement will be verified"
                  value={measurementMethod}
                  onChange={(e) => setMeasurementMethod(e.target.value)}
                  className="w-full text-sm px-3 py-1.5 border border-slate-300 rounded-xl bg-white"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">Expected Outcome</label>
                <input
                  type="text"
                  placeholder="Expected departmental impact"
                  value={expectedOutcome}
                  onChange={(e) => setExpectedOutcome(e.target.value)}
                  className="w-full text-sm px-3 py-1.5 border border-slate-300 rounded-xl bg-white"
                />
              </div>
            </div>
          </div>

          {/* Initial Milestones (editable when creating from template or scratch) */}
          {!editingGoal && (
            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 space-y-2.5">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-600">
                  Initial Milestones ({initialMilestones.length})
                </h4>
                <button
                  type="button"
                  onClick={() =>
                    setInitialMilestones((prev) => [
                      ...prev,
                      {
                        title: "",
                        description: "",
                        due_date: targetDate || today,
                        order: prev.length + 1,
                        weight: 1.0,
                      },
                    ])
                  }
                  className="inline-flex items-center gap-1 text-xs font-bold text-indigo-600 hover:text-indigo-800"
                >
                  <Plus size={13} /> Add Milestone
                </button>
              </div>
              {initialMilestones.map((m, idx) => (
                <div key={idx} className="grid grid-cols-12 gap-2 items-center bg-white p-2 rounded-xl border border-slate-200">
                  <input
                    type="text"
                    placeholder="Milestone title"
                    value={m.title}
                    onChange={(e) => {
                      const next = [...initialMilestones];
                      next[idx] = { ...next[idx], title: e.target.value };
                      setInitialMilestones(next);
                    }}
                    className="col-span-6 text-xs px-2.5 py-1.5 border border-slate-200 rounded-lg"
                  />
                  <input
                    type="date"
                    value={m.due_date}
                    onChange={(e) => {
                      const next = [...initialMilestones];
                      next[idx] = { ...next[idx], due_date: e.target.value };
                      setInitialMilestones(next);
                    }}
                    className="col-span-4 text-xs px-2 py-1.5 border border-slate-200 rounded-lg"
                  />
                  <input
                    type="number"
                    min="0.5"
                    step="0.5"
                    title="Weight"
                    value={m.weight ?? 1}
                    onChange={(e) => {
                      const next = [...initialMilestones];
                      next[idx] = { ...next[idx], weight: Number(e.target.value) || 1 };
                      setInitialMilestones(next);
                    }}
                    className="col-span-1 text-xs px-1.5 py-1.5 border border-slate-200 rounded-lg text-center"
                  />
                  <button
                    type="button"
                    onClick={() => setInitialMilestones((prev) => prev.filter((_, i) => i !== idx))}
                    className="col-span-1 text-slate-400 hover:text-rose-600 flex justify-center"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              ))}
            </div>
          )}

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl">
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="px-5 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl disabled:opacity-50"
            >
              {saving ? "Saving..." : editingGoal ? "Save Changes" : "Create Official Goal"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface ProposeGoalModalProps {
  editingProposal?: GoalProposalResponse | null;
  employees: EmployeeResponse[];
  defaultDepartmentId?: string | null;
  onClose: () => void;
  onSubmitted: () => Promise<void>;
}

export function ProposeGoalModal({
  editingProposal,
  employees,
  defaultDepartmentId,
  onClose,
  onSubmitted,
}: ProposeGoalModalProps) {
  const today = new Date().toISOString().split("T")[0];
  const plus60 = new Date(Date.now() + 60 * 86400000).toISOString().split("T")[0];

  const [title, setTitle] = useState(editingProposal?.title || "");
  const [description, setDescription] = useState(editingProposal?.description || "");
  const [category, setCategory] = useState(editingProposal?.category || "Academic Performance");
  const [academicYear, setAcademicYear] = useState(editingProposal?.academic_year || "2026-2027");
  const [semester, setSemester] = useState(editingProposal?.semester || "Odd");
  const [startDate, setStartDate] = useState((editingProposal?.proposed_start_date || today).slice(0, 10));
  const [targetDate, setTargetDate] = useState((editingProposal?.proposed_target_date || plus60).slice(0, 10));
  const [targetMetric, setTargetMetric] = useState(editingProposal?.target_metric || "");
  const [targetValue, setTargetValue] = useState(editingProposal?.target_value != null ? String(editingProposal.target_value) : "");
  const [targetUnit, setTargetUnit] = useState(editingProposal?.target_unit || "");
  const [expectedOutcome, setExpectedOutcome] = useState(editingProposal?.expected_outcome || "");
  const [leadId, setLeadId] = useState(editingProposal?.suggested_lead_faculty_id || "");
  const [supportingIds, setSupportingIds] = useState<string[]>(editingProposal?.suggested_supporting_faculty_ids || []);
  const [docUrl, setDocUrl] = useState(editingProposal?.supporting_document_url || "");
  const [docName, setDocName] = useState(editingProposal?.supporting_document_name || "");
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleFileChange = async (file?: File | null) => {
    if (!file) return;
    setUploading(true);
    try {
      const res = await goalsApi.uploadSupportingFile(file);
      setDocUrl(res.url);
      setDocName(res.filename);
    } catch (err: any) {
      setError(err?.message || "Failed to upload supporting file.");
    } finally {
      setUploading(false);
    }
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!title.trim() || !description.trim() || !targetDate) {
      setError("Title, description, and proposed target date are required.");
      return;
    }
    if (targetDate < startDate) {
      setError("Proposed target date cannot be earlier than start date.");
      return;
    }

    setSubmitting(true);
    setError("");
    try {
      const payload = {
        title: title.trim(),
        description: description.trim(),
        category,
        academic_year: academicYear,
        semester,
        proposed_start_date: startDate,
        proposed_target_date: targetDate,
        target_metric: targetMetric.trim() || undefined,
        target_value: targetValue ? Number(targetValue) : undefined,
        target_unit: targetUnit.trim() || undefined,
        expected_outcome: expectedOutcome.trim() || undefined,
        suggested_lead_faculty_id: leadId || undefined,
        suggested_supporting_faculty_ids: supportingIds,
        supporting_document_url: docUrl || undefined,
        supporting_document_name: docName || undefined,
        department_id: defaultDepartmentId || undefined,
      };
      if (editingProposal) {
        await goalsApi.updateProposal(editingProposal.id, payload);
      } else {
        await goalsApi.submitProposal(payload);
      }
      await onSubmitted();
      onClose();
    } catch (err: any) {
      setError(err?.message || "Failed to submit proposal.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-xl w-full p-6 shadow-2xl border border-slate-100 relative max-h-[92vh] overflow-y-auto">
        <button type="button" onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-slate-600">
          <X size={20} />
        </button>

        <div className="flex items-center gap-2.5 mb-4">
          <div className="w-9 h-9 rounded-xl bg-amber-50 text-amber-600 flex items-center justify-center">
            <Lightbulb size={18} />
          </div>
          <div>
            <h3 className="text-lg font-bold text-slate-900">
              {editingProposal ? "Revise & Resubmit Goal Proposal" : "Suggest a Department Goal"}
            </h3>
            <p className="text-xs text-slate-500">Submitted proposals are reviewed by your HoD or Admin before activation.</p>
          </div>
        </div>

        {editingProposal?.reviewer_comments && (
          <div className="mb-4 p-3 rounded-xl bg-amber-50 border border-amber-200 text-xs text-amber-900">
            <strong>Reviewer Feedback:</strong> {editingProposal.reviewer_comments}
          </div>
        )}

        {error && (
          <div className="mb-4 p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">{error}</div>
        )}

        <form onSubmit={handleSubmit} className="space-y-3.5">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Proposed Goal Title *</label>
            <input
              type="text"
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="e.g., AI & Robotics Industry Bootcamp"
              className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
            />
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Description *</label>
            <textarea
              required
              rows={2}
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Category</label>
              <select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full text-sm px-2.5 py-2 border border-slate-300 rounded-xl bg-white">
                {PROPOSAL_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Academic Year</label>
              <input type="text" value={academicYear} onChange={(e) => setAcademicYear(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Semester</label>
              <select value={semester} onChange={(e) => setSemester(e.target.value)} className="w-full text-sm px-2.5 py-2 border border-slate-300 rounded-xl bg-white">
                <option value="Odd">Odd</option>
                <option value="Even">Even</option>
                <option value="Annual">Annual</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Proposed Start Date</label>
              <input type="date" required value={startDate} onChange={(e) => setStartDate(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Proposed Target Date *</label>
              <input type="date" required value={targetDate} onChange={(e) => setTargetDate(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-4 gap-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Target Metric</label>
              <input type="text" placeholder="Workshops / Papers" value={targetMetric} onChange={(e) => setTargetMetric(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Target Value</label>
              <input type="number" step="any" placeholder="e.g., 2" value={targetValue} onChange={(e) => setTargetValue(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Unit</label>
              <input type="text" placeholder="e.g., Workshops" value={targetUnit} onChange={(e) => setTargetUnit(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Expected Outcome</label>
              <input type="text" placeholder="Outcome summary" value={expectedOutcome} onChange={(e) => setExpectedOutcome(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl" />
            </div>
          </div>

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Suggested Supporting Faculty</label>
            <div className="max-h-24 overflow-y-auto border border-slate-200 rounded-xl p-2 bg-slate-50 flex flex-wrap gap-1.5">
              {employees.map((emp) => {
                const checked = supportingIds.includes(emp.id);
                return (
                  <button
                    key={emp.id}
                    type="button"
                    onClick={() =>
                      setSupportingIds((prev) =>
                        prev.includes(emp.id)
                          ? prev.filter((id) => id !== emp.id)
                          : [...prev, emp.id]
                      )
                    }
                    className={`px-2.5 py-1 rounded-lg text-xs font-medium border transition-colors ${
                      checked
                        ? "bg-indigo-600 text-white border-indigo-600"
                        : "bg-white text-slate-700 border-slate-200 hover:bg-slate-100"
                    }`}
                  >
                    {emp.name}
                  </button>
                );
              })}
            </div>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Suggested Lead Faculty</label>
              <select value={leadId} onChange={(e) => setLeadId(e.target.value)} className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl bg-white">
                <option value="">Self (Proposer)</option>
                {employees.map((emp) => (
                  <option key={emp.id} value={emp.id}>{emp.name} ({emp.role})</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs font-bold text-slate-700 mb-1">Supporting Document (Optional)</label>
              <label className="flex items-center gap-2 px-3 py-2 border border-dashed border-slate-300 rounded-xl text-xs text-slate-600 cursor-pointer hover:bg-slate-50">
                <FileUp size={15} />
                <span className="truncate">{uploading ? "Uploading..." : docName || "Attach proposal PDF/DOCX"}</span>
                <input type="file" className="hidden" onChange={(e) => handleFileChange(e.target.files?.[0])} />
              </label>
            </div>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl">
              Cancel
            </button>
            <button type="submit" disabled={submitting || uploading} className="px-5 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl disabled:opacity-50">
              {submitting ? "Submitting..." : editingProposal ? "Resubmit Proposal" : "Submit for Review"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

interface ReviewProposalModalProps {
  proposal: GoalProposalResponse;
  employees: EmployeeResponse[];
  onClose: () => void;
  onReviewed: () => Promise<void>;
}

export function ReviewProposalModal({
  proposal,
  employees,
  onClose,
  onReviewed,
}: ReviewProposalModalProps) {
  const [decision, setDecision] = useState<"APPROVE" | "REQUEST_REVISION" | "REJECT" | "UNDER_REVIEW">("APPROVE");
  const [comments, setComments] = useState("");
  const [leadId, setLeadId] = useState(proposal.suggested_lead_faculty_id || proposal.proposer_id);
  const [supportingIds, setSupportingIds] = useState<string[]>(proposal.suggested_supporting_faculty_ids || []);
  const [priority, setPriority] = useState("Medium");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if ((decision === "REJECT" || decision === "REQUEST_REVISION") && !comments.trim()) {
      setError("Please add comments explaining your review decision.");
      return;
    }
    setSubmitting(true);
    setError("");
    try {
      await goalsApi.reviewProposal(proposal.id, {
        decision,
        comments: comments.trim() || undefined,
        ...(decision === "APPROVE"
          ? { lead_faculty_id: leadId, supporting_faculty_ids: supportingIds, priority }
          : {}),
      });
      await onReviewed();
      onClose();
    } catch (err: any) {
      setError(err?.message || "Failed to submit review.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 bg-slate-900/60 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-lg w-full p-6 shadow-2xl border border-slate-100 relative max-h-[90vh] overflow-y-auto">
        <button type="button" onClick={onClose} className="absolute top-4 right-4 text-slate-400 hover:text-slate-600">
          <X size={20} />
        </button>

        <h3 className="text-lg font-bold text-slate-900">Review Faculty Goal Proposal</h3>
        <p className="text-xs text-slate-500 mt-0.5">
          Proposed by <strong>{proposal.proposer_name}</strong> • {proposal.academic_year} ({proposal.semester})
        </p>

        <div className="mt-3 p-3.5 rounded-xl bg-slate-50 border border-slate-200 text-xs space-y-1.5">
          <div className="font-bold text-slate-900 text-sm">{proposal.title}</div>
          <p className="text-slate-600">{proposal.description}</p>
          <div className="text-slate-500">
            Timeline: {proposal.proposed_start_date} → {proposal.proposed_target_date}
            {proposal.target_metric ? ` • Target: ${proposal.target_value ?? ""} ${proposal.target_unit || proposal.target_metric}` : ""}
          </div>
        </div>

        {error && <div className="mt-3 p-2.5 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs">{error}</div>}

        <form onSubmit={handleSubmit} className="mt-4 space-y-3.5">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">Review Decision</label>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
              {(["APPROVE", "REQUEST_REVISION", "REJECT", "UNDER_REVIEW"] as const).map((opt) => (
                <button
                  key={opt}
                  type="button"
                  onClick={() => setDecision(opt)}
                  className={`py-2 px-2 text-[11px] font-bold rounded-xl border transition ${
                    decision === opt
                      ? opt === "APPROVE"
                        ? "bg-emerald-600 text-white border-emerald-600"
                        : opt === "REJECT"
                        ? "bg-rose-600 text-white border-rose-600"
                        : "bg-indigo-600 text-white border-indigo-600"
                      : "bg-white text-slate-700 border-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {opt.replace("_", " ")}
                </button>
              ))}
            </div>
          </div>

          {decision === "APPROVE" && (
            <div className="p-3 rounded-xl bg-emerald-50/60 border border-emerald-200 space-y-3">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">Assign Lead Faculty</label>
                  <select value={leadId} onChange={(e) => setLeadId(e.target.value)} className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-xl bg-white">
                    {employees.map((emp) => (
                      <option key={emp.id} value={emp.id}>{emp.name} ({emp.role})</option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">Priority</label>
                  <select value={priority} onChange={(e) => setPriority(e.target.value)} className="w-full text-xs px-2.5 py-2 border border-slate-300 rounded-xl bg-white">
                    <option value="High">High</option>
                    <option value="Medium">Medium</option>
                    <option value="Low">Low</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">Supporting Faculty</label>
                <div className="max-h-24 overflow-y-auto grid grid-cols-2 gap-1 bg-white p-2 rounded-xl border border-slate-200">
                  {employees
                    .filter((f) => f.id !== leadId)
                    .map((f) => (
                      <label key={f.id} className="flex items-center gap-1.5 text-[11px] text-slate-700 cursor-pointer">
                        <input
                          type="checkbox"
                          checked={supportingIds.includes(f.id)}
                          onChange={() =>
                            setSupportingIds((prev) =>
                              prev.includes(f.id) ? prev.filter((id) => id !== f.id) : [...prev, f.id]
                            )
                          }
                        />
                        <span className="truncate">{f.name}</span>
                      </label>
                    ))}
                </div>
              </div>
            </div>
          )}

          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">
              Review Comments {(decision === "REJECT" || decision === "REQUEST_REVISION") ? "*" : "(Optional)"}
            </label>
            <textarea
              rows={2}
              value={comments}
              onChange={(e) => setComments(e.target.value)}
              placeholder="Provide feedback or approval instructions..."
              className="w-full text-sm px-3 py-2 border border-slate-300 rounded-xl"
            />
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button type="button" onClick={onClose} className="px-4 py-2 text-xs font-bold text-slate-600 hover:bg-slate-100 rounded-xl">
              Cancel
            </button>
            <button type="submit" disabled={submitting} className="px-5 py-2 text-xs font-bold bg-indigo-600 hover:bg-indigo-700 text-white rounded-xl disabled:opacity-50">
              {submitting ? "Submitting..." : "Confirm Decision"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

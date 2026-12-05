import { useEffect, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Search, X } from "lucide-react";
import { EmployeeResponse } from "../../types";

interface FacultyMultiSelectProps {
  employees: EmployeeResponse[];
  selectedIds: string[];
  onChange: (nextIds: string[]) => void;
  placeholder?: string;
  disabled?: boolean;
}

export default function FacultyMultiSelect({
  employees,
  selectedIds,
  onChange,
  placeholder = "Search and select faculty members...",
  disabled = false,
}: FacultyMultiSelectProps) {
  const [open, setOpen] = useState(false);
  const [searchTerm, setSearchTerm] = useState("");
  const containerRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const normalizedSelected = useMemo(
    () => Array.from(new Set((selectedIds || []).filter(Boolean))),
    [selectedIds]
  );

  useEffect(() => {
    const handleOutsideClick = (event: MouseEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    return () => document.removeEventListener("mousedown", handleOutsideClick);
  }, []);

  const employeeMap = useMemo(() => {
    const map = new Map<string, EmployeeResponse>();
    for (const emp of employees) {
      if (emp?.id && !map.has(emp.id)) {
        map.set(emp.id, emp);
      }
    }
    return map;
  }, [employees]);

  const filteredEmployees = useMemo(() => {
    const q = searchTerm.trim().toLowerCase();
    return employees.filter((emp) => {
      if (!q) return true;
      const hay = [emp.name, emp.role, emp.designation, emp.email]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [employees, searchTerm]);

  const handleToggle = (id: string) => {
    if (disabled || !id) return;
    if (normalizedSelected.includes(id)) {
      onChange(normalizedSelected.filter((existingId) => existingId !== id));
    } else {
      onChange([...normalizedSelected, id]);
    }
    setSearchTerm("");
    inputRef.current?.focus();
  };

  const handleRemove = (id: string) => {
    if (disabled) return;
    onChange(normalizedSelected.filter((existingId) => existingId !== id));
  };

  return (
    <div ref={containerRef} className="relative w-full">
      <div
        onClick={() => {
          if (!disabled) {
            setOpen(true);
            inputRef.current?.focus();
          }
        }}
        className={`w-full border border-slate-300 rounded-lg bg-slate-50 focus-within:bg-white focus-within:ring-2 focus-within:ring-indigo-500 p-2 min-h-[44px] transition ${
          disabled ? "opacity-60 cursor-not-allowed" : "cursor-text"
        }`}
      >
        {/* Selected Faculty Removable Chips */}
        {normalizedSelected.length > 0 && (
          <div className="flex flex-wrap gap-1.5 mb-2">
            {normalizedSelected.map((id) => {
              const emp = employeeMap.get(id);
              const label = emp?.name || id;
              const roleBadge = emp?.designation || emp?.role;
              return (
                <span
                  key={id}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-indigo-50 text-indigo-800 border border-indigo-200 text-xs font-semibold shadow-2xs"
                >
                  <span>{label}</span>
                  {roleBadge && (
                    <span className="text-[10px] text-indigo-500 font-medium">
                      ({roleBadge})
                    </span>
                  )}
                  {!disabled && (
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleRemove(id);
                      }}
                      aria-label={`Remove ${label}`}
                      className="text-indigo-400 hover:text-rose-600 transition p-0.5 rounded"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  )}
                </span>
              );
            })}
          </div>
        )}

        {/* Search Input & Dropdown Toggle */}
        <div className="flex items-center gap-2">
          <Search className="w-3.5 h-3.5 text-slate-400 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            disabled={disabled}
            value={searchTerm}
            onFocus={() => setOpen(true)}
            onChange={(e) => {
              setSearchTerm(e.target.value);
              if (!open) setOpen(true);
            }}
            onKeyDown={(e) => {
              if (e.key === "Escape") {
                setOpen(false);
              }
            }}
            placeholder={
              normalizedSelected.length > 0
                ? "Add another faculty member..."
                : placeholder
            }
            className="flex-1 bg-transparent text-sm text-slate-800 placeholder-slate-400 outline-none min-w-[140px]"
          />
          <button
            type="button"
            disabled={disabled}
            onClick={(e) => {
              e.stopPropagation();
              setOpen((prev) => !prev);
            }}
            aria-label="Toggle faculty list"
            className="text-slate-400 hover:text-slate-600 p-0.5"
          >
            <ChevronDown
              className={`w-4 h-4 transition-transform ${open ? "rotate-180" : ""}`}
            />
          </button>
        </div>
      </div>

      {/* Dropdown Options */}
      {open && !disabled && (
        <div className="absolute z-40 mt-1 w-full bg-white border border-slate-200 rounded-xl shadow-lg max-h-56 overflow-y-auto py-1">
          {filteredEmployees.length === 0 ? (
            <div className="px-3 py-3 text-xs text-slate-500 text-center">
              No matching faculty members found.
            </div>
          ) : (
            filteredEmployees.map((emp) => {
              const isSelected = normalizedSelected.includes(emp.id);
              const isCurrentHod = (emp.role || "").toUpperCase() === "HOD";
              return (
                <button
                  key={emp.id}
                  type="button"
                  onClick={() => handleToggle(emp.id)}
                  className={`w-full text-left px-3 py-2 text-xs flex items-center justify-between gap-2 transition ${
                    isSelected
                      ? "bg-indigo-50 text-indigo-900 font-semibold"
                      : "text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">
                      {emp.name}{" "}
                      {isCurrentHod ? (
                        <span className="text-[10px] text-indigo-600 font-semibold">
                          (HOD)
                        </span>
                      ) : null}
                    </div>
                    {(emp.designation || emp.role || emp.email) && (
                      <div className="text-[10px] text-slate-400 truncate">
                        {[emp.designation || emp.role, emp.email]
                          .filter(Boolean)
                          .join(" • ")}
                      </div>
                    )}
                  </div>
                  <span
                    className={`w-4 h-4 rounded border flex items-center justify-center shrink-0 ${
                      isSelected
                        ? "bg-indigo-600 border-indigo-600 text-white"
                        : "border-slate-300 bg-white"
                    }`}
                  >
                    {isSelected && <Check className="w-3 h-3" />}
                  </span>
                </button>
              );
            })
          )}
        </div>
      )}
    </div>
  );
}

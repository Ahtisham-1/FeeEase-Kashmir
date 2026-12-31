import { useState } from "react";
import type { Student } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import {
  TrendingUpIcon,
  SearchIcon,
  CheckIcon,
  XIcon,
  ArrowRightIcon,
  ShieldIcon,
  UserIcon,
} from "../common/Icons";

export interface AdminPromoteClassProps {
  gradeClass: string[];
  gradeStudents: Student[];
  selectedGrade: string;
  onDropdownChange: (value: string) => void;
  onPromoteSubmit: (selectedStudentIds: string[]) => void;
}

export function AdminPromoteClass({
  gradeClass,
  gradeStudents,
  selectedGrade,
  onDropdownChange,
  onPromoteSubmit,
}: AdminPromoteClassProps) {
  // Sync state during render when selectedGrade changes (React 19 standard)
  const [prevGrade, setPrevGrade] = useState(selectedGrade);
  const [selectedIDs, setSelectedIDs] = useState<string[]>(() => gradeStudents.map((s) => s.id));
  const [searchQuery, setSearchQuery] = useState("");
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);

  if (prevGrade !== selectedGrade) {
    setPrevGrade(selectedGrade);
    setSelectedIDs(gradeStudents.map((s) => s.id));
    setSearchQuery("");
  }

  function handleToggle(studentId: string) {
    if (selectedIDs.includes(studentId)) {
      setSelectedIDs(selectedIDs.filter((id) => id !== studentId));
    } else {
      setSelectedIDs([...selectedIDs, studentId]);
    }
  }

  function handleSelectAll() {
    setSelectedIDs(gradeStudents.map((student) => student.id));
  }

  function handleDeselectAll() {
    setSelectedIDs([]);
  }

  function handleInitiatePromotion(event: React.FormEvent) {
    event.preventDefault();
    if (selectedIDs.length === 0) return;
    setIsConfirmModalOpen(true);
  }

  function handleCancelPromotion() {
    setIsConfirmModalOpen(false);
  }

  useModalBehavior(isConfirmModalOpen, handleCancelPromotion);

  function handleProceedPromotion() {
    onPromoteSubmit(selectedIDs);
    setIsConfirmModalOpen(false);
  }

  const currentIndex = gradeClass.indexOf(selectedGrade);
  const nextGrade =
    currentIndex < gradeClass.length - 1
      ? gradeClass[currentIndex + 1]
      : "Graduated";

  const filteredStudents = gradeStudents.filter((student) =>
    student.name.toLowerCase().includes(searchQuery.toLowerCase())
  );

  return (
    <div
      className="relative w-full animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Class Promotion Tool"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <TrendingUpIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>ANNUAL ACADEMIC CLASS PROMOTION</span>
      </div>

      <form onSubmit={handleInitiatePromotion}>
        {/* Top Section */}
        <div className="mb-4 flex w-full flex-col gap-[0.4rem]">
          <label
            htmlFor="promote-grade-select"
            className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
          >
            SELECT GRADE TO PROMOTE
          </label>
          <select
            id="promote-grade-select"
            className="select-chevron min-h-[44px] w-full cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-3 pl-4 pr-10 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
            value={selectedGrade}
            onChange={(e) => onDropdownChange(e.target.value)}
          >
            {gradeClass.map((grade) => (
              <option key={grade} value={grade}>
                Class {grade}
              </option>
            ))}
          </select>
        </div>

        {/* Lower Main 2-Column Grid */}
        <div className="grid grid-cols-[1fr_1.25fr] items-start gap-6 max-[860px]:grid-cols-1 max-[860px]:gap-5">
          {/* LEFT COLUMN */}
          <div>
            <div className="flex flex-col gap-2 rounded-[14px] border border-input-border bg-input-bg p-5">
              <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
                PROMOTION TRAJECTORY
              </span>
              <div className="mt-1 flex flex-wrap items-center gap-[0.65rem]">
                <div className="rounded-full bg-[#e2e8f0] px-3 py-[0.4rem] text-[0.78rem] font-bold uppercase text-text-primary">
                  Current: Class {selectedGrade}
                </div>
                <ArrowRightIcon className="size-[18px] text-emerald-dark" />
                <div className="rounded-full bg-emerald-gradient px-3 py-[0.4rem] text-[0.78rem] font-bold uppercase text-white shadow-emerald-glow">
                  Next: Class {nextGrade}
                </div>
              </div>
              <p className="mt-[0.4rem] text-[0.82rem] text-text-secondary">
                Checked students will advance to Class {nextGrade}. Unchecked students will remain in Class {selectedGrade}.
              </p>
            </div>

            <div className="mt-[0.65rem]">
              <button
                type="submit"
                className="inline-flex min-h-[44px] w-full cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none"
                disabled={selectedIDs.length === 0}
              >
                <TrendingUpIcon className="size-[18px] shrink-0" />
                <span>Promote {selectedIDs.length} Student{selectedIDs.length === 1 ? "" : "s"} to Class {nextGrade}</span>
              </button>
            </div>
          </div>

          {/* RIGHT COLUMN */}
          <div>
            <div className="mb-3 grid grid-cols-2 gap-[0.65rem]">
              <button
                type="button"
                className="inline-flex min-h-[38px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-3 py-2 font-sans text-[0.76rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
                onClick={handleSelectAll}
              >
                <CheckIcon className="size-[18px] shrink-0" />
                <span>Select All ({gradeStudents.length})</span>
              </button>
              <button
                type="button"
                className="inline-flex min-h-[38px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border border-input-border bg-[#f1f5f9] px-3 py-2 font-sans text-[0.76rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0]"
                onClick={handleDeselectAll}
              >
                <XIcon className="size-[18px] shrink-0" />
                <span>Deselect All</span>
              </button>
            </div>

            <div className="mb-3 flex w-full flex-col gap-[0.4rem]">
              <label
                htmlFor="student-search-input"
                className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
              >
                SEARCH BY NAME:
              </label>
              <div className="relative flex w-full items-center">
                <SearchIcon className="pointer-events-none absolute left-[0.85rem] text-text-muted" />
                <input
                  id="student-search-input"
                  type="text"
                  className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.35rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
                  placeholder="Type student name to filter..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </div>
            </div>

            <div className="rounded-[14px] border border-input-border bg-input-bg p-[0.65rem]">
              {gradeStudents.length === 0 ? (
                <p className="px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
                  No students enrolled in Class {selectedGrade} to promote.
                </p>
              ) : filteredStudents.length === 0 ? (
                <p className="px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
                  No students found matching "{searchQuery}".
                </p>
              ) : (
                <div className="thin-scrollbar flex max-h-[240px] flex-col gap-[0.45rem] overflow-y-auto pr-1">
                  {filteredStudents.map((student) => {
                    const isChecked = selectedIDs.includes(student.id);

                    return (
                      <div
                        key={student.id}
                        className={`flex cursor-pointer items-center justify-between rounded-[8px] border px-[0.95rem] py-[0.7rem] transition-all duration-[160ms] ease-in-out hover:border-[#cbd5e1] ${
                          isChecked
                            ? "border-success-border bg-emerald-light"
                            : "border-card-border bg-white opacity-60"
                        }`}
                        onClick={() => handleToggle(student.id)}
                      >
                        <div>
                          <strong className="flex flex-wrap items-center gap-[0.4rem] text-[0.92rem] font-bold text-text-primary">
                            <UserIcon className="size-[15px] shrink-0 text-emerald-dark" />
                            <span>{student.name}</span>
                          </strong>
                          <span className="text-[0.72rem] font-bold text-text-muted">
                            ID: {student.id}
                          </span>
                        </div>

                        <div onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            className="size-[18px] cursor-pointer accent-emerald-primary"
                            checked={isChecked}
                            onChange={() => handleToggle(student.id)}
                            aria-label={`Select ${student.name} for promotion`}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </div>
        </div>
      </form>

      {/* Confirmation Modal */}
      {isConfirmModalOpen && (
        <div
          className="fixed inset-0 z-[1000] flex animate-overlay-fade-in items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[8px]"
          onClick={handleCancelPromotion}
          role="dialog"
          aria-modal="true"
          aria-labelledby="promo-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[90vh] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[20px] border border-input-border bg-white p-[1.85rem] shadow-modal max-[480px]:rounded-[14px] max-[480px]:px-4 max-[480px]:py-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-[1.15rem]">
              <h3
                id="promo-confirm-title"
                className="text-[1.1rem] font-extrabold tracking-[-0.02em] text-text-primary"
              >
                CONFIRM CLASS COHORT PROMOTION
              </h3>
            </div>

            <div>
              <p className="mb-3 text-[0.85rem] text-text-secondary">
                Please verify this academic advancement action before proceeding:
              </p>

              <div className="my-4 flex flex-col gap-[0.3rem] rounded-[14px] border border-success-border bg-emerald-light p-[1.15rem]">
                <span className="text-[0.7rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark">
                  ACADEMIC PROMOTION PATH:
                </span>
                <strong className="text-[1.2rem] text-text-primary">
                  Class {selectedGrade} ➔ Class {nextGrade}
                </strong>
                <span className="text-[1.35rem] font-black tracking-[-0.03em] text-emerald-dark tabular-nums">
                  {selectedIDs.length} of {gradeStudents.length} Students Selected
                </span>
              </div>

              <p className="flex items-center gap-[0.4rem] text-[0.76rem] text-text-secondary">
                <ShieldIcon className="size-4 shrink-0 text-emerald-dark" />
                <span>Advances student grade levels across the entire school registry.</span>
              </p>
            </div>

            <div className="mt-5 flex gap-3 max-[440px]:flex-col-reverse">
              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border-0 bg-[#f1f5f9] px-[1.15rem] py-2 font-sans text-[0.82rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] max-[440px]:w-full"
                onClick={handleCancelPromotion}
              >
                <XIcon className="size-[18px] shrink-0" />
                <span>Cancel</span>
              </button>

              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] max-[440px]:w-full"
                onClick={handleProceedPromotion}
              >
                <CheckIcon className="size-[18px] shrink-0" />
                <span>Proceed & Promote</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default AdminPromoteClass;

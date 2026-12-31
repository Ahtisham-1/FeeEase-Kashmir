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

const controlButtonClass =
  "inline-flex h-8 shrink-0 cursor-pointer items-center justify-center gap-1.5 whitespace-nowrap rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-[13px] font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors duration-150 hover:bg-[#fafafa] focus-visible:outline-[#161618] disabled:pointer-events-none disabled:opacity-45";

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
  const nextGradeLabel = nextGrade === "Graduated" ? "Graduated" : `Class ${nextGrade}`;

  const filteredStudents = gradeStudents.filter((student) =>
    student.name.toLowerCase().includes(searchQuery.toLowerCase()),
  );

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="Class Promotion Tool"
    >
      <form onSubmit={handleInitiatePromotion}>
        {/* Card Header: Grade Picker & Promotion Trajectory */}
        <div className="flex flex-wrap items-center justify-between gap-4 border-b border-[#f0f0f0] px-5 py-4">
          <div className="min-w-0">
            <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
              Annual academic class promotion
            </h2>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center rounded-full border border-[#e6e8ea] bg-[#f4f4f5] px-2.5 py-0.5 text-xs font-medium text-[#525252]">
                Class {selectedGrade}
              </span>
              <ArrowRightIcon className="size-3.5 shrink-0 text-[#707070]" />
              <span className="inline-flex items-center rounded-full border border-[#cfe9da] bg-[#f0faf4] px-2.5 py-0.5 text-xs font-medium text-[#167e4b]">
                {nextGradeLabel}
              </span>
            </div>
          </div>

          <div className="flex flex-col gap-1">
            <label
              htmlFor="promote-grade-select"
              className="text-xs font-medium text-[#525252]"
            >
              Grade to promote
            </label>
            <select
              id="promote-grade-select"
              className="select-chevron-ink h-9 min-w-[160px] cursor-pointer appearance-none rounded-[8px] border border-[#e6e8ea] bg-white pl-3 pr-9 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 hover:bg-[#fafafa] focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10"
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
        </div>

        {/* Toolbar: Search & Bulk Selection */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#f0f0f0] bg-[#fafafa]/50 px-5 py-3">
          <div className="relative flex w-full max-w-[360px] items-center">
            <SearchIcon className="pointer-events-none absolute left-3 size-4 text-[#707070]" />
            <input
              id="student-search-input"
              type="text"
              className="h-9 w-full rounded-[8px] border border-[#e6e8ea] bg-white pl-9 pr-9 text-sm text-[#161618] placeholder:text-[#707070] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10"
              placeholder="Search student name to filter…"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              aria-label="Search students by name"
            />
            {searchQuery && (
              <button
                type="button"
                className="absolute right-2 grid size-6 cursor-pointer place-items-center rounded-md text-[#707070] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
                onClick={() => setSearchQuery("")}
                aria-label="Clear search"
                title="Clear search"
              >
                <XIcon className="size-3.5" />
              </button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              className={controlButtonClass}
              onClick={handleSelectAll}
              disabled={gradeStudents.length === 0}
            >
              <CheckIcon className="size-3.5 shrink-0 text-[#525252]" />
              <span>Select all ({gradeStudents.length})</span>
            </button>
            <button
              type="button"
              className={controlButtonClass}
              onClick={handleDeselectAll}
              disabled={selectedIDs.length === 0}
            >
              <XIcon className="size-3.5 shrink-0 text-[#525252]" />
              <span>Deselect all</span>
            </button>
          </div>
        </div>

        {/* Checklist Rows */}
        {gradeStudents.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-[#707070]">
            No students enrolled in Class {selectedGrade} to promote.
          </div>
        ) : filteredStudents.length === 0 ? (
          <div className="px-5 py-10 text-center text-sm text-[#707070]">
            No students found matching &ldquo;{searchQuery}&rdquo;.
          </div>
        ) : (
          <div className="thin-scrollbar max-h-[380px] overflow-y-auto divide-y divide-[#f0f0f0]">
            {filteredStudents.map((student) => {
              const isChecked = selectedIDs.includes(student.id);

              return (
                <div
                  key={student.id}
                  className="flex h-14 cursor-pointer items-center justify-between gap-3 px-5 transition-colors duration-150 hover:bg-[#fcfcfc]"
                  onClick={() => handleToggle(student.id)}
                >
                  <div className="flex min-w-0 items-center gap-3">
                    <span className="grid size-8 shrink-0 place-items-center rounded-full border border-[#e6e8ea] bg-[#f5f5f5] text-[#525252]">
                      <UserIcon className="size-4" />
                    </span>
                    <div className="min-w-0">
                      <p
                        className={`truncate text-sm font-medium ${
                          isChecked ? "text-[#161618]" : "text-[#707070]"
                        }`}
                      >
                        {student.name}
                      </p>
                      <p className="font-mono text-[11.5px] text-[#707070]">
                        ID: {student.id}
                      </p>
                    </div>
                  </div>

                  <div onClick={(e) => e.stopPropagation()}>
                    <input
                      type="checkbox"
                      className="size-4 cursor-pointer accent-[#167e4b]"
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

        {/* Footer Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
          <p className="text-xs text-[#707070] tabular-nums">
            <strong className="font-semibold text-[#161618]">{selectedIDs.length}</strong> of{" "}
            <strong className="font-semibold text-[#161618]">{gradeStudents.length}</strong> selected · Unchecked students remain in Class {selectedGrade}.
          </p>

          <button
            type="submit"
            className="inline-flex min-h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 py-2 text-center text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-45 max-[480px]:w-full"
            disabled={selectedIDs.length === 0}
          >
            <TrendingUpIcon className="size-4 shrink-0" />
            <span>
              Promote {selectedIDs.length} Student{selectedIDs.length === 1 ? "" : "s"} to {nextGradeLabel}
            </span>
          </button>
        </div>
      </form>

      {/* Confirmation Modal */}
      {isConfirmModalOpen && (
        <div
          className="fixed inset-0 z-50 flex animate-overlay-fade-in items-center justify-center bg-black/30 p-4 backdrop-blur-[2px]"
          onClick={handleCancelPromotion}
          role="dialog"
          aria-modal="true"
          aria-labelledby="promo-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[calc(100dvh-2rem)] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_20px_40px_-8px_rgba(0,0,0,0.16)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#f0f0f0] px-5 py-4">
              <div>
                <h3
                  id="promo-confirm-title"
                  className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]"
                >
                  Confirm class cohort promotion
                </h3>
                <p className="mt-0.5 text-xs text-[#707070]">
                  Please verify this academic advancement action before proceeding
                </p>
              </div>
              <button
                type="button"
                className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
                onClick={handleCancelPromotion}
                aria-label="Close confirmation modal"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <div className="flex flex-col gap-4 px-5 py-5">
              <div className="flex flex-col gap-1.5 rounded-[12px] border border-[#e6e8ea] bg-[#fafafa] p-4">
                <span className="text-xs font-medium text-[#707070]">
                  Academic promotion path
                </span>
                <strong className="inline-flex flex-wrap items-center gap-2 text-[15px] font-semibold text-[#161618]">
                  <span>Class {selectedGrade}</span>
                  <ArrowRightIcon className="size-4 shrink-0 text-[#525252]" />
                  <span>{nextGradeLabel}</span>
                </strong>
                <span className="mt-1 text-[30px] font-semibold leading-9 tracking-[-0.02em] text-[#161618] tabular-nums">
                  {selectedIDs.length} of {gradeStudents.length}
                </span>
                <span className="text-xs text-[#707070]">
                  students selected for promotion
                </span>
              </div>

              <p className="flex items-start gap-2 text-xs leading-relaxed text-[#6b6b70]">
                <ShieldIcon className="mt-0.5 size-4 shrink-0 text-[#525252]" />
                <span>Advances student grade levels across the entire school registry.</span>
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
                onClick={handleCancelPromotion}
              >
                Cancel
              </button>

              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b]"
                onClick={handleProceedPromotion}
              >
                <CheckIcon className="size-4 shrink-0" />
                <span>Proceed &amp; Promote</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

export default AdminPromoteClass;

import { useState } from "react";
import type { Student, FeeObligation } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { formatRupees } from "../../utils/format";
import { CheckCircleIcon, XIcon, PlusIcon, ShieldIcon } from "../common/Icons";

export interface AdminAssignFeesFormProps {
  assignFees: number;
  pickMonth: string[];
  pickClass: string[];
  feeObligations: FeeObligation[];
  students: Student[];
  onInputChange: (value: number) => void;
  onSubmitFeesForm: (
    targetClass: string,
    targetMonth: string,
    assignFees: number,
    academicYear: number
  ) => void;
}

const inputClass =
  "h-10 w-full rounded-[8px] border border-[#e6e8ea] bg-white px-3 text-sm font-normal text-[#161618] placeholder:text-[#707070] shadow-[0_1px_2px_rgba(0,0,0,0.03)] outline-none transition-[border-color,box-shadow] duration-150 focus:border-[#161618] focus:ring-2 focus:ring-[#161618]/10";

const labelClass = "text-xs font-medium text-[#525252]";

export function AdminAssignFeesForm({
  assignFees,
  pickMonth,
  pickClass,
  feeObligations,
  students,
  onInputChange,
  onSubmitFeesForm,
}: AdminAssignFeesFormProps) {
  const currentAcademicYear = new Date().getFullYear();

  const [selectGrade, setSelectGrade] = useState(pickClass[0] || "1st");
  const [selectMonth, setSelectMonth] = useState(pickMonth[0] || "January");
  const [feeInputString, setFeeInputString] = useState(String(assignFees));
  const [validationError, setValidationError] = useState<string | null>(null);
  const [isConfirmModalOpen, setIsConfirmModalOpen] = useState(false);

  const classStudents = students.filter((s) => s.gradeName === selectGrade);
  const transportCount = classStudents.filter((s) => Boolean(s.hasTransport)).length;
  const standardCount = classStudents.length - transportCount;
  const parsedFee = Number(feeInputString) || 0;

  // Sum of each bus student's ACTUAL individual transport fee (no hardcoded rate).
  const transportExtraTotal = classStudents.reduce(
    (sum, s) => sum + (s.hasTransport ? (s.transportFee ?? 0) : 0),
    0
  );
  const totalBatchAmount = parsedFee * classStudents.length + transportExtraTotal;

  // Months of the current session already billed for this class — one scan.
  const classStudentIds = new Set(classStudents.map((s) => s.id));
  const assignedMonthsForClass = new Set<string>();
  for (const bill of feeObligations) {
    if (bill.academicYear === currentAcademicYear && classStudentIds.has(bill.studentId)) {
      assignedMonthsForClass.add(bill.month);
    }
  }
  const isCurrentSelectionAssigned = assignedMonthsForClass.has(selectMonth);

  function handleFormSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setValidationError(null);

    const validFee = Number(feeInputString);

    if (isNaN(validFee) || validFee <= 0) {
      setValidationError("Please specify a valid tuition fee amount greater than ₹0.");
      return;
    }

    if (classStudents.length === 0) {
      setValidationError(`No students currently enrolled in Class ${selectGrade}. Enroll students first.`);
      return;
    }

    if (isCurrentSelectionAssigned) {
      setValidationError(
        `Class ${selectGrade} has already been assigned fee obligations for ${selectMonth} (${currentAcademicYear}).`
      );
      return;
    }

    setIsConfirmModalOpen(true);
  }

  function handleCancelGeneration() {
    setIsConfirmModalOpen(false);
  }

  useModalBehavior(isConfirmModalOpen, handleCancelGeneration);

  function handleProceedGeneration() {
    const validFee = Number(feeInputString);
    onSubmitFeesForm(selectGrade, selectMonth, validFee, currentAcademicYear);
    setIsConfirmModalOpen(false);
  }

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="Generate Class Fees"
    >
      <div className="border-b border-[#f0f0f0] px-5 py-4">
        <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
          Generate monthly class fee obligations
        </h2>
        <p className="mt-0.5 text-xs text-[#707070]">
          Issue tuition and individual bus transport fee obligations for a classroom
        </p>
      </div>

      <form onSubmit={handleFormSubmit}>
        <div className="flex flex-col gap-4 px-5 py-5">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
            {/* 1. Target Classroom */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="assign-class-select" className={labelClass}>
                Target classroom
              </label>
              <select
                id="assign-class-select"
                className={`${inputClass} select-chevron-ink cursor-pointer appearance-none pr-9`}
                value={selectGrade}
                onChange={(e) => setSelectGrade(e.target.value)}
              >
                {pickClass.map((grade) => (
                  <option value={grade} key={grade}>
                    Class {grade}
                  </option>
                ))}
              </select>
            </div>

            {/* 2. Target Academic Month */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="assign-month-select" className={labelClass}>
                Academic month ({currentAcademicYear})
              </label>
              <select
                id="assign-month-select"
                className={`${inputClass} select-chevron-ink cursor-pointer appearance-none pr-9`}
                value={selectMonth}
                onChange={(e) => setSelectMonth(e.target.value)}
              >
                {pickMonth.map((month) => {
                  const alreadyAssigned = assignedMonthsForClass.has(month);
                  return (
                    <option
                      value={month}
                      key={month}
                      disabled={alreadyAssigned}
                    >
                      {month} {alreadyAssigned ? `(Assigned ${currentAcademicYear})` : ""}
                    </option>
                  );
                })}
              </select>
            </div>

            {/* 3. Assigned Tuition Fee */}
            <div className="flex flex-col gap-1.5">
              <label htmlFor="assign-fee-amount-input" className={labelClass}>
                Base tuition fee per student (₹)
              </label>
              <div className="relative flex items-center">
                <span className="pointer-events-none absolute left-3 text-sm font-medium text-[#707070]">
                  ₹
                </span>
                <input
                  id="assign-fee-amount-input"
                  type="number"
                  className={`${inputClass} pl-7 tabular-nums`}
                  placeholder="Enter fee amount"
                  value={feeInputString}
                  onChange={(e) => {
                    setFeeInputString(e.target.value);
                    onInputChange(Number(e.target.value) || 0);
                    if (validationError) setValidationError(null);
                  }}
                  min="1"
                />
              </div>
            </div>
          </div>

          {isCurrentSelectionAssigned && (
            <div
              className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3.5 py-2.5 text-xs font-medium text-[#b91c1c]"
              role="alert"
            >
              <strong>Notice:</strong> Fees for Class {selectGrade} ({selectMonth} {currentAcademicYear}) have already been created.
            </div>
          )}

          {validationError && (
            <div
              className="rounded-[8px] border border-[#fbe3e3] bg-[#fbf2f0] px-3.5 py-2.5 text-xs font-medium text-[#b91c1c]"
              role="alert"
            >
              {validationError}
            </div>
          )}
        </div>

        {/* Footer Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
          <p className="text-xs text-[#707070] tabular-nums">
            {classStudents.length === 0 ? (
              <span>No students enrolled in Class {selectGrade}</span>
            ) : (
              <>
                <strong className="font-semibold text-[#161618]">{classStudents.length}</strong>{" "}
                student{classStudents.length === 1 ? "" : "s"} · Total batch{" "}
                <strong className="font-semibold text-[#161618]">{formatRupees(totalBatchAmount)}</strong>
                {transportCount > 0 ? ` (includes ${transportCount} bus)` : ""}
              </>
            )}
          </p>

          <button
            type="submit"
            className="inline-flex min-h-9 shrink-0 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 py-2 text-center text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b] disabled:pointer-events-none disabled:opacity-45 max-[480px]:w-full"
            disabled={isCurrentSelectionAssigned || classStudents.length === 0}
          >
            <PlusIcon className="size-4 shrink-0" />
            <span>
              Generate Fees for Class {selectGrade} ({selectMonth} {currentAcademicYear})
            </span>
          </button>
        </div>
      </form>

      {/* Confirmation Modal */}
      {isConfirmModalOpen && (
        <div
          className="fixed inset-0 z-50 flex animate-overlay-fade-in items-center justify-center bg-black/30 p-4 backdrop-blur-[2px]"
          onClick={handleCancelGeneration}
          role="dialog"
          aria-modal="true"
          aria-labelledby="batch-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[calc(100dvh-2rem)] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[16px] border border-[#e6e8ea] bg-white shadow-[0_20px_40px_-8px_rgba(0,0,0,0.16)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 border-b border-[#f0f0f0] px-5 py-4">
              <div>
                <h3
                  id="batch-confirm-title"
                  className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]"
                >
                  Confirm batch fee generation
                </h3>
                <p className="mt-0.5 text-xs text-[#707070]">
                  You are about to issue monthly fee obligations for an entire classroom
                </p>
              </div>
              <button
                type="button"
                className="grid size-8 shrink-0 cursor-pointer place-items-center rounded-[8px] text-[#525252] transition-colors hover:bg-black/[0.05] hover:text-[#161618] focus-visible:outline-[#161618]"
                onClick={handleCancelGeneration}
                aria-label="Close confirmation modal"
              >
                <XIcon className="size-4" />
              </button>
            </div>

            <div className="flex flex-col gap-4 px-5 py-5">
              <div className="flex flex-col gap-1.5 rounded-[12px] border border-[#e6e8ea] bg-[#fafafa] p-4">
                <span className="text-xs font-medium text-[#707070]">
                  Target class &amp; session
                </span>
                <strong className="text-[15px] font-semibold text-[#161618]">
                  Class {selectGrade} — {selectMonth} {currentAcademicYear}
                </strong>
                <span className="mt-1 text-[30px] font-semibold leading-9 tracking-[-0.02em] text-[#161618] tabular-nums">
                  {formatRupees(totalBatchAmount)}
                </span>
                <span className="text-xs text-[#707070] tabular-nums">
                  Cohort: {classStudents.length} student{classStudents.length === 1 ? "" : "s"} ({standardCount} standard @ {formatRupees(parsedFee)}
                  {transportCount > 0 ? ` + ${transportCount} bus transport (+${formatRupees(transportExtraTotal)})` : ""})
                </span>
              </div>

              <p className="flex items-start gap-2 text-xs leading-relaxed text-[#6b6b70]">
                <ShieldIcon className="mt-0.5 size-4 shrink-0 text-[#525252]" />
                <span>Each bus-enrolled student&apos;s individual transport fee is added on top of the base tuition.</span>
              </p>
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#f0f0f0] bg-[#fafafa]/70 px-5 py-3.5">
              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center rounded-[8px] border border-[#e6e8ea] bg-white px-4 text-sm font-medium text-[#161618] shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-colors hover:bg-[#fafafa] focus-visible:outline-[#161618]"
                onClick={handleCancelGeneration}
              >
                Cancel
              </button>

              <button
                type="button"
                className="inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-[8px] border border-[#167e4b] bg-[#167e4b] px-4 text-sm font-medium text-white shadow-[0_1px_2px_rgba(0,0,0,0.05)] transition-[background-color,box-shadow] duration-150 hover:border-[#12693e] hover:bg-[#12693e] hover:shadow-[0_6px_16px_-6px_rgba(22,126,75,0.45)] focus-visible:outline-[#167e4b]"
                onClick={handleProceedGeneration}
              >
                <CheckCircleIcon className="size-4 shrink-0" />
                <span>Proceed &amp; Generate Bills</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

export default AdminAssignFeesForm;

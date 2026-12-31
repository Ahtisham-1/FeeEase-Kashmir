import { useState } from "react";
import type { Student, FeeObligation } from "../../types";
import { useModalBehavior } from "../../hooks/useModalBehavior";
import { formatRupees } from "../../utils/format";
import { CalendarIcon, CheckCircleIcon, XIcon, PlusIcon, ShieldIcon } from "../common/Icons";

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
    <div
      className="relative mx-auto w-full max-w-[940px] animate-card-enter rounded-[20px] border border-card-border bg-card-bg px-7 py-6 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Generate Class Fees"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <CalendarIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>GENERATE MONTHLY CLASS FEE OBLIGATIONS</span>
      </div>

      <form onSubmit={handleFormSubmit}>
        <div className="grid grid-cols-[1fr_1.25fr_1fr] gap-[0.85rem] max-[768px]:grid-cols-1">
          {/* 1. Target Classroom */}
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="assign-class-select"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              TARGET CLASSROOM
            </label>
            <select
              id="assign-class-select"
              className="select-chevron min-h-[44px] w-full cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-3 pl-4 pr-10 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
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
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="assign-month-select"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              ACADEMIC MONTH ({currentAcademicYear})
            </label>
            <select
              id="assign-month-select"
              className="select-chevron min-h-[44px] w-full cursor-pointer appearance-none rounded-[14px] border border-input-border bg-input-bg py-3 pl-4 pr-10 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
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
          <div className="flex w-full flex-col gap-[0.4rem]">
            <label
              htmlFor="assign-fee-amount-input"
              className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary"
            >
              BASE TUITION FEE PER STUDENT (₹)
            </label>
            <div className="relative flex w-full items-center">
              <span className="pointer-events-none absolute left-4 text-[1rem] font-extrabold text-emerald-dark">
                ₹
              </span>
              <input
                id="assign-fee-amount-input"
                type="number"
                className="min-h-[44px] w-full rounded-[14px] border border-input-border bg-input-bg py-3 pl-[2.2rem] pr-4 font-sans text-[16px] font-semibold text-text-primary outline-none transition-all duration-[160ms] ease-in-out focus:border-emerald-primary focus:bg-white focus:shadow-[0_0_0_3px_rgba(16,185,129,0.15)]"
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
            className="mt-[0.65rem] rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold text-danger-text"
            role="alert"
          >
            <strong>Notice:</strong> Fees for Class {selectGrade} ({selectMonth} {currentAcademicYear}) have already been created.
          </div>
        )}

        {validationError && (
          <div
            className="mt-[0.65rem] rounded-[8px] border border-danger-border bg-danger-bg px-4 py-[0.65rem] text-[0.82rem] font-semibold text-danger-text"
            role="alert"
          >
            {validationError}
          </div>
        )}

        <button
          type="submit"
          className="mt-[0.65rem] inline-flex min-h-[44px] w-full cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] disabled:translate-y-0 disabled:cursor-not-allowed disabled:bg-[#cbd5e1] disabled:bg-none disabled:text-[#64748b] disabled:opacity-45 disabled:shadow-none"
          disabled={isCurrentSelectionAssigned || classStudents.length === 0}
        >
          <PlusIcon className="size-[18px] shrink-0" />
          <span>
            Generate Fees for Class {selectGrade} ({selectMonth} {currentAcademicYear})
          </span>
        </button>
      </form>

      {/* Confirmation Modal */}
      {isConfirmModalOpen && (
        <div
          className="fixed inset-0 z-[1000] flex animate-overlay-fade-in items-center justify-center bg-slate-900/45 p-4 backdrop-blur-[8px]"
          onClick={handleCancelGeneration}
          role="dialog"
          aria-modal="true"
          aria-labelledby="batch-confirm-title"
        >
          <div
            className="thin-scrollbar max-h-[90vh] w-full max-w-[480px] animate-modal-pop-in overflow-y-auto rounded-[20px] border border-input-border bg-white p-[1.85rem] shadow-modal max-[480px]:rounded-[14px] max-[480px]:px-4 max-[480px]:py-5"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="mb-[1.15rem]">
              <h3
                id="batch-confirm-title"
                className="text-[1.1rem] font-extrabold tracking-[-0.02em] text-text-primary"
              >
                CONFIRM BATCH FEE GENERATION
              </h3>
            </div>

            <div>
              <p className="mb-3 text-[0.85rem] text-text-secondary">
                You are about to issue monthly fee obligations for an entire classroom:
              </p>

              <div className="my-4 flex flex-col gap-[0.3rem] rounded-[14px] border border-success-border bg-emerald-light p-[1.15rem]">
                <span className="text-[0.7rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark">
                  TARGET CLASS & SESSION:
                </span>
                <strong className="text-[1.2rem] text-text-primary">
                  Class {selectGrade} — {selectMonth} {currentAcademicYear}
                </strong>
                <span className="text-[clamp(1.3rem,4vw,1.7rem)] font-black tracking-[-0.03em] text-emerald-dark tabular-nums">
                  {formatRupees(totalBatchAmount)} Total Batch
                </span>
                <span className="text-[0.76rem] text-text-secondary">
                  Cohort: {classStudents.length} Students ({standardCount} Standard @ {formatRupees(parsedFee)}{transportCount > 0 ? ` + ${transportCount} Bus Transport (+${formatRupees(transportExtraTotal)})` : ""})
                </span>
              </div>

              <p className="flex items-center gap-[0.4rem] text-[0.76rem] text-text-secondary">
                <ShieldIcon className="size-4 shrink-0 text-emerald-dark" />
                <span>Each bus-enrolled student's individual transport fee is added on top of the base tuition.</span>
              </p>
            </div>

            <div className="mt-5 flex gap-3 max-[440px]:flex-col-reverse">
              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-[0.45rem] whitespace-nowrap rounded-full border-0 bg-[#f1f5f9] px-[1.15rem] py-2 font-sans text-[0.82rem] font-bold text-text-primary shadow-none transition-all duration-[160ms] ease-in-out hover:bg-[#e2e8f0] max-[440px]:w-full"
                onClick={handleCancelGeneration}
              >
                <XIcon className="size-[18px] shrink-0" />
                <span>Cancel</span>
              </button>

              <button
                type="button"
                className="inline-flex min-h-[44px] cursor-pointer items-center justify-center gap-2 rounded-[14px] border-0 bg-emerald-gradient px-[1.35rem] py-3 font-sans text-[0.9rem] font-extrabold text-white shadow-emerald-glow transition-all duration-[160ms] ease-in-out hover:-translate-y-px hover:shadow-emerald-glow-hover hover:brightness-105 active:translate-y-px active:brightness-[0.96] max-[440px]:w-full"
                onClick={handleProceedGeneration}
              >
                <CheckCircleIcon className="size-[18px] shrink-0" />
                <span>Proceed & Generate Bills</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default AdminAssignFeesForm;

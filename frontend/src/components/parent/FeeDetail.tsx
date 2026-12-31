import type { Student, FeeObligation, Payment } from "../../types";
import {
  getStudentFinancialSummary,
  calculateSequentialFeeKnockout,
} from "../../utils/feeCalculator";
import { formatRupees } from "../../utils/format";
import { CreditCardIcon, CheckCircleIcon, AlertCircleIcon, CalendarIcon } from "../common/Icons";

export interface FeeDetailProps {
  student: Student | undefined;
  feeObligations: FeeObligation[];
  payments: Payment[];
}

export function FeeDetail({
  student,
  feeObligations,
  payments,
}: FeeDetailProps) {
  if (!student) {
    return (
      <div
        className="relative flex min-h-[380px] w-full animate-card-enter flex-col items-center justify-center rounded-[20px] border border-card-border bg-card-bg px-6 py-10 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px]"
        role="region"
        aria-label="Fee Ledger"
      >
        <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
          STUDENT FEE LEDGER
        </div>
        <p className="mb-[0.2rem] text-center text-[0.92rem] text-text-primary">
          No student selected.
        </p>
      </div>
    );
  }

  const { totalAssigned, totalPaid, netBalance } = getStudentFinancialSummary(
    student.id,
    feeObligations,
    payments
  );

  const sequentialKnockoutSchedule = calculateSequentialFeeKnockout(
    student.id,
    feeObligations,
    payments
  );

  return (
    <div
      className="relative flex min-h-[380px] w-full animate-card-enter flex-col rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Fee Ledger Breakdown"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <CreditCardIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>FEE BREAKDOWN — {student.name.toUpperCase()} (CLASS {student.gradeName})</span>
      </div>

      {/* Top Stats Ribbon */}
      <div className="mb-5 grid grid-cols-3 gap-3 rounded-[14px] border border-input-border bg-input-bg p-4 max-[600px]:grid-cols-1 max-[600px]:gap-[0.65rem]">
        <div className="flex flex-col">
          <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            TOTAL ASSIGNED
          </span>
          <strong className="mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] text-text-primary tabular-nums">
            {formatRupees(totalAssigned)}
          </strong>
        </div>

        <div className="flex flex-col">
          <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            TOTAL PAID
          </span>
          <strong className="mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] text-emerald-dark tabular-nums">
            {formatRupees(totalPaid)}
          </strong>
        </div>

        <div className="flex flex-col">
          <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
            NET BALANCE
          </span>
          <strong
            className={`mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] tabular-nums ${
              netBalance === 0 ? "text-emerald-dark" : "text-amber-primary"
            }`}
          >
            {formatRupees(netBalance)}
          </strong>
        </div>
      </div>

      {/* Real-time Settlement Status Ribbon */}
      {netBalance === 0 && sequentialKnockoutSchedule.length > 0 && (
        <div className="my-3 flex items-center gap-2 rounded-[8px] border border-success-border bg-success-bg px-[0.85rem] py-[0.55rem] text-[0.82rem] font-semibold text-success-text">
          <CheckCircleIcon className="size-4 shrink-0" />
          <span>All assigned fee obligations for {student.name} are fully settled!</span>
        </div>
      )}

      {netBalance > 0 && (
        <div className="my-3 flex items-center justify-between gap-2 rounded-[8px] border border-warning-border bg-warning-bg px-[0.85rem] py-[0.55rem] text-[0.82rem] font-semibold text-warning-text">
          <span className="inline-flex items-center gap-[0.4rem]">
            <AlertCircleIcon className="size-4 shrink-0" />
            <span>Outstanding dues requiring payment:</span>
          </span>
          <strong className="text-[0.9rem] tabular-nums">{formatRupees(netBalance)}</strong>
        </div>
      )}

      {/* Monthly Fee Schedule Feed */}
      <div className="thin-scrollbar flex max-h-[240px] flex-col gap-[0.65rem] overflow-y-auto pr-1">
        {sequentialKnockoutSchedule.length === 0 ? (
          <p className="px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
            No fee obligations assigned for this academic session.
          </p>
        ) : (
          sequentialKnockoutSchedule.map((obligation) => {
            const isFullyCleared = obligation.isCovered;
            const isPartiallyPaid = obligation.paidAmount > 0 && !isFullyCleared;

            return (
              <div
                key={obligation.id}
                className="flex items-center justify-between gap-3 rounded-[14px] border border-card-border bg-white px-[1.15rem] py-[0.85rem] shadow-item transition-all duration-[160ms] ease-in-out hover:border-[#cbd5e1] hover:shadow-item-hover max-[520px]:flex-col max-[520px]:items-start max-[520px]:gap-[0.65rem]"
              >
                <div className="flex flex-col items-start gap-[0.2rem]">
                  <strong className="flex flex-wrap items-center gap-[0.4rem] text-[0.9rem] font-bold text-text-primary">
                    <CalendarIcon className="size-[15px] shrink-0 text-emerald-dark" />
                    <span>{obligation.month} {obligation.academicYear}</span>
                  </strong>
                  <span className="text-[0.76rem] text-text-secondary">
                    {obligation.feeType === "tuition+transport"
                      ? "Tuition + Bus Transport"
                      : "Tuition Fee"}
                  </span>
                </div>

                <div className="flex shrink-0 items-center gap-[0.65rem] max-[520px]:w-full max-[520px]:justify-between">
                  <div className="flex flex-col items-end gap-[0.15rem]">
                    <span className="text-[0.95rem] font-extrabold text-text-primary tabular-nums">
                      {formatRupees(obligation.feeAmount)}
                    </span>

                    {/* Real-time Monthly Net Balance Feedback */}
                    {isPartiallyPaid && (
                      <span className="text-[0.72rem] font-bold tracking-[-0.01em] text-amber-primary">
                        Paid: {formatRupees(obligation.paidAmount)} • Due: {formatRupees(obligation.remainingDue)}
                      </span>
                    )}
                  </div>

                  <span
                    className={`inline-flex items-center gap-[0.3rem] whitespace-nowrap rounded-full border px-3 py-[0.3rem] text-[0.72rem] font-extrabold uppercase tracking-[0.04em] ${
                      isFullyCleared
                        ? "border-success-border bg-success-bg text-success-text"
                        : "border-warning-border bg-warning-bg text-warning-text"
                    }`}
                  >
                    {isFullyCleared ? (
                      <>
                        <CheckCircleIcon className="size-[14px] shrink-0" />
                        <span>Cleared</span>
                      </>
                    ) : isPartiallyPaid ? (
                      <>
                        <AlertCircleIcon className="size-[14px] shrink-0" />
                        <span>Due: {formatRupees(obligation.remainingDue)}</span>
                      </>
                    ) : (
                      <>
                        <AlertCircleIcon className="size-[14px] shrink-0" />
                        <span>Due</span>
                      </>
                    )}
                  </span>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

export default FeeDetail;

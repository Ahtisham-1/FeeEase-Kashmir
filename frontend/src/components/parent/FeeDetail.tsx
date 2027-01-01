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
      <section
        className="flex w-full flex-col items-center justify-center rounded-[12px] border border-[#e6e8ea] bg-white px-6 py-12 text-center shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
        role="region"
        aria-label="Fee Ledger"
      >
        <h2 className="text-[15px] font-semibold tracking-[-0.015em] text-[#161618]">
          Student Fee Ledger
        </h2>
        <p className="mt-1 text-sm text-[#707070]">No student selected.</p>
      </section>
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
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      role="region"
      aria-label="Fee Ledger Breakdown"
    >
      {/* Card Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#f0f0f0] px-4 py-3 sm:px-5 sm:py-4">
        <div className="flex min-w-0 items-center gap-2.5">
          <CreditCardIcon className="size-4 shrink-0 text-[#525252]" />
          <div className="min-w-0">
            <h2 className="truncate text-[15px] font-semibold tracking-[-0.015em] text-[#161618] sm:text-[16px]">
              Fee Breakdown — {student.name}
            </h2>
            <p className="text-xs text-[#707070]">Class {student.gradeName}</p>
          </div>
        </div>
      </div>

      {/* Connected 3-Column KPI Strip (single row on phone & desktop) */}
      <div className="grid grid-cols-3 divide-x divide-[#f0f0f0] border-b border-[#f0f0f0]">
        <div className="flex min-w-0 flex-col gap-0.5 px-3 py-2.5 transition-colors duration-150 hover:bg-[#fcfcfc] sm:gap-1 sm:px-5 sm:py-3.5">
          <span className="truncate text-[11px] font-medium text-[#6b6b70] sm:text-xs">Total assigned</span>
          <strong className="whitespace-nowrap text-[16px] font-semibold leading-6 tracking-[-0.02em] text-[#161618] tabular-nums sm:text-[24px] sm:leading-7">
            {formatRupees(totalAssigned)}
          </strong>
        </div>

        <div className="flex min-w-0 flex-col gap-0.5 px-3 py-2.5 transition-colors duration-150 hover:bg-[#fcfcfc] sm:gap-1 sm:px-5 sm:py-3.5">
          <span className="truncate text-[11px] font-medium text-[#6b6b70] sm:text-xs">Total paid</span>
          <strong className="whitespace-nowrap text-[16px] font-semibold leading-6 tracking-[-0.02em] text-[#167e4b] tabular-nums sm:text-[24px] sm:leading-7">
            {formatRupees(totalPaid)}
          </strong>
        </div>

        <div className="flex min-w-0 flex-col gap-0.5 px-3 py-2.5 transition-colors duration-150 hover:bg-[#fcfcfc] sm:gap-1 sm:px-5 sm:py-3.5">
          <span className="truncate text-[11px] font-medium text-[#6b6b70] sm:text-xs">Net balance</span>
          <strong
            className={`whitespace-nowrap text-[16px] font-semibold leading-6 tracking-[-0.02em] tabular-nums sm:text-[24px] sm:leading-7 ${
              netBalance === 0 ? "text-[#167e4b]" : "text-[#b45309]"
            }`}
          >
            {formatRupees(netBalance)}
          </strong>
        </div>
      </div>

      {/* Settlement Status Banner */}
      {netBalance === 0 && sequentialKnockoutSchedule.length > 0 && (
        <div className="border-b border-[#f0f0f0] px-4 py-2 sm:px-5 sm:py-3">
          <div className="flex items-center gap-2 rounded-[8px] border border-[#cfe9da] bg-[#f0faf4] px-3 py-1.5 text-xs font-medium text-[#167e4b] sm:px-3.5 sm:py-2.5 sm:text-[13px]">
            <CheckCircleIcon className="size-3.5 shrink-0 sm:size-4" />
            <span>All assigned fee obligations for {student.name} are fully settled!</span>
          </div>
        </div>
      )}

      {netBalance > 0 && (
        <div className="border-b border-[#f0f0f0] px-4 py-2 sm:px-5 sm:py-3">
          <div className="flex items-center justify-between gap-2 rounded-[8px] border border-[#fde68a] bg-[#fffbeb] px-3 py-1.5 text-xs font-medium text-[#b45309] sm:px-3.5 sm:py-2.5 sm:text-[13px]">
            <span className="inline-flex min-w-0 items-center gap-1.5 sm:gap-2">
              <AlertCircleIcon className="size-3.5 shrink-0 sm:size-4" />
              <span className="truncate">Outstanding dues requiring payment:</span>
            </span>
            <strong className="shrink-0 font-semibold tabular-nums">{formatRupees(netBalance)}</strong>
          </div>
        </div>
      )}

      {/* Monthly Fee Schedule Feed */}
      <div className="thin-scrollbar divide-y divide-[#f0f0f0] sm:max-h-[340px] sm:overflow-y-auto">
        {sequentialKnockoutSchedule.length === 0 ? (
          <p className="px-4 py-8 text-center text-sm text-[#707070] sm:px-5 sm:py-10">
            No fee obligations assigned for this academic session.
          </p>
        ) : (
          sequentialKnockoutSchedule.map((obligation) => {
            const isFullyCleared = obligation.isCovered;
            const isPartiallyPaid = obligation.paidAmount > 0 && !isFullyCleared;

            return (
              <div
                key={obligation.id}
                className="flex items-center justify-between gap-2 px-4 py-2.5 transition-colors duration-150 hover:bg-[#fcfcfc] sm:gap-4 sm:px-5 sm:py-3.5"
              >
                <div className="flex min-w-0 flex-col gap-0.5">
                  <strong className="inline-flex items-center gap-1.5 text-[13.5px] font-medium leading-tight text-[#161618] sm:gap-2 sm:text-sm">
                    <CalendarIcon className="hidden size-4 shrink-0 text-[#707070] sm:inline-block" />
                    <span className="truncate">{obligation.month} {obligation.academicYear}</span>
                  </strong>
                  <span className="text-[11.5px] leading-tight text-[#707070] sm:pl-6 sm:text-xs">
                    {obligation.feeType === "tuition+transport"
                      ? "Tuition + Bus Transport"
                      : "Tuition Fee"}
                  </span>
                </div>

                <div className="flex shrink-0 items-center gap-2 sm:gap-3">
                  <div className="flex flex-col items-end gap-0.5">
                    <span className="text-[13.5px] font-semibold leading-tight text-[#161618] tabular-nums sm:text-sm">
                      {formatRupees(obligation.feeAmount)}
                    </span>

                    {isPartiallyPaid && (
                      <span className="whitespace-nowrap text-[11px] font-medium leading-tight text-[#b45309] tabular-nums sm:text-xs">
                        Paid: {formatRupees(obligation.paidAmount)} · Due: {formatRupees(obligation.remainingDue)}
                      </span>
                    )}
                  </div>

                  <span
                    className={`inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-full border px-2 py-0.5 text-[11px] font-medium sm:min-w-[108px] sm:px-2.5 sm:text-xs ${
                      isFullyCleared
                        ? "border-[#cfe9da] bg-[#f0faf4] text-[#167e4b]"
                        : "border-[#fde68a] bg-[#fffbeb] text-[#b45309]"
                    }`}
                  >
                    {isFullyCleared ? (
                      <>
                        <CheckCircleIcon className="size-3 shrink-0 sm:size-3.5" />
                        <span>Cleared</span>
                      </>
                    ) : isPartiallyPaid ? (
                      <>
                        <AlertCircleIcon className="size-3 shrink-0 sm:size-3.5" />
                        <span>Due: {formatRupees(obligation.remainingDue)}</span>
                      </>
                    ) : (
                      <>
                        <AlertCircleIcon className="size-3 shrink-0 sm:size-3.5" />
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
    </section>
  );
}

export default FeeDetail;

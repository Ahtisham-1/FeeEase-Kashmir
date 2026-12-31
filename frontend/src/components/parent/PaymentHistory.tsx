import type { Payment } from "../../types";
import { formatPaymentStatus, formatRupees, formatTimestamp } from "../../utils/format";
import { ReceiptIcon, CheckCircleIcon, AlertCircleIcon } from "../common/Icons";

export interface PaymentHistoryProps {
  payments: Payment[];
}

export function PaymentHistory({ payments }: PaymentHistoryProps) {
  // Newest receipts first
  const sortedPayments = [...payments].sort(
    (a, b) => new Date(b.dateTime).getTime() - new Date(a.dateTime).getTime(),
  );

  return (
    <div
      className="relative flex min-h-[380px] w-full animate-card-enter flex-col rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[960px]:min-h-0 max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Transaction Receipts"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <ReceiptIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>PAYMENT HISTORY & RECEIPTS</span>
      </div>

      <div className="thin-scrollbar flex max-h-[240px] flex-col gap-[0.65rem] overflow-y-auto pr-1">
        {sortedPayments.length === 0 ? (
          <p className="px-2 py-6 text-center text-[0.85rem] leading-[1.55] text-text-secondary">
            No transaction records found for this student.
          </p>
        ) : (
          sortedPayments.map((receipt) => {
            const isSuccess = receipt.status === "SUCCESS";

            return (
              <div
                key={receipt.id}
                className={`flex items-center justify-between gap-3 rounded-[14px] border border-card-border border-l-4 px-[1.15rem] py-[0.85rem] shadow-item transition-all duration-[160ms] ease-in-out hover:border-[#cbd5e1] hover:shadow-item-hover max-[520px]:flex-col max-[520px]:items-start max-[520px]:gap-[0.65rem] ${
                  isSuccess
                    ? "border-l-emerald-primary bg-white"
                    : "border-l-danger-text bg-[#fffafa]"
                }`}
              >
                <div className="flex flex-col items-start gap-[0.2rem]">
                  <span className="flex flex-wrap items-center gap-[0.4rem] text-[0.9rem] font-bold text-text-primary">
                    <ReceiptIcon className="size-[15px] shrink-0 text-emerald-dark" />
                    <span>Receipt: {receipt.id}</span>
                  </span>
                  <span className="text-[0.76rem] text-text-secondary">
                    {formatTimestamp(receipt.dateTime)}
                  </span>

                  {!isSuccess && (
                    <span className="text-[0.72rem] font-semibold text-danger-text">
                      {receipt.status === "FAILED"
                        ? "Declined by issuing bank • Balance not deducted"
                        : `${formatPaymentStatus(receipt.status)} • Not counted toward fee balance`}
                    </span>
                  )}
                </div>

                <div className="flex shrink-0 items-center gap-[0.65rem] max-[520px]:w-full max-[520px]:justify-between">
                  <span
                    className={`text-[0.95rem] font-extrabold tabular-nums ${
                      isSuccess
                        ? "text-emerald-dark"
                        : "text-danger-text line-through opacity-65"
                    }`}
                  >
                    {formatRupees(receipt.amount)}
                  </span>

                  <span
                    className={`inline-flex items-center gap-[0.3rem] whitespace-nowrap rounded-full border px-3 py-[0.3rem] text-[0.72rem] font-extrabold uppercase tracking-[0.04em] ${
                      isSuccess
                        ? "border-success-border bg-success-bg text-success-text"
                        : "border-danger-border bg-danger-bg text-danger-text"
                    }`}
                  >
                    {isSuccess ? (
                      <>
                        <CheckCircleIcon className="size-[14px] shrink-0" />
                        <span>Success</span>
                      </>
                    ) : (
                      <>
                        <AlertCircleIcon className="size-[14px] shrink-0" />
                        <span>{formatPaymentStatus(receipt.status)}</span>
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

export default PaymentHistory;

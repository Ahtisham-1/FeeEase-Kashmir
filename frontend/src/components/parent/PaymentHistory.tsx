import type { Payment } from "../../types";
import { formatPaymentStatus, formatRupees, formatTimestamp } from "../../utils/format";
import { CheckCircleIcon, AlertCircleIcon } from "../common/Icons";

export interface PaymentHistoryProps {
  payments: Payment[];
}

export function PaymentHistory({ payments }: PaymentHistoryProps) {
  // Newest receipts first
  const sortedPayments = [...payments].sort(
    (a, b) => new Date(b.dateTime).getTime() - new Date(a.dateTime).getTime(),
  );

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      role="region"
      aria-label="Transaction Receipts"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
        <div>
          <h2 className="text-[16px] font-semibold tracking-[-0.015em] text-[#161618]">
            Payment history & receipts
          </h2>
          <p className="mt-0.5 text-[13px] text-[#707070]">
            {sortedPayments.length} transaction{sortedPayments.length === 1 ? "" : "s"} · newest first
          </p>
        </div>
      </div>

      <div className="thin-scrollbar max-h-[420px] overflow-x-auto overflow-y-auto">
        <table className="w-full min-w-[540px] border-collapse text-left text-sm">
          <thead className="sticky top-0 z-10 bg-[#fafafa]">
            <tr>
              <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-[13px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Receipt
              </th>
              <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-[13px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Time
              </th>
              <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-right text-[13px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Amount
              </th>
              <th className="h-10 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-right text-[13px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Status
              </th>
            </tr>
          </thead>
          <tbody>
            {sortedPayments.length === 0 ? (
              <tr>
                <td
                  colSpan={4}
                  className="px-5 py-10 text-center text-sm text-[#707070]"
                >
                  No transaction records found for this student.
                </td>
              </tr>
            ) : (
              sortedPayments.map((receipt) => {
                const isSuccess = receipt.status === "SUCCESS";

                return (
                  <tr
                    key={receipt.id}
                    className="border-b border-[#f0f0f0] transition-colors duration-150 last:border-b-0 hover:bg-[#fcfcfc]"
                  >
                    <td className="px-4 py-3 first:pl-5 last:pr-5">
                      <p className="font-mono text-[13.5px] font-medium text-[#161618]">
                        {receipt.id}
                      </p>
                      {!isSuccess && (
                        <p className="mt-0.5 text-xs font-medium text-[#b91c1c]">
                          {receipt.status === "FAILED"
                            ? "Declined by issuing bank · Balance not deducted"
                            : `${formatPaymentStatus(receipt.status)} · Not counted toward fee balance`}
                        </p>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[13px] text-[#6b6b70] tabular-nums first:pl-5 last:pr-5">
                      {formatTimestamp(receipt.dateTime)}
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-right text-sm font-semibold tabular-nums first:pl-5 last:pr-5 ${
                        isSuccess
                          ? "text-[#161618]"
                          : "text-[#b91c1c] line-through opacity-75"
                      }`}
                    >
                      {formatRupees(receipt.amount)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right first:pl-5 last:pr-5">
                      <span
                        className={`inline-flex items-center gap-1 whitespace-nowrap rounded-full border px-2.5 py-0.5 text-xs font-medium ${
                          isSuccess
                            ? "border-[#cfe9da] bg-[#f0faf4] text-[#167e4b]"
                            : "border-[#fbe3e3] bg-[#fbf2f0] text-[#b91c1c]"
                        }`}
                      >
                        {isSuccess ? (
                          <>
                            <CheckCircleIcon className="size-3.5 shrink-0" />
                            <span>Success</span>
                          </>
                        ) : (
                          <>
                            <AlertCircleIcon className="size-3.5 shrink-0" />
                            <span>{formatPaymentStatus(receipt.status)}</span>
                          </>
                        )}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export default PaymentHistory;

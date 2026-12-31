import type { Payment, Student } from "../../types";
import { formatPaymentStatus, formatRupees, formatTimestamp } from "../../utils/format";
import { CheckCircleIcon, AlertCircleIcon, UserIcon } from "../common/Icons";

export interface AdminPaymentHistoryProps {
  payments: Payment[];
  students: Student[];
}

export function AdminPaymentHistory({
  payments,
  students,
}: AdminPaymentHistoryProps) {
  // Index students once instead of scanning the array for every receipt.
  const studentsById = new Map(students.map((student) => [student.id, student]));

  // Newest receipts first
  const sortedPayments = [...payments].sort(
    (a, b) => new Date(b.dateTime).getTime() - new Date(a.dateTime).getTime(),
  );

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="School Audit Log"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 px-5 py-4">
        <div>
          <h2 className="text-[20px] font-semibold tracking-[-0.015em] text-[#161618]">
            School-wide transaction audit log
          </h2>
          <p className="mt-0.5 text-[16px] text-[#707070]">
            {sortedPayments.length} transaction{sortedPayments.length === 1 ? "" : "s"} · newest first
          </p>
        </div>
      </div>

      <div className="thin-scrollbar max-h-[420px] overflow-x-auto overflow-y-auto">
        <table className="w-full min-w-[720px] border-collapse text-left text-[18px]">
          <thead className="sticky top-0 z-10 bg-[#fafafa]">
            <tr>
              <th className="h-12 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-[16px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Student
              </th>
              <th className="h-12 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-[16px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Receipt
              </th>
              <th className="h-12 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-[16px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Time
              </th>
              <th className="h-12 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-right text-[16px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Amount
              </th>
              <th className="h-12 whitespace-nowrap border-y border-[#f0f0f0] px-4 text-right text-[16px] font-semibold text-[#525252] first:pl-5 last:pr-5">
                Status
              </th>
            </tr>
          </thead>
          <tbody>
            {sortedPayments.length === 0 ? (
              <tr>
                <td
                  colSpan={5}
                  className="px-5 py-10 text-center text-[18px] text-[#707070]"
                >
                  No payments have been received school-wide yet.
                </td>
              </tr>
            ) : (
              sortedPayments.map((receipt) => {
                const student = studentsById.get(receipt.belongsTo);
                const isSuccess = receipt.status === "SUCCESS";

                return (
                  <tr
                    key={receipt.id}
                    className="h-16 border-b border-[#f0f0f0] transition-colors duration-150 last:border-b-0 hover:bg-[#fcfcfc]"
                  >
                    <td className="whitespace-nowrap px-4 py-3 first:pl-5 last:pr-5">
                      <div className="flex items-center gap-3">
                        <span className="grid size-9 shrink-0 place-items-center rounded-full border border-[#e6e8ea] bg-[#f5f5f5] text-[#525252]">
                          <UserIcon className="size-[18px]" />
                        </span>
                        <div className="min-w-0">
                          <p className="text-[18px] font-medium leading-snug text-[#161618]">
                            {student ? student.name : "Student (Archived)"}
                          </p>
                          {student && (
                            <p className="text-[16px] leading-snug text-[#707070]">
                              Class {student.gradeName}
                            </p>
                          )}
                        </div>
                      </div>
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 font-mono text-[16.5px] text-[#525252] first:pl-5 last:pr-5">
                      {receipt.id}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-[16px] text-[#6b6b70] tabular-nums first:pl-5 last:pr-5">
                      {formatTimestamp(receipt.dateTime)}
                    </td>
                    <td
                      className={`whitespace-nowrap px-4 py-3 text-right text-[18px] font-semibold tabular-nums first:pl-5 last:pr-5 ${
                        isSuccess
                          ? "text-[#161618]"
                          : "text-[#b91c1c] line-through opacity-75"
                      }`}
                    >
                      {formatRupees(receipt.amount)}
                    </td>
                    <td className="whitespace-nowrap px-4 py-3 text-right first:pl-5 last:pr-5">
                      <span
                        className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-3 py-1 text-[16px] font-medium ${
                          isSuccess
                            ? "border-[#cfe9da] bg-[#f0faf4] text-[#167e4b]"
                            : "border-[#fbe3e3] bg-[#fbf2f0] text-[#b91c1c]"
                        }`}
                      >
                        {isSuccess ? (
                          <>
                            <CheckCircleIcon className="size-4 shrink-0" />
                            <span>Success</span>
                          </>
                        ) : (
                          <>
                            <AlertCircleIcon className="size-4 shrink-0" />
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

export default AdminPaymentHistory;

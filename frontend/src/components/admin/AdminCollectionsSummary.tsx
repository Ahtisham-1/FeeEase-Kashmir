import type { Payment } from "../../types";
import { formatRupees } from "../../utils/format";
import { TrendingUpIcon, CalendarIcon } from "../common/Icons";

export interface AdminCollectionsSummaryProps {
  payments: Payment[];
}

export function AdminCollectionsSummary({ payments }: AdminCollectionsSummaryProps) {
  const now = new Date();

  // Single pass: successful payments bucketed into today / this month / this year.
  let todayRevenue = 0;
  let thisMonthRevenue = 0;
  let thisYearRevenue = 0;

  for (const payment of payments) {
    if (payment.status !== "SUCCESS") continue;
    const paidAt = new Date(payment.dateTime);
    if (isNaN(paidAt.getTime()) || paidAt.getFullYear() !== now.getFullYear()) continue;

    thisYearRevenue += payment.amount;
    if (paidAt.getMonth() === now.getMonth()) {
      thisMonthRevenue += payment.amount;
      if (paidAt.getDate() === now.getDate()) {
        todayRevenue += payment.amount;
      }
    }
  }

  const metrics = [
    {
      label: "Collected today",
      value: formatRupees(todayRevenue),
      meta: "24-Hour Settlement",
      icon: (
        <span
          className="inline-block size-2 shrink-0 rounded-full bg-[#20aa4e]"
          title="Live Today"
          aria-hidden="true"
        />
      ),
    },
    {
      label: "Monthly revenue",
      value: formatRupees(thisMonthRevenue),
      meta: `${now.toLocaleString(undefined, { month: "long" })} ${now.getFullYear()}`,
      icon: <CalendarIcon className="size-4 shrink-0 text-[#707070]" />,
    },
    {
      label: "Yearly revenue",
      value: formatRupees(thisYearRevenue),
      meta: `Academic Session ${now.getFullYear()}`,
      icon: <TrendingUpIcon className="size-4 shrink-0 text-[#707070]" />,
    },
  ];

  return (
    <section
      className="w-full overflow-hidden rounded-[12px] border border-[#e6e8ea] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.05)]"
      aria-label="Collections Overview"
    >
      <div className="grid grid-cols-1 divide-y divide-[#f0f0f0] sm:grid-cols-3 sm:divide-x sm:divide-y-0">
        {metrics.map((metric) => (
          <div
            key={metric.label}
            className="flex flex-col gap-1.5 px-5 py-3.5 transition-colors duration-150 hover:bg-[#fcfcfc]"
          >
            <div className="flex items-center gap-2 text-sm text-[#6b6b70]">
              {metric.icon}
              <span className="truncate">{metric.label}</span>
            </div>
            <div className="flex flex-col gap-0.5">
              <strong className="text-[26px] font-semibold leading-8 tracking-[-0.02em] text-[#161618] tabular-nums">
                {metric.value}
              </strong>
              <span className="text-[13px] text-[#707070]">{metric.meta}</span>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

export default AdminCollectionsSummary;

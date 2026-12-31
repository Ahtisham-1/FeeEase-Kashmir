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

  return (
    <div
      className="relative w-full animate-card-enter rounded-[20px] border border-card-border bg-card-bg p-7 shadow-card transition-all duration-[220ms] ease-[cubic-bezier(0.16,1,0.3,1)] hover:border-[#cbd5e1] hover:shadow-card-hover max-[600px]:rounded-[14px] max-[600px]:px-4 max-[600px]:py-5"
      role="region"
      aria-label="Collections Overview"
    >
      <div className="mb-5 flex flex-wrap items-center justify-center gap-2 text-center text-[0.82rem] font-extrabold uppercase tracking-[0.05em] text-emerald-dark max-[480px]:mb-4 max-[480px]:text-[0.78rem]">
        <TrendingUpIcon className="size-[18px] shrink-0 text-emerald-primary" />
        <span>TOTAL SCHOOL REVENUE OVERVIEW</span>
      </div>

      <div className="grid grid-cols-3 gap-[0.85rem] max-[640px]:grid-cols-1">
        {/* 1. Daily Today */}
        <div className="flex flex-col gap-[0.3rem] rounded-[14px] border border-input-border bg-input-bg px-4 py-[1.15rem]">
          <div className="flex items-center justify-between">
            <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
              COLLECTED TODAY
            </span>
            <span
              className="size-2 animate-pulse-dot rounded-full bg-emerald-primary shadow-[0_0_0_3px_rgba(16,185,129,0.2)]"
              title="Live Today"
            ></span>
          </div>
          <strong className="mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] text-emerald-dark tabular-nums">
            {formatRupees(todayRevenue)}
          </strong>
          <span className="text-[0.72rem] text-text-muted">24-Hour Settlement</span>
        </div>

        {/* 2. Monthly */}
        <div className="flex flex-col gap-[0.3rem] rounded-[14px] border border-input-border bg-input-bg px-4 py-[1.15rem]">
          <div className="flex items-center justify-between">
            <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
              MONTHLY REVENUE
            </span>
            <CalendarIcon className="size-[18px] text-emerald-dark" />
          </div>
          <strong className="mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] text-emerald-dark tabular-nums">
            {formatRupees(thisMonthRevenue)}
          </strong>
          <span className="text-[0.72rem] text-text-muted">
            {now.toLocaleString(undefined, { month: "long" })} {now.getFullYear()}
          </span>
        </div>

        {/* 3. Yearly */}
        <div className="flex flex-col gap-[0.3rem] rounded-[14px] border border-input-border bg-input-bg px-4 py-[1.15rem]">
          <div className="flex items-center justify-between">
            <span className="text-[0.72rem] font-extrabold uppercase tracking-[0.05em] text-text-secondary">
              YEARLY REVENUE
            </span>
            <TrendingUpIcon className="size-[18px] text-emerald-dark" />
          </div>
          <strong className="mt-[0.2rem] text-[clamp(1.1rem,3.5vw,1.35rem)] font-extrabold tracking-[-0.025em] text-emerald-dark tabular-nums">
            {formatRupees(thisYearRevenue)}
          </strong>
          <span className="text-[0.72rem] text-text-muted">
            Academic Session {now.getFullYear()}
          </span>
        </div>
      </div>
    </div>
  );
}

export default AdminCollectionsSummary;

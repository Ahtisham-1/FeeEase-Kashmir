import type { Payment, PaymentStatus } from "../types";
import {
  buildQueryString,
  fetchAllPages,
  type PaginatedResponse,
  requestJson,
  unwrapPaginated,
} from "./apiClient";

interface BackendPayment {
  id: number;
  amount: number;
  date_time: string;
  status: PaymentStatus;
  student_id: number;
  fee_id: number;
}

export interface NewPaymentData {
  amount: number;
  fee_id: number;
  student_id: number;
  date_time: string;
  status: string;
}

export interface PaymentQueryParams {
  page?: number;
  limit?: number;
  status?: string;
}

function mapPayment(p: BackendPayment): Payment {
  return {
    id: String(p.id),
    amount: Number(p.amount),
    dateTime: String(p.date_time),
    belongsTo: String(p.student_id),
    status: p.status as Payment["status"],
  };
}

export async function getPaymentsPage(
  params?: PaymentQueryParams,
): Promise<PaginatedResponse<Payment>> {
  const qs = buildQueryString(params ? { ...params } : undefined);
  const raw = await requestJson<
    PaginatedResponse<BackendPayment> | BackendPayment[]
  >(`/api/payments/${qs}`);
  const page = unwrapPaginated<BackendPayment>(raw, "payments");
  return { ...page, data: page.data.map(mapPayment) };
}

export async function getPayments(
  params?: PaymentQueryParams,
): Promise<Payment[]> {
  if (
    params &&
    (params.page !== undefined || params.limit !== undefined || params.status)
  ) {
    const page = await getPaymentsPage(params);
    return page.data;
  }
  const rows = await fetchAllPages<BackendPayment>(
    (page, limit) => `/api/payments/${buildQueryString({ page, limit })}`,
    "payments",
  );
  return rows.map(mapPayment);
}

export async function sendPayment(
  data: NewPaymentData,
  idempotencyKey: string = crypto.randomUUID(),
): Promise<Payment> {
  const sentPayment = await requestJson<BackendPayment>("/api/payments/", {
    method: "POST",
    headers: { "Idempotency-Key": idempotencyKey },
    body: data,
  });
  return mapPayment(sentPayment);
}

import type { FeeObligation, FeeStatus, AssignFeesPayload } from "../types";
import {
  buildQueryString,
  fetchAllPages,
  type PaginatedResponse,
  requestJson,
  unwrapPaginated,
} from "./apiClient";

interface BackendFee {
  id: number;
  student_id: number;
  fee_amount: number;
  month: string;
  academic_year: number;
  fee_type: string;
  fee_status: string;
}

export interface FeeQueryParams {
  page?: number;
  limit?: number;
  month?: string;
  fee_status?: FeeStatus;
}

function mapFee(f: BackendFee): FeeObligation {
  return {
    id: String(f.id),
    studentId: String(f.student_id),
    feeAmount: f.fee_amount,
    month: f.month,
    academicYear: f.academic_year,
    feeType: f.fee_type as FeeObligation["feeType"],
    feeStatus: f.fee_status as FeeObligation["feeStatus"],
  };
}

export async function getFeesPage(
  params?: FeeQueryParams,
): Promise<PaginatedResponse<FeeObligation>> {
  const qs = buildQueryString(params ? { ...params } : undefined);
  const raw = await requestJson<PaginatedResponse<BackendFee> | BackendFee[]>(
    `/api/fees/${qs}`,
  );
  const page = unwrapPaginated<BackendFee>(raw, "fees");
  return { ...page, data: page.data.map(mapFee) };
}

export async function getFees(params?: FeeQueryParams): Promise<FeeObligation[]> {
  if (
    params &&
    (params.page !== undefined ||
      params.limit !== undefined ||
      params.month ||
      params.fee_status)
  ) {
    const page = await getFeesPage(params);
    return page.data;
  }
  const rows = await fetchAllPages<BackendFee>(
    (page, limit) => `/api/fees/${buildQueryString({ page, limit })}`,
    "fees",
  );
  return rows.map(mapFee);
}

export async function assignBulkFees(
  payload: AssignFeesPayload,
): Promise<{ message: string; count: number }> {
  return requestJson<{ message: string; count: number }>("/api/fees/assign", {
    method: "POST",
    body: {
      target_class: payload.targetClass,
      target_month: payload.targetMonth,
      assign_fees: payload.assignFees,
      academic_year: payload.academicYear,
    },
  });
}

/** Removes a single fee obligation via the existing DELETE /api/fees/{id} route. */
export async function deleteFee(feeId: string): Promise<void> {
  await requestJson<{ Ok: boolean }>(`/api/fees/${feeId}`, {
    method: "DELETE",
  });
}

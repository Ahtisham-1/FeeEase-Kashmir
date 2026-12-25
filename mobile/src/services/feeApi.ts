import type { FeeObligation, FeeStatus, FeeType } from "../types/index";
import {
  expectRecord,
  parseNonNegativeInt,
  parsePositiveInt,
  parsePositiveIntId,
  parseStringField,
} from "../utils/validation";
import {
  ApiError,
  buildQueryString,
  fetchAllPages,
  requestJson,
  unwrapPaginated,
  type ApiClient,
} from "./apiClient";

export interface FeeQueryParams {
  page?: number;
  limit?: number;
  month?: string;
  fee_status?: FeeStatus;
}

export interface FeeApi {
  getFees(params?: FeeQueryParams): Promise<FeeObligation[]>;
}

type FeeClient = Pick<ApiClient, "requestJson">;

const defaultFeeClient: FeeClient = {
  requestJson,
};

function parseFeeType(raw: unknown): FeeType {
  if (raw === "tuition" || raw === "tuition+transport") {
    return raw;
  }
  throw new ApiError(
    "Invalid fee type received from server.",
    0,
    "invalid_response",
  );
}

function parseFeeStatus(raw: unknown): FeeStatus {
  if (
    raw === "paid" ||
    raw === "partially_paid" ||
    raw === "pending" ||
    raw === "cancelled"
  ) {
    return raw;
  }
  throw new ApiError(
    "Invalid fee status received from server.",
    0,
    "invalid_response",
  );
}

function mapFee(raw: unknown): FeeObligation {
  const f = expectRecord(raw, "fee");
  const academicYear = parsePositiveInt(f.academic_year, "academic_year", 2100);
  if (academicYear < 2000) {
    throw new ApiError(
      "Invalid academic_year received from server.",
      0,
      "invalid_response",
    );
  }

  return {
    id: parsePositiveIntId(f.id, "fee"),
    studentId: parsePositiveIntId(f.student_id, "student"),
    feeAmount: parseNonNegativeInt(f.fee_amount, "fee_amount"),
    month: parseStringField(f.month, "month", true),
    academicYear,
    feeType: parseFeeType(f.fee_type),
    feeStatus: parseFeeStatus(f.fee_status),
  };
}

export function createFeeApi(client: FeeClient = defaultFeeClient): FeeApi {
  async function getFees(params?: FeeQueryParams): Promise<FeeObligation[]> {
    if (params?.page !== undefined) {
      if (!Number.isSafeInteger(params.page) || params.page < 1) {
        throw new ApiError("Invalid page number.", 400, "validation");
      }
    }
    if (params?.limit !== undefined) {
      if (
        !Number.isSafeInteger(params.limit) ||
        params.limit < 1 ||
        params.limit > 100
      ) {
        throw new ApiError("Invalid page limit.", 400, "validation");
      }
    }
    const trimmedMonth = params?.month?.trim();
    if (
      params &&
      (params.page !== undefined ||
        params.limit !== undefined ||
        trimmedMonth ||
        params.fee_status !== undefined)
    ) {
      const qs = buildQueryString({
        page: params.page,
        limit: params.limit,
        month: trimmedMonth,
        fee_status: params.fee_status,
      });
      const raw = await client.requestJson<unknown>(`/api/fees/${qs}`);
      return unwrapPaginated<unknown>(raw, "fees").data.map(mapFee);
    }

    const rawFees = await fetchAllPages<unknown>(
      client.requestJson,
      (page, limit) => `/api/fees/${buildQueryString({ page, limit })}`,
      "fees",
    );
    return rawFees.map(mapFee);
  }

  return { getFees };
}

const defaultFeeApi = createFeeApi();

export const getFees = defaultFeeApi.getFees;

import type { Student } from "../types/index";
import {
  expectRecord,
  parseBooleanField,
  parseNonNegativeInt,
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

export interface StudentApi {
  getStudents(params?: {
    page?: number;
    limit?: number;
    search?: string;
  }): Promise<Student[]>;
}

type StudentClient = Pick<ApiClient, "requestJson">;

const defaultStudentClient: StudentClient = {
  requestJson,
};

function mapStudent(raw: unknown): Student {
  const s = expectRecord(raw, "student");
  return {
    id: parsePositiveIntId(s.id, "student"),
    name: parseStringField(s.student_name, "student_name"),
    parentId: s.parent_id === null ? "" : parsePositiveIntId(s.parent_id, "parent"),
    gradeName: parseStringField(s.grade, "grade"),
    hasTransport: parseBooleanField(s.has_transport, "has_transport"),
    transportFee: parseNonNegativeInt(s.transport_fee, "transport_fee"),
  };
}

export function createStudentApi(
  client: StudentClient = defaultStudentClient,
): StudentApi {
  async function getStudents(params?: {
    page?: number;
    limit?: number;
    search?: string;
  }): Promise<Student[]> {
    let trimmedSearch: string | undefined;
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
    if (params?.search !== undefined) {
      const trimmed = params.search.trim();
      if (trimmed.length > 100 || /[\x00-\x1f\x7f]/.test(trimmed)) {
        throw new ApiError("Invalid search query.", 400, "validation");
      }
      if (trimmed) {
        trimmedSearch = trimmed;
      }
    }

    if (
      params &&
      (params.page !== undefined ||
        params.limit !== undefined ||
        trimmedSearch !== undefined)
    ) {
      const qs = buildQueryString({
        page: params.page,
        limit: params.limit,
        search: trimmedSearch,
      });
      const raw = await client.requestJson<unknown>(`/api/students/${qs}`);
      return unwrapPaginated<unknown>(raw, "students").data.map(mapStudent);
    }

    const rawStudents = await fetchAllPages<unknown>(
      client.requestJson,
      (page, limit) => `/api/students/${buildQueryString({ page, limit })}`,
      "students",
    );
    return rawStudents.map(mapStudent);
  }

  return { getStudents };
}

const defaultStudentApi = createStudentApi();

export const getStudents = defaultStudentApi.getStudents;

// Shared HTTP client for all backend services.
// Single source of truth for the API base URL, JSON parsing, timeouts and
// error extraction (FastAPI returns { detail: "..." } on failures).
const envApiUrl = import.meta.env.VITE_API_URL as string | undefined
if (! envApiUrl && import.meta.env.PROD){
  throw new Error("VITE_API_URL is not set - refusing to fall back localhost in production")
}
export const API_BASE: string = envApiUrl ?? "http://localhost:8000"

const REQUEST_TIMEOUT_MS = 15000;
const TOKEN_KEY = "fee_ease_auth_token";
let unauthorizedHandler: (() => void) | null = null;

export function setUnauthorizedHandler(handler: (() => void) | null): void {
  unauthorizedHandler = handler;
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setAuthToken(token: string): void {
  localStorage.setItem(TOKEN_KEY, token);
}

export function clearAuthToken(): void {
  localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function parseJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    throw new ApiError(
      "Server returned an invalid response. Is the backend running?",
      response.status,
    );
  }
}

function extractErrorMessage(body: unknown, fallback: string): string {
  if (
    body &&
    typeof body === "object" &&
    "detail" in body &&
    typeof (body as { detail: unknown }).detail === "string"
  ) {
    return (body as { detail: string }).detail;
  }
  return fallback;
}

export type JsonRequestInit = Omit<RequestInit, "body"> & { body?: unknown };

export async function requestJson<T>(
  path: string,
  init: JsonRequestInit = {},
): Promise<T> {
  const { body, headers, ...rest } = init;

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), REQUEST_TIMEOUT_MS);

  const mergedHeaders = new Headers(headers);

  if (body !== undefined && !mergedHeaders.has("Content-Type")) {
    mergedHeaders.set("Content-Type", "application/json");
  }

  const token = getToken();
  if (token && !mergedHeaders.has("Authorization")) {
    mergedHeaders.set("Authorization", `Bearer ${token}`);
  }
  const requestAuthHeader = mergedHeaders.get("Authorization");

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...rest,
      signal: controller.signal,
      headers: mergedHeaders,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw new ApiError("Request timed out. Check your connection.", 0);
    }
    throw new ApiError(
      "Cannot reach the server. Check that the backend is running.",
      0,
    );
  } finally {
    clearTimeout(timeout);
  }

  const parsed = await parseJson(response);

  if (!response.ok) {
    if (response.status === 401 && requestAuthHeader?.startsWith("Bearer ")) {
      const currentToken = getToken();
      if (currentToken && requestAuthHeader === `Bearer ${currentToken}`) {
        clearAuthToken();
        unauthorizedHandler?.();
      }
      throw new ApiError(
        "Your session expired. Please log in again.",
        response.status,
      );
    }
    throw new ApiError(
      extractErrorMessage(parsed, `Request failed (${response.status})`),
      response.status,
    );
  }

  return parsed as T;
}

export interface PaginatedResponse<T> {
  total: number;
  page: number;
  limit: number;
  data: T[];
}

export function buildQueryString(
  params?: Record<string, string | number | undefined>,
): string {
  if (!params) return "";
  const query = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && String(value).trim() !== "") {
      query.append(key, String(value));
    }
  }
  const encoded = query.toString();
  return encoded ? `?${encoded}` : "";
}

export function unwrapPaginated<T>(
  value: unknown,
  what: string,
): PaginatedResponse<T> {
  if (Array.isArray(value)) {
    return {
      total: value.length,
      page: 1,
      limit: value.length,
      data: value as T[],
    };
  }
  if (
    value &&
    typeof value === "object" &&
    "data" in value &&
    Array.isArray((value as PaginatedResponse<T>).data)
  ) {
    const pageObj = value as PaginatedResponse<T>;
    return {
      total: typeof pageObj.total === "number" ? pageObj.total : pageObj.data.length,
      page: typeof pageObj.page === "number" ? pageObj.page : 1,
      limit: typeof pageObj.limit === "number" ? pageObj.limit : pageObj.data.length,
      data: pageObj.data,
    };
  }
  throw new ApiError(`Unexpected response while loading ${what}.`, 0);
}

export async function fetchAllPages<T>(
  buildPath: (page: number, limit: number) => string,
  what: string,
): Promise<T[]> {
  const limit = 100;
  const firstRaw = await requestJson<PaginatedResponse<T> | T[]>(
    buildPath(1, limit),
  );
  const firstPage = unwrapPaginated<T>(firstRaw, what);
  const items = [...firstPage.data];
  let page = 2;
  while (items.length < firstPage.total && firstPage.data.length > 0) {
    const nextRaw = await requestJson<PaginatedResponse<T> | T[]>(
      buildPath(page, limit),
    );
    const nextPage = unwrapPaginated<T>(nextRaw, what);
    if (nextPage.data.length === 0) break;
    items.push(...nextPage.data);
    page += 1;
  }
  return items;
}

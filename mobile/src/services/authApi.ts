import type { CurrentUser } from "../types/index";
import {
  expectRecord,
  hasSafeOwnKey,
  normalizeIndianPhone,
  parsePositiveInt,
  parseStringField,
} from "../utils/validation";
import { ApiError, requestJson, type ApiClient } from "./apiClient";
import { isValidAuthTokenFormat } from "./tokenStorage";

export interface LoginResponse {
  access_token: string;
  token_type: string;
}

export interface AuthMessageResponse {
  message: string;
  Parent_id?: number;
}

export interface AuthApi {
  loginApi(email: string, password: string): Promise<LoginResponse>;
  getCurrentUserApi(): Promise<CurrentUser>;
  logoutApi(): Promise<AuthMessageResponse>;
  registerApi(email: string, password: string): Promise<AuthMessageResponse>;
  verifyOtpApi(email: string, otp_code: string): Promise<AuthMessageResponse>;
  sendPhoneOtpApi(phone: string): Promise<AuthMessageResponse>;
  verifyPhoneOtpApi(phone: string, otp_code: string): Promise<AuthMessageResponse>;
}

type AuthClient = Pick<ApiClient, "requestJson">;

const defaultAuthClient: AuthClient = {
  requestJson,
};

const BASIC_EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;

function normalizeEmailInput(email: string): string {
  return typeof email === "string" ? email.trim().toLowerCase() : "";
}

function assertValidEmail(normalizedEmail: string): void {
  if (!BASIC_EMAIL_PATTERN.test(normalizedEmail)) {
    throw new ApiError(
      "Please enter a valid email address.",
      400,
      "validation",
    );
  }
}

function getUtf8ByteLength(value: string): number {
  let bytes = 0;
  for (const ch of value) {
    const cp = ch.codePointAt(0) ?? 0;
    bytes += cp <= 0x7f ? 1 : cp <= 0x7ff ? 2 : cp <= 0xffff ? 3 : 4;
  }
  return bytes;
}

function assertValidRegistrationPassword(password: string): void {
  if (password.length < 8) {
    throw new ApiError(
      "Password must contain at least 8 characters.",
      400,
      "validation",
    );
  }
  if (getUtf8ByteLength(password) > 72) {
    throw new ApiError(
      "Password must not exceed 72 UTF-8 bytes.",
      400,
      "validation",
    );
  }
  if (!/[A-Za-z]/.test(password) || !/\d/.test(password)) {
    throw new ApiError(
      "Password must include at least one letter and one number.",
      400,
      "validation",
    );
  }
}

function parseAuthMessageResponse(raw: unknown): AuthMessageResponse {
  const record = expectRecord(raw, "auth");
  if (!hasSafeOwnKey(record, "message") || typeof record.message !== "string") {
    throw new ApiError(
      "Invalid auth response from server.",
      0,
      "invalid_response",
    );
  }

  const parsed: AuthMessageResponse = { message: record.message };
  if (hasSafeOwnKey(record, "Parent_id") && record.Parent_id !== undefined) {
    if (
      typeof record.Parent_id !== "number" ||
      !Number.isSafeInteger(record.Parent_id) ||
      record.Parent_id <= 0
    ) {
      throw new ApiError(
        "Invalid auth response from server.",
        0,
        "invalid_response",
      );
    }
    parsed.Parent_id = record.Parent_id;
  }
  return parsed;
}

export function createAuthApi(client: AuthClient = defaultAuthClient): AuthApi {
  async function loginApi(
    email: string,
    password: string,
  ): Promise<LoginResponse> {
    const normalizedEmail = normalizeEmailInput(email);
    if (!normalizedEmail || typeof password !== "string" || !password.trim()) {
      throw new ApiError(
        "Email and password are required.",
        400,
        "validation",
      );
    }
    assertValidEmail(normalizedEmail);

    const formData = new URLSearchParams();
    formData.append("username", normalizedEmail);
    formData.append("password", password);

    const result = await client.requestJson<unknown>("/api/auth/login", {
      method: "POST",
      body: formData,
      skipAuth: true,
    });

    const record = expectRecord(result, "login");
    if (
      !hasSafeOwnKey(record, "access_token") ||
      typeof record.access_token !== "string"
    ) {
      throw new ApiError(
        "Invalid login response from server.",
        0,
        "invalid_response",
      );
    }

    const token = record.access_token.trim();
    if (!token || !isValidAuthTokenFormat(token)) {
      throw new ApiError(
        "Invalid login response from server.",
        0,
        "invalid_response",
      );
    }

    if (hasSafeOwnKey(record, "token_type") && record.token_type !== undefined) {
      if (
        typeof record.token_type !== "string" ||
        record.token_type.trim().toLowerCase() !== "bearer"
      ) {
        throw new ApiError(
          "Invalid login response from server.",
          0,
          "invalid_response",
        );
      }
    }

    return { access_token: token, token_type: "bearer" };
  }

  async function registerApi(
    email: string,
    password: string,
  ): Promise<AuthMessageResponse> {
    const normalizedEmail = normalizeEmailInput(email);
    if (!normalizedEmail || typeof password !== "string" || !password.trim()) {
      throw new ApiError(
        "Email and password are required.",
        400,
        "validation",
      );
    }
    assertValidEmail(normalizedEmail);
    assertValidRegistrationPassword(password);

    // Mobile registration always forces role="parent" so admin accounts cannot be created here.
    const raw = await client.requestJson<unknown>("/api/auth/register", {
      method: "POST",
      body: { email: normalizedEmail, password, role: "parent" },
      skipAuth: true,
    });
    return parseAuthMessageResponse(raw);
  }

  async function verifyOtpApi(
    email: string,
    otp_code: string,
  ): Promise<AuthMessageResponse> {
    const normalizedEmail = normalizeEmailInput(email);
    const trimmedCode = typeof otp_code === "string" ? otp_code.trim() : "";
    if (!normalizedEmail || !/^\d{6}$/.test(trimmedCode)) {
      throw new ApiError(
        "Email and 6-digit verification code are required.",
        400,
        "validation",
      );
    }
    assertValidEmail(normalizedEmail);

    const raw = await client.requestJson<unknown>("/api/auth/verify_otp", {
      method: "POST",
      body: { email: normalizedEmail, otp_code: trimmedCode },
      skipAuth: true,
    });
    return parseAuthMessageResponse(raw);
  }

  async function sendPhoneOtpApi(phone: string): Promise<AuthMessageResponse> {
    const normalizedPhone = normalizeIndianPhone(phone);
    const raw = await client.requestJson<unknown>("/api/auth/phone/send-otp", {
      method: "POST",
      body: { phone: normalizedPhone },
    });
    return parseAuthMessageResponse(raw);
  }

  async function verifyPhoneOtpApi(
    phone: string,
    otp_code: string,
  ): Promise<AuthMessageResponse> {
    const normalizedPhone = normalizeIndianPhone(phone);
    const trimmedCode = typeof otp_code === "string" ? otp_code.trim() : "";
    if (!/^\d{6}$/.test(trimmedCode)) {
      throw new ApiError(
        "Valid 6-digit verification code is required.",
        400,
        "validation",
      );
    }

    const raw = await client.requestJson<unknown>(
      "/api/auth/phone/verify-otp",
      {
        method: "POST",
        body: { phone: normalizedPhone, otp_code: trimmedCode },
      },
    );
    return parseAuthMessageResponse(raw);
  }

  async function getCurrentUserApi(): Promise<CurrentUser> {
    const raw = await client.requestJson<unknown>("/api/auth/me");
    const record = expectRecord(raw, "user");
    const role = record.role;
    if (role !== "admin" && role !== "parent") {
      throw new ApiError(
        "Invalid user role received from server.",
        0,
        "invalid_response",
      );
    }
    const parentId =
      record.parent_id === null || record.parent_id === undefined
        ? null
        : parsePositiveInt(record.parent_id, "user.parent_id");

    return {
      id: parsePositiveInt(record.id, "user.id"),
      email: parseStringField(record.email, "user.email", true),
      role,
      parentId,
    };
  }

  async function logoutApi(): Promise<AuthMessageResponse> {
    const raw = await client.requestJson<unknown>("/api/auth/logout", {
      method: "POST",
      timeoutMs: 5_000,
    });
    return parseAuthMessageResponse(raw);
  }

  return {
    loginApi,
    getCurrentUserApi,
    logoutApi,
    registerApi,
    verifyOtpApi,
    sendPhoneOtpApi,
    verifyPhoneOtpApi,
  };
}

const defaultAuthApi = createAuthApi();

export const loginApi = defaultAuthApi.loginApi;
export const getCurrentUserApi = defaultAuthApi.getCurrentUserApi;
export const logoutApi = defaultAuthApi.logoutApi;
export const registerApi = defaultAuthApi.registerApi;
export const verifyOtpApi = defaultAuthApi.verifyOtpApi;
export const sendPhoneOtpApi = defaultAuthApi.sendPhoneOtpApi;
export const verifyPhoneOtpApi = defaultAuthApi.verifyPhoneOtpApi;

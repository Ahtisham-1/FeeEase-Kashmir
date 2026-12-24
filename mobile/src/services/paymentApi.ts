import type {
  GatewayProvider,
  Payment,
  PaymentOrder,
  PaymentStatus,
} from "../types/index";
import {
  generateIdempotencyKey,
  validateIdempotencyKey,
} from "../utils/idempotency";
import {
  expectRecord,
  isRecord,
  MAX_PG_INT,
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

export interface NewPaymentData {
  amount: number;
  fee_id: number;
  student_id: number;
  date_time: string;
  status: PaymentStatus;
}

export interface PaymentQueryParams {
  page?: number;
  limit?: number;
  status?: PaymentStatus;
}

export interface PaymentOrderCreateData {
  fee_id: number;
  amount?: number;
  gateway_provider?: GatewayProvider;
}

export interface PaymentOrderVerifyData {
  gateway_payment_id: string;
  gateway_signature?: string;
}

export interface PaymentApi {
  getPayments(params?: PaymentQueryParams): Promise<Payment[]>;
  sendPayment(data: NewPaymentData, idempotencyKey?: string): Promise<Payment>;
  createPaymentOrder(data: PaymentOrderCreateData): Promise<PaymentOrder>;
  verifyPaymentOrder(
    orderId: number,
    data: PaymentOrderVerifyData,
  ): Promise<Payment>;
}

type PaymentClient = Pick<ApiClient, "requestJson">;

const defaultPaymentClient: PaymentClient = {
  requestJson,
};

const ALLOWED_PAYMENT_STATUSES: ReadonlySet<PaymentStatus> = new Set([
  "SUCCESS",
  "FAILED",
  "REVERSED",
  "REFUNDED",
  "OVERPAYMENT_REFUND_NEEDED",
  "PENDING",
]);

function parsePaymentStatus(raw: unknown): PaymentStatus {
  if (typeof raw === "string" && ALLOWED_PAYMENT_STATUSES.has(raw as PaymentStatus)) {
    return raw as PaymentStatus;
  }
  throw new ApiError(
    "Invalid payment status received from server.",
    0,
    "invalid_response",
  );
}

function mapOptionalString(raw: unknown): string | null | undefined {
  if (raw === undefined) return undefined;
  if (raw === null) return null;
  if (typeof raw === "string") return raw;
  throw new ApiError(
    "Invalid payment metadata received from server.",
    0,
    "invalid_response",
  );
}

function mapPayment(raw: unknown): Payment {
  const p = expectRecord(raw, "payment");
  const mapped: Payment = {
    id: parsePositiveIntId(p.id, "payment"),
    amount: parsePositiveInt(p.amount, "amount"),
    dateTime: parseStringField(p.date_time, "date_time", true),
    belongsTo: parsePositiveIntId(p.student_id, "student"),
    status: parsePaymentStatus(p.status),
  };

  if (p.fee_id !== undefined && p.fee_id !== null) {
    mapped.feeId = parsePositiveIntId(p.fee_id, "fee");
  }
  if (typeof p.payment_mode === "string" && p.payment_mode.trim()) {
    mapped.paymentMode = p.payment_mode.trim();
  }
  const gatewayProvider = mapOptionalString(p.gateway_provider);
  if (gatewayProvider !== undefined) {
    mapped.gatewayProvider = gatewayProvider;
  }
  const gatewayOrderId = mapOptionalString(p.gateway_order_id);
  if (gatewayOrderId !== undefined) {
    mapped.gatewayOrderId = gatewayOrderId;
  }
  const gatewayPaymentId = mapOptionalString(p.gateway_payment_id);
  if (gatewayPaymentId !== undefined) {
    mapped.gatewayPaymentId = gatewayPaymentId;
  }

  return mapped;
}

function mapPaymentOrder(raw: unknown): PaymentOrder {
  const o = expectRecord(raw, "payment order");
  if (o.gateway_provider !== "razorpay") {
    throw new ApiError(
      "Unsupported gateway provider received from server.",
      0,
      "invalid_response",
    );
  }
  const gatewayOrderId =
    o.gateway_order_id === null || o.gateway_order_id === undefined
      ? null
      : parseStringField(o.gateway_order_id, "gateway_order_id", true);

  return {
    id: parsePositiveInt(o.id, "payment_order.id"),
    schoolId: parsePositiveInt(o.school_id, "payment_order.school_id"),
    feeId: parsePositiveInt(o.fee_id, "payment_order.fee_id"),
    userId: parsePositiveInt(o.user_id, "payment_order.user_id"),
    expectedAmount: parsePositiveInt(
      o.expected_amount,
      "payment_order.expected_amount",
    ),
    currency: parseStringField(o.currency, "payment_order.currency", true),
    gatewayProvider: "razorpay",
    gatewayOrderId,
    status: parseStringField(o.status, "payment_order.status", true),
    createdAt: parseStringField(o.created_at, "payment_order.created_at", true),
    expiresAt: parseStringField(o.expires_at, "payment_order.expires_at", true),
  };
}

export function createPaymentApi(
  client: PaymentClient = defaultPaymentClient,
): PaymentApi {
  async function getPayments(params?: PaymentQueryParams): Promise<Payment[]> {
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

    if (
      params &&
      (params.page !== undefined ||
        params.limit !== undefined ||
        params.status !== undefined)
    ) {
      const qs = buildQueryString({
        page: params.page,
        limit: params.limit,
        status: params.status,
      });
      const raw = await client.requestJson<unknown>(`/api/payments/${qs}`);
      return unwrapPaginated<unknown>(raw, "payments").data.map(mapPayment);
    }

    const rawPayments = await fetchAllPages<unknown>(
      client.requestJson,
      (page, limit) => `/api/payments/${buildQueryString({ page, limit })}`,
      "payments",
    );
    return rawPayments.map(mapPayment);
  }

  async function sendPayment(
    data: NewPaymentData,
    idempotencyKey?: string,
  ): Promise<Payment> {
    if (!isRecord(data)) {
      throw new ApiError("Invalid payment payload.", 400, "validation");
    }
    if (
      !Number.isSafeInteger(data.amount) ||
      data.amount <= 0 ||
      data.amount > MAX_PG_INT
    ) {
      throw new ApiError(
        "Payment must be a positive whole rupee amount.",
        400,
        "validation",
      );
    }
    if (
      !Number.isSafeInteger(data.fee_id) ||
      data.fee_id <= 0 ||
      data.fee_id > MAX_PG_INT ||
      !Number.isSafeInteger(data.student_id) ||
      data.student_id <= 0 ||
      data.student_id > MAX_PG_INT
    ) {
      throw new ApiError(
        "Invalid student or fee reference.",
        400,
        "validation",
      );
    }
    if (typeof data.date_time !== "string" || !data.date_time.trim()) {
      throw new ApiError("Payment timestamp is required.", 400, "validation");
    }
    const trimmedDateTime = data.date_time.trim();
    if (!Number.isFinite(Date.parse(trimmedDateTime))) {
      throw new ApiError(
        "Invalid payment timestamp format.",
        400,
        "validation",
      );
    }

    if (!ALLOWED_PAYMENT_STATUSES.has(data.status)) {
      throw new ApiError("Invalid payment status.", 400, "validation");
    }

    let resolvedIdempotencyKey: string;
    if (idempotencyKey === undefined) {
      resolvedIdempotencyKey = generateIdempotencyKey();
    } else {
      try {
        resolvedIdempotencyKey = validateIdempotencyKey(idempotencyKey);
      } catch (err) {
        throw new ApiError(
          err instanceof Error ? err.message : "Invalid Idempotency-Key.",
          400,
          "validation",
        );
      }
    }

    const payload: NewPaymentData = {
      amount: data.amount,
      fee_id: data.fee_id,
      student_id: data.student_id,
      date_time: trimmedDateTime,
      status: data.status,
    };

    const sentPayment = await client.requestJson<unknown>("/api/payments/", {
      method: "POST",
      headers: { "Idempotency-Key": resolvedIdempotencyKey },
      body: payload,
    });
    return mapPayment(sentPayment);
  }

  async function createPaymentOrder(
    data: PaymentOrderCreateData,
  ): Promise<PaymentOrder> {
    if (!isRecord(data)) {
      throw new ApiError("Invalid payment order payload.", 400, "validation");
    }
    if (
      !Number.isSafeInteger(data.fee_id) ||
      data.fee_id <= 0 ||
      data.fee_id > MAX_PG_INT
    ) {
      throw new ApiError("Invalid fee reference.", 400, "validation");
    }
    if (
      data.amount !== undefined &&
      (!Number.isSafeInteger(data.amount) ||
        data.amount <= 0 ||
        data.amount > MAX_PG_INT)
    ) {
      throw new ApiError(
        "Payment order amount must be a positive whole rupee amount.",
        400,
        "validation",
      );
    }
    const provider: GatewayProvider = data.gateway_provider ?? "razorpay";
    if (provider !== "razorpay") {
      throw new ApiError("Unsupported payment gateway.", 400, "validation");
    }

    const payload: {
      fee_id: number;
      amount?: number;
      gateway_provider: GatewayProvider;
    } = {
      fee_id: data.fee_id,
      gateway_provider: provider,
    };
    if (data.amount !== undefined) {
      payload.amount = data.amount;
    }

    const raw = await client.requestJson<unknown>("/api/payments/orders", {
      method: "POST",
      body: payload,
    });
    return mapPaymentOrder(raw);
  }

  async function verifyPaymentOrder(
    orderId: number,
    data: PaymentOrderVerifyData,
  ): Promise<Payment> {
    if (
      !Number.isSafeInteger(orderId) ||
      orderId <= 0 ||
      orderId > MAX_PG_INT
    ) {
      throw new ApiError("Invalid payment order reference.", 400, "validation");
    }
    if (!isRecord(data)) {
      throw new ApiError("Invalid verification payload.", 400, "validation");
    }
    const paymentId =
      typeof data.gateway_payment_id === "string"
        ? data.gateway_payment_id.trim()
        : "";
    if (!paymentId || paymentId.length > 128) {
      throw new ApiError(
        "Valid gateway payment ID is required.",
        400,
        "validation",
      );
    }

    const body: {
      gateway_payment_id: string;
      gateway_signature?: string;
    } = { gateway_payment_id: paymentId };
    if (data.gateway_signature !== undefined) {
      const sig =
        typeof data.gateway_signature === "string"
          ? data.gateway_signature.trim()
          : "";
      if (!sig || sig.length > 256) {
        throw new ApiError("Invalid gateway signature.", 400, "validation");
      }
      body.gateway_signature = sig;
    }

    const raw = await client.requestJson<unknown>(
      `/api/payments/orders/${orderId}/verify`,
      {
        method: "POST",
        body,
      },
    );
    return mapPayment(raw);
  }

  return {
    getPayments,
    sendPayment,
    createPaymentOrder,
    verifyPaymentOrder,
  };
}

const defaultPaymentApi = createPaymentApi();

export const getPayments = defaultPaymentApi.getPayments;
export const sendPayment = defaultPaymentApi.sendPayment;
export const createPaymentOrder = defaultPaymentApi.createPaymentOrder;
export const verifyPaymentOrder = defaultPaymentApi.verifyPaymentOrder;

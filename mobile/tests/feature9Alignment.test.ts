import assert from "node:assert/strict";
import test from "node:test";

import {
  ApiError,
  fetchAllPages,
  unwrapPaginated,
  type ApiClient,
  type JsonRequestInit,
} from "../src/services/apiClient";
import { createAuthApi } from "../src/services/authApi";
import { createFeeApi } from "../src/services/feeApi";
import { createPaymentApi } from "../src/services/paymentApi";
import { createStudentApi } from "../src/services/studentApi";
import { createAuthController } from "../src/context/authController";
import type { FeeObligation, Payment, Student } from "../src/types/index";
import {
  buildFifoPaymentAllocations,
  calculateSequentialFeeKnockout,
  getStudentFinancialSummary,
} from "../src/utils/feeCalculator";
import { buildStudentLedgerViewModel } from "../src/utils/feeLedgerViewModel";
import {
  generateIdempotencyKey,
  validateIdempotencyKey,
} from "../src/utils/idempotency";
import { buildReceiptListViewModel } from "../src/utils/paymentHelpers";

function toBase64Url(value: string): string {
  return Buffer.from(value, "utf8")
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

function makeJwt(payload: Record<string, unknown>): string {
  return `${toBase64Url(JSON.stringify({ alg: "HS256", typ: "JWT" }))}.${toBase64Url(JSON.stringify(payload))}.c2lnX3BsYWNlaG9sZGVy`;
}

function createMockClient(
  handler: (path: string, options?: JsonRequestInit) => unknown,
): {
  client: Pick<ApiClient, "requestJson">;
  calls: { path: string; options?: JsonRequestInit }[];
} {
  const calls: { path: string; options?: JsonRequestInit }[] = [];
  return {
    calls,
    client: {
      async requestJson<T>(path: string, options?: JsonRequestInit): Promise<T> {
        calls.push({ path, options });
        return handler(path, options) as T;
      },
    },
  };
}

test("unwrapPaginated and fetchAllPages handle multi-page envelopes, legacy arrays, and malformed payloads", async () => {
  const legacy = unwrapPaginated<number>([1, 2], "items");
  assert.deepEqual(legacy, { total: 2, page: 1, limit: 2, data: [1, 2] });

  assert.throws(
    () => unwrapPaginated({ items: [] }, "items"),
    (err: unknown) => err instanceof ApiError && err.code === "invalid_response",
  );

  const { client, calls } = createMockClient((path) => {
    if (path.includes("page=1")) {
      return { total: 3, page: 1, limit: 2, data: ["a", "b"] };
    }
    if (path.includes("page=2")) {
      return { total: 3, page: 2, limit: 2, data: ["c"] };
    }
    throw new Error(`Unexpected path: ${path}`);
  });

  const all = await fetchAllPages<string>(
    client.requestJson,
    (page, limit) => `/api/items/?page=${page}&limit=${limit}`,
    "items",
    2,
  );
  assert.deepEqual(all, ["a", "b", "c"]);
  assert.equal(calls.length, 2);

  // Guard against runaway pagination loops.
  const infiniteClient = createMockClient(() => ({
    total: 50000,
    page: 1,
    limit: 1,
    data: ["x"],
  })).client;
  await assert.rejects(
    () =>
      fetchAllPages<string>(
        infiniteClient.requestJson,
        (page, limit) => `/api/items/?page=${page}&limit=${limit}`,
        "items",
        1,
      ),
    /Too many items pages/i,
  );
});

test("studentApi, feeApi, and paymentApi aggregate paginated backend responses and accept new statuses", async () => {
  const { client } = createMockClient((path) => {
    if (path.startsWith("/api/students/")) {
      if (path.includes("page=1")) {
        return {
          total: 2,
          page: 1,
          limit: 100,
          data: [
            { id: 1, student_name: "Aarav", parent_id: 7, grade: "6th", has_transport: true, transport_fee: 500 },
          ],
        };
      }
      return {
        total: 2,
        page: 2,
        limit: 100,
        data: [
          { id: 2, student_name: "Zoya", parent_id: 7, grade: "3rd", has_transport: false, transport_fee: 0 },
        ],
      };
    }
    if (path.startsWith("/api/fees/")) {
      return {
        total: 2,
        page: 1,
        limit: 100,
        data: [
          { id: 10, student_id: 1, fee_amount: 2000, month: "April", academic_year: 2026, fee_type: "tuition", fee_status: "partially_paid" },
          { id: 11, student_id: 1, fee_amount: 2000, month: "May", academic_year: 2026, fee_type: "tuition", fee_status: "cancelled" },
        ],
      };
    }
    if (path.startsWith("/api/payments/")) {
      return {
        total: 6,
        page: 1,
        limit: 100,
        data: [
          { id: 1, amount: 500, date_time: "2026-04-01T00:00:00Z", status: "SUCCESS", student_id: 1, fee_id: 10, payment_mode: "razorpay", gateway_provider: "razorpay", gateway_order_id: "order_1", gateway_payment_id: "pay_1" },
          { id: 2, amount: 500, date_time: "2026-04-02T00:00:00Z", status: "PENDING", student_id: 1, fee_id: 10 },
          { id: 3, amount: 500, date_time: "2026-04-03T00:00:00Z", status: "OVERPAYMENT_REFUND_NEEDED", student_id: 1, fee_id: 10 },
          { id: 4, amount: 500, date_time: "2026-04-04T00:00:00Z", status: "REVERSED", student_id: 1, fee_id: 10 },
          { id: 5, amount: 500, date_time: "2026-04-05T00:00:00Z", status: "REFUNDED", student_id: 1, fee_id: 10 },
          { id: 6, amount: 500, date_time: "2026-04-06T00:00:00Z", status: "FAILED", student_id: 1, fee_id: 10 },
        ],
      };
    }
    throw new Error(`Unexpected path: ${path}`);
  });

  const students = await createStudentApi(client).getStudents();
  assert.deepEqual(students.map((s) => s.name), ["Aarav", "Zoya"]);

  const fees = await createFeeApi(client).getFees();
  assert.deepEqual(fees.map((f) => f.feeStatus), ["partially_paid", "cancelled"]);

  const payments = await createPaymentApi(client).getPayments();
  assert.equal(payments.length, 6);
  assert.equal(payments[0].feeId, "10");
  assert.equal(payments[0].gatewayOrderId, "order_1");
});

test("idempotency helpers and paymentApi enforce Idempotency-Key and support Razorpay order lifecycle", async () => {
  const generated = generateIdempotencyKey();
  assert.ok(generated.length >= 8 && generated.length <= 128);
  assert.equal(validateIdempotencyKey(`  ${generated}  `), generated);
  assert.throws(() => validateIdempotencyKey("short"), /between 8 and 128/i);
  assert.throws(() => validateIdempotencyKey("has space key"), /whitespace/i);

  const { client, calls } = createMockClient((path) => {
    if (path === "/api/payments/") {
      return { id: 701, amount: 1500, date_time: "2026-04-06T09:00:00Z", status: "SUCCESS", student_id: 1, fee_id: 10 };
    }
    if (path === "/api/payments/orders") {
      return {
        id: 55,
        school_id: 39,
        fee_id: 10,
        user_id: 7,
        expected_amount: 1500,
        currency: "INR",
        gateway_provider: "razorpay",
        gateway_order_id: "order_rzp_123",
        status: "CREATED",
        created_at: "2026-04-06T09:00:00Z",
        expires_at: "2026-04-06T09:15:00Z",
      };
    }
    if (path === "/api/payments/orders/55/verify") {
      return {
        id: 702,
        amount: 1500,
        date_time: "2026-04-06T09:01:00Z",
        status: "SUCCESS",
        student_id: 1,
        fee_id: 10,
        gateway_provider: "razorpay",
        gateway_order_id: "order_rzp_123",
        gateway_payment_id: "pay_rzp_999",
      };
    }
    throw new Error(`Unexpected path: ${path}`);
  });

  const paymentApi = createPaymentApi(client);

  await assert.rejects(
    () =>
      paymentApi.sendPayment(
        { amount: 1500, fee_id: 10, student_id: 1, date_time: "2026-04-06T09:00:00Z", status: "SUCCESS" },
        "bad",
      ),
    /between 8 and 128/i,
  );

  await paymentApi.sendPayment(
    { amount: 1500, fee_id: 10, student_id: 1, date_time: "2026-04-06T09:00:00Z", status: "SUCCESS" },
    "custom-idem-key-1234",
  );
  assert.equal(
    (calls[0].options?.headers as Record<string, string>)["Idempotency-Key"],
    "custom-idem-key-1234",
  );

  const order = await paymentApi.createPaymentOrder({ fee_id: 10, amount: 1500 });
  assert.equal(order.id, 55);
  assert.equal(order.gatewayOrderId, "order_rzp_123");
  assert.deepEqual(calls[1].options?.body, {
    fee_id: 10,
    gateway_provider: "razorpay",
    amount: 1500,
  });

  const verified = await paymentApi.verifyPaymentOrder(55, {
    gateway_payment_id: " pay_rzp_999 ",
    gateway_signature: "sig_abc",
  });
  assert.equal(verified.id, "702");
  assert.equal(verified.gatewayPaymentId, "pay_rzp_999");

  await assert.rejects(
    () => paymentApi.verifyPaymentOrder(0, { gateway_payment_id: "pay_1" }),
    /Invalid payment order/i,
  );
});

test("authApi /me and /logout work and authController revokes parent token best-effort on sign out", async () => {
  const { client, calls } = createMockClient((path) => {
    if (path === "/api/auth/me") {
      return { id: 9, email: "parent@example.com", role: "parent", parent_id: 40 };
    }
    if (path === "/api/auth/logout") {
      return { message: "Logged out successfully" };
    }
    throw new Error(`Unexpected path: ${path}`);
  });

  const authApi = createAuthApi(client);
  const me = await authApi.getCurrentUserApi();
  assert.deepEqual(me, {
    id: 9,
    email: "parent@example.com",
    role: "parent",
    parentId: 40,
  });
  const loggedOut = await authApi.logoutApi();
  assert.equal(loggedOut.message, "Logged out successfully");
  assert.equal(calls[1].options?.timeoutMs, 5_000);

  const now = 1_800_000_000;
  const parentJwt = makeJwt({ sub: "parent@example.com", role: "parent", exp: now + 3600 });
  const events: string[] = [];
  let storedToken: string | null = parentJwt;

  const controller = createAuthController({
    getToken: async () => storedToken,
    setAuthToken: async (t) => {
      storedToken = t;
    },
    clearAuthToken: async () => {
      events.push("clearToken");
      storedToken = null;
    },
    loginApi: async () => ({ access_token: parentJwt, token_type: "bearer" }),
    logoutApi: async () => {
      events.push("serverLogout");
      throw new ApiError("Offline", 0, "network");
    },
    registerUnauthorizedHandler: () => () => {},
    onStateChange: () => {},
    nowSeconds: () => now,
  });

  const stop = controller.start();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(controller.getState().isLoggedIn, true);

  // Even when server logout fails offline, it must be attempted before clearing the local token.
  await controller.logout();
  assert.deepEqual(events, ["serverLogout", "clearToken"]);
  assert.equal(storedToken, null);
  assert.equal(controller.getState().isLoggedIn, false);
  stop();
});

test("cancelled fees are excluded from balances and FIFO allocations, and all 6 payment statuses map cleanly", () => {
  const student: Student = { id: "1", name: "Aarav", parentId: "7", gradeName: "6th" };
  const fees: FeeObligation[] = [
    { id: "1", studentId: "1", feeAmount: 2000, month: "January", academicYear: 2026, feeType: "tuition", feeStatus: "cancelled" },
    { id: "2", studentId: "1", feeAmount: 2500, month: "February", academicYear: 2026, feeType: "tuition+transport", feeStatus: "partially_paid" },
  ];
  const payments: Payment[] = [
    { id: "10", amount: 1000, dateTime: "2026-02-01T10:00:00Z", belongsTo: "1", status: "SUCCESS" },
    { id: "11", amount: 500, dateTime: "2026-02-02T10:00:00Z", belongsTo: "1", status: "PENDING" },
    { id: "12", amount: 500, dateTime: "2026-02-03T10:00:00Z", belongsTo: "1", status: "OVERPAYMENT_REFUND_NEEDED" },
    { id: "13", amount: 500, dateTime: "2026-02-04T10:00:00Z", belongsTo: "1", status: "REVERSED" },
    { id: "14", amount: 500, dateTime: "2026-02-05T10:00:00Z", belongsTo: "1", status: "REFUNDED" },
    { id: "15", amount: 500, dateTime: "2026-02-06T10:00:00Z", belongsTo: "1", status: "FAILED" },
  ];

  const summary = getStudentFinancialSummary("1", fees, payments);
  assert.equal(summary.totalAssigned, 2500);
  assert.equal(summary.totalPaid, 1000);
  assert.equal(summary.netBalance, 1500);

  const knockout = calculateSequentialFeeKnockout("1", fees, payments);
  assert.equal(knockout.length, 1);
  assert.equal(knockout[0].id, "2");
  assert.equal(knockout[0].feeStatus, "partially_paid");

  const allocs = buildFifoPaymentAllocations("1", fees, payments, 1500);
  assert.deepEqual(allocs, [{ feeId: "2", amount: 1500 }]);

  const ledger = buildStudentLedgerViewModel(student, fees, payments);
  assert.equal(ledger.rows.length, 2);
  assert.equal(ledger.rows[0].status, "partial");
  assert.equal(ledger.rows[1].status, "cancelled");
  assert.equal(ledger.rows[1].statusLabel, "Cancelled");

  const receipts = buildReceiptListViewModel(payments, "1");
  assert.deepEqual(
    receipts.map((r) => [r.statusLabel, r.tone, r.strikeAmount]),
    [
      ["Failed", "danger", true],
      ["Refunded", "neutral", true],
      ["Reversed", "neutral", true],
      ["Refund Due", "warning", false],
      ["Pending", "pending", false],
      ["Success", "success", false],
    ],
  );
});

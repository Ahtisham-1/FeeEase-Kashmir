import assert from "node:assert/strict";
import test from "node:test";

import {
  buildRazorpayCheckoutHtml,
  isAllowedCheckoutNavigationUrl,
  isUpiIntentUrl,
  parseRazorpayMessage,
  resolveRazorpayKeyId,
} from "../src/utils/razorpayCheckout";

test("resolveRazorpayKeyId validates public Razorpay keys and rejects secrets/malformed values", () => {
  assert.equal(resolveRazorpayKeyId("  rzp_test_AbC123  "), "rzp_test_AbC123");
  assert.equal(resolveRazorpayKeyId("rzp_live_987xyz"), "rzp_live_987xyz");
  assert.throws(() => resolveRazorpayKeyId(""), /missing EXPO_PUBLIC_RAZORPAY_KEY_ID/i);
  assert.throws(() => resolveRazorpayKeyId("secret_not_a_key"), /Invalid Razorpay public Key ID/i);
  assert.throws(() => resolveRazorpayKeyId("rzp_test_bad<script>"), /Invalid Razorpay public Key ID/i);
});

test("buildRazorpayCheckoutHtml escapes untrusted strings and validates order/amount", () => {
  const html = buildRazorpayCheckoutHtml({
    keyId: "rzp_test_AbC123",
    orderId: "order_N9xYz123",
    amountInr: 1500,
    currency: "INR",
    name: "FeeEase",
    description: '</script><script>alert(1)</script> April 2026',
    prefillEmail: "parent@example.com",
  });

  assert.match(html, /checkout\.razorpay\.com\/v1\/checkout\.js/);
  assert.match(html, /"amount":150000/);
  assert.match(html, /"order_id":"order_N9xYz123"/);
  assert.doesNotMatch(html, /<\/script><script>alert\(1\)/);
  assert.match(html, /\\u003c\/script\\u003e/);

  assert.throws(
    () =>
      buildRazorpayCheckoutHtml({
        keyId: "rzp_test_AbC123",
        orderId: "order_local_123\"bad",
        amountInr: 1500,
        name: "FeeEase",
        description: "Test",
      }),
    /Invalid Razorpay order ID/i,
  );
  assert.throws(
    () =>
      buildRazorpayCheckoutHtml({
        keyId: "rzp_test_AbC123",
        orderId: "order_N9xYz123",
        amountInr: 0,
        name: "FeeEase",
        description: "Test",
      }),
    /Invalid payment amount/i,
  );
});

test("parseRazorpayMessage safely parses success, failed, dismissed, and rejects malformed events", () => {
  assert.deepEqual(
    parseRazorpayMessage(
      JSON.stringify({
        type: "success",
        razorpay_payment_id: "pay_123",
        razorpay_order_id: "order_456",
        razorpay_signature: "sig_789",
      }),
    ),
    {
      type: "success",
      razorpayPaymentId: "pay_123",
      razorpayOrderId: "order_456",
      razorpaySignature: "sig_789",
    },
  );
  assert.deepEqual(parseRazorpayMessage(JSON.stringify({ type: "dismissed" })), {
    type: "dismissed",
  });
  assert.equal(
    parseRazorpayMessage(
      JSON.stringify({ type: "failed", description: "Bank declined", code: "BAD_REQUEST_ERROR" }),
    ).type,
    "failed",
  );
  assert.equal(parseRazorpayMessage("not json").type, "error");
  assert.equal(
    parseRazorpayMessage(JSON.stringify({ type: "success", razorpay_payment_id: "pay_1" })).type,
    "error",
  );
  assert.equal(
    parseRazorpayMessage(
      JSON.stringify({
        type: "success",
        razorpay_payment_id: "pay_1\n2",
        razorpay_order_id: "order_456",
      }),
    ).type,
    "error",
  );
});

test("checkout navigation guards allow HTTPS and UPI intents while blocking unsafe schemes", () => {
  assert.equal(isAllowedCheckoutNavigationUrl("about:blank"), true);
  assert.equal(isAllowedCheckoutNavigationUrl("https://api.razorpay.com/v1/checkout"), true);
  assert.equal(isAllowedCheckoutNavigationUrl("data:text/html,<script>alert(1)</script>"), false);
  assert.equal(isAllowedCheckoutNavigationUrl("http://insecure.example.com"), false);
  assert.equal(isAllowedCheckoutNavigationUrl("javascript:alert(1)"), false);
  assert.equal(isUpiIntentUrl("upi://pay?pa=school@upi"), true);
  assert.equal(isUpiIntentUrl("phonepe://pay"), true);
  assert.equal(isUpiIntentUrl("https://checkout.razorpay.com"), false);
});

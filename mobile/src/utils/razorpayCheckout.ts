export interface RazorpayCheckoutOptions {
  keyId: string;
  orderId: string;
  amountInr: number;
  currency?: string;
  name: string;
  description: string;
  prefillEmail?: string | null;
}

export type RazorpayCheckoutEvent =
  | {
      type: "success";
      razorpayPaymentId: string;
      razorpayOrderId: string;
      razorpaySignature?: string;
    }
  | {
      type: "failed";
      description: string;
      code?: string;
      reason?: string;
    }
  | { type: "dismissed" }
  | { type: "error"; message: string };

const RAZORPAY_KEY_ID_PATTERN = /^rzp_(test|live)_[A-Za-z0-9]+$/;
const RAZORPAY_ORDER_ID_PATTERN = /^order_[A-Za-z0-9]+$/;
const UPI_SCHEMES = new Set(["upi:", "tez:", "phonepe:", "paytmmp:", "bhim:"]);

export function resolveRazorpayKeyId(rawKey?: string): string {
  const candidate = (
    rawKey !== undefined
      ? rawKey
      : process.env.EXPO_PUBLIC_RAZORPAY_KEY_ID ?? ""
  ).trim();

  if (!candidate) {
    throw new Error(
      "Online payments are not configured (missing EXPO_PUBLIC_RAZORPAY_KEY_ID).",
    );
  }
  if (!RAZORPAY_KEY_ID_PATTERN.test(candidate)) {
    throw new Error("Invalid Razorpay public Key ID configuration.");
  }
  return candidate;
}

function escapeJsonForScript(value: unknown): string {
  return JSON.stringify(value)
    .replace(/</g, "\\u003c")
    .replace(/>/g, "\\u003e")
    .replace(/&/g, "\\u0026")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
}

/** Builds self-contained HTML loading Razorpay Standard Checkout inside a WebView. */
export function buildRazorpayCheckoutHtml(
  options: RazorpayCheckoutOptions,
): string {
  const keyId = resolveRazorpayKeyId(options.keyId);
  const orderId = options.orderId.trim();
  if (!RAZORPAY_ORDER_ID_PATTERN.test(orderId)) {
    throw new Error("Invalid Razorpay order ID returned by server.");
  }
  if (
    !Number.isSafeInteger(options.amountInr) ||
    options.amountInr <= 0 ||
    options.amountInr > 10_000_000
  ) {
    throw new Error("Invalid payment amount for checkout.");
  }
  const currency = (options.currency ?? "INR").trim().toUpperCase();
  if (!/^[A-Z]{3}$/.test(currency)) {
    throw new Error("Invalid currency code for checkout.");
  }

  const trimmedEmail = options.prefillEmail?.trim();
  const checkoutConfig = {
    key: keyId,
    amount: options.amountInr * 100,
    currency,
    order_id: orderId,
    name: options.name.trim().slice(0, 100) || "FeeEase",
    description: options.description.trim().slice(0, 200) || "School Fee Payment",
    theme: { color: "#10b981" },
    prefill: trimmedEmail ? { email: trimmedEmail.slice(0, 120) } : {},
    modal: {
      confirm_close: true,
    },
  };

  return `<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0" />
  <title>FeeEase Secure Checkout</title>
  <style>
    body {
      margin: 0;
      min-height: 100vh;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      background: #f6f8fa;
      color: #0f172a;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      padding: 24px;
      text-align: center;
    }
    .spinner {
      width: 36px;
      height: 36px;
      border: 3px solid #d1fae5;
      border-top-color: #10b981;
      border-radius: 50%;
      animation: spin 0.9s linear infinite;
      margin-bottom: 16px;
    }
    @keyframes spin {
      to { transform: rotate(360deg); }
    }
    p { margin: 4px 0; font-size: 14px; color: #475569; }
    strong { color: #0f172a; font-size: 16px; }
  </style>
</head>
<body>
  <div class="spinner"></div>
  <strong>Opening Secure Payment…</strong>
  <p>Please wait and do not press back.</p>
  <script src="https://checkout.razorpay.com/v1/checkout.js"></script>
  <script>
    (function () {
      function send(payload) {
        if (window.ReactNativeWebView && window.ReactNativeWebView.postMessage) {
          window.ReactNativeWebView.postMessage(JSON.stringify(payload));
        }
      }
      if (typeof window.Razorpay !== "function") {
        send({ type: "error", message: "Could not load Razorpay checkout. Check your internet connection and retry." });
        return;
      }
      try {
        var config = ${escapeJsonForScript(checkoutConfig)};
        config.handler = function (response) {
          send({
            type: "success",
            razorpay_payment_id: response && response.razorpay_payment_id,
            razorpay_order_id: response && response.razorpay_order_id,
            razorpay_signature: response && response.razorpay_signature
          });
        };
        config.modal = config.modal || {};
        config.modal.ondismiss = function () {
          send({ type: "dismissed" });
        };
        var rzp = new window.Razorpay(config);
        rzp.on("payment.failed", function (resp) {
          var err = (resp && resp.error) || {};
          send({
            type: "failed",
            code: typeof err.code === "string" ? err.code : undefined,
            description: typeof err.description === "string" ? err.description : "Payment failed or was cancelled.",
            reason: typeof err.reason === "string" ? err.reason : undefined
          });
        });
        rzp.open();
      } catch (e) {
        send({ type: "error", message: "Could not initialize payment checkout." });
      }
    })();
  </script>
</body>
</html>`;
}

/** Validates JSON messages emitted by the Razorpay WebView bridge. */
export function parseRazorpayMessage(raw: string): RazorpayCheckoutEvent {
  if (typeof raw !== "string" || !raw.trim() || raw.length > 8192) {
    return { type: "error", message: "Unexpected checkout response." };
  }

  let parsed: unknown;
  try {
    parsed = JSON.parse(raw);
  } catch {
    return { type: "error", message: "Unexpected checkout response." };
  }

  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return { type: "error", message: "Unexpected checkout response." };
  }

  const data = parsed as Record<string, unknown>;
  if (data.type === "dismissed") {
    return { type: "dismissed" };
  }

  if (data.type === "success") {
    const paymentId =
      typeof data.razorpay_payment_id === "string"
        ? data.razorpay_payment_id.trim()
        : "";
    const orderId =
      typeof data.razorpay_order_id === "string"
        ? data.razorpay_order_id.trim()
        : "";
    const signature =
      typeof data.razorpay_signature === "string"
        ? data.razorpay_signature.trim()
        : undefined;

    if (
      !paymentId ||
      paymentId.length > 128 ||
      /[\x00-\x1f\x7f\s]/.test(paymentId) ||
      !orderId ||
      orderId.length > 128 ||
      /[\x00-\x1f\x7f\s]/.test(orderId) ||
      (signature !== undefined &&
        (signature.length > 256 || /[\x00-\x1f\x7f\s]/.test(signature)))
    ) {
      return {
        type: "error",
        message: "Payment response was incomplete. Please refresh your ledger.",
      };
    }

    return {
      type: "success",
      razorpayPaymentId: paymentId,
      razorpayOrderId: orderId,
      ...(signature ? { razorpaySignature: signature } : {}),
    };
  }

  if (data.type === "failed") {
    const description =
      typeof data.description === "string" && data.description.trim()
        ? data.description.trim().slice(0, 240)
        : "Payment could not be completed.";
    return {
      type: "failed",
      description,
      ...(typeof data.code === "string" ? { code: data.code.slice(0, 64) } : {}),
      ...(typeof data.reason === "string"
        ? { reason: data.reason.slice(0, 64) }
        : {}),
    };
  }

  if (data.type === "error") {
    const message =
      typeof data.message === "string" && data.message.trim()
        ? data.message.trim().slice(0, 240)
        : "Payment checkout encountered an error.";
    return { type: "error", message };
  }

  return { type: "error", message: "Unexpected checkout response." };
}

export function isUpiIntentUrl(url: string): boolean {
  try {
    const parsed = new URL(url);
    return UPI_SCHEMES.has(parsed.protocol.toLowerCase());
  } catch {
    return false;
  }
}

export function isAllowedCheckoutNavigationUrl(url: string): boolean {
  if (!url || url === "about:blank") {
    return true;
  }
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:";
  } catch {
    return false;
  }
}

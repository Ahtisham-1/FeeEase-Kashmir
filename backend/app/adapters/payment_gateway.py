import base64
from dataclasses import dataclass
import hashlib
import hmac
import json
import logging
import os
import urllib.error
import urllib.parse
import urllib.request

from fastapi import HTTPException

logger = logging.getLogger(__name__)

GATEWAY_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class GatewayPaymentSnapshot:
    gateway_provider: str
    gateway_order_id: str
    gateway_payment_id: str
    amount_inr: int
    currency: str
    status: str


def paise_to_inr(amount_paise: int) -> int:
    """Convert Razorpay smallest-unit paise into whole INR, rejecting fractional amounts."""
    if isinstance(amount_paise, bool) or not isinstance(amount_paise, int):
        raise HTTPException(400, detail="Invalid gateway payment amount")
    if amount_paise <= 0 or amount_paise % 100 != 0:
        raise HTTPException(400, detail="Unsupported fractional or non-positive gateway amount")
    return amount_paise // 100


def verify_checkout_signature(
    gateway_order_id: str,
    gateway_payment_id: str,
    signature: str,
    key_secret: str,
) -> bool:
    """Constant-time HMAC-SHA256 verification of Razorpay Checkout callback signature."""
    if not gateway_order_id or not gateway_payment_id or not signature or not key_secret:
        return False
    expected = hmac.new(
        key_secret.encode("utf-8"),
        f"{gateway_order_id}|{gateway_payment_id}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def verify_webhook_signature(
    raw_body: bytes, signature: str, webhook_secret: str
) -> bool:
    """Constant-time HMAC-SHA256 verification against exact raw webhook bytes."""
    if not raw_body or not signature or not webhook_secret:
        return False
    expected = hmac.new(
        webhook_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(expected, signature)


def get_razorpay_credentials() -> tuple[str, str]:
    key_id = (os.getenv("RAZORPAY_KEY_ID") or "").strip()
    key_secret = (os.getenv("RAZORPAY_KEY_SECRET") or "").strip()
    if not key_id or not key_secret:
        raise HTTPException(503, detail="Payment gateway credentials are not configured")
    return key_id, key_secret


def _razorpay_get(path: str) -> dict:
    key_id, key_secret = get_razorpay_credentials()
    encoded_auth = base64.b64encode(f"{key_id}:{key_secret}".encode("utf-8")).decode(
        "ascii"
    )
    req = urllib.request.Request(
        f"https://api.razorpay.com/v1/{path}",
        headers={"Authorization": f"Basic {encoded_auth}"},
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=GATEWAY_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code in {400, 404}:
            raise HTTPException(400, detail="Gateway payment could not be verified")
        raise HTTPException(502, detail="Payment gateway request failed")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        raise HTTPException(502, detail="Payment gateway unavailable")

    if not isinstance(data, dict):
        raise HTTPException(502, detail="Malformed response from payment gateway")
    return data


def _razorpay_post(path: str, payload: dict) -> dict:
    key_id, key_secret = get_razorpay_credentials()
    encoded_auth = base64.b64encode(f"{key_id}:{key_secret}".encode("utf-8")).decode(
        "ascii"
    )
    req = urllib.request.Request(
        f"https://api.razorpay.com/v1/{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Basic {encoded_auth}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=GATEWAY_TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        # Log only the upstream status code and path — never the response
        # body or credentials — so a config failure (401/403) is separable
        # from a transient gateway outage in server logs.
        logger.warning("Razorpay POST %s failed with status %s", path, exc.code)
        if exc.code in {401, 403}:
            raise HTTPException(
                503, detail="Payment gateway credentials are not configured"
            )
        raise HTTPException(502, detail="Payment gateway request failed")
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        raise HTTPException(502, detail="Payment gateway unavailable")

    if not isinstance(data, dict):
        raise HTTPException(502, detail="Malformed response from payment gateway")
    return data


def create_order(
    amount_paise: int,
    receipt: str | None = None,
    notes: dict[str, str] | None = None,
) -> str:
    """Create a Razorpay order and return its gateway order id (``order_…``)."""
    if (
        isinstance(amount_paise, bool)
        or not isinstance(amount_paise, int)
        or amount_paise <= 0
    ):
        raise HTTPException(400, detail="Invalid gateway order amount")

    payload: dict = {"amount": amount_paise, "currency": "INR"}
    if receipt and receipt.strip():
        payload["receipt"] = receipt.strip()
    if notes:
        payload["notes"] = {key: str(value) for key, value in notes.items()}

    data = _razorpay_post("orders", payload)
    gateway_order_id = data.get("id")
    response_amount = data.get("amount")
    response_currency = data.get("currency")
    response_status = data.get("status")
    if (
        not isinstance(gateway_order_id, str)
        or not gateway_order_id.startswith("order_")
        or isinstance(response_amount, bool)
        or not isinstance(response_amount, int)
        or response_amount != amount_paise
        or not isinstance(response_currency, str)
        or response_currency.upper() != "INR"
        or not isinstance(response_status, str)
        or response_status.lower() != "created"
    ):
        raise HTTPException(502, detail="Malformed response from payment gateway")
    return gateway_order_id


def _parse_razorpay_payment(
    gateway_provider: str, data: dict
) -> GatewayPaymentSnapshot:
    order_id = data.get("order_id")
    payment_id = data.get("id")
    amount_paise = data.get("amount")
    currency = data.get("currency")
    status = data.get("status")
    if (
        not isinstance(order_id, str)
        or not isinstance(payment_id, str)
        or not isinstance(currency, str)
        or not isinstance(status, str)
    ):
        raise HTTPException(502, detail="Malformed response from payment gateway")

    return GatewayPaymentSnapshot(
        gateway_provider=gateway_provider,
        gateway_order_id=order_id,
        gateway_payment_id=payment_id,
        amount_inr=paise_to_inr(amount_paise),
        currency=currency.upper(),
        status=status.lower(),
    )


def fetch_gateway_payment(
    gateway_provider: str, gateway_payment_id: str
) -> GatewayPaymentSnapshot:
    """Fetch authoritative payment state from the gateway REST API with a bounded timeout."""
    if gateway_provider != "razorpay":
        raise HTTPException(400, detail="Unsupported payment gateway provider")
    safe_payment_id = urllib.parse.quote(gateway_payment_id, safe="")
    data = _razorpay_get(f"payments/{safe_payment_id}")
    return _parse_razorpay_payment(gateway_provider, data)


def fetch_order_payments(
    gateway_provider: str, gateway_order_id: str
) -> list[GatewayPaymentSnapshot]:
    """Fetch gateway payments for an order so reconciliation can recover dropped webhooks."""
    if gateway_provider != "razorpay":
        raise HTTPException(400, detail="Unsupported payment gateway provider")
    safe_order_id = urllib.parse.quote(gateway_order_id, safe="")
    data = _razorpay_get(f"orders/{safe_order_id}/payments")
    items = data.get("items")
    if not isinstance(items, list):
        raise HTTPException(502, detail="Malformed response from payment gateway")
    return [
        _parse_razorpay_payment(gateway_provider, item)
        for item in items
        if isinstance(item, dict)
    ]

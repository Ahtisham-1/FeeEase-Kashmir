import base64
import json
import logging
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from app.security import is_production_environment, normalize_phone

logger = logging.getLogger(__name__)

_HTTP_TIMEOUT_SECONDS = 10


def _mask_phone(phone: str) -> str:
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) <= 4:
        return "***"
    return f"***{digits[-4:]}"


@dataclass(frozen=True)
class SmsSettings:
    provider: str
    twilio_account_sid: str = ""
    twilio_api_key_sid: str = ""
    twilio_api_key_secret: str = ""
    twilio_phone_number: str = ""

    @classmethod
    def from_env(cls) -> "SmsSettings":
        settings = cls(
            provider=(os.getenv("SMS_PROVIDER") or "console").strip().lower(),
            twilio_account_sid=(os.getenv("TWILIO_ACCOUNT_SID") or "").strip(),
            twilio_api_key_sid=(os.getenv("TWILIO_API_KEY_SID") or "").strip(),
            twilio_api_key_secret=(os.getenv("TWILIO_API_KEY_SECRET") or "").strip(),
            twilio_phone_number=(os.getenv("TWILIO_PHONE_NUMBER") or "").strip(),
        )
        if settings.provider == "console" and is_production_environment():
            raise RuntimeError(
                "SMS_PROVIDER=console must not be used in production — "
                "OTP codes would be written to server logs"
            )
        if settings.provider == "twilio" and not all(
            [
                settings.twilio_account_sid,
                settings.twilio_api_key_sid,
                settings.twilio_api_key_secret,
                settings.twilio_phone_number,
            ]
        ):
            raise RuntimeError(
                "Twilio SMS is not configured: TWILIO_ACCOUNT_SID, "
                "TWILIO_API_KEY_SID, TWILIO_API_KEY_SECRET and "
                "TWILIO_PHONE_NUMBER must all be set when "
                "SMS_PROVIDER=twilio"
            )
        if settings.provider == "twilio" and not re.fullmatch(
            r"\+[1-9]\d{7,14}", settings.twilio_phone_number
        ):
            raise RuntimeError(
                "TWILIO_PHONE_NUMBER must be in E.164 format (for example +14155551234)"
            )
        return settings


def _send_console(phone: str, otp: str) -> None:
    print(f"OTP for {phone}:{otp}")


def _send_twilio(
    settings: SmsSettings,
    phone: str,
    otp: str,
    opener=urllib.request.urlopen,
) -> None:
    try:
        to_number = normalize_phone(phone)
    except ValueError as exc:
        raise RuntimeError("Invalid phone number for SMS") from exc

    account_sid = urllib.parse.quote(settings.twilio_account_sid, safe="")
    url = f"https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json"
    data = urllib.parse.urlencode(
        {
            "From": settings.twilio_phone_number,
            "To": to_number,
            "Body": (
                f"Your FeeEase verification code is {otp}. It expires in 5 minutes."
            ),
        }
    ).encode("utf-8")
    auth = base64.b64encode(
        f"{settings.twilio_api_key_sid}:{settings.twilio_api_key_secret}".encode(
            "utf-8"
        )
    ).decode("ascii")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Basic {auth}",
            "Content-Type": "application/x-www-form-urlencoded",
        },
    )
    try:
        with opener(request, timeout=_HTTP_TIMEOUT_SECONDS) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        twilio_code = None
        try:
            error_payload = json.loads(exc.read().decode("utf-8"))
            if isinstance(error_payload, dict) and isinstance(
                error_payload.get("code"), int
            ):
                twilio_code = error_payload["code"]
        except Exception:
            twilio_code = None
        logger.warning(
            "Twilio SMS send failed status=%s twilio_code=%s phone=%s",
            exc.code,
            twilio_code,
            _mask_phone(to_number),
        )
        if twilio_code is not None:
            raise RuntimeError(
                f"Failed to send SMS via Twilio (code {twilio_code})"
            ) from exc
        raise RuntimeError("Failed to send SMS via Twilio") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Twilio SMS unavailable") from exc

    if not isinstance(payload, dict) or not payload.get("sid"):
        raise RuntimeError("Malformed response from Twilio")
    logger.info(
        "Twilio SMS queued sid=%s phone=%s status=%s",
        payload["sid"],
        _mask_phone(to_number),
        payload.get("status", "unknown"),
    )


def send_otp_sms(phone: str, otp: str) -> None:
    settings = SmsSettings.from_env()
    if settings.provider == "console":
        _send_console(phone, otp)
    elif settings.provider == "twilio":
        _send_twilio(settings, phone, otp)
    else:
        raise RuntimeError(f"Unsupported SMS_PROVIDER: {settings.provider!r}")

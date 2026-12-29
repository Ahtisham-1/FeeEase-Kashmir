import base64
import io
import json
import urllib.error
import urllib.parse

import pytest

from app.sms_service import SmsSettings, _mask_phone, _send_console, _send_twilio


def _twilio_settings(**overrides) -> SmsSettings:
    values = {
        "provider": "twilio",
        "twilio_account_sid": "ACtest123",
        "twilio_api_key_sid": "SKtest123",
        "twilio_api_key_secret": "test-secret",
        "twilio_phone_number": "+17372508034",
    }
    values.update(overrides)
    return SmsSettings(**values)


class _FakeResponse:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self) -> bytes:
        return self._body


def test_console_provider_prints_otp(capsys):
    _send_console("+919876543210", "123456")
    assert "123456" in capsys.readouterr().out


def test_twilio_provider_posts_form_and_requires_sid():
    captured = {}

    def fake_opener(req, timeout=None):
        captured["req"] = req
        captured["timeout"] = timeout
        return _FakeResponse({"sid": "SMtest123", "status": "queued"})

    _send_twilio(_twilio_settings(), "9876543210", "123456", opener=fake_opener)

    req = captured["req"]
    assert req.full_url == (
        "https://api.twilio.com/2010-04-01/Accounts/"
        "ACtest123/Messages.json"
    )
    assert req.get_method() == "POST"
    assert captured["timeout"] == 10
    expected_auth = "Basic " + base64.b64encode(b"SKtest123:test-secret").decode()
    assert req.get_header("Authorization") == expected_auth
    fields = urllib.parse.parse_qs(req.data.decode("utf-8"))
    assert fields["From"] == ["+17372508034"]
    assert fields["To"] == ["+919876543210"]
    assert "123456" in fields["Body"][0]
    assert "5 minutes" in fields["Body"][0]


def test_twilio_provider_rejects_malformed_response():
    def fake_opener(req, timeout=None):
        return _FakeResponse({"status": "queued"})

    with pytest.raises(RuntimeError, match="Malformed"):
        _send_twilio(_twilio_settings(), "+919876543210", "123456", opener=fake_opener)


def test_twilio_provider_http_error_becomes_runtime_error():
    def fake_opener(req, timeout=None):
        raise urllib.error.HTTPError(req.full_url, 401, "bad key", None, None)

    with pytest.raises(RuntimeError, match="Failed to send SMS"):
        _send_twilio(_twilio_settings(), "+919876543210", "123456", opener=fake_opener)


def test_twilio_http_error_surfaces_twilio_code():
    def fake_opener(req, timeout=None):
        body = json.dumps({"code": 21608, "message": "unverified number"}).encode()
        raise urllib.error.HTTPError(
            req.full_url, 400, "bad request", None, io.BytesIO(body)
        )

    with pytest.raises(RuntimeError, match="21608"):
        _send_twilio(_twilio_settings(), "+919876543210", "123456", opener=fake_opener)


def test_twilio_provider_invalid_phone_fails_before_http():
    def fail_opener(req, timeout=None):
        raise AssertionError("opener must not be called for invalid phone")

    with pytest.raises(RuntimeError, match="Invalid phone"):
        _send_twilio(_twilio_settings(), "123", "123456", opener=fail_opener)


def test_settings_production_console_is_rejected(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("SMS_PROVIDER", "console")
    with pytest.raises(RuntimeError, match="console"):
        SmsSettings.from_env()


def test_settings_twilio_requires_all_credentials(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest123")
    monkeypatch.delenv("TWILIO_API_KEY_SID", raising=False)
    monkeypatch.delenv("TWILIO_API_KEY_SECRET", raising=False)
    monkeypatch.delenv("TWILIO_PHONE_NUMBER", raising=False)
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        SmsSettings.from_env()


def test_settings_twilio_rejects_non_e164_from_number(monkeypatch):
    monkeypatch.setenv("SMS_PROVIDER", "twilio")
    monkeypatch.setenv("TWILIO_ACCOUNT_SID", "ACtest123")
    monkeypatch.setenv("TWILIO_API_KEY_SID", "SKtest123")
    monkeypatch.setenv("TWILIO_API_KEY_SECRET", "test-secret")
    monkeypatch.setenv("TWILIO_PHONE_NUMBER", "17372508034")
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(RuntimeError, match="E.164"):
        SmsSettings.from_env()


def test_mask_phone_keeps_only_last_four():
    assert _mask_phone("+919876543210") == "***3210"
    assert _mask_phone("123") == "***"

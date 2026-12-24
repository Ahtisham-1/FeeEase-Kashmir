from datetime import datetime, timedelta, timezone

from sqlmodel import Session, col, delete

from app.models.email_otp import OTP
from app.models.payment_idempotency import PaymentIdempotency
from app.models.pending_registration import PendingRegistration
from app.models.phone_otp import PhoneOTP
from app.models.rate_limit import RateLimitEvent
from app.models.revoked_token import RevokedToken
from app.rate_limiter import WINDOW_SECONDS


def cleanup_expired_records(
    session: Session, now: datetime | None = None
) -> dict[str, int]:
    """Delete expired OTP, registration, revoked token, and rate-limit records."""
    cutoff = now or datetime.now(timezone.utc)
    rate_limit_cutoff = cutoff - timedelta(seconds=WINDOW_SECONDS)

    statements = {
        "phone_otp": delete(PhoneOTP).where(col(PhoneOTP.expires_at) <= cutoff),
        "email_otp": delete(OTP).where(col(OTP.expires_at) <= cutoff),
        "pending_registration": delete(PendingRegistration).where(
            col(PendingRegistration.expires_at) <= cutoff
        ),
        "revoked_token": delete(RevokedToken).where(
            col(RevokedToken.expires_at) <= cutoff
        ),
        "rate_limit": delete(RateLimitEvent).where(
            col(RateLimitEvent.created_at) <= rate_limit_cutoff
        ),
        "payment_idempotency": delete(PaymentIdempotency).where(
            col(PaymentIdempotency.expires_at) <= cutoff
        ),
    }

    counts = {
        key: int(session.exec(stmt).rowcount or 0)
        for key, stmt in statements.items()
    }
    session.commit()
    return counts

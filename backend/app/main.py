import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlmodel import Session

from app.cleanup import cleanup_expired_records
from app.database import SessionDep, create_db_and_tables, engine
from app.models.audit_log import AuditLog
from app.models.payment_idempotency import PaymentIdempotency
from app.models.payment_order import PaymentOrder
from app.models.pending_registration import PendingRegistration
from app.models.phone_otp import PhoneOTP
from app.models.rate_limit import RateLimitEvent
from app.models.revoked_token import RevokedToken
from app.models.school import School
from app.models.webhook_event import WebhookEvent
from app.routes import auth, fees, parents, payments, students, webhooks

STARTUP_CLEANUP_GRACE_HOURS = 1


@asynccontextmanager
async def lifespan(_app: FastAPI):
    create_db_and_tables()
    stale_cutoff = datetime.now(timezone.utc) - timedelta(
        hours=STARTUP_CLEANUP_GRACE_HOURS
    )
    with Session(engine) as session:
        cleanup_expired_records(session, now=stale_cutoff)
    yield


ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
app = FastAPI(
    lifespan=lifespan,
    docs_url=("/docs" if ENABLE_API_DOCS else None),
    redoc_url=None,
    openapi_url=("/openapi.json" if ENABLE_API_DOCS else None),
)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An internal server error occurred. Please try again later."
        },
    )


def _allowed_cors_origins() -> list[str]:
    configured = os.getenv("CORS_ORIGINS", "")
    if configured.strip():
        return [o.strip() for o in configured.split(",") if o.strip()]
    origins = ["https://fee-ease-react-green.vercel.app"]
    env_name = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "").strip().lower()
    if env_name != "production":
        origins.extend(["http://localhost:5173", "http://127.0.0.1:5173"])
    return origins


app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-Id"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    return response


@app.get("/")
def read_root():
    return {"message": "Clean start successful!"}


@app.get("/health")
def health_check(session: SessionDep):
    checked_at = datetime.now(timezone.utc).isoformat()
    try:
        session.execute(text("SELECT 1"))
    except Exception:
        return JSONResponse(
            status_code=503,
            content={
                "status": "error",
                "database": "unavailable",
                "service": "FeeEase API",
                "checked_at": checked_at,
            },
        )
    return {
        "status": "ok",
        "database": "ok",
        "service": "FeeEase API",
        "checked_at": checked_at,
    }


app.include_router(parents.router)
app.include_router(students.router)
app.include_router(fees.router)
app.include_router(payments.router)
app.include_router(webhooks.router)
app.include_router(auth.router)

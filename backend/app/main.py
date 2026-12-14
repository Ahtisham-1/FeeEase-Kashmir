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


app = FastAPI(lifespan=lifespan)


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An internal server error occurred. Please try again later."
        },
    )


origins = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://fee-ease-react-green.vercel.app",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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

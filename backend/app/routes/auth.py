import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, select

from app.database import SessionDep, get_session
from app.email_service import send_otp_email
from app.models.email_otp import OTP, OTPVerifyRequest
from app.models.parent import ParentBlueprint
from app.models.pending_registration import PendingRegistration
from app.models.phone_otp import PhoneOTP, PhoneOTPRequest, PhoneOTPVerifyRequest
from app.models.school import School
from app.models.user import AdminCreate, Token, User, UserRegister, UserResponse
from app.rate_limiter import (
    LOGIN_FAIL_IP_LIMIT,
    LOGIN_FAIL_LIMIT,
    LOGIN_IP_LIMIT,
    VERIFY_FAIL_IP_LIMIT,
    VERIFY_IP_LIMIT,
    check_rate_limit,
    get_client_ip,
    is_rate_limited,
)
from app.security import (
    CurrentUser,
    create_access_token,
    decode_access_token,
    ensure_school_is_active,
    generate_otp,
    hash_password,
    normalize_email,
    normalize_email_or_400,
    normalize_phone_or_400,
    oauth2_scheme,
    protect_otp,
    require_admin,
    revoke_token,
    validate_password_strength,
    verify_password,
)
from app.services.audit import extract_request_id, record_audit_log
from app.sms_service import send_otp_sms

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["Authentication"])
EMAIL_OTP_EXPIRY_MINUTES = 5
PENDING_REGISTRATION_EXPIRY_MINUTES = 15
_DUMMY_PASSWORD_HASH = hash_password("dummy-timing-guard-password")


def _enforce_login_rate_limits(client_ip: str, email: str) -> None:
    if (
        check_rate_limit(f"login-ip:{client_ip}", limit=LOGIN_IP_LIMIT)
        or check_rate_limit(
            f"login-fail:{client_ip}:{email}", limit=LOGIN_FAIL_LIMIT, record=False
        )
        or check_rate_limit(
            f"login-fail-ip:{client_ip}", limit=LOGIN_FAIL_IP_LIMIT, record=False
        )
    ):
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts. Please try again later.",
        )


def _record_failed_login(client_ip: str, email: str) -> None:
    check_rate_limit(
        f"login-fail:{client_ip}:{email}", limit=LOGIN_FAIL_LIMIT, record=True
    )
    check_rate_limit(
        f"login-fail-ip:{client_ip}", limit=LOGIN_FAIL_IP_LIMIT, record=True
    )


def _enforce_verify_rate_limits(scope: str, client_ip: str) -> None:
    if check_rate_limit(
        f"{scope}-ip:{client_ip}", limit=VERIFY_IP_LIMIT
    ) or check_rate_limit(
        f"{scope}-fail-ip:{client_ip}", limit=VERIFY_FAIL_IP_LIMIT, record=False
    ):
        raise HTTPException(
            status_code=429,
            detail="Too many verification attempts. Please try again later.",
        )


def _record_failed_verify(scope: str, client_ip: str) -> None:
    check_rate_limit(
        f"{scope}-fail-ip:{client_ip}", limit=VERIFY_FAIL_IP_LIMIT, record=True
    )


# Email OTP
@router.post(
    "/register",
)
def register_user(payload: UserRegister, session: SessionDep, request: Request):
    ip_address = get_client_ip(request)
    if is_rate_limited(ip_address):
        raise HTTPException(
            status_code=429,
            detail="Too many registration requests. Please try again later",
        )
    email = normalize_email_or_400(payload.email)
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    now = datetime.now(timezone.utc)
    latest_otp = session.exec(
        select(OTP).where(OTP.email == email).order_by(col(OTP.id).desc())
    ).first()
    # Reject emails that already have registered accounts
    existing_user = session.exec(select(User).where(User.email == email)).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="Email already registered")
    pending_rows = session.exec(
        select(PendingRegistration).where(PendingRegistration.email == email)
    ).all()
    for pending in pending_rows:
        pending_expires_at = pending.expires_at
        if pending_expires_at.tzinfo is None:
            pending_expires_at = pending_expires_at.replace(tzinfo=timezone.utc)
        if now < pending_expires_at and not verify_password(
            payload.password, pending.hashed_password
        ):
            raise HTTPException(
                status_code=409,
                detail="Email verification is already pending. Use the original password to resend.",
            )
    if latest_otp:
        created_at = latest_otp.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        cooldown_ends_at = created_at + timedelta(seconds=60)
        if now < cooldown_ends_at:
            raise HTTPException(
                status_code=429, detail="Please wait before requesting another OTP"
            )
    hashed_password = hash_password(payload.password)
    code = generate_otp()
    try:
        send_otp_email(recipient_email=email, otp=code)
    except Exception:
        logger.exception("Registration OTP email delivery failed")
        session.rollback()
        raise HTTPException(
            status_code=502,
            detail="Could not send verification email. Please try again",
        )

    # Clear previous pending signups and invalidate any older unused OTPs.
    for pending in pending_rows:
        session.delete(pending)

    previous_otps = session.exec(
        select(OTP).where(OTP.email == email, col(OTP.is_used).is_(False))
    ).all()
    for previous_otp in previous_otps:
        previous_otp.is_used = True

    pending_registration = PendingRegistration(
        email=email,
        hashed_password=hashed_password,
        role="parent",
        created_at=now,
        expires_at=now + timedelta(minutes=PENDING_REGISTRATION_EXPIRY_MINUTES),
    )
    new_otp = OTP(
        email=email,
        otp_hash=protect_otp(code, email),
        expires_at=now + timedelta(minutes=EMAIL_OTP_EXPIRY_MINUTES),
        created_at=now,
    )
    session.add(pending_registration)
    session.add(new_otp)
    try:
        session.commit()
    except Exception:
        session.rollback()
        raise HTTPException(status_code=500, detail="Could not start registration")
    return {"message": "verification code sent. Complete OTP verification to register"}


@router.post("/login", response_model=Token)
def login_user(
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
    session: SessionDep,
    request: Request,
):
    email = normalize_email(form_data.username)
    client_ip = get_client_ip(request)
    _enforce_login_rate_limits(client_ip, email)

    user = session.exec(select(User).where(User.email == email)).first()
    candidate_hash = user.hashed_password if user is not None else _DUMMY_PASSWORD_HASH
    password_valid = verify_password(form_data.password, candidate_hash)

    if not user or not password_valid:
        _record_failed_login(client_ip, email)
        raise HTTPException(
            status_code=401,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    ensure_school_is_active(user, session)

    access_token = create_access_token(
        data={"sub": user.email, "role": user.role, "user_id": user.id}
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/me", response_model=UserResponse)
def read_current_user(current_user: CurrentUser):
    return current_user


@router.post("/logout")
def logout_user(
    current_user: CurrentUser,
    token: Annotated[str, Depends(oauth2_scheme)],
    session: SessionDep,
):
    payload = decode_access_token(token)
    expires_at = datetime.fromtimestamp(payload["exp"], tz=timezone.utc)
    revoke_token(payload["jti"], expires_at, session)
    return {"message": "Logged out successfully"}


@router.post("/verify_otp")
def verify_otp_email(
    payload: OTPVerifyRequest,
    request: Request,
    session: Session = Depends(get_session),
):
    client_ip = get_client_ip(request)
    _enforce_verify_rate_limits("verify-email", client_ip)

    email = normalize_email_or_400(payload.email)
    db_otp = session.exec(
        select(OTP)
        .where(OTP.email == email)
        .order_by(col(OTP.id).desc())
        .with_for_update()
    ).first()

    if db_otp is None:
        _record_failed_verify("verify-email", client_ip)
        raise HTTPException(status_code=404, detail="No OTP found request a OTP first")

    if db_otp.is_used:
        _record_failed_verify("verify-email", client_ip)
        raise HTTPException(
            status_code=400, detail="OTP has been already used request a new one"
        )

    current_time = datetime.now(timezone.utc)
    expires_at = db_otp.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    if current_time >= expires_at:
        _record_failed_verify("verify-email", client_ip)
        raise HTTPException(
            status_code=400, detail="OTP has expired. Please request a new one."
        )

    if db_otp.attempts >= 3:
        _record_failed_verify("verify-email", client_ip)
        raise HTTPException(
            status_code=429, detail="Too many failed attempts. This code is now locked."
        )
    submitted_otp_hash = protect_otp(payload.otp_code.strip(), email)
    if not hmac.compare_digest(submitted_otp_hash, db_otp.otp_hash):
        db_otp.attempts += 1
        session.commit()
        _record_failed_verify("verify-email", client_ip)
        raise HTTPException(status_code=400, detail="Invalid")
    pending_rows = session.exec(
        select(PendingRegistration)
        .where(PendingRegistration.email == email)
        .order_by(col(PendingRegistration.id).desc())
    ).all()

    if not pending_rows:
        raise HTTPException(status_code=404, detail="No user found for this otp")
    pending_user = pending_rows[0]
    verified_user = User(
        email=email,
        hashed_password=pending_user.hashed_password,
        role=pending_user.role,
    )

    try:
        session.add(verified_user)
        db_otp.is_used = True
        for row in pending_rows:
            session.delete(row)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    except Exception:
        session.rollback()
        logger.exception("Failed to complete email OTP registration")
        raise HTTPException(500, detail="Internal Error!")

    return {"message": "OTP verified correctly"}


# Phone OTP
@router.post("/phone/send-otp")
def send_phone_otp(
    payload: PhoneOTPRequest,
    current_user: CurrentUser,
    session: SessionDep,
    request: Request,
):
    if current_user.role != "parent":
        raise HTTPException(status_code=403, detail="Only parent accounts can verify a phone number")
    ip_address = get_client_ip(request)
    rate_limited = is_rate_limited(ip_address)
    if rate_limited is True:
        raise HTTPException(429, detail="Too many OTP requests. Please try again later")
    now = datetime.now(timezone.utc)
    phone_number = normalize_phone_or_400(payload.phone)

    if current_user.id is None:
        raise HTTPException(
            status_code=500, detail="Authenticated user has no database ID"
        )

    latest_otp = session.exec(
        select(PhoneOTP)
        .where(PhoneOTP.user_id == current_user.id, PhoneOTP.phone == phone_number)
        .order_by(col(PhoneOTP.id).desc())
    ).first()
    if latest_otp:
        created_at = latest_otp.created_at
        if created_at.tzinfo is None:
            created_at = created_at.replace(tzinfo=timezone.utc)
        cooldown_ends_at = created_at + timedelta(seconds=60)
        if now < cooldown_ends_at:
            raise HTTPException(429, detail="Please wait before requesting another OTP")
        expires_at = latest_otp.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if not latest_otp.is_used and now < expires_at:
            raise HTTPException(
                status_code=429, detail="Please wait until the current otp expires"
            )
    old_otps = session.exec(
        select(PhoneOTP).where(
            PhoneOTP.user_id == current_user.id,
            PhoneOTP.phone == phone_number,
            PhoneOTP.is_used == False,
        )
    ).all()

    for old_otp in old_otps:
        old_otp.is_used = True

    code = generate_otp()
    otp_hash = protect_otp(code, phone_number)

    phone_otp = PhoneOTP(
        user_id=current_user.id,
        phone=phone_number,
        otp_hash=otp_hash,
        expires_at=now + timedelta(minutes=5),
    )
    session.add(phone_otp)

    try:
        send_otp_sms(phone=phone_number, otp=code)
        session.commit()
    except Exception:
        session.rollback()
        raise HTTPException(
            status_code=500,
            detail="Could not create phone verification request",
        )
    return {
        "message": "If the phone number is eligible, a verification code has been sent"
    }


@router.post("/phone/verify-otp")
def verify_phone_otp(
    payload: PhoneOTPVerifyRequest,
    current_user: CurrentUser,
    session: SessionDep,
    request: Request,
):
    if current_user.role != "parent":
        raise HTTPException(status_code=403, detail="Only parent accounts can verify a phone number")
    if current_user.id is None:
        raise HTTPException(500, detail="Authenticated user has no database ID")

    client_ip = get_client_ip(request)
    _enforce_verify_rate_limits("verify-phone", client_ip)

    phone_number = normalize_phone_or_400(payload.phone)
    phone_otp = session.exec(
        select(PhoneOTP)
        .where(
            PhoneOTP.user_id == current_user.id,
            PhoneOTP.phone == phone_number,
        )
        .order_by(col(PhoneOTP.id).desc())
        .with_for_update()
    ).first()

    if phone_otp is None:
        _record_failed_verify("verify-phone", client_ip)
        raise HTTPException(404, detail="No phone verification request found")

    if phone_otp.is_used:
        _record_failed_verify("verify-phone", client_ip)
        raise HTTPException(400, detail="This verification code has already been used")

    now = datetime.now(timezone.utc)
    expires_at = phone_otp.expires_at

    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if now >= expires_at:
        _record_failed_verify("verify-phone", client_ip)
        raise HTTPException(400, detail="This verification code has expired")
    if phone_otp.attempts >= 3:
        _record_failed_verify("verify-phone", client_ip)
        raise HTTPException(429, detail="Too many failed attempts. This code is locked")

    expected_hash = protect_otp(payload.otp_code.strip(), phone_number)

    if not hmac.compare_digest(expected_hash, phone_otp.otp_hash):
        phone_otp.attempts += 1
        session.add(phone_otp)
        session.commit()
        _record_failed_verify("verify-phone", client_ip)
        raise HTTPException(status_code=400, detail="Invalid verification code")
    if current_user.parent_id is not None:
        raise HTTPException(
            status_code=400, detail="Parent account already linked to this user"
        )
    parent_query = select(ParentBlueprint).where(ParentBlueprint.phone == phone_number)
    if current_user.school_id is not None:
        parent_query = parent_query.where(
            ParentBlueprint.school_id == current_user.school_id
        )
    matching_parents = session.exec(parent_query.with_for_update()).all()
    if len(matching_parents) != 1:
        raise HTTPException(400, detail="Verification failed")
    parent = matching_parents[0]
    if not parent.is_active:
        raise HTTPException(400, detail="Verification failed")
    school = session.get(School, parent.school_id)
    if not school or not school.is_active:
        raise HTTPException(400, detail="Verification failed")
    # Enforce 1-to-1 login-to-family mapping so a second account cannot claim this parent.
    existing_owner = session.exec(
        select(User).where(User.parent_id == parent.id)
    ).first()
    if existing_owner is not None:
        raise HTTPException(400, detail="Verification failed")
    current_user.parent_id = parent.id
    current_user.school_id = parent.school_id
    phone_otp.is_used = True
    session.add(current_user)
    session.add(phone_otp)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=400, detail="Verification failed")
    except Exception:
        session.rollback()
        raise HTTPException(500, detail="Could not link parent account")
    return {"message": "Parent account linked successfully", "Parent_id": parent.id}


@router.post("/admins", response_model=UserResponse)
def create_school_admin(
    payload: AdminCreate,
    current_admin: Annotated[User, Depends(require_admin)],
    session: SessionDep,
    request: Request,
):
    if current_admin.school_id is None:
        raise HTTPException(status_code=403, detail="Admin is not assigned to a school")
    email = normalize_email_or_400(payload.email)
    try:
        validate_password_strength(payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    existing_user = session.exec(select(User).where(User.email == email)).first()
    if existing_user:
        raise HTTPException(status_code=409, detail="Email already registered")

    new_admin = User(
        email=email,
        hashed_password=hash_password(payload.password),
        role="admin",
        school_id=current_admin.school_id,
    )
    session.add(new_admin)
    try:
        session.flush()
        if new_admin.id is not None:
            record_audit_log(
                session,
                school_id=current_admin.school_id,
                actor_user_id=current_admin.id,
                action="admin.created",
                entity_type="user",
                entity_id=new_admin.id,
                after_data={"email": new_admin.email, "role": new_admin.role},
                request_id=extract_request_id(request),
            )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Email already registered")
    except Exception:
        session.rollback()
        raise HTTPException(status_code=500, detail="Could not create admin account")
    session.refresh(new_admin)
    return new_admin

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import uuid4

import bcrypt
import jwt
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, col, delete, select

from app.database import SessionDep
from app.models.revoked_token import RevokedToken
from app.models.school import School
from app.models.student import StudentBlueprint
from app.models.user import User

load_dotenv()
SECRET_KEY = os.getenv("SECRET_KEY", "")
ALGORITHM = os.getenv("ALGORITHM", "HS256")
ALLOWED_JWT_ALGORITHMS = {"HS256"}
if ALGORITHM not in ALLOWED_JWT_ALGORITHMS:
    raise RuntimeError(f"Unsupported JWT ALGORITHM: {ALGORITHM}")
JWT_ISSUER = "feeease-api"
JWT_AUDIENCE = "feeease-client"
OTP_SECRET = os.getenv("PHONE_OTP_SECRET")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY environment variable is not set")
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY must be at least 32 characters")

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    salt = bcrypt.gensalt()
    hashed_bytes = bcrypt.hashpw(password_bytes, salt)
    return hashed_bytes.decode("utf-8")


def validate_password_strength(password: str) -> str:
    "Require 8..72 UTF-8 bytes with both letters and digits."

    if len(password) < 8:
        raise ValueError("Password must contain at least 8 characters")
    if len(password.encode("utf-8")) > 72:
        raise ValueError("Password must not exceed 72 UTF-8 bytes")
    if not any(ch.isalpha() for ch in password) or not any(
        ch.isdigit() for ch in password
    ):
        raise ValueError("Password must include at least one letter and one number")
    return password


def verify_password(plain_password: str, hashed_password: str) -> bool:
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    hashed_bytes = hashed_password.encode("utf-8")
    return bcrypt.checkpw(password_bytes, hashed_bytes)


def create_access_token(data: dict) -> str:
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=60)
    to_encode = data.copy()
    to_encode.setdefault("jti", str(uuid4()))
    to_encode.update(
        {
            "iat": now,
            "exp": expire,
            "token_type": "access",
            "iss": JWT_ISSUER,
            "aud": JWT_AUDIENCE,
        }
    )
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def decode_access_token(token: str) -> dict:
    """Decode and strictly validate required JWT access-token claims."""
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            SECRET_KEY,
            algorithms=[ALGORITHM],
            issuer=JWT_ISSUER,
            audience=JWT_AUDIENCE,
            options={"require": ["exp", "sub", "jti", "token_type", "iss", "aud"]},
        )
    except jwt.InvalidTokenError as exc:
        raise credentials_exception from exc

    email = payload.get("sub")
    jti = payload.get("jti")
    token_type = payload.get("token_type")
    if (
        not isinstance(email, str)
        or not email
        or not isinstance(jti, str)
        or not jti
        or token_type != "access"
    ):
        raise credentials_exception
    return payload


def revoke_token(jti: str, expires_at: datetime, session: Session) -> None:
    """Persist a revoked JWT ID and purge expired revocation entries."""
    now = datetime.now(timezone.utc)
    session.exec(delete(RevokedToken).where(col(RevokedToken.expires_at) <= now))
    existing = session.exec(select(RevokedToken).where(RevokedToken.jti == jti)).first()
    if existing is None:
        session.add(RevokedToken(jti=jti, expires_at=expires_at))
    session.commit()


def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], session: SessionDep
) -> User:
    credentials_exception = HTTPException(
        status_code=401,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_access_token(token)
    jti = payload["jti"]
    revoked = session.exec(select(RevokedToken).where(RevokedToken.jti == jti)).first()
    if revoked is not None:
        raise credentials_exception
    email = payload["sub"]
    user = session.exec(select(User).where(User.email == email)).first()
    if user is None:
        raise credentials_exception
    ensure_school_is_active(user, session)
    return user


def ensure_school_is_active(user: User, session: Session) -> None:
    if user.school_id is None:
        return
    school = session.get(School, user.school_id)
    if not school or not school.is_active:
        raise HTTPException(
            status_code=403,
            detail="School account is inactive",
        )


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_admin(current_user: CurrentUser) -> User:
    if current_user.role != "admin":
        raise HTTPException(
            status_code=403,
            detail="You are not authorized to do this!",
        )
    if current_user.school_id is None:
        raise HTTPException(
            status_code=403,
            detail="Admin is not assigned to a school",
        )
    return current_user


def require_parent(current_parent: CurrentUser) -> User:
    if current_parent.role != "parent":
        raise HTTPException(
            status_code=403, detail="You need to be an parent for this feature to run"
        )
    return current_parent


def require_student_access(student: StudentBlueprint, current_user: User) -> None:
    """Allow only an admin or the linked parent of this student."""
    if current_user.role not in {"admin", "parent"}:
        raise HTTPException(status_code=403, detail="Forbidden")
    # Require a non-null parent_id so None == None never leaks unlinked students.
    if current_user.role == "parent" and (
        current_user.parent_id is None or current_user.parent_id != student.parent_id
    ):
        raise HTTPException(status_code=403, detail="Forbidden")


def get_authorized_student(
    student_id: int, session: Session, current_user: User
) -> StudentBlueprint:
    """Fetch a student in current_user's school and enforce student access."""
    student = session.get(StudentBlueprint, student_id)
    if (
        not student
        or current_user.school_id is None
        or student.school_id != current_user.school_id
    ):
        raise HTTPException(status_code=404, detail="Student not found")
    require_student_access(student, current_user)
    return student


# OTP Generator function
def generate_otp() -> str:
    num = secrets.randbelow(1_000_000)
    otp = f"{num:06d}"
    return otp


def protect_otp(otp: str, identifier: str) -> str:
    if not OTP_SECRET:
        raise RuntimeError("PHONE_OTP_SECRET environment variable is not set")
    message = f"{identifier}:{otp}".encode("utf-8")
    secret_key = OTP_SECRET.encode("utf-8")

    return hmac.new(
        secret_key,
        message,
        hashlib.sha256,
    ).hexdigest()


def is_production_environment() -> bool:
    env_name = (os.getenv("ENVIRONMENT") or os.getenv("APP_ENV") or "").strip().lower()
    return env_name == "production"


def normalize_email(email: str) -> str:
    return email.strip().lower()


def normalize_email_or_400(email: str) -> str:
    """Normalize an email address and enforce basic local@domain syntax."""
    cleaned = normalize_email(email)
    local, sep, domain = cleaned.partition("@")
    if (
        not cleaned
        or not sep
        or not local
        or not domain
        or "@" in domain
        or " " in cleaned
    ):
        raise HTTPException(
            status_code=400, detail="Please enter a valid email address"
        )
    return cleaned


def normalize_phone(phone: str) -> str:
    cleaned_phone = re.sub(r"[^\d+]", "", phone)

    if cleaned_phone.startswith("+91"):
        national_number = cleaned_phone[3:]

    elif cleaned_phone.startswith("91") and len(cleaned_phone) == 12:
        national_number = cleaned_phone[2:]
    elif cleaned_phone.startswith("0") and len(cleaned_phone) == 11:
        national_number = cleaned_phone[1:]

    else:
        national_number = cleaned_phone

    if len(national_number) != 10:
        raise ValueError("Invalid phone number")
    if not national_number.isdigit():
        raise ValueError("Invalid phone number")
    if national_number[0] not in "6789":
        raise ValueError("Invalid phone number")
    return "+91" + national_number


def normalize_phone_or_400(phone: str) -> str:
    """Normalize a phone string or raise HTTP 400 with validation detail."""
    try:
        return normalize_phone(phone)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def require_non_empty_text(value: str, field_label: str) -> str:
    """Strip surrounding whitespace and reject blank required strings with 400."""
    cleaned = value.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail=f"{field_label} cannot be empty")
    return cleaned

from datetime import datetime, timedelta, timezone
import re
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from google.auth.exceptions import GoogleAuthError, TransportError
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token
import jwt
from pwdlib import PasswordHash
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.config import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    FIREBASE_PROJECT_ID,
    JWT_ALGORITHM,
    JWT_SECRET_KEY,
)
from app.database import get_db
from app.models import User

password_hash = PasswordHash.recommended()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/token")
_google_request = google_requests.Request()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2."""
    return password_hash.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored Argon2 hash."""
    return password_hash.verify(plain_password, hashed_password)


def create_access_token(user: User) -> str:
    """Issue a signed JWT containing user identity and role claims."""
    expire = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": user.username,
        "uid": user.id,
        "role": user.role,
        "exp": expire,
    }
    return jwt.encode(payload, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)


def _unique_username(db: Session, raw_candidate: str) -> str:
    """Derive a clean, unique lowercase username inside the 3-32 char constraint."""
    base = re.sub(r"[^a-z0-9_.-]+", "_", raw_candidate.strip().lower()).strip("._-")
    if len(base) < 3:
        base = f"user_{base}" if base else "operator"
    base = base[:26]

    candidate = base
    suffix = 1
    while db.query(User.id).filter(func.lower(User.username) == candidate).first():
        candidate = f"{base[:24]}{suffix}"
        suffix += 1
    return candidate


def verify_firebase_id_token(token: str) -> dict[str, Any]:
    """Verify a Firebase ID token against Google's public certificates."""
    if not FIREBASE_PROJECT_ID:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Firebase Authentication is not configured on the backend",
        )
    try:
        return dict(
            google_id_token.verify_firebase_token(
                token,
                _google_request,
                audience=FIREBASE_PROJECT_ID,
            )
        )
    except TransportError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Unable to reach Google authentication keys right now",
        ) from exc
    except (ValueError, GoogleAuthError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Firebase authentication token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def register_local_user(
    db: Session,
    *,
    username: str,
    email: str,
    password: str,
    full_name: str = "",
) -> User:
    """Create a new local operator account after checking uniqueness."""
    norm_user = username.strip().lower()
    norm_email = email.strip().lower()

    if db.query(User.id).filter(func.lower(User.username) == norm_user).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken")
    if db.query(User.id).filter(func.lower(User.email) == norm_email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered")

    user = User(
        username=norm_user,
        email=norm_email,
        full_name=full_name.strip() or norm_user,
        hashed_password=hash_password(password),
        auth_provider="local",
        role="operator",
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_local_user(db: Session, identifier: str, password: str) -> User:
    """Authenticate an existing user by username or email plus local password."""
    ident = identifier.strip().lower()
    user = (
        db.query(User)
        .filter(or_(func.lower(User.username) == ident, func.lower(User.email) == ident))
        .first()
    )
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password",
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated. Contact an administrator.",
        )
    if not user.hashed_password:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="This account uses Firebase/Google Sign-In. Please sign in with Firebase.",
        )
    if not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username/email or password",
        )

    user.last_login_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(user)
    return user


def provision_or_link_firebase_user(
    db: Session,
    claims: dict[str, Any],
    *,
    preferred_username: str | None = None,
    preferred_full_name: str | None = None,
) -> User:
    """Look up, safely link by verified email, or provision a Firebase-authenticated user."""
    uid = str(claims["sub"])
    email = (claims.get("email") or "").strip().lower() or None
    email_verified = bool(claims.get("email_verified"))
    sign_in_provider = str((claims.get("firebase") or {}).get("sign_in_provider") or "")
    provider_label = "firebase_google" if sign_in_provider == "google.com" else "firebase_email"
    display_name = (preferred_full_name or claims.get("name") or "").strip()

    now = datetime.now(timezone.utc)
    user = db.query(User).filter(User.firebase_uid == uid).first()
    if user:
        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This account has been deactivated. Contact an administrator.",
            )
        if email and not user.email:
            email_taken = db.query(User.id).filter(func.lower(User.email) == email, User.id != user.id).first()
            if not email_taken:
                user.email = email
        if display_name and not user.full_name:
            user.full_name = display_name
        user.last_login_at = now
        db.commit()
        db.refresh(user)
        return user

    if email:
        existing_by_email = db.query(User).filter(func.lower(User.email) == email).first()
        if existing_by_email:
            if not existing_by_email.is_active:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="This account has been deactivated. Contact an administrator.",
                )
            if existing_by_email.firebase_uid and existing_by_email.firebase_uid != uid:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Email is already linked to a different Firebase account",
                )
            # Only auto-link a Firebase credential to an existing local email when verified.
            if not email_verified and sign_in_provider != "google.com":
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="An account with this email already exists. Verify your Firebase email or log in with your local password.",
                )
            existing_by_email.firebase_uid = uid
            if existing_by_email.hashed_password:
                existing_by_email.auth_provider = "hybrid"
            else:
                existing_by_email.auth_provider = provider_label
            if display_name and not existing_by_email.full_name:
                existing_by_email.full_name = display_name
            existing_by_email.last_login_at = now
            db.commit()
            db.refresh(existing_by_email)
            return existing_by_email

    if preferred_username:
        norm_pref = preferred_username.strip().lower()
        if db.query(User.id).filter(func.lower(User.username) == norm_pref).first():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username is already taken")
        username = norm_pref
    else:
        email_prefix = email.split("@", 1)[0] if email else (display_name or "user")
        username = _unique_username(db, email_prefix)

    user = User(
        username=username,
        email=email,
        full_name=display_name or username,
        hashed_password=None,
        auth_provider=provider_label,
        firebase_uid=uid,
        role="operator",
        is_active=True,
        last_login_at=now,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Resolve current user from a WasteSense JWT or a Firebase RS256 ID token."""
    credentials_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        header = jwt.get_unverified_header(token)
    except jwt.InvalidTokenError:
        raise credentials_exc

    if header.get("alg") == "RS256" and FIREBASE_PROJECT_ID:
        claims = verify_firebase_id_token(token)
        return provision_or_link_firebase_user(db, claims)

    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        uid = payload.get("uid")
        username: str | None = payload.get("sub")
        if uid is None and not username:
            raise credentials_exc
    except jwt.InvalidTokenError:
        raise credentials_exc

    user = (
        db.query(User).filter(User.id == int(uid)).first()
        if uid is not None
        else db.query(User).filter(User.username == username).first()
    )
    if not user:
        raise credentials_exc
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This account has been deactivated",
        )
    return user


def require_operator(current_user: User = Depends(get_current_user)) -> User:
    """Allow active operators and administrators to operate dashboard controls."""
    if current_user.role not in {"admin", "operator"}:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Operator or Admin permissions required for this action",
        )
    return current_user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Restrict user/role management endpoints to administrators."""
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Administrator privileges required",
        )
    return current_user


get_current_admin = require_admin

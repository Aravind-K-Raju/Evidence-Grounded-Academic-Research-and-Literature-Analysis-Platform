import re
import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple, Dict, Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.user import User, UserSession
from app.services.auth.password import hash_password, verify_password, check_needs_rehash
from app.services.auth.token import (
    create_access_token,
    generate_refresh_token,
    hash_refresh_token,
)
from app.core.config import ACCESS_TOKEN_EXPIRE_MINUTES

EMAIL_REGEX = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")


class AuthService:
    @staticmethod
    def validate_email(email: str) -> str:
        """Validate and normalize email address."""
        if not email or not isinstance(email, str):
            raise HTTPException(
                status_code=422,
                detail="Email address is required."
            )
        cleaned = email.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise HTTPException(
                status_code=422,
                detail="Invalid email format."
            )
        return cleaned

    @staticmethod
    def validate_password(password: str) -> str:
        """Validate password strength."""
        if not password or not isinstance(password, str):
            raise HTTPException(
                status_code=422,
                detail="Password is required."
            )
        if len(password) < 8:
            raise HTTPException(
                status_code=422,
                detail="Password must be at least 8 characters long."
            )
        if len(password) > 128:
            raise HTTPException(
                status_code=422,
                detail="Password cannot exceed 128 characters."
            )
        return password

    @classmethod
    def register_user(
        cls,
        db: Session,
        email: str,
        password: str,
        full_name: Optional[str] = None
    ) -> User:
        """Register a new user with Argon2id password hashing."""
        clean_email = cls.validate_email(email)
        cls.validate_password(password)

        existing = db.query(User).filter(User.email == clean_email).first()
        if existing:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="An account with this email already exists."
            )

        clean_name = full_name.strip() if full_name else None
        pw_hash = hash_password(password)
        new_user = User(
            email=clean_email,
            password_hash=pw_hash,
            full_name=clean_name,
            is_active=True
        )
        db.add(new_user)
        db.commit()
        db.refresh(new_user)
        return new_user

    @classmethod
    def authenticate_user(
        cls,
        db: Session,
        email: str,
        password: str
    ) -> User:
        """Authenticate user by email and password."""
        clean_email = email.strip().lower() if email else ""
        user = db.query(User).filter(User.email == clean_email).first()

        # Generic error message to prevent account enumeration
        invalid_credentials_exc = HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

        if not user or not user.is_active:
            raise invalid_credentials_exc

        if not verify_password(password, user.password_hash):
            raise invalid_credentials_exc

        # Upgrade hash if cost parameters changed
        if check_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)
            db.commit()

        return user

    @classmethod
    def create_session(
        cls,
        db: Session,
        user: User,
        family_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """Create a new access token and refresh token session."""
        family = family_id or str(uuid.uuid4())
        raw_refresh, token_hash, expires_at = generate_refresh_token()

        # Strip timezone info if MySQL DATETIME column doesn't support tz
        expires_at_naive = expires_at.replace(tzinfo=None)

        session = UserSession(
            user_id=user.id,
            token_hash=token_hash,
            family_id=family,
            expires_at=expires_at_naive,
            is_revoked=False
        )
        db.add(session)
        db.commit()

        access_token = create_access_token(user_id=user.id, email=user.email)
        return {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
            "expires_in": ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            "user": user
        }

    @classmethod
    def rotate_refresh_token(
        cls,
        db: Session,
        raw_refresh_token: str
    ) -> Dict[str, Any]:
        """
        Validate and rotate a refresh token.
        Detects token reuse and revokes entire family if an already-revoked token is used.
        """
        if not raw_refresh_token or not isinstance(raw_refresh_token, str):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        token_hash = hash_refresh_token(raw_refresh_token)
        session = db.query(UserSession).filter(UserSession.token_hash == token_hash).first()

        if not session:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # REUSE DETECTION: If token was already revoked, someone is attempting replay!
        if session.is_revoked:
            # Revoke all sessions in the same family immediately
            db.query(UserSession).filter(UserSession.family_id == session.family_id).update({"is_revoked": True})
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Suspicious activity detected. All sessions in this chain have been revoked. Please log in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Check expiration
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        if session.expires_at < now_naive:
            session.is_revoked = True
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired. Please log in again.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Token is valid: Revoke the old token (rotation)
        session.is_revoked = True

        user = session.user
        if not user or not user.is_active:
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive.",
                headers={"WWW-Authenticate": "Bearer"},
            )

        # Issue new token pair within the same session family
        return cls.create_session(db, user, family_id=session.family_id)

    @classmethod
    def revoke_session(
        cls,
        db: Session,
        raw_refresh_token: str
    ) -> bool:
        """Revoke a specific session by its refresh token."""
        if not raw_refresh_token:
            return False
        token_hash = hash_refresh_token(raw_refresh_token)
        session = db.query(UserSession).filter(UserSession.token_hash == token_hash).first()
        if session and not session.is_revoked:
            session.is_revoked = True
            db.commit()
            return True
        return False

    @classmethod
    def revoke_all_user_sessions(cls, db: Session, user_id: int) -> int:
        """Revoke all sessions for a specific user (e.g., password reset or logout all)."""
        count = db.query(UserSession).filter(
            UserSession.user_id == user_id,
            UserSession.is_revoked == False
        ).update({"is_revoked": True})
        db.commit()
        return count

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.models.user import User
from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    UserResponse,
    TokenResponse,
    RefreshTokenRequest,
    LogoutRequest,
    MessageResponse,
)
from app.services.auth.auth_service import AuthService
from app.api.deps import get_current_user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(request: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a new user account and return authentication tokens."""
    user = AuthService.register_user(
        db=db,
        email=request.email,
        password=request.password,
        full_name=request.full_name,
    )
    return AuthService.create_session(db=db, user=user)


@router.post("/login", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def login(request: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate with email and password, returning tokens and profile."""
    user = AuthService.authenticate_user(
        db=db,
        email=request.email,
        password=request.password,
    )
    return AuthService.create_session(db=db, user=user)


@router.get("/me", response_model=UserResponse, status_code=status.HTTP_200_OK)
def get_profile(current_user: User = Depends(get_current_user)):
    """Get the current authenticated user profile."""
    return current_user


@router.post("/refresh", response_model=TokenResponse, status_code=status.HTTP_200_OK)
def refresh_tokens(request: RefreshTokenRequest, db: Session = Depends(get_db)):
    """Exchange a valid refresh token for a new access token and rotated refresh token."""
    return AuthService.rotate_refresh_token(
        db=db,
        raw_refresh_token=request.refresh_token,
    )


@router.post("/logout", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def logout(request: LogoutRequest, db: Session = Depends(get_db)):
    """Revoke the current refresh token session."""
    if request.refresh_token:
        AuthService.revoke_session(db=db, raw_refresh_token=request.refresh_token)
    return {"message": "Logged out successfully"}


@router.post("/logout-all", response_model=MessageResponse, status_code=status.HTTP_200_OK)
def logout_all(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Revoke all active sessions for the authenticated user."""
    revoked_count = AuthService.revoke_all_user_sessions(db=db, user_id=current_user.id)
    return {"message": f"Successfully revoked {revoked_count} active sessions."}

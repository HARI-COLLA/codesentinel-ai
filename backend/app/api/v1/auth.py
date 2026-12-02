from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import AuthenticationError, ValidationError
from app.core.rate_limit import limiter, AUTH_LIMIT
from app.core.security import (
    create_access_token,
    create_refresh_token,
    get_password_hash,
    verify_password,
    verify_password_reset_token,
    generate_password_reset_token,
)
from app.models.user import User
from app.schemas.auth import (
    UserRegisterRequest,
    UserLoginRequest,
    TokenRefreshRequest,
    PasswordResetRequest,
    PasswordResetConfirmRequest,
    UserResponse,
    TokenResponse,
    LoginResponse,
    MessageResponse,
)
from app.services.user_service import UserService


router = APIRouter()
oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"/api/v1/auth/login")


@router.post("/register", response_model=UserResponse, status_code=201)
@limiter.limit(AUTH_LIMIT)
async def register(
    request: Request,
    user_data: UserRegisterRequest,
    db: DbSession,
) -> UserResponse:
    """Register a new user."""
    user_service = UserService(db)
    
    # Check if user already exists
    existing_user = await user_service.get_user_by_email(user_data.email)
    if existing_user:
        from app.core.exceptions import ConflictError
        raise ConflictError("User with this email already exists")
    
    # Create new user
    user = await user_service.create_user(
        email=user_data.email,
        name=user_data.name,
        password=user_data.password,
    )
    
    return UserResponse.model_validate(user)


@router.post("/login", response_model=LoginResponse)
@limiter.limit(AUTH_LIMIT)
async def login(
    request: Request,
    login_data: UserLoginRequest,
    db: DbSession,
) -> LoginResponse:
    """Login user and return access/refresh tokens."""
    user_service = UserService(db)
    
    # Get user by email
    user = await user_service.get_user_by_email(login_data.email)
    if not user or not verify_password(login_data.password, user.password_hash):
        raise AuthenticationError("Invalid email or password")
    
    if not user.is_active:
        raise AuthenticationError("User account is inactive")
    
    # Create tokens
    access_token = create_access_token(data={"sub": str(user.id)})
    refresh_token = create_refresh_token(data={"sub": str(user.id)})
    
    return LoginResponse(
        user=UserResponse.model_validate(user),
        tokens=TokenResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            expires_in=30 * 60,  # 30 minutes in seconds
        ),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    token_data: TokenRefreshRequest,
) -> TokenResponse:
    """Refresh access token using refresh token."""
    from app.core.security import verify_token, get_token_type
    
    # Verify refresh token
    payload = verify_token(token_data.refresh_token)
    if not payload:
        raise AuthenticationError("Invalid refresh token")
    
    # Check token type
    token_type = get_token_type(token_data.refresh_token)
    if token_type != "refresh":
        raise AuthenticationError("Invalid token type")
    
    # Create new access token
    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")
    
    access_token = create_access_token(data={"sub": user_id})
    
    return TokenResponse(
        access_token=access_token,
        refresh_token=token_data.refresh_token,
        expires_in=30 * 60,
    )


@router.post("/logout")
async def logout() -> MessageResponse:
    """Logout user (client-side token invalidation)."""
    return MessageResponse(message="Logged out successfully")


@router.get("/me", response_model=UserResponse)
async def get_current_user_info(
    current_user: CurrentUser,
) -> UserResponse:
    """Get current user information."""
    return UserResponse.model_validate(current_user)


@router.post("/password-reset")
async def request_password_reset(
    reset_data: PasswordResetRequest,
    db: DbSession,
) -> MessageResponse:
    """Request password reset."""
    user_service = UserService(db)
    
    user = await user_service.get_user_by_email(reset_data.email)
    if user:
        # Generate reset token (in real app, send email)
        reset_token = generate_password_reset_token(reset_data.email)
        # Here you would send the token via email
        # For now, we'll just return a message
        pass
    
    # Always return success to prevent email enumeration
    return MessageResponse(
        message="If your email exists in our system, you will receive a password reset link"
    )


@router.post("/password-reset/confirm")
async def confirm_password_reset(
    reset_data: PasswordResetConfirmRequest,
    db: DbSession,
) -> MessageResponse:
    """Confirm password reset."""
    # Verify reset token
    email = verify_password_reset_token(reset_data.token)
    if not email:
        raise AuthenticationError("Invalid or expired reset token")
    
    user_service = UserService(db)
    user = await user_service.get_user_by_email(email)
    if not user:
        raise AuthenticationError("User not found")
    
    # Update password
    await user_service.update_user_password(user.id, reset_data.new_password)
    
    return MessageResponse(message="Password reset successfully")
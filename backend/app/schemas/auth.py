from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, validator


# Request schemas
class UserRegisterRequest(BaseModel):
    """User registration request."""
    
    email: EmailStr
    name: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=8, max_length=100)
    
    @validator("password")
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        # Add more password validation as needed
        return v


class UserLoginRequest(BaseModel):
    """User login request."""
    
    email: EmailStr
    password: str = Field(..., min_length=1, max_length=100)


class TokenRefreshRequest(BaseModel):
    """Token refresh request."""
    
    refresh_token: str


class PasswordResetRequest(BaseModel):
    """Password reset request."""
    
    email: EmailStr


class PasswordResetConfirmRequest(BaseModel):
    """Password reset confirmation request."""
    
    token: str
    new_password: str = Field(..., min_length=8, max_length=100)


# Response schemas
class UserResponse(BaseModel):
    """User response."""
    
    id: UUID
    email: EmailStr
    name: str
    is_active: bool
    github_username: Optional[str] = None
    avatar_url: Optional[str] = None
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class TokenResponse(BaseModel):
    """Token response."""
    
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class LoginResponse(BaseModel):
    """Login response."""
    
    user: UserResponse
    tokens: TokenResponse


class MessageResponse(BaseModel):
    """Generic message response."""
    
    message: str


# Internal schemas
class TokenData(BaseModel):
    """Token payload data."""
    
    sub: str
    type: str
    exp: datetime
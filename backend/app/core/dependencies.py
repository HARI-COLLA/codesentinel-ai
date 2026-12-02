from typing import Annotated, AsyncGenerator, Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AuthenticationError, AuthorizationError
from app.core.security import verify_token, get_token_type
from app.db.session import get_db
from app.models.user import User
from app.models.organization import Organization
from app.models.membership import Membership
from app.services.user_service import UserService


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    authorization: Optional[str] = Header(None),
) -> User:
    """Get the current authenticated user from JWT token."""
    if not authorization:
        raise AuthenticationError("Missing authorization header")
    
    # Extract token from "Bearer <token>"
    try:
        scheme, token = authorization.split()
        if scheme.lower() != "bearer":
            raise AuthenticationError("Invalid authentication scheme")
    except ValueError:
        raise AuthenticationError("Invalid authorization header format")
    
    # Verify token
    payload = verify_token(token)
    if not payload:
        raise AuthenticationError("Invalid token")
    
    # Check token type
    token_type = get_token_type(token)
    if token_type != "access":
        raise AuthenticationError("Invalid token type")
    
    # Get user from database
    user_id = payload.get("sub")
    if not user_id:
        raise AuthenticationError("Invalid token payload")
    
    user_service = UserService(db)
    user = await user_service.get_user_by_id(user_id)
    
    if not user:
        raise AuthenticationError("User not found")
    
    if not user.is_active:
        raise AuthenticationError("User account is inactive")
    
    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Get the current active user."""
    if not current_user.is_active:
        raise AuthenticationError("Inactive user")
    return current_user


async def require_admin(
    organization_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Membership:
    """Check if the current user is an admin of the organization."""
    from sqlalchemy import select
    
    # Check membership and role
    stmt = select(Membership).where(
        Membership.organization_id == organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("User is not a member of this organization")
    
    if membership.role not in ["admin", "owner"]:
        raise AuthorizationError("Admin role required")
    
    return membership


async def require_member(
    organization_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Membership:
    """Check if the current user is a member of the organization."""
    from sqlalchemy import select
    
    stmt = select(Membership).where(
        Membership.organization_id == organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("User is not a member of this organization")
    
    return membership


async def require_repository_access(
    repository_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Check if the current user has access to the repository."""
    from sqlalchemy import select
    from app.models.repository import Repository
    
    # Get repository
    stmt = select(Repository).where(Repository.id == repository_id)
    result = await db.execute(stmt)
    repository = result.scalar_one_or_none()
    
    if not repository:
        raise AuthorizationError("Repository not found")
    
    # Check if user is a member of the organization that owns the repository
    stmt = select(Membership).where(
        Membership.organization_id == repository.organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("User does not have access to this repository")


# Type aliases for dependency injection
CurrentUser = Annotated[User, Depends(get_current_active_user)]
DbSession = Annotated[AsyncSession, Depends(get_db)]
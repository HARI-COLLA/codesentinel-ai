from typing import Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import get_password_hash
from app.models.user import User


class UserService:
    """Service for user management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def get_user_by_id(self, user_id: str) -> Optional[User]:
        """Get user by ID."""
        stmt = select(User).where(User.id == UUID(user_id))
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_by_email(self, email: str) -> Optional[User]:
        """Get user by email."""
        stmt = select(User).where(User.email == email)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def create_user(
        self,
        email: str,
        name: str,
        password: str,
    ) -> User:
        """Create a new user."""
        user = User(
            email=email,
            name=name,
            password_hash=get_password_hash(password),
            is_active=True,
        )
        
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        
        return user
    
    async def update_user_password(self, user_id: str, new_password: str) -> User:
        """Update user password."""
        user = await self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        
        user.password_hash = get_password_hash(new_password)
        
        await self.db.commit()
        await self.db.refresh(user)
        
        return user
    
    async def update_user_profile(
        self,
        user_id: str,
        name: Optional[str] = None,
        github_username: Optional[str] = None,
        avatar_url: Optional[str] = None,
    ) -> User:
        """Update user profile information."""
        user = await self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        
        if name is not None:
            user.name = name
        if github_username is not None:
            user.github_username = github_username
        if avatar_url is not None:
            user.avatar_url = avatar_url
        
        await self.db.commit()
        await self.db.refresh(user)
        
        return user
    
    async def deactivate_user(self, user_id: str) -> User:
        """Deactivate a user account."""
        user = await self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        
        user.is_active = False
        
        await self.db.commit()
        await self.db.refresh(user)
        
        return user
    
    async def activate_user(self, user_id: str) -> User:
        """Activate a user account."""
        user = await self.get_user_by_id(user_id)
        if not user:
            raise ValueError("User not found")
        
        user.is_active = True
        
        await self.db.commit()
        await self.db.refresh(user)
        
        return user
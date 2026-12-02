from typing import List, Optional
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.models.organization import Organization
from app.models.membership import Membership
from app.models.user import User


class OrganizationService:
    """Service for organization management operations."""
    
    def __init__(self, db: AsyncSession):
        self.db = db
    
    async def create_organization(
        self,
        name: str,
        owner_id: str,
        description: Optional[str] = None,
    ) -> Organization:
        """Create a new organization."""
        # Check if organization with same name already exists for this user
        stmt = select(Organization).where(
            Organization.name == name,
            Organization.owner_id == owner_id,
        )
        result = await self.db.execute(stmt)
        existing_org = result.scalar_one_or_none()
        
        if existing_org:
            raise ConflictError("Organization with this name already exists")
        
        # Create organization
        organization = Organization(
            name=name,
            description=description,
            owner_id=owner_id,
        )
        
        self.db.add(organization)
        await self.db.commit()
        await self.db.refresh(organization)
        
        # Add owner as member with owner role
        membership = Membership(
            organization_id=organization.id,
            user_id=owner_id,
            role="owner",
        )
        
        self.db.add(membership)
        await self.db.commit()
        
        return organization
    
    async def get_organization_by_id(self, organization_id: str) -> Optional[Organization]:
        """Get organization by ID."""
        stmt = select(Organization).where(Organization.id == organization_id)
        result = await self.db.execute(stmt)
        return result.scalar_one_or_none()
    
    async def get_user_organizations(
        self,
        user_id: str,
        skip: int = 0,
        limit: int = 100,
    ) -> List[Organization]:
        """Get organizations a user is a member of."""
        stmt = (
            select(Organization)
            .join(Membership, Membership.organization_id == Organization.id)
            .where(Membership.user_id == user_id)
            .offset(skip)
            .limit(limit)
            .order_by(Organization.created_at.desc())
        )
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def update_organization(
        self,
        organization_id: str,
        name: Optional[str] = None,
        description: Optional[str] = None,
    ) -> Organization:
        """Update organization details."""
        organization = await self.get_organization_by_id(organization_id)
        if not organization:
            raise NotFoundError("Organization not found")
        
        if name is not None:
            organization.name = name
        if description is not None:
            organization.description = description
        
        await self.db.commit()
        await self.db.refresh(organization)
        
        return organization
    
    async def delete_organization(self, organization_id: str) -> None:
        """Delete an organization."""
        organization = await self.get_organization_by_id(organization_id)
        if not organization:
            raise NotFoundError("Organization not found")
        
        await self.db.delete(organization)
        await self.db.commit()
    
    async def add_member(
        self,
        organization_id: str,
        user_id: str,
        role: str = "member",
    ) -> Membership:
        """Add a member to an organization."""
        # Check if organization exists
        organization = await self.get_organization_by_id(organization_id)
        if not organization:
            raise NotFoundError("Organization not found")
        
        # Check if user exists
        stmt = select(User).where(User.id == user_id)
        result = await self.db.execute(stmt)
        user = result.scalar_one_or_none()
        
        if not user:
            raise NotFoundError("User not found")
        
        # Check if user is already a member
        stmt = select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        existing_membership = result.scalar_one_or_none()
        
        if existing_membership:
            raise ConflictError("User is already a member of this organization")
        
        # Validate role
        if role not in ["owner", "admin", "member", "viewer"]:
            raise ValidationError("Invalid role")
        
        # Create membership
        membership = Membership(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
        )
        
        self.db.add(membership)
        await self.db.commit()
        await self.db.refresh(membership)
        
        return membership
    
    async def get_organization_members(self, organization_id: str) -> List[Membership]:
        """Get members of an organization."""
        stmt = select(Membership).where(
            Membership.organization_id == organization_id
        ).order_by(Membership.created_at.desc())
        
        result = await self.db.execute(stmt)
        return list(result.scalars().all())
    
    async def update_member_role(
        self,
        organization_id: str,
        user_id: str,
        role: str,
    ) -> Membership:
        """Update a member's role in an organization."""
        # Validate role
        if role not in ["owner", "admin", "member", "viewer"]:
            raise ValidationError("Invalid role")
        
        # Get membership
        stmt = select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
        )
        result = await self.db.execute(stmt)
        membership = result.scalar_one_or_none()
        
        if not membership:
            raise NotFoundError("Membership not found")
        
        # Update role
        membership.role = role
        
        await self.db.commit()
        await self.db.refresh(membership)
        
        return membership
    
    async def remove_member(self, organization_id: str, user_id: str) -> None:
        """Remove a member from an organization."""
        # Check if trying to remove the last owner
        stmt = select(Membership).where(
            Membership.organization_id == organization_id,
            Membership.role == "owner",
        )
        result = await self.db.execute(stmt)
        owners = list(result.scalars().all())
        
        if len(owners) == 1 and str(owners[0].user_id) == user_id:
            raise ValidationError("Cannot remove the last owner of an organization")
        
        # Delete membership
        stmt = delete(Membership).where(
            Membership.organization_id == organization_id,
            Membership.user_id == user_id,
        )
        
        await self.db.execute(stmt)
        await self.db.commit()
from datetime import datetime
from typing import Optional
from uuid import UUID

from pydantic import BaseModel, Field


# Request schemas
class OrganizationCreateRequest(BaseModel):
    """Organization creation request."""
    
    name: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class OrganizationUpdateRequest(BaseModel):
    """Organization update request."""
    
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=1000)


class MembershipUpdateRequest(BaseModel):
    """Membership update request."""
    
    role: str = Field(..., pattern="^(owner|admin|member|viewer)$")


# Response schemas
class OrganizationResponse(BaseModel):
    """Organization response."""
    
    id: UUID
    name: str
    description: Optional[str] = None
    owner_id: UUID
    created_at: datetime
    updated_at: datetime
    
    class Config:
        from_attributes = True


class MembershipResponse(BaseModel):
    """Membership response."""
    
    organization_id: UUID
    user_id: UUID
    role: str
    created_at: datetime
    
    class Config:
        from_attributes = True


class OrganizationWithMembersResponse(OrganizationResponse):
    """Organization response with members."""
    
    members: list[MembershipResponse] = []
    
    class Config:
        from_attributes = True


# Internal schemas
class OrganizationStats(BaseModel):
    """Organization statistics."""
    
    total_repositories: int
    total_pull_requests: int
    total_reviews: int
    active_members: int
    last_review_date: Optional[datetime] = None
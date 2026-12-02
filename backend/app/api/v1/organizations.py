from typing import List
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import CurrentUser, DbSession, require_admin, require_member
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.models.organization import Organization
from app.models.membership import Membership
from app.schemas.organization import (
    OrganizationCreateRequest,
    OrganizationUpdateRequest,
    OrganizationResponse,
    MembershipResponse,
    MembershipUpdateRequest,
)
from app.services.organization_service import OrganizationService


router = APIRouter()


@router.post("", response_model=OrganizationResponse, status_code=201)
async def create_organization(
    org_data: OrganizationCreateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> OrganizationResponse:
    """Create a new organization."""
    organization_service = OrganizationService(db)
    
    organization = await organization_service.create_organization(
        name=org_data.name,
        description=org_data.description,
        owner_id=current_user.id,
    )
    
    return OrganizationResponse.model_validate(organization)


@router.get("", response_model=List[OrganizationResponse])
async def list_organizations(
    current_user: CurrentUser,
    db: DbSession,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> List[OrganizationResponse]:
    """List organizations the user is a member of."""
    organization_service = OrganizationService(db)
    
    organizations = await organization_service.get_user_organizations(
        user_id=current_user.id,
        skip=skip,
        limit=limit,
    )
    
    return [OrganizationResponse.model_validate(org) for org in organizations]


@router.get("/{organization_id}", response_model=OrganizationResponse)
async def get_organization(
    organization_id: str,
    db: DbSession,
    _: Membership = Depends(require_member),
) -> OrganizationResponse:
    """Get organization details."""
    organization_service = OrganizationService(db)
    
    organization = await organization_service.get_organization_by_id(organization_id)
    if not organization:
        raise NotFoundError("Organization not found")
    
    return OrganizationResponse.model_validate(organization)


@router.patch("/{organization_id}", response_model=OrganizationResponse)
async def update_organization(
    organization_id: str,
    org_data: OrganizationUpdateRequest,
    db: DbSession,
    _: Membership = Depends(require_admin),
) -> OrganizationResponse:
    """Update organization details."""
    organization_service = OrganizationService(db)
    
    organization = await organization_service.update_organization(
        organization_id=organization_id,
        name=org_data.name,
        description=org_data.description,
    )
    
    return OrganizationResponse.model_validate(organization)


@router.delete("/{organization_id}")
async def delete_organization(
    organization_id: str,
    db: DbSession,
    _: Membership = Depends(require_admin),
) -> dict:
    """Delete an organization."""
    organization_service = OrganizationService(db)
    
    await organization_service.delete_organization(organization_id)
    
    return {"message": "Organization deleted successfully"}


@router.post("/{organization_id}/members", response_model=MembershipResponse)
async def add_member(
    organization_id: str,
    user_id: str,
    db: DbSession,
    role: str = Query("member", regex="^(owner|admin|member|viewer)$"),
    _: Membership = Depends(require_admin),
) -> MembershipResponse:
    """Add a member to an organization."""
    organization_service = OrganizationService(db)
    
    membership = await organization_service.add_member(
        organization_id=organization_id,
        user_id=user_id,
        role=role,
    )
    
    return MembershipResponse.model_validate(membership)


@router.get("/{organization_id}/members", response_model=List[MembershipResponse])
async def list_members(
    organization_id: str,
    db: DbSession,
    _: Membership = Depends(require_member),
) -> List[MembershipResponse]:
    """List members of an organization."""
    organization_service = OrganizationService(db)
    
    memberships = await organization_service.get_organization_members(organization_id)
    
    return [MembershipResponse.model_validate(membership) for membership in memberships]


@router.patch("/{organization_id}/members/{user_id}", response_model=MembershipResponse)
async def update_member_role(
    organization_id: str,
    user_id: str,
    member_data: MembershipUpdateRequest,
    db: DbSession,
    _: Membership = Depends(require_admin),
) -> MembershipResponse:
    """Update a member's role in an organization."""
    organization_service = OrganizationService(db)
    
    membership = await organization_service.update_member_role(
        organization_id=organization_id,
        user_id=user_id,
        role=member_data.role,
    )
    
    return MembershipResponse.model_validate(membership)


@router.delete("/{organization_id}/members/{user_id}")
async def remove_member(
    organization_id: str,
    user_id: str,
    db: DbSession,
    _: Membership = Depends(require_admin),
) -> dict:
    """Remove a member from an organization."""
    organization_service = OrganizationService(db)
    
    await organization_service.remove_member(organization_id, user_id)
    
    return {"message": "Member removed successfully"}
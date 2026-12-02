from typing import List, Optional

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import CurrentUser, DbSession, require_member
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.models.membership import Membership
from app.schemas.repository import (
    RepositoryResponse,
    RepositoryConnectRequest,
    RepositoryUpdateRequest,
)
from app.services.repository_service import RepositoryService
from app.services.github_service import GitHubService


router = APIRouter()


@router.get("", response_model=List[RepositoryResponse])
async def list_repositories(
    current_user: CurrentUser,
    db: DbSession,
    organization_id: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> List[RepositoryResponse]:
    """List repositories accessible to the current user."""
    repository_service = RepositoryService(db)
    
    repositories = []
    
    if organization_id:
        # List repositories for a specific organization
        repositories = await repository_service.get_organization_repositories(
            organization_id=organization_id,
            user_id=current_user.id,
            skip=skip,
            limit=limit,
        )
    else:
        # List repositories across all organizations the user is a member of
        from sqlalchemy import select
        from app.models.organization import Organization
        
        # Get organizations the user is a member of
        stmt = select(Organization).join(
            Membership, Membership.organization_id == Organization.id
        ).where(Membership.user_id == current_user.id)
        
        result = await db.execute(stmt)
        organizations = list(result.scalars().all())
        
        # Get repositories from each organization
        for org in organizations:
            org_repos = await repository_service.get_organization_repositories(
                organization_id=str(org.id),
                user_id=current_user.id,
                skip=0,
                limit=limit,
            )
            repositories.extend(org_repos)
        
        # Apply skip and limit manually
        repositories = repositories[skip:skip + limit]
    
    return [RepositoryResponse.model_validate(repo) for repo in repositories]


@router.post("/connect", response_model=RepositoryResponse)
async def connect_repository(
    connect_data: RepositoryConnectRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RepositoryResponse:
    """Connect a GitHub repository to CodeSentinel."""
    repository_service = RepositoryService(db)
    
    repository = await repository_service.connect_repository(
        organization_id=str(connect_data.organization_id),
        user_id=str(current_user.id),
        installation_id=connect_data.installation_id,
        github_repo_id=connect_data.github_repo_id,
        full_name=connect_data.full_name,
    )
    
    return RepositoryResponse.model_validate(repository)


@router.get("/{repository_id}", response_model=RepositoryResponse)
async def get_repository(
    repository_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> RepositoryResponse:
    """Get repository details."""
    repository_service = RepositoryService(db)
    
    repository = await repository_service.get_repository_by_id(repository_id)
    if not repository:
        raise NotFoundError("Repository not found")
    
    # Check if user has access to this repository
    stmt = select(Membership).where(
        Membership.organization_id == repository.organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("User does not have access to this repository")
    
    return RepositoryResponse.model_validate(repository)


@router.patch("/{repository_id}", response_model=RepositoryResponse)
async def update_repository(
    repository_id: str,
    update_data: RepositoryUpdateRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> RepositoryResponse:
    """Update repository settings."""
    repository_service = RepositoryService(db)
    
    # Check if user has admin access to the repository's organization
    repository = await repository_service.get_repository_by_id(repository_id)
    if not repository:
        raise NotFoundError("Repository not found")
    
    stmt = select(Membership).where(
        Membership.organization_id == repository.organization_id,
        Membership.user_id == current_user.id,
        Membership.role.in_(["owner", "admin"]),
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("Admin access required to update repository")
    
    # Update repository
    repository = await repository_service.update_repository(
        repository_id=repository_id,
        name=update_data.name,
        description=update_data.description,
        default_branch=update_data.default_branch,
        is_active=update_data.is_active,
    )
    
    return RepositoryResponse.model_validate(repository)


@router.delete("/{repository_id}")
async def delete_repository(
    repository_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Disconnect a repository from CodeSentinel (soft delete)."""
    repository_service = RepositoryService(db)
    
    # Check if user has admin access to the repository's organization
    repository = await repository_service.get_repository_by_id(repository_id)
    if not repository:
        raise NotFoundError("Repository not found")
    
    stmt = select(Membership).where(
        Membership.organization_id == repository.organization_id,
        Membership.user_id == current_user.id,
        Membership.role.in_(["owner", "admin"]),
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("Admin access required to delete repository")
    
    # Soft delete repository
    await repository_service.delete_repository(repository_id)
    
    return {"message": "Repository disconnected successfully"}


@router.get("/{repository_id}/pull-requests")
async def list_repository_pull_requests(
    repository_id: str,
    current_user: CurrentUser,
    db: DbSession,
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=1000),
) -> dict:
    """List pull requests for a repository."""
    repository_service = RepositoryService(db)
    review_service = ReviewService(db)
    
    # Check if user has access to this repository
    repository = await repository_service.get_repository_by_id(repository_id)
    if not repository:
        raise NotFoundError("Repository not found")
    
    stmt = select(Membership).where(
        Membership.organization_id == repository.organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    membership = result.scalar_one_or_none()
    
    if not membership:
        raise AuthorizationError("User does not have access to this repository")
    
    # Get pull requests
    pull_requests = await review_service.get_repository_pull_requests(
        repository_id=repository_id,
        skip=skip,
        limit=limit,
    )
    
    return {
        "repository_id": repository_id,
        "pull_requests": pull_requests,
        "total": len(pull_requests),
        "skip": skip,
        "limit": limit,
    }


# Import needed for select
from sqlalchemy import select
from app.services.review_service import ReviewService
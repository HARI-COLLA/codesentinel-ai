from typing import List

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import CurrentUser, DbSession, require_member
from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.membership import Membership
from app.schemas.repository import PullRequestResponse, ReviewJobResponse
from app.services.review_service import ReviewService
from app.services.repository_service import RepositoryService


router = APIRouter()


@router.get("/{pull_request_id}", response_model=PullRequestResponse)
async def get_pull_request(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> PullRequestResponse:
    """Get pull request details."""
    review_service = ReviewService(db)
    
    pull_request = await review_service.get_pull_request_by_id(pull_request_id)
    if not pull_request:
        raise NotFoundError("Pull request not found")
    
    # Check if user has access to the repository
    repository_service = RepositoryService(db)
    repository = await repository_service.get_repository_by_id(
        str(pull_request.repository_id)
    )
    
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
    
    return PullRequestResponse.model_validate(pull_request)


@router.post("/{pull_request_id}/review")
async def trigger_pull_request_review(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Trigger a manual review for a pull request."""
    review_service = ReviewService(db)
    
    review_job = await review_service.trigger_manual_review(
        pull_request_id=pull_request_id,
        user_id=current_user.id,
    )
    
    return {
        "message": "Review job created successfully",
        "review_job_id": review_job.id,
        "status": review_job.status,
    }


@router.get("/{pull_request_id}/reviews")
async def get_pull_request_reviews(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Get review jobs for a pull request."""
    review_service = ReviewService(db)
    
    # Check if user has access to the pull request
    pull_request = await review_service.get_pull_request_by_id(pull_request_id)
    if not pull_request:
        raise NotFoundError("Pull request not found")
    
    repository_service = RepositoryService(db)
    repository = await repository_service.get_repository_by_id(
        str(pull_request.repository_id)
    )
    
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
    
    # Get review jobs
    review_jobs = await review_service.get_pull_request_review_jobs(pull_request_id)
    
    return {
        "pull_request_id": pull_request_id,
        "review_jobs": [
            ReviewJobResponse.model_validate(job) for job in review_jobs
        ],
        "total": len(review_jobs),
    }


# Import needed for select
from sqlalchemy import select
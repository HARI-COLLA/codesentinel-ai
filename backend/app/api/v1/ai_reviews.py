"""API endpoints for AI-powered code reviews."""

from typing import Optional

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import AuthorizationError, NotFoundError, ValidationError
from app.core.rate_limit import limiter, AI_REVIEW_LIMIT
from app.models.membership import Membership
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.ai.review_service import AIReviewService
from app.services.review_service import ReviewService
from app.services.repository_service import RepositoryService


router = APIRouter()


async def _check_pull_request_access(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> PullRequest:
    """Load a pull request and verify the user has org access."""
    review_service = ReviewService(db)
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
    if not result.scalar_one_or_none():
        raise AuthorizationError("User does not have access to this repository")
    
    return pull_request


@router.post("/{pull_request_id}/ai-review")
@limiter.limit(AI_REVIEW_LIMIT)
async def run_ai_review(
    request: Request,
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
    review_type: str = Query(
        default="comprehensive",
        description="comprehensive, security, or architecture",
    ),
    llm_provider: Optional[str] = Query(
        default=None,
        description="Override LLM provider (openai, anthropic, local)",
    ),
) -> dict:
    """Run an AI review for a pull request (static + LLM combined)."""
    if review_type not in ("comprehensive", "security", "architecture"):
        raise ValidationError(
            "review_type must be one of: comprehensive, security, architecture"
        )
    
    await _check_pull_request_access(pull_request_id, current_user, db)
    
    ai_review_service = AIReviewService(db)
    result = await ai_review_service.review_pull_request(
        pull_request_id=pull_request_id,
        review_type=review_type,
        llm_provider=llm_provider,
    )
    
    return result


@router.get("/{pull_request_id}/ai-review/comparison")
async def compare_ai_reviews(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
    review_types: Optional[str] = Query(default=None),
) -> dict:
    """Compare AI reviews of different types for a pull request."""
    await _check_pull_request_access(pull_request_id, current_user, db)
    
    types = review_types.split(",") if review_types else None
    
    ai_review_service = AIReviewService(db)
    return await ai_review_service.compare_reviews(
        pull_request_id=pull_request_id,
        review_types=types,
    )


@router.get("/ai-reviews/{code_review_id}")
async def get_ai_review(
    code_review_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Get a stored AI review with its findings."""
    from app.models.code_review import CodeReview
    
    stmt = select(CodeReview).where(CodeReview.id == code_review_id)
    result = await db.execute(stmt)
    code_review = result.scalar_one_or_none()
    
    if not code_review:
        raise NotFoundError("AI review not found")
    
    # Access check via the pull request's repository
    await _check_pull_request_access(
        str(code_review.pull_request_id), current_user, db
    )
    
    ai_review_service = AIReviewService(db)
    review_data = await ai_review_service.get_ai_review(code_review_id)
    
    if not review_data:
        raise NotFoundError("AI review not found")
    
    review = review_data["review_data"]
    code_review_obj = review_data["code_review"]
    
    return {
        "code_review_id": code_review_id,
        "pull_request_id": str(code_review_obj.pull_request_id),
        "review_type": code_review_obj.review_type,
        "model_provider": code_review_obj.model_provider,
        "model_name": code_review_obj.model_name,
        "overall_status": code_review_obj.overall_status,
        "summary": review.get("summary", {}),
        "metrics": review.get("metrics", {}),
        "issues": review.get("issues", []),
        "created_at": code_review_obj.created_at.isoformat(),
    }


@router.get("/ai-reviews/{code_review_id}/report")
async def get_ai_review_report(
    code_review_id: str,
    current_user: CurrentUser,
    db: DbSession,
    format: str = Query(default="markdown"),
) -> dict:
    """Generate a report for an AI review (markdown or json)."""
    if format not in ("markdown", "json"):
        raise ValidationError("format must be markdown or json")
    
    # Access check
    from app.models.code_review import CodeReview
    
    stmt = select(CodeReview).where(CodeReview.id == code_review_id)
    result = await db.execute(stmt)
    code_review = result.scalar_one_or_none()
    
    if not code_review:
        raise NotFoundError("AI review not found")
    
    await _check_pull_request_access(
        str(code_review.pull_request_id), current_user, db
    )
    
    ai_review_service = AIReviewService(db)
    report = await ai_review_service.generate_review_report(
        code_review_id=code_review_id,
        format=format,
    )
    
    return {
        "code_review_id": code_review_id,
        "format": format,
        "report": report,
    }

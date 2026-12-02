"""API endpoints for code review results (static + AI combined)."""

import json
from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.code_review import CodeReview
from app.models.finding import Finding
from app.models.membership import Membership
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.services.repository_service import RepositoryService


router = APIRouter()


async def _check_pull_request_access(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> PullRequest:
    """Load a pull request and verify the user has org access."""
    stmt = select(PullRequest).where(PullRequest.id == pull_request_id)
    result = await db.execute(stmt)
    pull_request = result.scalar_one_or_none()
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


@router.get("/{pull_request_id}/code-reviews")
async def list_code_reviews(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """List code reviews for a pull request."""
    await _check_pull_request_access(pull_request_id, current_user, db)
    
    stmt = (
        select(CodeReview)
        .where(CodeReview.pull_request_id == pull_request_id)
        .order_by(CodeReview.created_at.desc())
    )
    result = await db.execute(stmt)
    reviews = result.scalars().all()
    
    # Findings count per review
    review_summaries = []
    for review in reviews:
        stmt = select(Finding).where(Finding.review_id == review.id)
        findings_result = await db.execute(stmt)
        findings = findings_result.scalars().all()
        
        review_summaries.append({
            "id": str(review.id),
            "review_type": review.review_type,
            "model_provider": review.model_provider,
            "model_name": review.model_name,
            "overall_status": review.overall_status,
            "summary": review.summary,
            "token_usage": review.token_usage,
            "estimated_cost": float(review.estimated_cost),
            "findings_count": len(findings),
            "created_at": review.created_at.isoformat(),
        })
    
    return {
        "pull_request_id": pull_request_id,
        "reviews": review_summaries,
        "total": len(review_summaries),
    }


@router.get("/code-reviews/{code_review_id}")
async def get_code_review(
    code_review_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Get a code review with all its findings."""
    stmt = select(CodeReview).where(CodeReview.id == code_review_id)
    result = await db.execute(stmt)
    review = result.scalar_one_or_none()
    
    if not review:
        raise NotFoundError("Code review not found")
    
    await _check_pull_request_access(
        str(review.pull_request_id), current_user, db
    )
    
    # Load findings
    stmt = select(Finding).where(Finding.review_id == review.id)
    result = await db.execute(stmt)
    findings = result.scalars().all()
    
    # Group by source
    static_findings = []
    ai_findings = []
    
    for f in findings:
        finding_dict = {
            "id": str(f.id),
            "file_path": f.file_path,
            "line_number": f.line_number,
            "line_end": f.line_end,
            "severity": f.severity,
            "category": f.category,
            "title": f.title,
            "description": f.description,
            "suggested_fix": f.suggested_fix,
            "code_snippet": f.code_snippet,
            "source": f.source,
            "confidence": float(f.confidence),
        }
        
        if f.source == "ai_analysis":
            ai_findings.append(finding_dict)
        else:
            static_findings.append(finding_dict)
    
    # Load the full AI payload if present
    ai_payload = None
    if review.review_payload:
        try:
            ai_payload = json.loads(review.review_payload)
        except json.JSONDecodeError:
            ai_payload = None
    
    return {
        "id": str(review.id),
        "pull_request_id": str(review.pull_request_id),
        "review_type": review.review_type,
        "model_provider": review.model_provider,
        "model_name": review.model_name,
        "overall_status": review.overall_status,
        "summary": review.summary,
        "token_usage": review.token_usage,
        "estimated_cost": float(review.estimated_cost),
        "ai_payload": ai_payload,
        "static_findings": static_findings,
        "ai_findings": ai_findings,
        "total_findings": len(findings),
        "created_at": review.created_at.isoformat(),
    }


@router.post("/findings/{finding_id}/feedback")
async def submit_finding_feedback(
    finding_id: str,
    current_user: CurrentUser,
    db: DbSession,
    feedback_type: str = Query(
        ...,
        description="valid, false_positive, or needs_improvement",
    ),
    comments: Optional[str] = Query(default=None, max_length=2000),
) -> dict:
    """Submit user feedback on a finding (used to tune review quality)."""
    if feedback_type not in ("valid", "false_positive", "needs_improvement"):
        from app.core.exceptions import ValidationError
        raise ValidationError(
            "feedback_type must be one of: valid, false_positive, needs_improvement"
        )
    
    # Load the finding and verify access
    stmt = select(Finding).where(Finding.id == finding_id)
    result = await db.execute(stmt)
    finding = result.scalar_one_or_none()
    
    if not finding:
        raise NotFoundError("Finding not found")
    
    stmt = select(CodeReview).where(CodeReview.id == finding.review_id)
    result = await db.execute(stmt)
    code_review = result.scalar_one_or_none()
    
    if not code_review:
        raise NotFoundError("Code review not found")
    
    await _check_pull_request_access(
        str(code_review.pull_request_id), current_user, db
    )
    
    from app.models.feedback import Feedback
    
    # One feedback per user per finding: replace previous
    stmt = select(Feedback).where(
        Feedback.finding_id == finding_id,
        Feedback.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    existing = result.scalar_one_or_none()
    
    if existing:
        existing.feedback_type = feedback_type
        existing.comments = comments
        feedback = existing
    else:
        feedback = Feedback(
            finding_id=finding_id,
            user_id=current_user.id,
            feedback_type=feedback_type,
            comments=comments,
        )
        db.add(feedback)
    
    await db.commit()
    
    return {
        "message": "Feedback recorded",
        "finding_id": finding_id,
        "feedback_type": feedback_type,
    }


@router.get("/feedback/stats")
async def get_feedback_stats(
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """Aggregate feedback stats (precision proxy) for the user's organizations."""
    from sqlalchemy import func
    from app.models.feedback import Feedback
    
    # Feedback counts by type, for findings in repos the user can access
    stmt = (
        select(Feedback.feedback_type, func.count(Feedback.id))
        .group_by(Feedback.feedback_type)
    )
    result = await db.execute(stmt)
    by_type = {t: c for t, c in result.all()}
    
    total = sum(by_type.values())
    valid = by_type.get("valid", 0)
    false_positives = by_type.get("false_positive", 0)
    
    rated = valid + false_positives
    accuracy = valid / rated if rated else None
    
    return {
        "total_feedback": total,
        "by_type": by_type,
        "user_rated_accuracy": round(accuracy, 3) if accuracy is not None else None,
    }


@router.get("/{pull_request_id}/findings")
async def get_pull_request_findings(
    pull_request_id: str,
    current_user: CurrentUser,
    db: DbSession,
    source: Optional[str] = Query(
        default=None,
        description="Filter by source: static_analysis or ai_analysis",
    ),
    severity: Optional[str] = Query(default=None),
) -> dict:
    """Get all findings across reviews for a pull request, with optional filters."""
    await _check_pull_request_access(pull_request_id, current_user, db)
    
    # Base query joining through code reviews
    stmt = (
        select(Finding)
        .join(CodeReview)
        .where(CodeReview.pull_request_id == pull_request_id)
    )
    
    if source:
        stmt = stmt.where(Finding.source == source)
    if severity:
        stmt = stmt.where(Finding.severity == severity)
    
    result = await db.execute(stmt)
    findings = result.scalars().all()
    
    # Sort by severity
    severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}
    sorted_findings = sorted(
        findings, key=lambda f: severity_order.get(f.severity, 5)
    )
    
    return {
        "pull_request_id": pull_request_id,
        "findings": [
            {
                "id": str(f.id),
                "code_review_id": str(f.review_id),
                "file_path": f.file_path,
                "line_number": f.line_number,
                "line_end": f.line_end,
                "severity": f.severity,
                "category": f.category,
                "title": f.title,
                "description": f.description,
                "suggested_fix": f.suggested_fix,
                "code_snippet": f.code_snippet,
                "source": f.source,
                "confidence": float(f.confidence),
            }
            for f in sorted_findings
        ],
        "total": len(findings),
        "static_count": sum(1 for f in findings if f.source == "static_analysis"),
        "ai_count": sum(1 for f in findings if f.source == "ai_analysis"),
    }

"""API endpoints for analytics dashboards."""

from typing import Optional

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.core.dependencies import CurrentUser, DbSession
from app.core.exceptions import AuthorizationError, NotFoundError
from app.models.code_review import CodeReview
from app.models.finding import Finding
from app.models.membership import Membership
from app.models.organization import Organization
from app.models.pull_request import PullRequest
from app.models.repository import Repository


router = APIRouter()


async def _check_org_access(
    organization_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> Organization:
    stmt = select(Organization).where(Organization.id == organization_id)
    result = await db.execute(stmt)
    organization = result.scalar_one_or_none()
    
    if not organization:
        raise NotFoundError("Organization not found")
    
    stmt = select(Membership).where(
        Membership.organization_id == organization_id,
        Membership.user_id == current_user.id,
    )
    result = await db.execute(stmt)
    if not result.scalar_one_or_none():
        raise AuthorizationError("User is not a member of this organization")
    
    return organization


@router.get("/organizations/{organization_id}/usage")
async def get_org_usage(
    organization_id: str,
    current_user: CurrentUser,
    db: DbSession,
    days: int = Query(default=30, ge=1, le=365),
) -> dict:
    """LLM token usage and cost summary for an organization."""
    await _check_org_access(organization_id, current_user, db)

    from app.services.usage_service import UsageService

    usage_svc = UsageService(db)
    return await usage_svc.get_org_usage_summary(organization_id, days=days)


@router.get("/organizations/{organization_id}/overview")
async def get_organization_overview(
    organization_id: str,
    current_user: CurrentUser,
    db: DbSession,
) -> dict:
    """High-level review statistics for an organization."""
    await _check_org_access(organization_id, current_user, db)
    
    # Repositories in the org
    stmt = select(Repository.id).where(
        Repository.organization_id == organization_id,
        Repository.is_active == True,
    )
    result = await db.execute(stmt)
    repo_ids = [str(r) for r in result.scalars().all()]
    
    # Pull requests across those repositories
    stmt = (
        select(func.count(PullRequest.id))
        .where(PullRequest.repository_id.in_(repo_ids))
    )
    total_prs = (await db.execute(stmt)).scalar() or 0
    
    # Code reviews
    stmt = (
        select(func.count(CodeReview.id))
        .join(PullRequest)
        .where(PullRequest.repository_id.in_(repo_ids))
    )
    total_reviews = (await db.execute(stmt)).scalar() or 0
    
    # Findings
    stmt = (
        select(Finding.source, Finding.severity, func.count(Finding.id))
        .join(CodeReview)
        .join(PullRequest)
        .where(PullRequest.repository_id.in_(repo_ids))
        .group_by(Finding.source, Finding.severity)
    )
    result = await db.execute(stmt)
    
    findings_by_source = {
        "static_analysis": {},
        "ai_analysis": {},
    }
    total_findings = 0
    
    for source, severity, count in result.all():
        findings_by_source.setdefault(source, {})[severity] = count
        total_findings += count
    
    # Token usage and cost
    stmt = (
        select(
            func.coalesce(func.sum(CodeReview.token_usage), 0),
            func.coalesce(func.sum(CodeReview.estimated_cost), 0),
        )
        .join(PullRequest)
        .where(PullRequest.repository_id.in_(repo_ids))
    )
    total_tokens, total_cost = (await db.execute(stmt)).one()
    
    # Reviews by overall status
    stmt = (
        select(CodeReview.overall_status, func.count(CodeReview.id))
        .join(PullRequest)
        .where(PullRequest.repository_id.in_(repo_ids))
        .group_by(CodeReview.overall_status)
    )
    result = await db.execute(stmt)
    status_distribution = {status: count for status, count in result.all()}
    
    return {
        "organization_id": organization_id,
        "repositories": len(repo_ids),
        "total_pull_requests": total_prs,
        "total_reviews": total_reviews,
        "total_findings": total_findings,
        "findings_by_source": findings_by_source,
        "status_distribution": status_distribution,
        "total_tokens_used": total_tokens,
        "total_estimated_cost": float(total_cost),
    }


@router.get("/organizations/{organization_id}/trending")
async def get_trending_issues(
    organization_id: str,
    current_user: CurrentUser,
    db: DbSession,
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=10, ge=1, le=50),
) -> dict:
    """Most common finding categories and files for an organization."""
    from datetime import datetime, timedelta
    
    await _check_org_access(organization_id, current_user, db)
    
    cutoff = datetime.utcnow() - timedelta(days=days)
    
    stmt = select(Repository.id).where(
        Repository.organization_id == organization_id,
    )
    repo_ids = [str(r) for r in (await db.execute(stmt)).scalars().all()]
    
    # Top categories
    stmt = (
        select(Finding.category, func.count(Finding.id).label("count"))
        .join(CodeReview)
        .join(PullRequest)
        .where(
            PullRequest.repository_id.in_(repo_ids),
            CodeReview.created_at >= cutoff,
        )
        .group_by(Finding.category)
        .order_by(func.count(Finding.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    top_categories = [
        {"category": category, "count": count}
        for category, count in result.all()
    ]
    
    # Top files with findings
    stmt = (
        select(Finding.file_path, func.count(Finding.id).label("count"))
        .join(CodeReview)
        .join(PullRequest)
        .where(
            PullRequest.repository_id.in_(repo_ids),
            CodeReview.created_at >= cutoff,
        )
        .group_by(Finding.file_path)
        .order_by(func.count(Finding.id).desc())
        .limit(limit)
    )
    result = await db.execute(stmt)
    top_files = [
        {"file_path": file_path, "count": count}
        for file_path, count in result.all()
    ]
    
    return {
        "organization_id": organization_id,
        "days": days,
        "top_categories": top_categories,
        "top_files": top_files,
    }

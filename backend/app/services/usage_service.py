"""
Usage tracking service for CodeSentinel AI.

Records LLM token usage and estimated cost per code review.
Used for per-organization billing dashboards and quota enforcement.
"""

import logging
from decimal import Decimal
from typing import Dict, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.code_review import CodeReview
from app.models.pull_request import PullRequest
from app.models.repository import Repository
from app.models.usage_record import UsageRecord


logger = logging.getLogger(__name__)


class UsageService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def record(
        self,
        code_review_id: str,
        organization_id: str,
        model_provider: str,
        input_tokens: int,
        output_tokens: int,
        estimated_cost: float,
    ) -> UsageRecord:
        """Persist a usage record for one code review."""
        record = UsageRecord(
            organization_id=organization_id,
            review_id=code_review_id,
            model_provider=model_provider,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            estimated_cost=Decimal(str(estimated_cost)),
        )
        self.db.add(record)
        await self.db.commit()
        await self.db.refresh(record)
        logger.debug(
            "Usage recorded: %s tokens (cost $%.6f) for review %s",
            input_tokens + output_tokens,
            estimated_cost,
            code_review_id,
        )
        return record

    async def record_from_code_review(self, code_review: CodeReview, organization_id: str) -> None:
        """Convenience wrapper — record usage directly from a CodeReview row."""
        try:
            await self.record(
                code_review_id=str(code_review.id),
                organization_id=organization_id,
                model_provider=code_review.model_provider,
                input_tokens=code_review.token_usage // 2,   # rough split (no breakdown stored)
                output_tokens=code_review.token_usage // 2,
                estimated_cost=float(code_review.estimated_cost),
            )
        except Exception as e:
            # Never block a review over a usage recording failure
            logger.warning("Failed to record usage for review %s: %s", code_review.id, e)

    async def get_org_usage_summary(
        self,
        organization_id: str,
        days: Optional[int] = 30,
    ) -> Dict:
        """Aggregate usage stats for an organization."""
        from datetime import datetime, timedelta

        cutoff = datetime.utcnow() - timedelta(days=days or 30)

        stmt = (
            select(
                func.count(UsageRecord.id).label("record_count"),
                func.coalesce(func.sum(UsageRecord.input_tokens), 0).label("total_input"),
                func.coalesce(func.sum(UsageRecord.output_tokens), 0).label("total_output"),
                func.coalesce(func.sum(UsageRecord.estimated_cost), 0).label("total_cost"),
            )
            .where(
                UsageRecord.organization_id == organization_id,
                UsageRecord.created_at >= cutoff,
            )
        )

        result = await self.db.execute(stmt)
        row = result.one()

        return {
            "organization_id": organization_id,
            "period_days": days,
            "review_count": row.record_count,
            "total_input_tokens": int(row.total_input),
            "total_output_tokens": int(row.total_output),
            "total_tokens": int(row.total_input) + int(row.total_output),
            "total_estimated_cost": float(row.total_cost),
        }

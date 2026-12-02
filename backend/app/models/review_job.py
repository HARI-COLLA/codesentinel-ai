from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ReviewJob(Base):
    """Review job for tracking background processing."""
    
    pull_request_id: Mapped[str] = mapped_column(
        ForeignKey("pullrequest.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
    )  # pending, queued, processing, completed, failed, cancelled
    attempts: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    error_message: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    started_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
    )
    completed_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
    )
    
    # Relationships
    pull_request: Mapped["PullRequest"] = relationship(
        back_populates="review_jobs",
    )
    code_review: Mapped[Optional["CodeReview"]] = relationship(
        back_populates="review_job",
        uselist=False,
    )
    
    def __repr__(self) -> str:
        return f"<ReviewJob(status={self.status}, attempts={self.attempts})>"
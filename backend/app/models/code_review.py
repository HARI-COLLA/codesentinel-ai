from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class CodeReview(Base):
    """Code review results from AI analysis."""
    
    pull_request_id: Mapped[str] = mapped_column(
        ForeignKey("pullrequest.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    review_job_id: Mapped[str] = mapped_column(
        ForeignKey("reviewjob.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    model_provider: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    model_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    review_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="comprehensive",
    )  # comprehensive, security, architecture, performance
    review_payload: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )  # Full AI review JSON payload (issues, metrics, feedback, meta)
    summary: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    overall_status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="pending",
    )  # pending, approved, needs_changes, rejected
    token_usage: Mapped[int] = mapped_column(
        Integer,
        default=0,
        nullable=False,
    )
    estimated_cost: Mapped[Decimal] = mapped_column(
        Numeric(10, 6),
        default=0.0,
        nullable=False,
    )
    
    # Relationships
    pull_request: Mapped["PullRequest"] = relationship(
        back_populates="code_reviews",
    )
    review_job: Mapped["ReviewJob"] = relationship(
        back_populates="code_review",
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="code_review",
        cascade="all, delete-orphan",
    )
    
    def __repr__(self) -> str:
        return f"<CodeReview(model={self.model_name}, status={self.overall_status})>"
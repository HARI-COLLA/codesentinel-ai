from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from app.db.base import Base


class PullRequest(Base):
    """GitHub Pull Request model."""
    
    repository_id: Mapped[str] = mapped_column(
        ForeignKey("repository.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    pr_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    base_branch: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    head_branch: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    head_sha: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    author: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="open",
    )  # open, closed, merged
    
    # Relationships
    repository: Mapped["Repository"] = relationship(
        back_populates="pull_requests",
    )
    review_jobs: Mapped[list["ReviewJob"]] = relationship(
        back_populates="pull_request",
        cascade="all, delete-orphan",
    )
    code_reviews: Mapped[list["CodeReview"]] = relationship(
        back_populates="pull_request",
        cascade="all, delete-orphan",
    )
    
    __table_args__ = (
        UniqueConstraint("repository_id", "pr_number", name="uq_pr_repo_number"),
    )
    
    def __repr__(self) -> str:
        return f"<PullRequest(#{self.pr_number} - {self.title})>"
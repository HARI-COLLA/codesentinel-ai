from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class ReviewComment(Base):
    """GitHub review comments published from findings."""
    
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("finding.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    github_comment_id: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
    )
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="published",
    )  # published, failed, deleted
    published_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
    )
    
    # Relationships
    finding: Mapped["Finding"] = relationship(
        back_populates="review_comments",
    )
    
    def __repr__(self) -> str:
        return f"<ReviewComment(github_id={self.github_comment_id}, status={self.status})>"
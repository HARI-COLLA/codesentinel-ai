from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Feedback(Base):
    """User feedback on findings."""
    
    finding_id: Mapped[str] = mapped_column(
        ForeignKey("finding.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    feedback_type: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )  # valid, false_positive, needs_improvement
    comments: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    
    # Relationships
    finding: Mapped["Finding"] = relationship(
        back_populates="feedback",
    )
    user: Mapped["User"] = relationship()
    
    def __repr__(self) -> str:
        return f"<Feedback(type={self.feedback_type}, user={self.user_id})>"
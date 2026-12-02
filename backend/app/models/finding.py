from decimal import Decimal
from sqlalchemy import ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Finding(Base):
    """Individual code finding from static analysis or AI."""
    
    review_id: Mapped[str] = mapped_column(
        ForeignKey("codereview.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    file_path: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    line_number: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )
    severity: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )  # critical, high, medium, low, informational
    category: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )  # security, bug, performance, maintainability, style, reliability
    title: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )
    description: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )
    suggested_fix: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    line_end: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )
    code_snippet: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    references_json: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )  # JSON array of reference links
    source: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
    )  # static_analysis, ai_analysis
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(5, 4),
        default=1.0,
        nullable=False,
    )
    fingerprint: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    
    # Relationships
    code_review: Mapped["CodeReview"] = relationship(
        back_populates="findings",
    )
    review_comments: Mapped[list["ReviewComment"]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
    )
    feedback: Mapped[list["Feedback"]] = relationship(
        back_populates="finding",
        cascade="all, delete-orphan",
    )
    
    def __repr__(self) -> str:
        return f"<Finding(severity={self.severity}, category={self.category}, file={self.file_path}:{self.line_number})>"
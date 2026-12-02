from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class WebhookEvent(Base):
    """GitHub webhook event — stores the full payload for auditability and replay."""

    github_delivery_id: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False,
        index=True,
    )
    event_type: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        index=True,
    )
    action: Mapped[Optional[str]] = mapped_column(
        String(100),
        nullable=True,
        index=True,
    )
    # Three-field metadata for fast queries (action, repo_id, sender)
    payload_metadata: Mapped[dict] = mapped_column(
        JSON,
        nullable=False,
    )
    # Full raw payload for auditability and replay
    raw_payload: Mapped[Optional[dict]] = mapped_column(
        JSON,
        nullable=True,
    )
    # Processing state
    status: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="received",
        index=True,
    )  # received, processed, failed, ignored
    error_message: Mapped[Optional[str]] = mapped_column(
        Text,
        nullable=True,
    )
    processed_at: Mapped[Optional[datetime]] = mapped_column(
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"<WebhookEvent(type={self.event_type}, action={self.action}, "
            f"delivery={self.github_delivery_id}, status={self.status})>"
        )

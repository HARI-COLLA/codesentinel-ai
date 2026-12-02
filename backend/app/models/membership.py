from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.schema import UniqueConstraint

from app.db.base import Base


class Membership(Base):
    """Membership model for user-organization relationships."""
    
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organization.id", ondelete="CASCADE"),
        primary_key=True,
    )
    user_id: Mapped[str] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"),
        primary_key=True,
    )
    role: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="member",
    )  # owner, admin, member, viewer
    
    # Relationships
    organization: Mapped["Organization"] = relationship(
        back_populates="members",
    )
    user: Mapped["User"] = relationship(
        back_populates="memberships",
    )
    
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", name="uq_membership_org_user"),
    )
    
    def __repr__(self) -> str:
        return f"<Membership(org={self.organization_id}, user={self.user_id}, role={self.role})>"
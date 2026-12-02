from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, MetaData, Uuid
from sqlalchemy.ext.declarative import declared_attr
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.sql import func
from sqlalchemy.types import TypeDecorator


class UuidCoerce(TypeDecorator):
    """UUID column that accepts plain strings in queries (coerces on bind).

    The generic SQLAlchemy ``Uuid`` type raises ``'str' object has no
    attribute 'hex'`` when compared against a raw string, which happens in
    several services that receive IDs as path parameters. This wrapper
    converts str → UUID transparently.
    """

    impl = Uuid(as_uuid=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if isinstance(value, str):
            try:
                return UUID(value)
            except ValueError:
                return value  # Let the DB reject invalid UUIDs
        return value


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy models.

    Uses SQLAlchemy 2.0 generic ``Uuid`` (not the PG-specific dialect type) so
    the same models work against both PostgreSQL (production) and SQLite
    (test isolation without Docker).
    """

    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )

    @declared_attr
    def __tablename__(cls) -> str:  # noqa: N805
        return cls.__name__.lower()

    id: Mapped[str] = mapped_column(
        UuidCoerce(),
        primary_key=True,
        default=uuid4,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def to_dict(self) -> dict[str, Any]:
        return {c.name: getattr(self, c.name) for c in self.__table__.columns}

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__}(id={self.id})>"

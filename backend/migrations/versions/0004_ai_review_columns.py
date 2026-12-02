"""Add AI review columns to code_review and finding tables.

Revision ID: 0004_ai_review_columns
Revises: 0003_static_analysis  (update if your chain differs)
Create Date: 2026-12-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_ai_review_columns"
# First versioned migration in the chain (schema is created via
# Base.metadata.create_all for fresh installs; this migration upgrades
# pre-existing deployments that predate the Week 4 AI columns).
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- codereview table ---
    op.add_column(
        "codereview",
        sa.Column("review_type", sa.String(50), nullable=False, server_default="comprehensive"),
    )
    op.add_column(
        "codereview",
        sa.Column("review_payload", sa.Text(), nullable=True),
    )
    
    # --- finding table ---
    op.add_column(
        "finding",
        sa.Column("line_end", sa.Integer(), nullable=True),
    )
    op.add_column(
        "finding",
        sa.Column("code_snippet", sa.Text(), nullable=True),
    )
    op.add_column(
        "finding",
        sa.Column("references_json", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("finding", "references_json")
    op.drop_column("finding", "code_snippet")
    op.drop_column("finding", "line_end")
    op.drop_column("codereview", "review_payload")
    op.drop_column("codereview", "review_type")

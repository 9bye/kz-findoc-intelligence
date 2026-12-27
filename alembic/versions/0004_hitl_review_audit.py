"""Add human-in-the-loop review audit columns to documents.

Revision ID: 0004_hitl_review_audit
Revises: 0003_doc_types_evidence
Create Date: 2026-12-27
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_hitl_review_audit"
down_revision: str | None = "0003_doc_types_evidence"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.add_column(
            sa.Column("human_review_decision", sa.String(length=32), nullable=True)
        )
        batch_op.add_column(sa.Column("reviewed_by", sa.String(length=128), nullable=True))
        batch_op.add_column(
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True)
        )
        batch_op.add_column(sa.Column("review_notes", sa.Text(), nullable=True))
        batch_op.add_column(sa.Column("human_overrides_json", sa.JSON(), nullable=True))
        batch_op.create_index(
            "ix_documents_human_review_decision",
            ["human_review_decision"],
            unique=False,
        )


def downgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_index("ix_documents_human_review_decision")
        batch_op.drop_column("human_overrides_json")
        batch_op.drop_column("review_notes")
        batch_op.drop_column("reviewed_at")
        batch_op.drop_column("reviewed_by")
        batch_op.drop_column("human_review_decision")

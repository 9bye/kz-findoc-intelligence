"""Add document_type, review_status, OCR metadata, and versioned extraction_runs.

Revision ID: 0003_doc_types_evidence
Revises: 0002_reliability_alignment
Create Date: 2026-12-24
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_doc_types_evidence"
down_revision: str | None = "0002_reliability_alignment"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("documents") as batch_op:
        batch_op.add_column(sa.Column("document_type", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("review_status", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column("unit_price", sa.Numeric(precision=18, scale=2), nullable=True)
        )
        batch_op.add_column(sa.Column("effective_date", sa.Date(), nullable=True))
        batch_op.add_column(sa.Column("expiration_date", sa.Date(), nullable=True))
        batch_op.add_column(
            sa.Column("ocr_applied", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(sa.Column("ocr_pages_json", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("windowed_pages_json", sa.JSON(), nullable=True))
        batch_op.create_index("ix_documents_document_type", ["document_type"], unique=False)
        batch_op.create_index("ix_documents_review_status", ["review_status"], unique=False)

    with op.batch_alter_table("extraction_runs") as batch_op:
        batch_op.add_column(
            sa.Column("run_version", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.add_column(sa.Column("pipeline_version", sa.String(length=32), nullable=True))
        batch_op.add_column(
            sa.Column("is_current", sa.Boolean(), nullable=False, server_default=sa.true())
        )
        batch_op.add_column(sa.Column("extracted_json", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("evidence_json", sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column("ocr_engine", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("ocr_dpi", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("ocr_latency_ms", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("ocr_avg_confidence", sa.Float(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("extraction_runs") as batch_op:
        batch_op.drop_column("ocr_avg_confidence")
        batch_op.drop_column("ocr_latency_ms")
        batch_op.drop_column("ocr_dpi")
        batch_op.drop_column("ocr_engine")
        batch_op.drop_column("evidence_json")
        batch_op.drop_column("extracted_json")
        batch_op.drop_column("is_current")
        batch_op.drop_column("pipeline_version")
        batch_op.drop_column("run_version")

    with op.batch_alter_table("documents") as batch_op:
        batch_op.drop_index("ix_documents_review_status")
        batch_op.drop_index("ix_documents_document_type")
        batch_op.drop_column("windowed_pages_json")
        batch_op.drop_column("ocr_pages_json")
        batch_op.drop_column("ocr_applied")
        batch_op.drop_column("expiration_date")
        batch_op.drop_column("effective_date")
        batch_op.drop_column("unit_price")
        batch_op.drop_column("review_status")
        batch_op.drop_column("document_type")

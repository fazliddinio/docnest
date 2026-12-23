"""Add trace_id and feedback metadata to rag_logs."""

import sqlalchemy as sa
from alembic import op

revision = "b2c3d4e5f6a7"
down_revision = "a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("rag_logs", sa.Column("trace_id", sa.String(length=32), nullable=True))
    op.add_column(
        "rag_logs",
        sa.Column("feedback_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("rag_logs", sa.Column("feedback_comment", sa.Text(), nullable=True))
    op.create_index("ix_rag_logs_trace_id", "rag_logs", ["trace_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_rag_logs_trace_id", table_name="rag_logs")
    op.drop_column("rag_logs", "feedback_comment")
    op.drop_column("rag_logs", "feedback_at")
    op.drop_column("rag_logs", "trace_id")

"""Add security audit action enum values."""

from alembic import op

revision = "a1b2c3d4e5f6"
down_revision = "620cd10bd97b"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'security.output_blocked'")
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'security.injection_detected'")
    op.execute("ALTER TYPE audit_action ADD VALUE IF NOT EXISTS 'security.tool_call_blocked'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values safely.
    pass

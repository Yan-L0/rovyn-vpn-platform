"""Persist the schedule for device removal retries."""

import sqlalchemy as sa
from alembic import op

revision = "0010_device_retry"
down_revision = "0009_device_usage_archive"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "vpn_devices",
        sa.Column("revoke_failures", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column("vpn_devices", sa.Column("revoke_retry_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("vpn_devices", "revoke_retry_at")
    op.drop_column("vpn_devices", "revoke_failures")

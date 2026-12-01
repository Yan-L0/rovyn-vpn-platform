"""Retain usage after removing an individual device credential."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0009_device_usage_archive"
down_revision = "0008_rovyn_brand"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vpn_devices", sa.Column("final_usage_bytes", sa.BigInteger()))
    op.add_column("vpn_devices", sa.Column("daily_usage_archive", JSONB()))


def downgrade() -> None:
    op.drop_column("vpn_devices", "daily_usage_archive")
    op.drop_column("vpn_devices", "final_usage_bytes")

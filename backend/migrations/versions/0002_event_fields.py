"""Add normalized event attributes while preserving Phase 2 rows."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import INET, JSONB

revision = "0002_event_fields"
down_revision = "0001_foundation"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("events", sa.Column("host", sa.String(253)))
    op.add_column("events", sa.Column("severity", sa.String(16)))
    op.add_column("events", sa.Column("username", sa.String(128)))
    op.add_column("events", sa.Column("source_ip", INET()))
    op.add_column("events", sa.Column("raw_metadata", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_check_constraint("ck_events_severity", "events", "severity IN ('info','low','medium','high','critical')")
    op.create_index("ix_events_host", "events", ["host"])


def downgrade():
    op.drop_index("ix_events_host", table_name="events")
    op.drop_constraint("ck_events_severity", "events", type_="check")
    for name in ("raw_metadata", "source_ip", "username", "severity", "host"):
        op.drop_column("events", name)

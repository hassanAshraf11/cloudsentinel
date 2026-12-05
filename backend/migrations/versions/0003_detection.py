"""Add rule settings, alert investigation context and correlation indexes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import INET, JSONB

revision = "0003_detection"
down_revision = "0002_event_fields"
branch_labels = None
depends_on = None


def upgrade():
    for col in (
        sa.Column("name", sa.String(160)), sa.Column("severity", sa.String(16)),
        sa.Column("config", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")),
    ):
        op.add_column("detection_rules", col)
    for col in (
        sa.Column("title", sa.String(160)), sa.Column("source", sa.String(128)),
        sa.Column("host", sa.String(253)), sa.Column("username", sa.String(128)),
        sa.Column("source_ip", INET()), sa.Column("first_match_at", sa.DateTime(timezone=True)),
        sa.Column("last_match_at", sa.DateTime(timezone=True)),
        sa.Column("correlation_keys", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
    ):
        op.add_column("alerts", col)
    op.create_index("ix_alerts_incident", "alerts", ["source", "host", "rule_id", "last_match_at"])
    op.create_index("ix_events_correlation", "events", ["source", "host", "event_type", "occurred_at"])


def downgrade():
    op.drop_index("ix_events_correlation", table_name="events")
    op.drop_index("ix_alerts_incident", table_name="alerts")
    for name in ("resolved_at", "correlation_keys", "last_match_at", "first_match_at",
                 "source_ip", "username", "host", "source", "title"):
        op.drop_column("alerts", name)
    for name in ("config", "severity", "name"):
        op.drop_column("detection_rules", name)

"""Create the CloudSentinel foundation schema."""
from alembic import op
import sqlalchemy as sa

revision = "0001_foundation"
down_revision = None
branch_labels = None
depends_on = None


def identity():
    return sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True)


def timestamp(name="created_at"):
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade():
    op.create_table(
        "users", identity(),
        sa.Column("username", sa.String(128), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        timestamp(),
    )
    op.create_table(
        "events", identity(),
        sa.Column("source", sa.String(128), nullable=False),
        sa.Column("source_event_id", sa.String(128), nullable=False),
        sa.Column("event_type", sa.String(96), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        timestamp("received_at"),
        sa.UniqueConstraint("source", "source_event_id", name="uq_events_source_identity"),
    )
    op.create_index("ix_events_type_occurred", "events", ["event_type", "occurred_at"])
    op.create_index("ix_events_occurred_at", "events", ["occurred_at"])
    op.create_table(
        "detection_rules", identity(),
        sa.Column("code", sa.String(96), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.true(), nullable=False),
        timestamp(),
    )
    op.create_table(
        "alerts", identity(),
        sa.Column("rule_id", sa.BigInteger(), sa.ForeignKey("detection_rules.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assignee_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL")),
        sa.Column("severity", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), server_default="open", nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        timestamp(),
        sa.CheckConstraint("severity IN ('low','medium','high','critical')", name="ck_alerts_severity"),
        sa.CheckConstraint("status IN ('open','acknowledged','resolved')", name="ck_alerts_status"),
    )
    for name, fields in (
        ("ix_alerts_status_created", ["status", "created_at"]),
        ("ix_alerts_rule_id", ["rule_id"]),
        ("ix_alerts_assignee_id", ["assignee_id"]),
    ):
        op.create_index(name, "alerts", fields)
    op.create_table(
        "alert_events",
        sa.Column("alert_id", sa.BigInteger(), sa.ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("event_id", sa.BigInteger(), sa.ForeignKey("events.id", ondelete="RESTRICT"), primary_key=True),
    )
    op.create_index("ix_alert_events_event_id", "alert_events", ["event_id"])


def downgrade():
    for table in ("alert_events", "alerts", "detection_rules", "events", "users"):
        op.drop_table(table)

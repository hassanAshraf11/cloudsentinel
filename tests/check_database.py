"""Run through verify-foundation.sh inside the backend container."""
import json
import os
import sys
from urllib.request import Request, urlopen
from uuid import UUID

from sqlalchemy import delete, inspect, select, text
from sqlalchemy.orm import configure_mappers

from app.database import SessionLocal
from app.models import Alert, DetectionRule, Event, alert_events


mode, marker = sys.argv[1:]
source = 'foundation-' + str(UUID(marker))
configure_mappers()
with SessionLocal.begin() as session:
    if mode == "insert":
        inspector = inspect(session.connection())
        tables = sorted(inspector.get_table_names())
        assert tables == ["alembic_version", "alert_events", "alerts", "audit_log", "detection_rules", "events", "user_sessions", "users"]
        assert session.scalar(text("SHOW timezone")) == "UTC"
        assert session.scalar(text("SELECT current_user")) == "cloudsentinel_app"
        assert not session.scalar(text("SELECT rolsuper FROM pg_roles WHERE rolname = current_user"))
        print("Tables:", ", ".join(tables))
        print("Database timezone: UTC. Application role: cloudsentinel_app, non-superuser.")
        payload = {
            "source": source, "source_event_id": marker,
            "event_type": "service_stopped", "message": "Synthetic persistence test",
            "occurred_at": "2026-01-01T05:30:00+05:30", "host": "DEMO.example",
            "severity": "info", "raw_metadata": {"fixture": marker, "service_name": "audit-collector"},
        }
        request = Request(
            "http://127.0.0.1:8000/api/v1/events", data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", "X-API-Key": os.environ["INGEST_API_KEY"]},
        )
        with urlopen(request, timeout=10) as response:
            assert response.status == 201
            receipt = json.load(response)
        alert_id = session.scalar(select(Alert.id).where(Alert.source == source))
        assert alert_id is not None
        print(f"Created alert id={alert_id}")
        print(f"API accepted synthetic event id={receipt['id']}, marker={marker}")
    elif mode == "verify":
        event = session.scalars(select(Event).filter_by(
            source=source, source_event_id=marker
        )).one()
        assert event.message == "Synthetic persistence test"
        assert (event.host, event.severity, event.raw_metadata) == ("demo.example", "info", {"fixture": marker, "service_name": "audit-collector"})
        assert event.occurred_at.isoformat() == "2026-01-01T00:00:00+00:00"
        assert event.received_at.utcoffset().total_seconds() == 0
        alert = session.scalars(select(Alert).join(Alert.rule).where(Alert.source == source, DetectionRule.code == "CS-005")).one()
        assert session.scalars(select(alert_events.c.event_id).where(alert_events.c.alert_id == alert.id)).all() == [event.id]
        print(f"Recovered alert id={alert.id} with evidence event id={event.id}")
        print(f"Recovered synthetic event id={event.id}, marker={marker}")
    elif mode == "cleanup":
        session.execute(delete(Alert).where(Alert.source == source))
        session.execute(delete(Event).filter_by(source=source, source_event_id=marker))
    else:
        raise ValueError("Unknown verification mode")

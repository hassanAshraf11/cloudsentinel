"""Run inside the backend. All config changes and fixtures are rolled back."""
from uuid import uuid4

from fastapi import Response
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine
from app.detection.registry import DetectionUnavailable, seed, validated
from app.event_schemas import EventInput
from app.events import ingest
from app.models import Alert, DetectionRule, Event, alert_events

source = f"phase4-isolation-{uuid4()}"
base = dict(source=source, host="maintenance.example", severity="info", message="Synthetic service",
            event_type="service_stopped", raw_metadata={"service_name":"audit-collector"})
with engine.connect() as connection, connection.begin() as outer:
    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
        def send(eid, when):
            data = EventInput(**base, source_event_id=eid, occurred_at=when)
            return ingest(data, session, Response())

        def count(model):
            with session.begin():
                return session.scalar(select(func.count()).select_from(model).where(model.source == source))

        with session.begin():
            rule = session.scalars(select(DetectionRule).where(DetectionRule.code == "CS-005")).one()
            rule.config = {"services":["audit-collector"], "maintenance":[
                {"service":"audit-collector", "host":"maintenance.example",
                 "start":"2026-01-01T01:00:00Z", "end":"2026-01-01T02:00:00Z"}]}
            validated(rule)
        send("inside", "2026-01-01T01:00:00Z")
        assert count(Alert) == 0
        send("end", "2026-01-01T02:00:00Z")
        assert count(Alert) == 1
        with session.begin():
            rule.enabled = False
            rule.name = None  # Simulate an existing Phase 2 rule with newly added fields unset.
            seed(session)
            session.refresh(rule)
            assert rule.name == 'Critical service disruption'
            assert not rule.enabled and rule.config["maintenance"]
        send("disabled", "2026-01-01T03:00:00Z")
        assert count(Alert) == 1
        with session.begin():
            rule.enabled = True
            rule.config = {"services": 2}
        try:
            send("retry", "2026-01-01T04:00:00Z")
        except DetectionUnavailable:
            pass
        else:
            raise AssertionError("Invalid settings accepted")
        assert count(Event) == 3
        with session.begin():
            rule.config = {"services":["audit-collector"]}

        def fail_evidence(conn, cursor, statement, parameters, context, executemany):
            if statement.startswith("INSERT INTO alert_events"):
                raise OperationalError("synthetic evidence-write failure", None, None)

        event.listen(connection, "before_cursor_execute", fail_evidence)
        try:
            send("retry", "2026-01-01T04:00:00Z")
        except OperationalError:
            pass
        else:
            raise AssertionError("Evidence fault not exercised")
        finally:
            event.remove(connection, "before_cursor_execute", fail_evidence)
        assert (count(Event), count(Alert)) == (3, 1)
        accepted = send("retry", "2026-01-01T04:00:00Z")
        assert not accepted.duplicate
        assert send("retry", "2026-01-01T04:00:00Z").duplicate
        assert (count(Event), count(Alert)) == (4, 2)
        with session.begin():
            assert session.scalar(select(func.count()).select_from(alert_events).where(
                alert_events.c.event_id == accepted.id)) == 1
    outer.rollback()
print("Maintenance boundaries, disabled rules, seed preservation, configuration failure and evidence-write retry passed.")

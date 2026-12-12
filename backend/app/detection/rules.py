from dataclasses import dataclass
from datetime import UTC

from sqlalchemy import select

from app.detection.correlation import affected_endpoints, context, failed_ids, shift
from app.detection.registry import FAIL, SUCCESS
from app.models import Event


@dataclass
class Match:
    endpoint: object
    keys: list[str]
    evidence: set[int]
    gap: int = 0


def in_window(session, event, kind, seconds, column=None, value=None, before=False):
    """Selected events of a kind in the occurrence-time lookback of an event."""
    upper = Event.occurred_at < event.occurred_at if before else Event.occurred_at <= event.occurred_at
    query = context(event, kind).where(
        Event.occurred_at >= shift(event.occurred_at, -seconds), upper,
    )
    if column is not None and value is not None:
        query = query.where(column == value)
    return query


def repeated(session, event, cfg):
    dimensions = ("username", "source_ip")
    endpoints = [event, *affected_endpoints(session, event, FAIL, cfg.window_seconds, dimensions)]
    for endpoint in endpoints:
        keys, evidence = [], set()
        for key in dimensions:
            ids = failed_ids(session, endpoint, key, cfg.window_seconds)
            if len(ids) >= cfg.threshold:
                keys.append(f"{key}:{getattr(endpoint, key)}")
                evidence.update(ids)
        if keys:
            yield Match(endpoint, keys, evidence, cfg.window_seconds)


def success_after_failures(session, event, cfg):
    endpoints = [event] if event.event_type == SUCCESS else affected_endpoints(
        session, event, SUCCESS, cfg.window_seconds, ("username",)
    )
    for endpoint in endpoints:
        ids = failed_ids(session, endpoint, "username", cfg.window_seconds, strict_end=True)
        if len(ids) >= cfg.threshold:
            yield Match(endpoint, [f"event:{endpoint.id}"], {endpoint.id, *ids})


def privileged_failure(session, event, cfg):
    if event.username in cfg.accounts:
        yield single(event)


def privilege_change(session, event, cfg):
    meta = event.raw_metadata
    if meta.get("authorization") == "unexpected" and (
        event.event_type == "privilege_granted" or meta.get("privileged") is True
    ):
        yield single(event)


def service_disruption(session, event, cfg):
    service = event.raw_metadata.get("service_name")
    if service in cfg.services and not any(
        item.host == event.host and item.service == service and item.start <= event.occurred_at < item.end
        for item in cfg.maintenance
    ):
        yield single(event)


def distributed_failures(session, event, cfg):
    """CS-006: one account, several source addresses, repeated failures."""
    if event.username is None:
        return
    rows = session.execute(in_window(session, event, FAIL, cfg.window_seconds,
                                     Event.username, event.username).with_only_columns(Event.id, Event.source_ip)).all()
    sources = {str(row.source_ip) for row in rows if row.source_ip is not None}
    if event.source_ip is not None:
        sources.add(str(event.source_ip))
    ids = {row.id for row in rows}
    if len(ids) + 1 >= cfg.threshold and len(sources) >= cfg.sources:
        yield Match(event, [f"username:{event.username}"], {event.id, *ids}, cfg.window_seconds)


def new_privileged_source(session, event, cfg):
    """CS-007: a privileged account succeeded from a source absent from its baseline."""
    if event.event_type != SUCCESS or event.username not in cfg.accounts or event.source_ip is None:
        return
    rows = session.scalars(in_window(session, event, SUCCESS, cfg.window_seconds,
                                     Event.username, event.username, before=True).order_by(Event.occurred_at, Event.id)).all()
    if not rows:
        return
    known = {str(row.source_ip) for row in rows if row.source_ip is not None}
    if known and str(event.source_ip) not in known:
        yield Match(event, [f"username:{event.username}", f"new_source:{event.source_ip}"],
                    {event.id, *(row.id for row in rows)}, cfg.window_seconds)


def account_burst(session, event, cfg):
    """CS-008: a burst of account creation in one host/source context."""
    ids = set(session.scalars(in_window(session, event, "user_created", cfg.window_seconds)
                              .with_only_columns(Event.id)).all())
    if len(ids) + 1 >= cfg.threshold:
        yield Match(event, ["account-creation-burst"], {event.id, *ids}, cfg.window_seconds)


def off_hours_privileged(session, event, cfg):
    """CS-009: privileged success outside the configured approved hours."""
    if event.event_type != SUCCESS or event.username not in cfg.accounts:
        return
    hour = event.occurred_at.astimezone(UTC).hour
    if not (cfg.start_hour <= hour < cfg.end_hour):
        yield single(event)


def service_flapping(session, event, cfg):
    """CS-010: repeated stops of a critical service in one context."""
    service = event.raw_metadata.get("service_name")
    if service not in cfg.services:
        return
    query = in_window(session, event, "service_stopped", cfg.window_seconds).where(
        Event.raw_metadata["service_name"].astext == service,
    )
    ids = set(session.scalars(query.with_only_columns(Event.id)).all())
    if len(ids) + 1 >= cfg.threshold:
        yield Match(event, [f"service:{service}"], {event.id, *ids}, cfg.window_seconds)


def source_sweep(session, event, cfg):
    """CS-011: one source failing against several accounts."""
    if event.source_ip is None or event.username is None:
        return
    rows = session.execute(in_window(session, event, FAIL, cfg.window_seconds,
                                     Event.source_ip, event.source_ip).with_only_columns(Event.id, Event.username)).all()
    accounts = {row.username for row in rows if row.username is not None}
    accounts.add(event.username)
    ids = {row.id for row in rows}
    if len(accounts) >= cfg.threshold:
        yield Match(event, [f"source_ip:{event.source_ip}"], {event.id, *ids}, cfg.window_seconds)


def single(event):
    return Match(event, [f"event:{event.id}"], {event.id})


EXECUTORS = {
    "CS-001": repeated, "CS-002": success_after_failures, "CS-003": privileged_failure,
    "CS-004": privilege_change, "CS-005": service_disruption,
    "CS-006": distributed_failures, "CS-007": new_privileged_source,
    "CS-008": account_burst, "CS-009": off_hours_privileged,
    "CS-010": service_flapping, "CS-011": source_sweep,
}

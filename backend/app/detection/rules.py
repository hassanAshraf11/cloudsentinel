from dataclasses import dataclass

from app.detection.correlation import affected_endpoints, failed_ids
from app.detection.registry import FAIL, SUCCESS


@dataclass
class Match:
    endpoint: object
    keys: list[str]
    evidence: set[int]
    gap: int = 0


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


def single(event):
    return Match(event, [f"event:{event.id}"], {event.id})


EXECUTORS = {
    "CS-001": repeated, "CS-002": success_after_failures, "CS-003": privileged_failure,
    "CS-004": privilege_change, "CS-005": service_disruption,
}

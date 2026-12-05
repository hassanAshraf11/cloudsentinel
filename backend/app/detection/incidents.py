from sqlalchemy import String, func, select
from sqlalchemy.dialects.postgresql import array, insert

from app.detection.correlation import shift
from app.models import Alert, alert_events


def record(session, rule, match):
    event = match.endpoint
    # Ingestion holds the transaction-level lock for this source and host.
    candidates = select(Alert).where(
        Alert.rule_id == rule.id, Alert.source == event.source, Alert.host == event.host,
        Alert.correlation_keys.op("?|")(array(match.keys, type_=String)),
        Alert.first_match_at <= shift(event.occurred_at, match.gap),
        Alert.last_match_at >= shift(event.occurred_at, -match.gap),
    ).order_by(Alert.last_match_at.desc(), Alert.id).limit(1)
    alert = session.scalar(candidates)
    if alert is None:
        alert = Alert(
            rule_id=rule.id, title=rule.name, reason=rule.description, severity=rule.severity,
            source=event.source, host=event.host, username=event.username, source_ip=event.source_ip,
            first_match_at=event.occurred_at, last_match_at=event.occurred_at,
            correlation_keys=match.keys, created_at=func.clock_timestamp(),
        )
        session.add(alert)
        session.flush()
    else:
        alert.first_match_at = min(alert.first_match_at, event.occurred_at)
        alert.last_match_at = max(alert.last_match_at, event.occurred_at)
        alert.correlation_keys = sorted(set(alert.correlation_keys).union(match.keys))
    # Chunk large histories to keep each statement below driver parameter limits.
    ids = sorted(match.evidence)
    for i in range(0, len(ids), 500):
        links = [{"alert_id": alert.id, "event_id": eid} for eid in ids[i:i + 500]]
        session.execute(insert(alert_events).values(links).on_conflict_do_nothing())

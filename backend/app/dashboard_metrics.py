from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.alert_api import alert_view
from app.models import Alert, DetectionRule, Event


def overview(session, hours):
    end = datetime.now(UTC)
    start = end - timedelta(hours=hours)
    event_range = Event.occurred_at.between(start, end)
    alert_range = Alert.created_at.between(start, end)
    bins = 24
    seconds = hours * 3600 / bins

    def series(model, column, window):
        bucket = func.floor(func.extract("epoch", column - start) / seconds)
        counts = [0] * bins
        for pos, count in session.execute(select(bucket, func.count()).select_from(model).where(window).group_by(bucket)):
            counts[min(int(pos), bins - 1)] += count
        return counts

    events = series(Event, Event.occurred_at, event_range)
    alerts = series(Alert, Alert.created_at, alert_range)
    severity = dict(session.execute(select(Alert.severity, func.count()).where(alert_range).group_by(Alert.severity)).all())
    states = dict(session.execute(select(Alert.status, func.count()).where(alert_range).group_by(Alert.status)).all())
    rules = session.execute(select(DetectionRule.code, func.count(Alert.id)).join(Alert, Alert.rule_id == DetectionRule.id)
                            .where(alert_range).group_by(DetectionRule.code).order_by(DetectionRule.code).limit(100)).all()
    hosts = session.execute(select(Event.host, func.count()).where(event_range, Event.host.is_not(None))
                            .group_by(Event.host).order_by(func.count().desc(), Event.host).limit(5)).all()
    recent = session.execute(select(Alert, DetectionRule.code).join(Alert.rule).where(alert_range)
                             .order_by(Alert.created_at.desc(), Alert.id.desc()).limit(6))
    return dict(start=start, end=end, hours=hours, events=sum(events), alerts=sum(alerts),
                event_series=events, alert_series=alerts, severity=severity, states=states,
                rules=dict(rules), hosts=dict(hosts), recent=[alert_view(a, code) for a, code in recent],
                active_rules=session.scalar(select(func.count()).select_from(DetectionRule).where(DetectionRule.enabled)),
                backend="Online", database="Connected")

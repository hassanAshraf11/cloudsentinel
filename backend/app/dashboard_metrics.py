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
    usernames = session.execute(select(Event.username, func.count()).where(event_range, Event.username.is_not(None))
                                .group_by(Event.username).order_by(func.count().desc(), Event.username).limit(5)).all()
    source_ips = session.execute(select(Event.source_ip, func.count()).where(event_range, Event.source_ip.is_not(None))
                                 .group_by(Event.source_ip).order_by(func.count().desc(), Event.source_ip).limit(5)).all()
    recent = session.execute(select(Alert, DetectionRule.code).join(Alert.rule).where(alert_range)
                             .order_by(Alert.created_at.desc(), Alert.id.desc()).limit(6))
    return dict(start=start, end=end, hours=hours, events=sum(events), alerts=sum(alerts),
                event_series=events, alert_series=alerts, severity=severity, states=states,
                rules=dict(rules), hosts=dict(hosts), usernames={str(k): v for k, v in usernames},
                sources={str(k): v for k, v in source_ips}, recent=[alert_view(a, code) for a, code in recent],
                active_rules=session.scalar(select(func.count()).select_from(DetectionRule).where(DetectionRule.enabled)),
                backend="Online", database="Connected")


def analytics(session, hours):
    """Extended detection analytics for the analyst workspace."""
    end = datetime.now(UTC)
    start = end - timedelta(hours=hours)
    event_range = Event.occurred_at.between(start, end)
    alert_range = Alert.created_at.between(start, end)
    bins, seconds = 24, hours * 3600 / 24

    def bucketed(model, column, window):
        bucket = func.floor(func.extract("epoch", column - start) / seconds)
        counts = [0] * bins
        for pos, count in session.execute(select(bucket, func.count()).select_from(model).where(window).group_by(bucket)):
            counts[min(int(pos), bins - 1)] += count
        return counts

    def top(column, window, limit=8):
        rows = session.execute(select(column, func.count()).where(window, column.is_not(None))
                               .group_by(column).order_by(func.count().desc(), column).limit(limit)).all()
        return {str(value): count for value, count in rows}

    rule_rows = session.execute(select(DetectionRule.code, func.count(Alert.id))
                                .join(Alert, Alert.rule_id == DetectionRule.id)
                                .where(alert_range).group_by(DetectionRule.code)
                                .order_by(func.count(Alert.id).desc()).limit(6)).all()
    rule_series = {}
    for code, _ in rule_rows:
        rule_series[code] = [0] * bins
    # Per-rule series needs the rule join; use a direct grouped query for accuracy.
    if rule_rows:
        codes = [code for code, _ in rule_rows]
        bucket = func.floor(func.extract("epoch", Alert.created_at - start) / seconds)
        for code, pos, count in session.execute(
            select(DetectionRule.code, bucket, func.count())
            .join(Alert, Alert.rule_id == DetectionRule.id).where(alert_range, DetectionRule.code.in_(codes))
            .group_by(DetectionRule.code, bucket)
        ):
            rule_series[code][min(int(pos), bins - 1)] += count
    return dict(
        start=start, end=end, hours=hours,
        events=session.scalar(select(func.count()).select_from(Event).where(event_range)),
        alerts=session.scalar(select(func.count()).select_from(Alert).where(alert_range)),
        event_series=bucketed(Event, Event.occurred_at, event_range),
        alert_series=bucketed(Alert, Alert.created_at, alert_range),
        types=top(Event.event_type, event_range),
        usernames=top(Event.username, event_range),
        sources=top(Event.source_ip, event_range),
        hosts=top(Event.host, event_range),
        rules={code: count for code, count in rule_rows},
        rule_series=rule_series,
        severity=dict(session.execute(select(Alert.severity, func.count()).where(alert_range).group_by(Alert.severity)).all()),
        states=dict(session.execute(select(Alert.status, func.count()).where(alert_range).group_by(Alert.status)).all()),
        active_rules=session.scalar(select(func.count()).select_from(DetectionRule).where(DetectionRule.enabled)),
    )

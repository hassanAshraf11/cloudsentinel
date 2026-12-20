from sqlalchemy import func, or_, select

from app.models import Alert, DetectionRule, Event, User, alert_events, audit_log
from app.v2.domain import AlertItem, EventItem, RuleItem
from app.v2.schemas import AlertFilter, EventFilter


def event_item(row) -> EventItem:
    return EventItem(
        id=row.id, occurred_at=row.occurred_at, received_at=row.received_at,
        event_type=row.event_type, severity=row.severity, username=row.username,
        source_ip=str(row.source_ip) if row.source_ip else None, host=row.host,
        source=row.source, source_event_id=row.source_event_id, message=row.message,
    )


def alert_item(row, count=0) -> AlertItem:
    alert, code = row
    return AlertItem(
        id=alert.id, rule=code, title=alert.title or code, description=alert.reason,
        severity=alert.severity, status=alert.status, host=alert.host,
        source=alert.source, username=alert.username,
        source_ip=str(alert.source_ip) if alert.source_ip else None,
        created_at=alert.created_at, first_match_at=alert.first_match_at,
        last_match_at=alert.last_match_at, evidence_count=count,
    )


class EventRepository:
    def list(self, session, f: EventFilter):
        stmt = select(Event)
        for key in ("source", "host", "event_type", "severity"):
            value = getattr(f, key)
            if value is not None:
                stmt = stmt.where(getattr(Event, key) == value)
        if f.username is not None:
            stmt = stmt.where(Event.username == f.username)
        if f.source_ip is not None:
            stmt = stmt.where(Event.source_ip == f.source_ip)
        if f.start is not None:
            stmt = stmt.where(Event.occurred_at >= f.start)
        if f.end is not None:
            stmt = stmt.where(Event.occurred_at <= f.end)
        if f.q:
            like = f"%{f.q}%"
            stmt = stmt.where(or_(Event.message.ilike(like), Event.username.ilike(like),
                                  Event.host.ilike(like)))
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = session.scalars(stmt.order_by(Event.occurred_at.desc(), Event.id.desc())
                               .limit(f.limit).offset(f.offset)).all()
        return [event_item(row) for row in rows], total

    def get(self, session, event_id):
        row = session.get(Event, event_id)
        return event_item(row) if row else None


class AlertRepository:
    BASE = select(Alert, DetectionRule.code).join(Alert.rule)

    def list(self, session, f: AlertFilter):
        stmt = self.BASE
        for key in ("status", "severity", "host", "source"):
            value = getattr(f, key)
            if value is not None:
                stmt = stmt.where(getattr(Alert, key) == value)
        if f.rule:
            stmt = stmt.where(DetectionRule.code == f.rule)
        if f.start:
            stmt = stmt.where(Alert.created_at >= f.start)
        if f.end:
            stmt = stmt.where(Alert.created_at <= f.end)
        if f.q:
            like = f"%{f.q}%"
            stmt = stmt.where(or_(Alert.title.ilike(like), Alert.reason.ilike(like),
                                  Alert.username.ilike(like), Alert.host.ilike(like)))
        total = session.scalar(select(func.count()).select_from(stmt.subquery()))
        rows = session.execute(stmt.order_by(Alert.created_at.desc(), Alert.id.desc())
                               .limit(f.limit).offset(f.offset)).all()
        return [alert_item(row) for row in rows], total

    def get(self, session, alert_id):
        row = session.execute(self.BASE.where(Alert.id == alert_id)).one_or_none()
        if not row:
            return None
        count = session.scalar(select(func.count()).select_from(alert_events)
                               .where(alert_events.c.alert_id == alert_id)) or 0
        return alert_item(row, count)


def get_user(session, user_id):
    return session.get(User, user_id)


def insert_user(session, username, password_hash, role, force_change=True):
    from sqlalchemy import text
    session.execute(text("SELECT pg_advisory_xact_lock(64155726)"))
    user = User(username=username, password_hash=password_hash, role=role,
                active=True, force_change=force_change)
    session.add(user)
    session.flush()
    return user_profile(session, user.id)


def update_user(session, user_id, role=None, active=None, password_hash=None, force_change=None):
    from sqlalchemy import text
    session.execute(text("SELECT pg_advisory_xact_lock(64155726)"))
    user = session.get(User, user_id)
    if user is None:
        return None
    if role is not None:
        user.role = role
    if active is not None:
        user.active = active
    if password_hash is not None:
        user.password_hash = password_hash
    if force_change is not None:
        user.force_change = force_change
    session.flush()
    return user_profile(session, user.id)


def user_profile(session, user_id):
    user = session.get(User, user_id)
    if user is None:
        return None
    return {"id": user.id, "username": user.username, "role": user.role,
            "active": user.active, "force_change": user.force_change,
            "created_at": user.created_at.isoformat(),
            "last_login": user.last_login.isoformat() if user.last_login else None}


def user_activity(session, user_id, limit=20):
    rows = session.execute(
        select(audit_log.c.occurred_at, audit_log.c.action, audit_log.c.target,
               audit_log.c.outcome, audit_log.c.details)
        .where(audit_log.c.actor_id == user_id)
        .order_by(audit_log.c.id.desc()).limit(limit)).all()
    return [{"occurred_at": r.occurred_at.isoformat(), "action": r.action,
             "target": r.target, "outcome": r.outcome, "details": r.details} for r in rows]


def list_users(session, limit=50, offset=0):
    rows = session.scalars(select(User).order_by(User.id).limit(limit).offset(offset)).all()
    return [{"id": u.id, "username": u.username, "role": u.role, "active": u.active,
             "created_at": u.created_at.isoformat(),
             "last_login": u.last_login.isoformat() if u.last_login else None} for u in rows]


def list_audit(session, limit=50, offset=0):
    stmt = (select(audit_log.c.id, audit_log.c.occurred_at, User.username,
                   audit_log.c.action, audit_log.c.target, audit_log.c.outcome, audit_log.c.details)
            .select_from(audit_log)
            .outerjoin(User, audit_log.c.actor_id == User.id)
            .order_by(audit_log.c.id.desc()).limit(limit).offset(offset))
    rows = session.execute(stmt).all()
    return [{"id": row.id, "occurred_at": row.occurred_at.isoformat(),
             "actor": row.username, "action": row.action, "target": row.target,
             "outcome": row.outcome, "details": row.details} for row in rows]


class RuleRepository:
    def list(self, session):
        rows = session.execute(select(DetectionRule).order_by(DetectionRule.code)).scalars().all()
        return [RuleItem(r.code, r.name, r.description, r.severity, r.enabled, r.config) for r in rows]

    def get(self, session, code):
        rule = session.get(DetectionRule, code)
        if not rule:
            return None
        return RuleItem(rule.code, rule.name, rule.description, rule.severity, rule.enabled, rule.config)

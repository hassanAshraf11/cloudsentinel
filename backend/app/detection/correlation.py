from datetime import UTC, datetime, timedelta

from sqlalchemy import or_, select

from app.models import Event
from app.detection.registry import FAIL


def shift(when, seconds):
    try:
        return when + timedelta(seconds=seconds)
    except OverflowError:
        return datetime.min.replace(tzinfo=UTC) if seconds < 0 else datetime.max.replace(tzinfo=UTC)


def context(event, kind):
    return select(Event).where(Event.source == event.source, Event.host == event.host, Event.event_type == kind)


def affected_endpoints(session, event, kind, seconds, dimensions):
    """Revisit already-stored endpoints whose lookback can contain this late failure."""
    identities = [getattr(Event, key) == getattr(event, key) for key in dimensions if getattr(event, key) is not None]
    if not identities:
        return []
    query = context(event, kind).where(
        Event.occurred_at >= event.occurred_at, Event.occurred_at <= shift(event.occurred_at, seconds),
        Event.id != event.id, or_(*identities),
    ).order_by(Event.occurred_at, Event.id)
    return session.scalars(query).all()


def failed_ids(session, endpoint, key, seconds, strict_end=False):
    value = getattr(endpoint, key)
    if value is None:
        return []
    upper = Event.occurred_at < endpoint.occurred_at if strict_end else Event.occurred_at <= endpoint.occurred_at
    query = context(endpoint, FAIL).where(
        getattr(Event, key) == value, Event.occurred_at >= shift(endpoint.occurred_at, -seconds), upper,
    ).with_only_columns(Event.id)
    return session.scalars(query).all()

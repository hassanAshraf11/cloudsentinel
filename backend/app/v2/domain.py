from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True)
class EventItem:
    id: int
    occurred_at: datetime
    received_at: datetime
    event_type: str
    severity: str | None
    username: str | None
    source_ip: str | None
    host: str | None
    source: str
    source_event_id: str
    message: str

    def to_dict(self):
        data = asdict(self)
        for key in ("occurred_at", "received_at"):
            data[key] = data[key].isoformat()
        return data


@dataclass(frozen=True)
class AlertItem:
    id: int
    rule: str
    title: str
    description: str | None
    severity: str
    status: str
    host: str | None
    source: str
    username: str | None
    source_ip: str | None
    created_at: datetime
    first_match_at: datetime | None
    last_match_at: datetime | None
    evidence_count: int = 0

    def to_dict(self):
        data = asdict(self)
        for key in ("created_at", "first_match_at", "last_match_at"):
            if data[key] is not None:
                data[key] = data[key].isoformat()
        return data


@dataclass(frozen=True)
class RuleItem:
    code: str
    name: str
    description: str | None
    severity: str
    enabled: bool
    config: dict[str, Any]




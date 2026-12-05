import math
import re
from datetime import UTC, datetime
from ipaddress import IPv4Address, IPv6Address, ip_address
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints,
    field_validator, model_validator,
)

EventType = Literal[
    "authentication_success", "authentication_failure", "user_created", "privilege_granted",
    "service_started", "service_stopped", "configuration_changed", "application_error",
]
Severity = Literal["info", "low", "medium", "high", "critical"]


def pg_text(value: str) -> str:
    value.encode("utf-8")
    if "\0" in value:
        raise ValueError("NUL in text")
    return value


def parse_timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value
    ):
        raise ValueError("Expected timestamp with an explicit UTC offset")
    try:
        return datetime.fromisoformat(value).astimezone(UTC)
    except OverflowError as error:
        raise ValueError("Timestamp outside supported range") from error


def parse_ip(value: Any):
    if not isinstance(value, str) or "%" in value:
        raise ValueError("Expected an IPv4 or IPv6 address")
    return ip_address(value)


def validate_metadata(value: Any, depth: int = 0) -> None:
    if depth > 8:
        raise ValueError("Metadata nesting limit exceeded")
    if isinstance(value, dict):
        for key, item in value.items():
            pg_text(key)
            validate_metadata(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            validate_metadata(item, depth + 1)
    elif isinstance(value, str):
        pg_text(value)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite metadata number")


Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128), AfterValidator(pg_text)]
Host = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, min_length=1, max_length=253), AfterValidator(pg_text)]
Message = Annotated[str, StringConstraints(min_length=1, max_length=4096), AfterValidator(pg_text)]
Timestamp = Annotated[datetime, BeforeValidator(parse_timestamp)]
Address = Annotated[IPv4Address | IPv6Address, BeforeValidator(parse_ip)]


class EventInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_event_id: Label
    occurred_at: Timestamp
    source: Label
    host: Host
    event_type: EventType
    severity: Severity
    username: Label | None = None
    source_ip: Address | None = None
    message: Message
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_detection_fields(self):
        meta = self.raw_metadata
        if self.event_type in ("user_created", "privilege_granted"):
            if "authorization" in meta and meta["authorization"] not in ("approved", "unexpected"):
                raise ValueError("Invalid privilege authorization context")
            if "privileged" in meta and type(meta["privileged"]) is not bool:
                raise ValueError("Expected a boolean privilege flag")
        if self.event_type == "service_stopped" and "service_name" in meta:
            name = meta["service_name"]
            if not isinstance(name, str) or not name.strip() or len(name) > 128:
                raise ValueError("Invalid service identifier")
            meta["service_name"] = name.strip()
        return self

    @field_validator("raw_metadata")
    @classmethod
    def check_metadata(cls, value: dict) -> dict:
        validate_metadata(value)
        return value


class Receipt(BaseModel):
    id: int
    duplicate: bool


class StoredEvent(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    source_event_id: str
    occurred_at: datetime
    source: str
    host: str | None
    event_type: str
    severity: str | None
    username: str | None
    source_ip: IPv4Address | IPv6Address | None
    message: str
    raw_metadata: dict
    received_at: datetime


class EventQuery(BaseModel):
    q: Label | None = None
    model_config = ConfigDict(extra="forbid")
    source: Label | None = None
    host: Host | None = None
    event_type: EventType | None = None
    severity: Severity | None = None
    username: Label | None = None
    source_ip: Address | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0, le=100_000)

    @model_validator(mode="after")
    def check_interval(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("Start must precede end")
        return self

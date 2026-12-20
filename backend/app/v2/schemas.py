from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.event_schemas import EventType, Severity

Status = Literal["open", "acknowledged", "resolved"]
Role = Literal["owner", "admin", "analyst", "viewer"]


class FilterBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str | None = Field(None, max_length=128)
    source: str | None = None
    host: str | None = None
    severity: Severity | None = None
    start: datetime | None = None
    end: datetime | None = None
    limit: int = Field(25, ge=1, le=100)
    offset: int = Field(0, ge=0, le=100000)


class EventFilter(FilterBase):
    event_type: EventType | None = None
    username: str | None = None
    source_ip: str | None = None


class AlertFilter(FilterBase):
    status: Status | None = None
    rule: str | None = None


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str
    password: str


class PasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current: str = Field(min_length=1, max_length=256)
    password: str = Field(min_length=12, max_length=256)


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=256)
    role: Role = "viewer"


class UserEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role | None = None
    active: bool | None = None


class UserReset(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=12, max_length=256)


class AlertUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    assignee_id: int | None = None
    resolution_notes: str | None = Field(None, max_length=1000)

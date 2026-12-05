"""Installed rule definitions and validated, operator-owned PostgreSQL settings."""
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert

from app.event_schemas import Host, Label, Timestamp
from app.models import DetectionRule


class RuleSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Window(RuleSettings):
    threshold: int = Field(default=5, ge=2, le=100)
    window_seconds: int = Field(default=300, ge=1, le=3600)


class Accounts(RuleSettings):
    accounts: list[Label] = Field(default_factory=lambda: ["demo-admin"], max_length=128)


class Maintenance(RuleSettings):
    host: Host
    service: Label
    start: Timestamp
    end: Timestamp

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("Maintenance end must follow start")
        return self


class Services(RuleSettings):
    services: list[Label] = Field(default_factory=lambda: ["audit-collector"], max_length=128)
    maintenance: list[Maintenance] = Field(default_factory=list, max_length=128)


@dataclass(frozen=True)
class Definition:
    name: str
    description: str
    severity: str
    schema: type[RuleSettings]
    types: tuple[str, ...]


FAIL = "authentication_failure"
SUCCESS = "authentication_success"
RULES = {
    "CS-001": Definition("Repeated authentication failures", "Failures meet the IP or account threshold in one authentication context.", "high", Window, (FAIL,)),
    "CS-002": Definition("Successful login after repeated failures", "An account login succeeded after repeated failures. Review the sequence.", "high", Window, (FAIL, SUCCESS)),
    "CS-003": Definition("Privileged account authentication failure", "An authentication failure targeted a configured privileged account.", "medium", Accounts, (FAIL,)),
    "CS-004": Definition("Unexpected privilege assignment", "A sender explicitly reported an unexpected privilege change.", "high", RuleSettings, ("user_created", "privilege_granted")),
    "CS-005": Definition("Critical service disruption", "A configured critical service stopped outside approved maintenance.", "medium", Services, ("service_stopped",)),
}


class DetectionUnavailable(Exception):
    """Ingestion can be retried after the operator corrects the rule settings."""


def validated(rule):
    try:
        if rule.severity not in ("low", "medium", "high", "critical") or not rule.name:
            raise ValueError("Invalid rule properties")
        return RULES[rule.code].schema.model_validate(rule.config)
    except (ValidationError, ValueError):
        raise DetectionUnavailable("Invalid detection configuration") from None


def seed(session):
    for code, definition in RULES.items():
        statement = insert(DetectionRule).values(
            code=code, name=definition.name, description=definition.description,
            severity=definition.severity, config=definition.schema().model_dump(mode="json"),
        )
        # Phase 2 permitted rows with only code, description and enabled status.
        session.execute(statement.on_conflict_do_update(
            index_elements=[DetectionRule.code],
            set_={"name": func.coalesce(DetectionRule.name, statement.excluded.name),
                  "severity": func.coalesce(DetectionRule.severity, statement.excluded.severity)},
            where=or_(DetectionRule.name.is_(None), DetectionRule.severity.is_(None)),
        ))
    seeded = select(DetectionRule).where(DetectionRule.code.in_(RULES)).execution_options(populate_existing=True)
    for rule in session.scalars(seeded):
        validated(rule)

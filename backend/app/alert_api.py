from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import func, or_, select

from app import dashboard_sessions as identity
from sqlalchemy import text
from app.auth import require_manager, require_reader
from app.event_schemas import Host, Label, StoredEvent, Timestamp
from app.events import Database, read_json
from app.models import Alert, DetectionRule, Event, alert_events

router = APIRouter(prefix="/api/v1", tags=["Detection"])
read = [Depends(require_reader)]
Status = Literal["open", "acknowledged", "resolved"]
Severity = Literal["low", "medium", "high", "critical"]
AlertId = Annotated[int, Path(ge=1, le=2**63 - 1)]


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")
    limit: int = Field(50, ge=1, le=100)
    offset: int = Field(0, ge=0, le=100000)


class AlertFilters(Page):
    q: Label | None = None
    severity: Severity | None = None
    status: Status | None = None
    rule: Label | None = None
    host: Host | None = None
    source: Label | None = None
    start: Timestamp | None = None
    end: Timestamp | None = None

    @model_validator(mode="after")
    def valid_interval(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("Invalid time interval")
        return self


class StatusChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status | None = None
    assignee_id: int | None = Field(None, ge=1, lt=2**63)
    resolution_notes: str | None = Field(None, max_length=1000)

    @model_validator(mode="after")
    def valid_change(self):
        if self.status is None and "assignee_id" not in self.model_fields_set:
            raise ValueError("No change specified")
        if self.resolution_notes is not None and (self.status != "resolved" or "\0" in self.resolution_notes):
            raise ValueError("Invalid resolution notes")
        return self


async def status_body(request: Request, _: Annotated[None, Depends(require_manager)]):
    data = await read_json(request)
    try:
        return StatusChange.model_validate(data)
    except ValidationError:
        raise HTTPException(422, "Invalid status update.") from None


def alert_view(alert, code):
    return {
        "id": alert.id, "rule": code, "title": alert.title or code, "description": alert.reason,
        "severity": alert.severity, "status": alert.status, "created_at": alert.created_at,
        "source": alert.source, "host": alert.host, "username": alert.username,
        "source_ip": str(alert.source_ip) if alert.source_ip else None,
        "first_match_at": alert.first_match_at, "last_match_at": alert.last_match_at,
        "assignee_id": alert.assignee_id, "resolved_at": alert.resolved_at,
    }


@router.get("/alerts", dependencies=read)
def list_alerts(filters: Annotated[AlertFilters, Query()], session: Database):
    stmt = select(Alert, DetectionRule.code).join(Alert.rule)
    for key in ("severity", "status", "host", "source"):
        value = getattr(filters, key)
        if value is not None:
            stmt = stmt.where(getattr(Alert, key) == value)
    if filters.q:
        fields = (Alert.title, Alert.reason, Alert.host, Alert.username, DetectionRule.code)
        stmt = stmt.where(or_(*(col.icontains(filters.q, autoescape=True) for col in fields)))
    if filters.rule:
        stmt = stmt.where(DetectionRule.code == filters.rule)
    if filters.start:
        stmt = stmt.where(Alert.created_at >= filters.start)
    if filters.end:
        stmt = stmt.where(Alert.created_at <= filters.end)
    stmt = stmt.order_by(Alert.created_at.desc(), Alert.id.desc()).limit(filters.limit).offset(filters.offset)
    return [alert_view(alert, code) for alert, code in session.execute(stmt)]


def find_alert(session, alert_id, lock=False):
    stmt = select(Alert, DetectionRule.code).join(Alert.rule).where(Alert.id == alert_id)
    if lock:
        stmt = stmt.with_for_update(of=Alert)
    row = session.execute(stmt).one_or_none()
    if row is None:
        raise HTTPException(404, "Alert not found.")
    return row


@router.get("/alerts/{alert_id}", dependencies=read)
def alert_detail(alert_id: AlertId, page: Annotated[Page, Query()], session: Database):
    result = alert_view(*find_alert(session, alert_id))
    evidence = select(Event).join(alert_events, alert_events.c.event_id == Event.id).where(
        alert_events.c.alert_id == alert_id
    ).order_by(Event.occurred_at, Event.id)
    result["evidence_count"] = session.scalar(select(func.count()).select_from(alert_events).where(
        alert_events.c.alert_id == alert_id
    ))
    result["events"] = [StoredEvent.model_validate(e) for e in session.scalars(evidence.limit(page.limit).offset(page.offset))]
    accountability = session.execute(text("""SELECT acknowledged_by, acknowledged_at,
        resolved_by, resolution_notes FROM alerts WHERE id=:id"""), {"id":alert_id}).mappings().one()
    result.update(accountability)
    return result


@router.patch("/alerts/{alert_id}", openapi_extra={"requestBody": {"required": True, "content": {
    "application/json": {"schema": StatusChange.model_json_schema()}
}}})
def change_status(alert_id: AlertId, body: Annotated[StatusChange, Depends(status_body)], session: Database, request: Request,
                  actor: Annotated[identity.Access, Depends(require_manager)]):
    with session.begin():
        alert, code = find_alert(session, alert_id, lock=True)
        session.execute(text("SELECT pg_advisory_xact_lock(64155726)"))
        active_role = session.scalar(text("""SELECT role FROM users u JOIN user_sessions s ON u.id=s.user_id
            WHERE u.id=:id AND u.active AND NOT u.force_change AND s.digest=:digest
            AND s.idle_until>now() AND s.expires_at>now()"""),
            dict(id=actor.id,digest=identity.digest(request.cookies.get(identity.COOKIE,""))))
        if active_role not in {"admin","analyst"}:
            raise HTTPException(403, "Permission denied.")
        if "assignee_id" in body.model_fields_set and body.assignee_id != alert.assignee_id:
            if body.assignee_id is not None and not session.scalar(text("""SELECT 1 FROM users
                WHERE id=:id AND active AND role IN ('admin','analyst')"""), {"id":body.assignee_id}):
                raise HTTPException(422, "Select an active eligible analyst.")
            alert.assignee_id = body.assignee_id
            identity.audit(session,"alert_assignment",actor.id,f"alert:{alert_id}",request=request,
                           details={"assignee_id":body.assignee_id})
        if body.status is not None and body.status != alert.status:
            transitions = {"open": "acknowledged", "acknowledged": "resolved"}
            if transitions.get(alert.status) != body.status:
                raise HTTPException(409, "Invalid alert status transition.")
            alert.status = body.status
            if body.status == "resolved":
                alert.resolved_at = datetime.now(UTC)
                session.execute(text("UPDATE alerts SET resolved_by=:actor,resolution_notes=:notes WHERE id=:id"),
                                dict(actor=actor.id,notes=body.resolution_notes,id=alert_id))
            else:
                session.execute(text("UPDATE alerts SET acknowledged_by=:actor,acknowledged_at=now() WHERE id=:id"),
                                dict(actor=actor.id,id=alert_id))
            identity.audit(session,"alert_"+body.status,actor.id,f"alert:{alert_id}",request=request)
        return alert_view(alert, code)


@router.get("/detection-rules", dependencies=read)
def rules(page: Annotated[Page, Query()], session: Database):
    rows = session.scalars(select(DetectionRule).order_by(DetectionRule.code).limit(page.limit).offset(page.offset))
    return [dict(code=r.code, name=r.name, description=r.description, enabled=r.enabled,
                 severity=r.severity, config=r.config) for r in rows]


@router.get("/metrics/summary", dependencies=read)
def summary(session: Database):
    events = select(func.count()).select_from(Event).scalar_subquery()
    row = session.execute(select(events, func.count(Alert.id), *[
        func.count(Alert.id).filter(Alert.status == state) for state in ("open", "acknowledged", "resolved")
    ])).one()
    return dict(events=row[0], alerts=row[1], by_status=dict(zip(("open", "acknowledged", "resolved"), row[2:])))

from datetime import UTC, datetime
import csv
import io
import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app import alert_api
from app.dashboard_metrics import analytics as analytics_metrics, overview
from app import dashboard_sessions as auth
from app.detection.registry import RULES
from app.event_schemas import EventQuery
from app.events import Database, get_event, list_events, read_json
from app.models import Alert, DetectionRule

router = APIRouter(prefix="/dashboard", include_in_schema=False)
templates = Jinja2Templates(directory="dashboard/templates")
Viewer = Annotated[auth.Access, Depends(auth.require_view)]
titles = {"overview":"Security overview", "events":"Event explorer", "event":"Event details",
          "alerts":"Alert queue", "investigation":"Alert investigation", "rules":"Detection rules",
          "status":"System status", "analytics":"Detection analytics", "login":"Workspace access",
          "profile":"Your profile", "users":"Users", "audit":"Audit log",
          "triage":"Alert triage", "hunt":"Threat hunt"}


def timestamp(value):
    if isinstance(value, datetime):
        return value.astimezone(UTC).strftime("%b %d, %H:%M:%S")
    return "—"


templates.env.filters["utc"] = timestamp


def page(request, name, **data):
    return templates.TemplateResponse(request=request, name=name+".html", context=dict(
        page=name, title=titles[name], access=auth.access(request), now=datetime.now(UTC),
        version=request.app.version, rule_codes=list(RULES), **data))


def page_access(request: Request):
    identity = auth.access(request)
    if not identity:
        raise HTTPException(303, headers={"Location":"/dashboard/login"})
    if identity.force_change:
        raise HTTPException(303, headers={"Location":"/dashboard/profile"})


guard = [Depends(page_access)]


@router.get("/login")
def login(request: Request):
    return page(request, "login")


@router.post("/session", dependencies=[Depends(auth.csrf)])
async def sign_in(request: Request):
    from starlette.concurrency import run_in_threadpool
    data = await read_json(request)
    result = JSONResponse({"ok": True})
    await run_in_threadpool(auth.issue, request, result, data if isinstance(data,dict) else {})
    return result


@router.post("/session/logout", dependencies=[Depends(auth.csrf)])
def end_session(request: Request, viewer: Annotated[auth.Access, Depends(auth.require_identity)]):
    result = JSONResponse({"ok":True})
    auth.logout(request, result)
    return result


@router.get("", dependencies=guard)
def home(request: Request):
    return page(request, "overview")


@router.get("/data/overview")
def overview_data(viewer: Viewer, session: Database, hours: Literal["1","6","24","168"]="24"):
    return overview(session, int(hours))


@router.get("/data/analytics")
def analytics_data(viewer: Viewer, session: Database, hours: Literal["1","6","24","168"]="24"):
    return analytics_metrics(session, int(hours))


@router.get("/analytics", dependencies=guard)
def analytics_page(request: Request):
    return page(request, "analytics")


def csv_download(rows, filename, fields=None):
    records = []
    for row in rows:
        if hasattr(row, "model_dump"):
            records.append(row.model_dump())
        elif isinstance(row, dict):
            records.append(row)
        else:
            records.append({key: getattr(row, key, None) for key in (fields or [])})
    fields = fields or (list(records[0].keys()) if records else [])
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for record in records:
        writer.writerow({key: "" if record.get(key) is None else record.get(key) for key in fields})
    return Response(stream.getvalue(), media_type="text/csv; charset=utf-8", headers={
        "Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store",
    })


def filters(request, schema):
    values = {k:v for k,v in request.query_params.items() if v}
    for key in ("start", "end"):
        if re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", values.get(key,"")):
            values[key] += ":00Z"
    values.setdefault("limit", 20)
    return schema.model_validate(values)


def explorer(request, session, name):
    events = name == "events"
    try:
        query = filters(request, EventQuery if events else alert_api.AlertFilters)
    except ValidationError:
        return page(request, name, rows=[], error="Check the filters, UTC date range and pagination values.",
                    prev=None, next_url=None)
    fetch = list_events if events else alert_api.list_alerts
    rows = fetch(query, session)
    offset, limit = query.offset, query.limit
    next_offset = offset + limit
    more = len(rows) == limit and next_offset <= 100000 and bool(fetch(query.model_copy(update={"limit":1,"offset":next_offset}), session))
    return page(request, name, rows=rows, prev=request.url.include_query_params(offset=max(0,offset-limit)) if offset else None,
                next_url=request.url.include_query_params(offset=next_offset) if more else None, offset=offset)


@router.get("/events", dependencies=guard)
def events_page(request: Request, session: Database):
    return explorer(request, session, "events")


@router.get("/events/export.csv", dependencies=guard)
def events_export(request: Request, session: Database, viewer: Viewer):
    try:
        query = filters(request, EventQuery).model_copy(update={"limit": 100, "offset": 0})
    except ValidationError:
        raise HTTPException(422, "Invalid export filters.") from None
    rows = []
    for _ in range(20):
        batch = list_events(query, session)
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < 100:
            break
        query = query.model_copy(update={"offset": query.offset + 100})
    return csv_download(rows, "cloudsentinel-events.csv", [
        "id", "occurred_at", "received_at", "event_type", "severity", "username",
        "source_ip", "host", "source", "source_event_id", "message",
    ])


@router.get("/events/{event_id}", dependencies=guard)
def event_page(event_id: alert_api.AlertId, request: Request, session: Database):
    return page(request, "event", event=get_event(event_id, session))


@router.get("/alerts", dependencies=guard)
def alerts_page(request: Request, session: Database):
    return explorer(request, session, "alerts")


@router.get("/alerts/export.csv", dependencies=guard)
def alerts_export(request: Request, session: Database, viewer: Viewer):
    try:
        query = filters(request, alert_api.AlertFilters).model_copy(update={"limit": 100, "offset": 0})
    except ValidationError:
        raise HTTPException(422, "Invalid export filters.") from None
    rows = []
    for _ in range(20):
        batch = alert_api.list_alerts(query, session)
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < 100:
            break
        query = query.model_copy(update={"offset": query.offset + 100})
    return csv_download(rows, "cloudsentinel-alerts.csv", [
        "id", "rule", "title", "severity", "status", "source", "host", "username",
        "source_ip", "first_match_at", "last_match_at", "created_at",
    ])


@router.get("/alerts/{alert_id}", dependencies=guard)
def investigation(alert_id: alert_api.AlertId, request: Request, session: Database):
    try:
        query = filters(request, alert_api.Page)
    except ValidationError:
        raise HTTPException(422, "Invalid evidence pagination.") from None
    detail = alert_api.alert_detail(alert_id, query, session)
    alert, _ = alert_api.find_alert(session, alert_id)
    return page(request, "investigation", alert=detail, keys=alert.correlation_keys,
                rule=alert.rule, prev=request.url.include_query_params(offset=max(0,query.offset-query.limit)) if query.offset else None,
                next_url=request.url.include_query_params(offset=query.offset+query.limit)
                if query.offset+query.limit < min(detail["evidence_count"],100001) else None)


@router.post("/alerts/{alert_id}/status", dependencies=[Depends(auth.csrf)])
async def update_alert(alert_id: alert_api.AlertId, request: Request, viewer: Viewer, session: Database):
    from starlette.concurrency import run_in_threadpool
    await run_in_threadpool(auth.require_role, request)
    body = await read_json(request)
    try:
        update = alert_api.StatusChange.model_validate(body)
    except ValidationError:
        raise HTTPException(422, "Invalid status update.") from None
    return await run_in_threadpool(alert_api.change_status, alert_id, update, session, request, viewer)


@router.get("/triage", dependencies=guard)
def triage_page(request: Request, session: Database):
    lanes = {}
    for status in ("open", "acknowledged", "resolved"):
        query = alert_api.AlertFilters(status=status, limit=40)
        lanes[status] = alert_api.list_alerts(query, session)
    return page(request, "triage", lanes=lanes)


@router.get("/hunt", dependencies=guard)
def hunt_page(request: Request, session: Database):
    sample = list_events(EventQuery(limit=10), session)
    return page(request, "hunt", sample=sample, rules=list(RULES))


@router.get("/rules", dependencies=guard)
def rules_page(request: Request, session: Database):
    stmt = select(DetectionRule, func.count(Alert.id)).outerjoin(Alert).group_by(DetectionRule.id).order_by(DetectionRule.code).limit(100)
    return page(request, "rules", rows=session.execute(stmt).all())


@router.get("/status", dependencies=guard)
def status_page(request: Request, session: Database):
    try:
        totals = alert_api.summary(session)
        count = session.scalar(select(func.count()).select_from(DetectionRule).where(DetectionRule.enabled))
    except SQLAlchemyError:
        totals, count = None, None
    return page(request, "status", totals=totals, rule_count=count)

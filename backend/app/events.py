import json
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, Response
from pydantic import ValidationError
from sqlalchemy import or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.auth import require_reader, require_sender
from app.database import get_session
from app.detection.engine import evaluate, lock_context
from app.event_schemas import EventInput, EventQuery, Receipt, StoredEvent
from app.models import Event

router = APIRouter(prefix="/api/v1/events", tags=["Events"])
Database = Annotated[Session, Depends(get_session)]
MAX_BYTES = 32 * 1024


async def read_json(request: Request):
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Expected application/json.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Request exceeds the 32 KiB limit.")
        body.extend(chunk)
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise HTTPException(422, "Invalid JSON.") from None


async def parse_event(request: Request, _: Annotated[None, Depends(require_sender)]) -> EventInput:
    data = await read_json(request)
    try:
        return EventInput.model_validate(data)
    except (ValueError, ValidationError, RecursionError):
        raise HTTPException(422, "Invalid event data.") from None


@router.post(
    "", status_code=201, response_model=Receipt, responses={200: {"model": Receipt}},
    openapi_extra={"requestBody": {"required": True, "content": {
        "application/json": {"schema": EventInput.model_json_schema()}
    }}},
)
def ingest(event: Annotated[EventInput, Depends(parse_event)], session: Database, response: Response):
    statement = insert(Event).values(**event.model_dump()).on_conflict_do_nothing(
        constraint="uq_events_source_identity"
    ).returning(Event)
    with session.begin():
        lock_context(session, event.source, event.host)
        stored = session.scalar(statement)
        duplicate = stored is None
        if duplicate:
            event_id = session.execute(select(Event.id).where(
                Event.source == event.source, Event.source_event_id == event.source_event_id
            )).scalar_one()
            response.status_code = 200
        else:
            evaluate(session, stored)
            event_id = stored.id
    return Receipt(id=event_id, duplicate=duplicate)


@router.get("", response_model=list[StoredEvent], dependencies=[Depends(require_reader)])
def list_events(filters: Annotated[EventQuery, Query()], session: Database):
    statement = select(Event)
    for field in ("source", "host", "event_type", "severity", "username", "source_ip"):
        value = getattr(filters, field)
        if value is not None:
            statement = statement.where(getattr(Event, field) == value)
    if filters.q:
        fields = (Event.message, Event.source, Event.host, Event.username, Event.event_type, Event.source_event_id)
        statement = statement.where(or_(*(col.icontains(filters.q, autoescape=True) for col in fields)))
    if filters.start:
        statement = statement.where(Event.occurred_at >= filters.start)
    if filters.end:
        statement = statement.where(Event.occurred_at <= filters.end)
    page = statement.order_by(Event.occurred_at.desc(), Event.id.desc()).limit(filters.limit).offset(filters.offset)
    return session.scalars(page).all()


@router.get("/{event_id}", response_model=StoredEvent, dependencies=[Depends(require_reader)])
def get_event(event_id: Annotated[int, Path(ge=1, le=2**63-1)], session: Database):
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(404, "Event not found.")
    return event

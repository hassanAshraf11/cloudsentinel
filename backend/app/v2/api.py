from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app import dashboard_sessions as auth
from app.events import Database, read_json
from app.v2 import repositories as repo
from app.v2.schemas import AlertFilter, AlertUpdate, EventFilter, LoginRequest, PasswordChange, UserCreate, UserEdit, UserReset
from app.v2.services import AnalyticsService, AlertService, AuthService, EventService, ProfileService, RuleService, UserService

router = APIRouter(prefix="/api/v2", tags=["CloudSentinel v2"])
Viewer = Annotated[auth.Access, Depends(auth.require_view)]


def require_admin(request: Request):
    return auth.require_role(request, admin=True)


Admin = Annotated[auth.Access, Depends(require_admin)]
Hours = Literal["1", "6", "24", "168"]

auth_service, event_service = AuthService(), EventService()
alert_service, rule_service = AlertService(), RuleService()
analytics_service, profile_service = AnalyticsService(), ProfileService()
user_service = UserService()


def parse(model, request: Request):
    try:
        return model.model_validate(dict(request.query_params))
    except ValidationError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid filters.") from None


@router.post("/auth/login", dependencies=[Depends(auth.csrf)])
async def login(request: Request, response: Response):
    data = await read_json(request)
    try:
        credentials = LoginRequest.model_validate(data)
    except ValidationError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid credentials.") from None
    await run_in_threadpool(auth_service.login, request, response, credentials)
    return {"ok": True}


@router.post("/auth/logout", dependencies=[Depends(auth.csrf)])
def logout(request: Request, response: Response, viewer: Viewer):
    auth_service.logout(request, response)
    return {"ok": True}


@router.get("/me")
def me(viewer: Viewer):
    return {"username": viewer.username, "role": viewer.role,
            "manager": viewer.manager, "admin": viewer.admin}


@router.get("/profile")
def profile(viewer: Viewer, session: Database):
    return profile_service.get(session, viewer)


@router.get("/profile/activity")
def profile_activity(viewer: Viewer, session: Database, limit: int = 20):
    return profile_service.activity(session, viewer, min(max(limit, 1), 100))


@router.post("/profile/password", dependencies=[Depends(auth.csrf)])
async def change_password(request: Request, viewer: Viewer):
    data = await read_json(request)
    try:
        change = PasswordChange.model_validate(data)
    except ValidationError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid password change.") from None
    return await run_in_threadpool(profile_service.change_password, request, viewer, change)


@router.get("/overview")
def overview(viewer: Viewer, session: Database, hours: Hours = "24"):
    return analytics_service.overview(session, int(hours))


@router.get("/analytics")
def analytics(viewer: Viewer, session: Database, hours: Hours = "24"):
    return analytics_service.analytics(session, int(hours))


@router.get("/events")
def events(viewer: Viewer, session: Database, request: Request):
    items, total = event_service.list(session, parse(EventFilter, request))
    return {"items": [item.to_dict() for item in items], "total": total}


@router.get("/events/{event_id}")
def event(viewer: Viewer, session: Database, event_id: int):
    return event_service.get(session, event_id).to_dict()


@router.get("/alerts")
def alerts(viewer: Viewer, session: Database, request: Request):
    items, total = alert_service.list(session, parse(AlertFilter, request))
    return {"items": [item.to_dict() for item in items], "total": total}


@router.get("/alerts/{alert_id}")
def alert(viewer: Viewer, session: Database, alert_id: int):
    return alert_service.get(session, alert_id).to_dict()


@router.patch("/alerts/{alert_id}", dependencies=[Depends(auth.csrf)])
async def update_alert(alert_id: int, request: Request, session: Database, viewer: Viewer):
    await run_in_threadpool(auth.require_role, request)
    data = await read_json(request)
    try:
        change = AlertUpdate.model_validate(data)
    except ValidationError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid alert update.") from None
    return await run_in_threadpool(alert_service.change, session, alert_id, change, request, viewer)


@router.get("/rules")
def rules(viewer: Viewer, session: Database):
    return [rule.to_dict() if hasattr(rule, "to_dict") else {
        "code": rule.code, "name": rule.name, "description": rule.description,
        "severity": rule.severity, "enabled": rule.enabled, "config": rule.config,
    } for rule in rule_service.list(session)]


@router.patch("/rules/{code}", dependencies=[Depends(auth.csrf)])
async def update_rule(code: str, request: Request, session: Database, admin: Admin):
    data = await read_json(request)
    if not isinstance(data, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid rule update.")
    enabled = data.get("enabled")
    config = data.get("config")
    if enabled is not None and not isinstance(enabled, bool):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid enabled value.")
    if config is not None and not isinstance(config, dict):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid configuration.")
    rule = await run_in_threadpool(rule_service.update, session, code, enabled, config)
    return {"code": rule.code, "enabled": rule.enabled, "config": rule.config}


@router.get("/users")
def users(admin: Admin, session: Database, limit: int = 50, offset: int = 0):
    return user_service.list(session, min(limit, 100), offset)


@router.post("/users", dependencies=[Depends(auth.csrf)])
def create_user(admin: Admin, session: Database, data: UserCreate):
    return user_service.create(session, admin, data)


@router.patch("/users/{user_id}", dependencies=[Depends(auth.csrf)])
def edit_user(user_id: int, admin: Admin, session: Database, data: UserEdit):
    return user_service.edit(session, admin, user_id, data)


@router.post("/users/{user_id}/reset", dependencies=[Depends(auth.csrf)])
def reset_user(user_id: int, admin: Admin, session: Database, data: UserReset):
    return user_service.reset(session, admin, user_id, data)


@router.get("/audit")
def audit(admin: Admin, session: Database, limit: int = 50, offset: int = 0):
    return repo.list_audit(session, min(limit, 100), offset)

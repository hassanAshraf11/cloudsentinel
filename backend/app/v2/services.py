from fastapi import HTTPException, Request, Response, status
from sqlalchemy import text

from app import alert_api
from app import dashboard_sessions as auth
from app import identity_admin
from app.dashboard_metrics import analytics as analytics_metrics, overview as overview_metrics
from app.detection.registry import DetectionUnavailable, validated
from app.models import DetectionRule
from app.v2 import repositories as repo
from app.v2.schemas import AlertFilter, AlertUpdate, EventFilter, LoginRequest, PasswordChange, UserCreate, UserEdit, UserReset


class AuthService:
    def login(self, request: Request, response: Response, data: LoginRequest):
        auth.issue(request, response, data.model_dump())

    def identity(self, request: Request):
        return auth.access(request)

    def logout(self, request: Request, response: Response):
        auth.logout(request, response)


class EventService:
    def __init__(self):
        self.repo = repo.EventRepository()

    def list(self, session, filters: EventFilter):
        return self.repo.list(session, filters)

    def get(self, session, event_id: int):
        item = self.repo.get(session, event_id)
        if not item:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Event not found.")
        return item


class AlertService:
    def __init__(self):
        self.repo = repo.AlertRepository()

    def list(self, session, filters: AlertFilter):
        return self.repo.list(session, filters)

    def get(self, session, alert_id: int):
        item = self.repo.get(session, alert_id)
        if not item:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found.")
        return item

    def change(self, session, alert_id: int, update: AlertUpdate, request, viewer):
        try:
            change = alert_api.StatusChange.model_validate(update.model_dump(exclude_none=True))
        except Exception:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid alert update.") from None
        return alert_api.change_status(alert_id, change, session, request, viewer)


class RuleService:
    def __init__(self):
        self.repo = repo.RuleRepository()

    def list(self, session):
        return self.repo.list(session)

    def update(self, session, code: str, enabled: bool | None = None, config: dict | None = None):
        rule = session.get(DetectionRule, code)
        if not rule:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Rule not found.")
        if enabled is not None:
            rule.enabled = enabled
        if config is not None:
            rule.config = config
        try:
            validated(rule)
        except DetectionUnavailable:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Invalid rule configuration.") from None
        session.commit()
        return self.repo.get(session, code)


class UserService:
    def list(self, session, limit=50, offset=0):
        return repo.list_users(session, limit, offset)

    def create(self, session, actor, data: UserCreate):
        if data.role == "owner" and actor.role != "owner":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can create another owner.")
        profile = repo.insert_user(session, data.username, auth.HASHER.hash(data.password), data.role, True)
        session.commit()
        return profile

    def edit(self, session, actor, user_id: int, data: UserEdit):
        target = repo.get_user(session, user_id)
        if target is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
        if data.role == "owner" and actor.role != "owner":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can promote to owner.")
        if target.role == "owner" and target.active and data.role not in (None, "owner"):
            count = session.scalar(text("SELECT count(*) FROM users WHERE active AND role='owner'"))
            if count <= 1:
                raise HTTPException(status.HTTP_409_CONFLICT, "Keep at least one active owner.")
        if target.role in {"owner", "admin"} and target.active and data.role not in (None, "owner", "admin"):
            count = session.scalar(text("SELECT count(*) FROM users WHERE active AND role IN ('owner','admin')"))
            if count <= 1:
                raise HTTPException(status.HTTP_409_CONFLICT, "Keep at least one active administrator.")
        profile = repo.update_user(session, user_id, role=data.role, active=data.active)
        session.commit()
        return profile

    def reset(self, session, actor, user_id: int, data: UserReset):
        target = repo.get_user(session, user_id)
        if target is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found.")
        if target.role == "owner" and actor.role != "owner":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Only an owner can reset an owner account.")
        profile = repo.update_user(session, user_id, password_hash=auth.HASHER.hash(data.password), force_change=True)
        session.commit()
        return profile


class ProfileService:
    def get(self, session, viewer):
        profile = repo.user_profile(session, viewer.id)
        if profile is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Profile not found.")
        return profile

    def activity(self, session, viewer, limit=20):
        return repo.user_activity(session, viewer.id, limit)

    def change_password(self, request: Request, viewer, data: PasswordChange):
        change = identity_admin.Change(action="password", current=data.current, password=data.password)
        return identity_admin.apply(request, change)


class AnalyticsService:
    def overview(self, session, hours: int):
        return overview_metrics(session, hours)

    def analytics(self, session, hours: int):
        return analytics_metrics(session, hours)

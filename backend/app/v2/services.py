from fastapi import HTTPException, Request, Response, status

from app import alert_api
from app import dashboard_sessions as auth
from app import identity_admin
from app.dashboard_metrics import analytics as analytics_metrics, overview as overview_metrics
from app.detection.registry import DetectionUnavailable, validated
from app.models import DetectionRule
from app.v2 import repositories as repo
from app.v2.schemas import AlertFilter, AlertUpdate, EventFilter, LoginRequest, PasswordChange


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

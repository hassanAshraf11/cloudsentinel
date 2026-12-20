"""Database-backed local authentication."""
from collections import deque
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from secrets import token_urlsafe
from threading import Lock
from time import monotonic

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import HTTPException, Request
from sqlalchemy import text

from app.config import get_settings
from app.database import SessionLocal

COOKIE = "cs_dashboard"
HASHER = PasswordHasher()
DUMMY = HASHER.hash(token_urlsafe(32))
attempts = deque()
lock = Lock()


@dataclass(frozen=True)
class Access:
    id: int
    username: str
    role: str
    force_change: bool

    @property
    def manager(self):
        return not self.force_change and self.role in {"owner", "admin", "analyst"}

    @property
    def admin(self):
        return not self.force_change and self.role in {"owner", "admin"}

    @property
    def owner(self):
        return not self.force_change and self.role == "owner"


def digest(token):
    return sha256(token.encode()).hexdigest()


def audit(db, action, actor=None, target="", outcome="success", request=None, details=None):
    db.execute(text("""INSERT INTO audit_log(actor_id, action, target, outcome, context, details)
        VALUES (:actor,:action,:target,:outcome,CAST(:context AS jsonb),CAST(:details AS jsonb))"""),
        dict(actor=actor, action=action, target=target, outcome=outcome,
             context=json.dumps({"peer": request.client.host} if request and request.client else {}),
             details=json.dumps(details or {})))


def csrf(request: Request):
    if (request.headers.get("origin") != get_settings().dashboard_origin
            or request.headers.get("x-cs-action") != "dashboard"):
        raise HTTPException(403, "Request origin or action header rejected.")


def access(request):
    if hasattr(request.state, "identity"):
        return request.state.identity
    token = request.cookies.get(COOKIE)
    request.state.identity = None
    if token:
        with SessionLocal.begin() as db:
            row = db.execute(text("""UPDATE user_sessions s SET idle_until=least(
                s.expires_at, now() + interval '30 minutes') FROM users u
                WHERE s.digest=:digest AND s.user_id=u.id AND u.active
                AND s.idle_until>now() AND s.expires_at>now()
                RETURNING u.id,u.username,u.role,u.force_change"""), {"digest":digest(token)}).first()
            if row:
                request.state.identity = Access(*row)
    return request.state.identity


def require_identity(request: Request):
    identity = access(request)
    if not identity:
        raise HTTPException(401, "Sign-in required.")
    return identity


def require_view(request: Request):
    identity = require_identity(request)
    if identity.force_change:
        raise HTTPException(403, "Change your password first.")
    return identity


def require_role(request, admin=False, owner=False):
    identity = require_view(request)
    allowed = identity.owner if owner else (identity.admin if admin else identity.manager)
    if not allowed:
        with SessionLocal.begin() as db:
            target = "ownership" if owner else ("administration" if admin else "alert_management")
            audit(db, "access_denied", identity.id, target, "denied", request)
        raise HTTPException(403, "Permission denied.")
    return identity


def matches(encoded, password):
    valid_input = isinstance(password, str) and len(password) <= 256
    try:
        return HASHER.verify(encoded, password if valid_input else "") and valid_input
    except (InvalidHashError, VerificationError):
        return False


def rotate(db, request, response, user_id):
    token = token_urlsafe(40)
    db.execute(text("DELETE FROM user_sessions WHERE digest=:old OR idle_until<=now() OR expires_at<=now()"),
               {"old":digest(request.cookies.get(COOKIE, ""))})
    db.execute(text("""INSERT INTO user_sessions VALUES
        (:digest,:uid,now(),now()+interval '30 minutes',now()+interval '8 hours')"""),
        {"digest":digest(token), "uid":user_id})
    response.set_cookie(COOKIE, token, path="/", httponly=True,
                        secure=get_settings().dashboard_secure_cookie, samesite="strict", max_age=28800)


def issue(request, response, data):
    now = monotonic()
    settings = get_settings()
    with lock:
        while attempts and attempts[0] <= now-settings.login_window_seconds:
            attempts.popleft()
        if len(attempts) >= settings.login_attempts:
            raise HTTPException(429, "Try again shortly.", headers={"Retry-After":str(settings.login_window_seconds)})
        attempts.append(now)
    username, password = data.get("username"), data.get("password")
    with SessionLocal.begin() as db:
        user = db.execute(text("""SELECT id,password_hash,active FROM users
            WHERE username=:name FOR UPDATE"""), {"name":username if isinstance(username, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", username) else ""}).first()
        valid = matches(user.password_hash if user and user.active else DUMMY, password)
        if valid and user and user.active:
            db.execute(text("UPDATE users SET last_login=now() WHERE id=:id"), {"id":user.id})
            rotate(db, request, response, user.id)
            audit(db, "login", user.id, "session", request=request)
            return
        audit(db, "login", None, "session", "failure", request)
    raise HTTPException(401, "Invalid username or password.")


def logout(request, response):
    with SessionLocal.begin() as db:
        db.execute(text("DELETE FROM user_sessions WHERE digest=:digest"), {"digest":digest(request.cookies.get(COOKIE,""))})
        audit(db, "logout", require_identity(request).id, "session", request=request)
    response.delete_cookie(COOKIE, path="/", httponly=True,
                           secure=get_settings().dashboard_secure_cookie, samesite="strict")

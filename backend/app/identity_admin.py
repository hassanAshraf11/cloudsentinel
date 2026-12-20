"""Account administration, profile changes and audit inspection."""
import re
from getpass import getpass
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from starlette.concurrency import run_in_threadpool

from app import dashboard_sessions as auth
from app.dashboard import page
from app.database import SessionLocal
from app.events import read_json

router = APIRouter(prefix="/dashboard", include_in_schema=False)
Role = Literal["owner", "admin", "analyst", "viewer"]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["create", "edit", "reset", "password", "rule"]
    username: str | None = Field(None, max_length=128)
    id: int | None = Field(None, ge=1, lt=2**63)
    role: Role | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=12, max_length=256)
    current: str | None = Field(None, max_length=256)
    code: str | None = Field(None, max_length=16)
    config: dict | None = None


def valid_name(name):
    return isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}", name)


def account_lock(db):
    db.execute(text("SELECT pg_advisory_xact_lock(64155726)"))


def create(db, name, password, role, force_change):
    if not valid_name(name) or not password or not 12 <= len(password) <= 256 or "\0" in password:
        raise HTTPException(422, "Use a valid username and 12–256 character password.")
    result = db.execute(text("""INSERT INTO users(username,password_hash,role,active,force_change)
        VALUES (:name,:hash,:role,true,:forced) ON CONFLICT(username) DO NOTHING RETURNING id"""),
        dict(name=name, hash=auth.HASHER.hash(password), role=role, forced=force_change)).scalar()
    if result is None:
        raise HTTPException(409, "Username already exists.")
    return result


def revoke(db, uid):
    db.execute(text("DELETE FROM user_sessions WHERE user_id=:id"), {"id":uid})


def apply(request, change):
    actor = auth.require_identity(request) if change.action == "password" else auth.require_role(request, admin=True)
    response = JSONResponse({"ok":True})
    with SessionLocal.begin() as db:
        account_lock(db)
        current_actor = db.execute(text("SELECT active,role,force_change FROM users WHERE id=:id FOR UPDATE"), {"id":actor.id}).one()
        token = auth.digest(request.cookies.get(auth.COOKIE,""))
        valid_session = db.scalar(text("""SELECT 1 FROM user_sessions WHERE digest=:d AND user_id=:id
            AND idle_until>now() AND expires_at>now()"""), dict(d=token,id=actor.id))
        if not current_actor.active or not valid_session or (
            change.action != "password" and (current_actor.role != "admin" or current_actor.force_change)
        ):
            raise HTTPException(403, "Permission denied.")
        target, details = actor.id, {}
        if change.action == "rule":
            from sqlalchemy import select
            from app.models import DetectionRule
            from app.detection.registry import RULES, validated, DetectionUnavailable
            if change.code not in RULES or (change.config is None and change.active is None):
                raise HTTPException(422, "Invalid rule update.")
            rule = db.scalars(select(DetectionRule).where(DetectionRule.code == change.code).with_for_update()).one()
            if change.config is not None:
                rule.config = change.config
            if change.active is not None:
                rule.enabled = change.active
            try:
                validated(rule)
            except DetectionUnavailable:
                raise HTTPException(422, "Invalid rule configuration.") from None
            audit_target = "rule:" + rule.code
            details = {"enabled":rule.enabled, "settings_changed":change.config is not None}
        elif change.action == "create":
            role = change.role or "viewer"
            if role == "owner" and current_actor.role != "owner":
                raise HTTPException(403, "Only an owner can create another owner.")
            target = create(db, change.username, change.password, role, True)
            details = {"role":role}
        else:
            target = actor.id if change.action == "password" else change.id
            user = db.execute(text("SELECT * FROM users WHERE id=:id FOR UPDATE"), {"id":target}).first()
            if user is None:
                raise HTTPException(404, "Account not found.")
            if change.action == "edit":
                role = change.role or user.role
                active = user.active if change.active is None else change.active
                if role == "owner" and user.role != "owner" and current_actor.role != "owner":
                    raise HTTPException(403, "Only an owner can promote to owner.")
                if user.role == "owner" and user.active and role != "owner":
                    if db.scalar(text("SELECT count(*) FROM users WHERE active AND role='owner'")) <= 1:
                        raise HTTPException(409, "Keep at least one active owner.")
                if user.role in {"owner", "admin"} and user.active and role not in {"owner", "admin"}:
                    if db.scalar(text("SELECT count(*) FROM users WHERE active AND role IN ('owner','admin')")) <= 1:
                        raise HTTPException(409, "Keep at least one active administrator.")
                db.execute(text("UPDATE users SET role=:role,active=:active WHERE id=:id"),
                           dict(role=role, active=active, id=target))
                details = {"role":role, "active":active}
            else:
                if not change.password or "\0" in change.password:
                    raise HTTPException(422, "Supply a valid new password.")
                if change.action == "password" and (
                    not auth.matches(user.password_hash, change.current) or change.password == change.current
                ):
                    raise HTTPException(422, "Check the current password and choose a different one.")
                db.execute(text("UPDATE users SET password_hash=:hash,force_change=:forced WHERE id=:id"),
                           dict(hash=auth.HASHER.hash(change.password), forced=change.action=="reset", id=target))
            revoke(db, target)
            if change.action == "password":
                auth.rotate(db, request, response, target)
        auth.audit(db, change.action, actor.id, audit_target if change.action=="rule" else f"user:{target}",
                   request=request, details=details)
    return response


@router.post("/accounts", dependencies=[Depends(auth.csrf)])
async def action(request: Request):
    data = await read_json(request)
    try:
        change = Change.model_validate(data)
    except ValidationError:
        raise HTTPException(422, "Invalid account or rule update.") from None
    return await run_in_threadpool(apply, request, change)


@router.get("/profile")
def profile(request: Request, _=Depends(auth.require_identity)):
    return page(request, "profile")


@router.get("/users")
def users(request: Request, offset: int = 0):
    auth.require_role(request, admin=True)
    with SessionLocal() as db:
        rows = db.execute(text("""SELECT id, username, role, active, created_at, last_login FROM users
            ORDER BY id LIMIT 51 OFFSET :offset"""), {"offset":max(0,min(offset,100000))}).all()
    return page(request, "users", rows=rows[:50], offset=offset, more=len(rows)>50)


@router.get("/audit")
def audits(request: Request, action: str = "", outcome: str = "", offset: int = 0):
    auth.require_role(request, admin=True)
    offset = max(0,min(offset,100000))
    with SessionLocal() as db:
        rows = db.execute(text("""SELECT a.*,u.username FROM audit_log a LEFT JOIN users u ON a.actor_id=u.id
            WHERE (:action='' OR a.action=:action) AND (:outcome='' OR a.outcome=:outcome)
            ORDER BY a.id DESC LIMIT 51 OFFSET :offset"""),
            dict(action=action[:64],outcome=outcome[:16],offset=offset)).all()
    return page(request,"audit",rows=rows[:50],offset=offset,more=len(rows)>50)


def bootstrap():
    name = input("Administrator username: ").strip()
    password = getpass("Administrator password: ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords differ.")
    with SessionLocal.begin() as db:
        account_lock(db)
        if db.scalar(text("SELECT 1 FROM users WHERE active AND role='admin' LIMIT 1")):
            raise SystemExit("An active administrator already exists.")
        uid = create(db, name, password, "admin", False)
        auth.audit(db,"bootstrap",uid,f"user:{uid}")
    print("Administrator created.")


if __name__ == "__main__":
    bootstrap()

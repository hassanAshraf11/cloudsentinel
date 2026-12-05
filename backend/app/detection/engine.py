import hashlib
import json

from sqlalchemy import func, select

from app.detection.incidents import record
from app.detection.registry import RULES, DetectionUnavailable, validated
from app.detection.rules import EXECUTORS
from app.models import DetectionRule


def lock_context(session, source, host):
    material = json.dumps([source, host], ensure_ascii=False).encode()
    key = int.from_bytes(hashlib.sha256(material).digest()[:8], "big", signed=True)
    session.execute(select(func.pg_advisory_xact_lock(key)))


def evaluate(session, event):
    codes = [code for code, spec in RULES.items() if event.event_type in spec.types]
    if not codes:
        return
    rows = session.scalars(select(DetectionRule).where(DetectionRule.code.in_(codes)).order_by(DetectionRule.code)).all()
    if len(rows) != len(codes):
        raise DetectionUnavailable("Missing detection rule")
    for rule in rows:
        if rule.enabled:
            for match in EXECUTORS[rule.code](session, event, validated(rule)):
                record(session, rule, match)

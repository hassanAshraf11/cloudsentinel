"""Operator-only test identities. The production app has no test authentication path."""
import atexit
import http.client
import json
import secrets

from tests.identity_browser import CLEAN, COMPOSE, ORIGIN, inside

identities = {}


def session(role):
    if role in identities:
        return identities[role]
    username = "qa-" + secrets.token_hex(8)
    password = secrets.token_urlsafe(32)
    create = """
import json,sys
from app.database import SessionLocal
from app.identity_admin import create
with SessionLocal.begin() as db:
    name,password,role=json.load(sys.stdin)
    create(db,name,password,role,False)
"""
    inside(create, [username,password,role])
    atexit.register(inside,CLEAN,username)
    conn = http.client.HTTPConnection("127.0.0.1", 8000,timeout=10)
    try:
        conn.request("POST","/dashboard/session",json.dumps(dict(username=username,password=password)),
                     {"Origin":ORIGIN,"X-CS-Action":"dashboard","Content-Type":"application/json"})
        response = conn.getresponse()
        if response.status != 200:
            raise RuntimeError(f"Fixture sign-in failed ({response.status})")
        identities[role] = response.getheader("Set-Cookie").split(";",1)[0]
        response.read()
        return identities[role]
    finally:
        conn.close()

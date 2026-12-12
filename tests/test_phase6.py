"""Phase 6 authentication and authorization contracts."""
import http.client
import json
import unittest

from agent.config import credential
from tests.identity_fixture import ORIGIN, session

ACTION = {"Origin":ORIGIN, "X-CS-Action":"dashboard"}


def visit(path, method="GET", body=None, cookie=None, headers=None):
    options = dict(headers or {})
    if cookie:
        options["Cookie"] = cookie
    if body is not None:
        options["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection("127.0.0.1", 8000,timeout=10)
    try:
        conn.request(method,path,json.dumps(body) if body is not None else None,options)
        result = conn.getresponse()
        return result.status,result.read().decode()
    finally:
        conn.close()


class Identity(unittest.TestCase):
    def test_role_boundary(self):
        for role in ("viewer","analyst","admin"):
            cookie = session(role)
            self.assertEqual(visit("/api/v1/events",cookie=cookie)[0],200)
            for path in ("/dashboard/users","/dashboard/audit"):
                self.assertEqual(visit(path,cookie=cookie)[0],200 if role=="admin" else 403)
        self.assertEqual(visit("/dashboard/data/overview")[0],401)
        self.assertEqual(visit("/dashboard/accounts","POST",{"action":"edit","id":1,"role":"admin"},
                               session("viewer"),ACTION)[0],403)
        self.assertEqual(visit("/dashboard/accounts","POST",{},session("admin"))[0],403)

    def test_generic_failure_and_machine_isolation(self):
        outcomes = [visit("/dashboard/session","POST",{"username":name,"password":"invalid"},
                          headers=ACTION) for name in ("unknown", "unknown' OR 'a'='a")]
        self.assertEqual(outcomes[0],outcomes[1])
        self.assertEqual(outcomes[0][0],401)
        names = ("INGEST_API_KEY","DEV_READ_API_KEY","DEV_MANAGE_API_KEY")
        for name in names:
            try:
                key = credential(name)
            except ValueError:
                continue
            self.assertEqual(visit("/api/v1/events",headers={"X-API-Key":key})[0],401)

    def test_dashboard_metrics_and_content(self):
        viewer = session("viewer")
        code, body = visit("/dashboard/data/overview",cookie=viewer)
        self.assertEqual(code,200)
        data=json.loads(body)
        self.assertEqual(sum(data["event_series"]),data["events"])
        self.assertEqual(sum(data["states"].values()),data["alerts"])
        for path in ("/dashboard","/dashboard/events","/dashboard/alerts","/dashboard/rules","/dashboard/status"):
            code, body = visit(path,cookie=viewer)
            self.assertEqual(code,200)
            self.assertNotIn(viewer.split("=",1)[1],body)
            self.assertNotIn(credential("INGEST_API_KEY"),body)

    def test_password_reset_change_and_expiry(self):
        import secrets
        from tests.identity_fixture import inside, CLEAN
        admin = session("admin")
        name = "qa-" + secrets.token_hex(8)
        initial, changed, reset = (secrets.token_urlsafe(32) for _ in range(3))
        self.addCleanup(inside,CLEAN,name)

        def login(password):
            conn = http.client.HTTPConnection("127.0.0.1", 8000,timeout=10)
            try:
                conn.request("POST","/dashboard/session",json.dumps(dict(username=name,password=password)),
                             {**ACTION,"Content-Type":"application/json"})
                response=conn.getresponse()
                cookie=response.getheader("Set-Cookie")
                response.read()
                return response.status, cookie.split(";",1)[0] if cookie else None
            finally:
                conn.close()

        def account(action, **fields):
            return visit("/dashboard/accounts","POST",dict(action=action,**fields),admin,ACTION)[0]

        self.assertEqual(account("create",username=name,password=initial,role="viewer"),200)
        import subprocess
        from tests.identity_fixture import COMPOSE
        uid = int(subprocess.check_output([*COMPOSE,"exec","-T","backend","python","-c",'''
from sqlalchemy import text
from app.database import SessionLocal
import sys
with SessionLocal() as db:
    row = db.execute(text("SELECT id,password_hash FROM users WHERE username=:name"), {"name":sys.argv[1]}).one()
    assert row.password_hash.startswith('$argon2id$')
    print(row.id)
''',name],text=True))
        code, first = login(initial)
        self.assertEqual(code,200)
        self.assertEqual(visit("/api/v1/events",cookie=first)[0],403)
        self.assertEqual(visit("/dashboard/accounts","POST",{"action":"password","current":initial,"password":changed},
                               first,ACTION)[0],200)
        self.assertEqual(visit("/api/v1/events",cookie=first)[0],401)
        self.assertEqual(login(initial)[0],401)
        code, second=login(changed)
        self.assertEqual(code,200)
        self.assertEqual(visit("/api/v1/events",cookie=second)[0],200)
        self.assertEqual(account("reset",id=uid,password=reset),200)
        self.assertEqual(visit("/api/v1/events",cookie=second)[0],401)
        code, third=login(reset)
        self.assertEqual(code,200)
        inside("""
import json,sys
from sqlalchemy import text
from app.database import SessionLocal
with SessionLocal.begin() as db:
    db.execute(text("UPDATE user_sessions SET idle_until=now() WHERE user_id=:id"), {"id":json.load(sys.stdin)})
""",uid)
        self.assertEqual(visit("/dashboard/profile",cookie=third)[0],401)
        self.assertEqual(account("edit",id=uid,active=False),200)
        self.assertEqual(login(reset)[0],401)

    def test_rule_configuration_authorization(self):
        payload = {"action":"rule","code":"CS-001","config":{"threshold":0,"window_seconds":300}}
        for role in ("viewer","analyst"):
            self.assertEqual(visit("/dashboard/accounts","POST",payload,session(role),ACTION)[0],403)
        self.assertEqual(visit("/dashboard/accounts","POST",payload,session("admin"),ACTION)[0],422)
        rules=json.loads(visit("/api/v1/detection-rules",cookie=session("admin"))[1])
        self.assertEqual(next(rule for rule in rules if rule["code"]=="CS-001")["config"]["threshold"],5)

"""Dashboard HTTP contract checks against the local stack."""
import http.client
import json
import subprocess
import unittest
from datetime import UTC, datetime
from uuid import uuid4

from agent.config import credential
from tests.identity_fixture import session
from test_phase3 import COMPOSE, FIXTURE_DB, request

ORIGIN = "http://127.0.0.1:8000"
ACTION = {"Origin": ORIGIN, "X-CS-Action": "dashboard"}


def visit(path, method="GET", data=None, cookie=None, headers=None):
    h = dict(headers or {})
    if cookie:
        h["Cookie"] = cookie
    if data is not None:
        h["Content-Type"] = "application/json"
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=12)
    try:
        conn.request(method, path, json.dumps(data).encode() if data is not None else None, h)
        r = conn.getresponse()
        return r.status, dict(r.getheaders()), r.read().decode()
    finally:
        conn.close()




class Dashboard(unittest.TestCase):
    def setUp(self):
        self.cookie = session("viewer")
        self.run = str(uuid4())
        self.source = "phase3-test-" + self.run
        self.sender = credential("INGEST_API_KEY")
        self.reader = self.cookie
        self.addCleanup(self.clean)

    def clean(self):
        out = subprocess.check_output([*COMPOSE, "exec", "-T", "backend", "python", "-c", FIXTURE_DB, "cleanup", self.run], text=True)
        self.assertEqual(int(out), 0)

    def insert(self, i, kind="authentication_failure"):
        e = dict(source=self.source, host="browser-fixture.example", source_event_id=str(i),
                 occurred_at=datetime.now(UTC).isoformat(), severity="info", event_type=kind,
                 username="demo-admin", source_ip="192.0.2.44", message="Synthetic literal <tag>",
                 raw_metadata={"record":"<tag>"})
        code, receipt = request("POST", key=self.sender, payload=e)
        self.assertEqual(code, 201)
        return receipt["id"]

    def test_metrics_pages_safe_text_and_filtering(self):
        def metrics():
            status, _, body=visit("/dashboard/data/overview?hours=24",cookie=self.cookie)
            self.assertEqual(status,200)
            return json.loads(body)
        before=metrics()
        ids=[self.insert(i) for i in range(3)]
        after=metrics()
        self.assertEqual((after["events"]-before["events"],after["alerts"]-before["alerts"]),(3,3))
        self.assertEqual(after["alerts"],sum(after["states"].values()))
        self.assertEqual(after["events"],sum(after["event_series"]))
        self.assertEqual(after["alerts"],sum(after["severity"].values()))
        self.assertEqual(after["rules"]["CS-003"]-before["rules"].get("CS-003",0),3)
        self.assertEqual(visit("/dashboard/data/overview?hours=200",cookie=self.cookie)[0],422)
        alerts=request("GET","/api/v1/alerts?source="+self.source,self.reader)[1]
        for segment,idxs in (("events",list(reversed(ids))),("alerts",[a["id"] for a in alerts])):
            base="/dashboard/"+segment+"?source="+self.source+"&limit=1"
            html=visit(base,cookie=self.cookie)[2]
            self.assertIn(f'/{segment}/{idxs[0]}"',html)
            self.assertNotIn(f'/{segment}/{idxs[1]}"',html)
            self.assertIn(f'/{segment}/{idxs[1]}"',visit(base+"&offset=1",cookie=self.cookie)[2])
            self.assertIn("No records match",visit(base+"&q=absent-phrase",cookie=self.cookie)[2])
        for path in ("/dashboard/events/"+str(ids[0]),"/dashboard/alerts/"+str(alerts[-1]["id"])):
            status,headers,html=visit(path,cookie=self.cookie)
            self.assertEqual(status,200)
            self.assertIn("&lt;tag&gt;",html)
            self.assertNotIn("<tag>",html)
            self.assertEqual(headers["cache-control"],"no-store")
            self.assertIn("frame-ancestors 'none'",headers["content-security-policy"])
        detail=visit("/dashboard/alerts/"+str(alerts[-1]["id"]),cookie=self.cookie)[2]
        self.assertIn(f'/dashboard/events/{ids[0]}"',detail)

    def test_analytics_and_exports(self):
        status,_,body=visit("/dashboard/data/analytics?hours=24",cookie=self.cookie)
        self.assertEqual(status,200)
        data=json.loads(body)
        for key in ("event_series","alert_series","rule_series","types","usernames","sources","states"):
            self.assertIn(key,data)
        status,_,html=visit("/dashboard/analytics",cookie=self.cookie)
        self.assertEqual(status,200)
        self.assertIn("Detection analytics",html)
        for path,column in (("/dashboard/events/export.csv","source_event_id"),
                            ("/dashboard/alerts/export.csv","rule")):
            status,headers,text=visit(path+"?source="+self.source,cookie=self.cookie)
            self.assertEqual(status,200)
            self.assertIn("text/csv",headers["content-type"])
            self.assertIn(column,text.splitlines()[0])

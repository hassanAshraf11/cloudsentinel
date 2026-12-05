"""Live Phase 3 contract tests. Run from the project root against the local stack."""
import http.client
import json
import subprocess
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from statistics import mean
from math import ceil
from unittest.mock import patch
from urllib.parse import urlencode
from uuid import uuid4

from tests.identity_fixture import session
from agent.config import credential, endpoint
from agent.generator import SCENARIOS, generate
from agent.sender import DeliveryError, submit

START = datetime(2026, 1, 1, tzinfo=UTC)
BASE = "/api/v1/events"
COMPOSE = ["docker", "compose", "--env-file", ".env", "-f", "deploy/docker-compose.yml"]
FIXTURE_DB = """
import sys
from uuid import UUID
from sqlalchemy import delete, func, select
from app.database import SessionLocal
from app.models import Alert, Event

action, run_id = sys.argv[1:]
source = "phase3-test-" + str(UUID(run_id))
with SessionLocal.begin() as db:
    if action == "cleanup":
        db.execute(delete(Alert).where(Alert.source == source))
        db.execute(delete(Event).where(Event.source == source))
    print(db.scalar(select(func.count()).select_from(Event).where(Event.source == source)))
"""


def request(method, path=BASE, key=None, payload=None, chunked=False):
    headers = {}
    if key and key.startswith("cs_dashboard="):
        headers.update(Cookie=key, Origin="http://127.0.0.1:8000", **{"X-CS-Action":"dashboard"})
    elif key is not None:
        headers["X-API-Key"] = key
    if payload is not None:
        headers["Content-Type"] = "application/json"
        if not isinstance(payload, bytes):
            payload = json.dumps(payload).encode()
        if chunked:
            payload = iter((payload[:1000], payload[1000:]))
    conn = http.client.HTTPConnection("127.0.0.1", 8000, timeout=12)
    try:
        conn.request(method, path, body=payload, headers=headers, encode_chunked=chunked)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


class Events(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sender = credential("INGEST_API_KEY")
        cls.reader = session("viewer")

    def setUp(self):
        self.run_id = str(uuid4())
        self.source = "phase3-test-" + self.run_id
        self.assertEqual(self.db("count"), 0)
        self.addCleanup(self.clean)
        self.event = next(generate("normal-auth", 1, self.source, self.run_id, START))

    def db(self, action):
        output = subprocess.check_output(
            [*COMPOSE, "exec", "-T", "backend", "python", "-c", FIXTURE_DB, action, self.run_id],
            text=True,
        )
        return int(output)

    def clean(self):
        self.assertEqual(self.db("cleanup"), 0)

    def page(self, **filters):
        return request("GET", BASE + "?" + urlencode({"source": self.source, **filters}), self.reader)

    def test_ingest_normalize_retrieve(self):
        data = dict(self.event, occurred_at="2026-01-01T05:30:00+05:30", host=" Demo.EXAMPLE ",
                    source_ip="2001:0db8::1", message="<literal log text>", raw_metadata={"nested": [True, 7]})
        status, receipt = request("POST", key=self.sender, payload=data)
        self.assertEqual((status, receipt["duplicate"]), (201, False))
        status, row = request("GET", f"{BASE}/{receipt['id']}", self.reader)
        self.assertEqual(status, 200)
        self.assertEqual(row["occurred_at"], "2026-01-01T00:00:00Z")
        self.assertTrue(row["received_at"].endswith("Z"))
        self.assertEqual((row["host"], row["source_ip"]), ("demo.example", "2001:db8::1"))
        self.assertEqual((row["message"], row["raw_metadata"]), (data["message"], data["raw_metadata"]))
        self.assertEqual(self.db("count"), 1)
        self.assertEqual(request("GET", BASE + "/9223372036854775807", self.reader)[0], 404)

    def test_authentication_and_key_separation(self):
        for key in (None, "invalid", self.reader):
            self.assertEqual(request("POST", key=key, payload=self.event)[0], 401)
        for key in (None, "invalid", self.sender):
            for path in (BASE, BASE + "/1"):
                self.assertEqual(request("GET", path, key)[0], 401)
        self.assertEqual(self.db("count"), 0)

    def test_validation(self):
        invalid = [
            {"occurred_at": "2026-01-01"}, {"occurred_at": "2026-02-30T00:00:00Z"},
            {"source_ip": "999.2.3.4"}, {"source_ip": "fe80::1%eth0"}, {"severity": "bogus"},
            {"event_type": "unknown"}, {"host": " "}, {"source_event_id": "a"*129},
            {"message": "x"*4097}, {"raw_metadata": {"value": "bad\x00text"}},
            {"raw_metadata": {"number": float("nan")}}, {"id": 4}, {"received_at": "yesterday"},
        ]
        for change in invalid:
            with self.subTest(field=next(iter(change))):
                self.assertEqual(request("POST", key=self.sender, payload={**self.event, **change})[0], 422)
        for field in ("source", "source_event_id", "occurred_at", "event_type", "severity", "host", "message"):
            data = self.event.copy()
            del data[field]
            self.assertEqual(request("POST", key=self.sender, payload=data)[0], 422)
        self.assertEqual(request("POST", key=self.sender, payload=b"{")[0], 422)
        self.assertEqual(self.db("count"), 0)

    def test_size_limit_including_chunked(self):
        for chunked in (False, True):
            status, _ = request("POST", key=self.sender, payload=b" " * 32769, chunked=chunked)
            self.assertEqual(status, 413)
        self.assertEqual(self.db("count"), 0)

    def test_duplicate_under_concurrent_submission(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(lambda _: request("POST", key=self.sender, payload=self.event), range(6)))
        self.assertEqual(sorted(status for status, _ in results), [200]*5 + [201])
        self.assertEqual(len({receipt["id"] for _, receipt in results}), 1)
        self.assertTrue(all(receipt["duplicate"] == (status == 200) for status, receipt in results))
        status, _ = request("POST", key=self.sender, payload={**self.event, "message": "later version"})
        self.assertEqual(status, 200)
        self.assertEqual(self.page()[1][0]["message"], self.event["message"])
        self.assertEqual(self.db("count"), 1)

    def test_filtering_and_pagination(self):
        ids = []
        for i in range(3):
            data = {**self.event, "source_event_id": str(i)}
            if i == 2:
                data.update(host="other.example", event_type="application_error", severity="high",
                            username="demo-other", source_ip="198.51.100.6", occurred_at="2026-01-02T00:00:00Z")
            status, item = request("POST", key=self.sender, payload=data)
            self.assertEqual(status, 201)
            ids.append(item["id"])
        for name, value in dict(host="OTHER.example", event_type="application_error", severity="high",
                                username="demo-other", source_ip="198.51.100.6", start="2026-01-02T00:00:00Z").items():
            self.assertEqual([r["id"] for r in self.page(**{name:value})[1]], ids[2:])
        self.assertEqual([r["id"] for r in self.page(end="2026-01-01T00:00:00Z")[1]], ids[1::-1])
        self.assertEqual([r["id"] for r in self.page(limit=1, offset=1)[1]], ids[1:2])
        self.assertEqual(self.page(source=self.source + "-absent")[1], [])
        for bad in ({"limit":101}, {"offset":-1}, {"start":"bad"}, {"start":"2026-01-02T00:00:00Z","end":"2026-01-01T00:00:00Z"}):
            self.assertEqual(self.page(**bad)[0], 422)

    def test_agent_all_scenarios(self):
        total = 0
        for name, cycle in SCENARIOS.items():
            records = list(generate(name, len(cycle), self.source, self.run_id, START))
            self.assertEqual(records, list(generate(name, len(cycle), self.source, self.run_id, START)))
            for event in records:
                self.assertEqual(submit(event, endpoint(), self.sender)[0], 201)
            total += len(cycle)
        self.assertEqual(self.db("count"), total)
        print(f"All {len(SCENARIOS)} scenarios delivered {total} events.")

    def test_500_synthetic_events(self):
        latencies = []
        accepted = rejected = 0
        begin = time.perf_counter()
        for event in generate("mixed", 500, self.source, self.run_id, START):
            before = time.perf_counter()
            status, _ = submit(event, endpoint(), self.sender)
            latencies.append(time.perf_counter() - before)
            accepted += status == 201
            rejected += status != 201
        elapsed = time.perf_counter() - begin
        stored = self.db("count")
        duplicate_status, receipt = submit(event, endpoint(), self.sender)
        after_replay = self.db("count")
        print(f"Submitted=500 accepted={accepted} rejected={rejected} stored={stored} "
              f"mean_ms={mean(latencies)*1000:.3f} p95_ms={sorted(latencies)[ceil(.95*len(latencies))-1]*1000:.3f} total_s={elapsed:.3f} "
              f"replay_http={duplicate_status} stored_after_replay={after_replay}")
        self.assertEqual((accepted, rejected, stored, duplicate_status, receipt["duplicate"], after_replay),
                         (500, 0, 500, 200, True, 500))


class AgentFailures(unittest.TestCase):
    def test_bounded_connection_retries(self):
        with patch("agent.sender.http.client.HTTPConnection") as conn:
            conn.return_value.request.side_effect = ConnectionRefusedError()
            waits = []
            with self.assertRaisesRegex(DeliveryError, "3 attempts"):
                submit({}, endpoint(), "test-placeholder", pause=waits.append)
            self.assertEqual(waits, [0.25, 0.5])
            self.assertEqual(conn.call_count, 3)

    def test_permanent_errors_and_transient_recovery(self):
        for status in (401, 413, 422):
            with patch("agent.sender.http.client.HTTPConnection") as conn:
                conn.return_value.getresponse.return_value.status = status
                with self.assertRaises(DeliveryError):
                    submit({}, endpoint(), "test-placeholder", pause=self.fail)
                self.assertEqual(conn.call_count, 1)
        with patch("agent.sender.http.client.HTTPConnection") as conn:
            from unittest.mock import Mock
            conn.return_value.getresponse.side_effect = [
                Mock(status=503), Mock(status=201, read=lambda _: b'{"id":1,"duplicate":false}'),
            ]
            waits = []
            self.assertEqual(submit({}, endpoint(), "test-placeholder", pause=waits.append)[0], 201)
            self.assertEqual(waits, [0.25])

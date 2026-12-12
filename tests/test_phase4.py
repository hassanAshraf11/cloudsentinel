"""Live HTTP evaluation and detection contracts. Uses a unique fixture source per test."""
import math
import subprocess
import time
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from statistics import mean
from urllib.parse import urlencode
from uuid import uuid4

from tests.identity_fixture import session
from agent.config import credential
from agent.generator import generate
from detection_dataset import FAIL, OK, START, cases, row
from test_phase3 import BASE, COMPOSE, FIXTURE_DB, request

ALERTS = "/api/v1/alerts"
CODES = [f"CS-{n:03}" for n in range(1, 12)]


class Detection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sender = credential("INGEST_API_KEY")
        cls.reader = session("viewer")
        cls.manager = session("analyst")

    def setUp(self):
        self.run_id = str(uuid4())
        self.source = "phase3-test-" + self.run_id
        self.counter = 0
        self.assertEqual(self.db("count"), 0)
        self.addCleanup(lambda: self.assertEqual(self.db("cleanup"), 0))

    def db(self, mode):
        return int(subprocess.check_output([*COMPOSE, "exec", "-T", "backend", "python", "-c", FIXTURE_DB,
                                            mode, self.run_id], text=True))

    def payload(self, host, fields):
        self.counter += 1
        return dict({"source": self.source, "source_event_id": str(self.counter), "host": host,
                     "username": "demo-user", "source_ip": "192.0.2.10", "message": "Synthetic evaluation",
                     "severity": "info"}, **fields)

    def send(self, host, fields):
        status, receipt = request("POST", BASE, self.sender, self.payload(host, fields))
        self.assertEqual(status, 201)
        return receipt["id"]

    def alerts(self, **filters):
        status, rows = request("GET", ALERTS + "?" + urlencode({"source": self.source, **filters}), self.reader)
        self.assertEqual(status, 200)
        return rows

    def test_labeled_evaluation(self):
        dataset = cases()
        expected, decisive_ids = {}, {}
        response_times = []
        started = time.perf_counter()
        for host, records, labels in dataset:
            ids = []
            for record in records:
                before = time.perf_counter()
                ids.append(self.send(host, record))
                response_times.append((time.perf_counter() - before)*1000)
            for code, index in labels.items():
                expected[host, code] = 1
                decisive_ids[host, code] = ids[index]
        elapsed = time.perf_counter() - started
        alerts = self.alerts(limit=100)
        actual = Counter((a["host"], a["rule"]) for a in alerts)
        missed = sum(1 for unit in expected if unit not in actual)
        unexpected = len(set(actual) - set(expected))
        duplicates = sum(n - 1 for n in actual.values())
        self.assertEqual((missed, unexpected, duplicates), (0, 0, 0))
        db_times = []
        for alert in alerts:
            key = (alert["host"], alert["rule"])
            eid = decisive_ids[key]
            status, event = request("GET", f"{BASE}/{eid}", self.reader)
            self.assertEqual(status, 200)
            duration = datetime.fromisoformat(alert["created_at"]) - datetime.fromisoformat(event["received_at"])
            db_times.append(duration.total_seconds()*1000)
        self.assertEqual(self.db("count"), len(response_times))
        units = len(dataset)*len(CODES)
        per_rule = [(c, sum(k[1]==c for k in expected), sum(a["rule"]==c for a in alerts)) for c in CODES]
        print(f"Data: cases={len(dataset)} units={units} submitted=accepted={len(response_times)} "
              f"expected/actual={per_rule} missed={missed} unexpected={unexpected} duplicates={duplicates}")
        print(f"Time: response_mean_ms={mean(response_times):.3f} response_p95_ms={sorted(response_times)[math.ceil(len(response_times)*.95)-1]:.3f} "
              f"db_detection_mean_ms={mean(db_times):.3f} db_detection_p95_ms={max(db_times):.3f} total_s={elapsed:.3f}")

    def test_late_failures_and_evidence(self):
        success = self.send("demo", row(OK, 300))
        failures = [self.send("demo", row(FAIL, t)) for t in (299, 298, 297, 296)]
        self.assertEqual(self.alerts(), [])
        failures.append(self.send("demo", row(FAIL, 0)))
        alerts = self.alerts()
        self.assertEqual(sorted(a["rule"] for a in alerts), ["CS-001", "CS-002"])
        for a in alerts:
            detail = request("GET", f"{ALERTS}/{a['id']}", self.reader)[1]
            ids = {e["id"] for e in detail["events"]}
            self.assertEqual(ids, set(failures + ([success] if a["rule"] == "CS-002" else [])))
            self.assertEqual(detail["evidence_count"], len(ids))
        for i in range(5):
            self.send("demo", row(FAIL, 900+i))
        self.assertEqual(len(self.alerts(rule="CS-001")), 2)

    def test_concurrent_threshold_and_retry(self):
        rows = [self.payload("concurrent", row(FAIL, i)) for i in range(8)]
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda e: request("POST", BASE, self.sender, e), rows))
        self.assertTrue(all(s == 201 for s, _ in results))
        self.assertEqual(request("POST", BASE, self.sender, rows[-1])[0], 200)
        alerts = self.alerts()
        self.assertEqual(len(alerts), 1)
        detail = request("GET", f"{ALERTS}/{alerts[0]['id']}", self.reader)[1]
        self.assertEqual({e["id"] for e in detail["events"]}, {r["id"] for _,r in results})

    def test_context_identity_and_metadata(self):
        for i in range(5):
            self.send(f"host-{i}", row(FAIL, username="Demo-Admin"))
        for i in range(4):
            self.send("isolated", row(FAIL, i, username=None))
        self.send("isolated", row(FAIL, 5, source_ip=None))
        self.send("isolated", row(OK, 6, username="other-user"))
        self.send("isolated", row("privilege_granted"))
        self.assertEqual(self.alerts(), [])
        for kind, metadata in [("user_created", {"privileged": "true"}), ("privilege_granted", {"authorization": True}),
                               ("service_stopped", {"service_name": []})]:
            self.assertEqual(request("POST", BASE, self.sender, self.payload("invalid", row(kind, raw_metadata=metadata)))[0], 422)

    def test_authorized_agent_scenario(self):
        for event in generate("privileged-creation", 2, self.source, self.run_id, START, "approved"):
            self.assertEqual(request("POST", BASE, self.sender, event)[0], 201)
        self.assertEqual(self.alerts(), [])

    def test_alert_api_and_lifecycle(self):
        for n in range(2):
            self.send("ui-test", row(FAIL, n, username="demo-admin"))
        rows = self.alerts(status="open", severity="medium", rule="CS-003", host="UI-TEST")
        self.assertEqual(len(rows), 2)
        self.assertGreater(rows[0]["id"], rows[1]["id"])
        self.assertEqual(self.alerts(limit=1, offset=1), rows[1:])
        self.assertEqual(self.alerts(start="2020-01-01T00:00:00Z", end="2020-01-02T00:00:00Z"), [])
        path = f"{ALERTS}/{rows[0]['id']}"
        for key, code in ((None,403), (self.reader,403), (self.sender,403)):
            self.assertEqual(request("PATCH", path, key, {"status":"acknowledged"})[0], code)
        for endpoint in (ALERTS, path, "/api/v1/detection-rules", "/api/v1/metrics/summary"):
            for key in (None, self.sender):
                self.assertEqual(request("GET", endpoint, key)[0], 401)
        self.assertEqual(request("POST", BASE, self.manager, {})[0], 401)
        self.assertEqual(request("GET", BASE, self.manager)[0], 200)
        for status, expected in [("resolved",409), ("bad",422), ("acknowledged",200), ("acknowledged",200),
                                 ("resolved",200), ("open",409)]:
            self.assertEqual(request("PATCH", path, self.manager, {"status":status})[0], expected)
        self.assertIsNotNone(self.alerts(status="resolved")[0]["resolved_at"])
        self.assertEqual(request("GET", ALERTS+"?limit=101", self.reader)[0], 422)
        self.assertEqual(request("GET", path+"?offset=1", self.reader)[1]["events"], [])
        rules = request("GET", "/api/v1/detection-rules", self.reader)[1]
        self.assertEqual([r["code"] for r in rules], CODES)
        metrics = request("GET", "/api/v1/metrics/summary", self.reader)[1]
        self.assertEqual(metrics["alerts"], sum(metrics["by_status"].values()))
        self.assertGreaterEqual(metrics["by_status"]["resolved"], 1)


class IsolatedConfiguration(unittest.TestCase):
    def test_maintenance_disabled_rules_and_recovery(self):
        with Path("tests/detection_transaction.py").open() as script:
            subprocess.run([*COMPOSE, "exec", "-T", "backend", "python", "-"], stdin=script, check=True)

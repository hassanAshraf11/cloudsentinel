"""Test representative Linux records through real ingestion and detection."""
from datetime import datetime, UTC
import subprocess
import unittest
from uuid import uuid4

from agent.config import credential
from agent.linux_records import normalize
from tests.identity_fixture import session
from tests.test_phase3 import COMPOSE, FIXTURE_DB, request


class NativeDetection(unittest.TestCase):
    def test_linux_evidence(self):
        run = str(uuid4())
        source = "phase3-test-" + run
        self.addCleanup(subprocess.check_output,
                        [*COMPOSE,"exec","-T","backend","python","-c",FIXTURE_DB,"cleanup",run])
        key = credential("INGEST_API_KEY")
        start = int(datetime.now(UTC).timestamp()) * 1000000 - 10000000
        fixtures = [("sshd","Failed password for demo-admin from 192.0.2.9 port 1234",{})]
        fixtures *= 5
        fixtures += [
            ("sshd","Accepted publickey for demo-admin from 192.0.2.9 port 1234",{}),
            ("useradd","new user: name=synthetic, UID=2000",{}),
            ("gpasswd","user root add 'synthetic' to group 'sudo'",{}),
            ("systemd","Stopped Audit Collector",dict(_PID="1",UNIT="audit-collector.service",
                MESSAGE_ID="9d1aaa27d60140bd96365438aad20286")),
        ]
        for index,(program,message,extra) in enumerate(fixtures):
            data = dict(__CURSOR=f"fixture-{index}",__REALTIME_TIMESTAMP=str(start+index*1000000),
                        _COMM=program,MESSAGE=message,**extra)
            event = normalize(data,source,"native-fixture.example",["audit-collector.service"],["demo-admin"])
            status,_ = request("POST",key=key,payload=event)
            self.assertEqual(status,201)
        self.assertEqual(request("POST",key=key,payload=event)[0],200)
        status, alerts = request("GET","/api/v1/alerts?source="+source,session("viewer"))
        self.assertEqual(status,200)
        from collections import Counter
        self.assertEqual(Counter(a["rule"] for a in alerts),{"CS-001":1,"CS-002":1,"CS-003":5,"CS-005":1})

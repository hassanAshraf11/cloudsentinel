"""Labeled scenario hosts, independent of the rule implementation.

Expected outcomes map rule code to the zero-based event that first makes it true.
"""
from datetime import UTC, datetime, timedelta

START = datetime(2026, 1, 1, tzinfo=UTC)
FAIL = "authentication_failure"
OK = "authentication_success"


def row(kind, second=0, **changes):
    return dict(event_type=kind, occurred_at=(START + timedelta(seconds=second)).isoformat(), **changes)


def cases():
    failures = [row(FAIL, i) for i in range(5)]
    return [
        ("normal", [row(OK)], {}),
        ("four", failures[:4], {}),
        ("ip-only", [row(FAIL, i, username=f"demo-{i}") for i in range(5)], {"CS-001": 4, "CS-011": 4}),
        ("account-only", [row(FAIL, i, source_ip=f"192.0.2.{i+1}") for i in range(5)], {"CS-001": 4, "CS-006": 4}),
        ("success-after", [*failures, row(OK, 5)], {"CS-001": 4, "CS-002": 5}),
        ("outside", [*failures[:4], row(FAIL, 301)], {}),
        ("privileged", [row(FAIL, username="demo-admin")], {"CS-003": 0}),
        ("ordinary-creation", [row("user_created", raw_metadata={"privileged": False, "authorization": "unexpected"})], {}),
        ("approved-grant", [row("privilege_granted", raw_metadata={"authorization": "approved"})], {}),
        ("unexpected-creation", [row("user_created", raw_metadata={"privileged": True, "authorization": "unexpected"})], {"CS-004": 0}),
        ("unexpected-grant", [row("privilege_granted", raw_metadata={"authorization": "unexpected"})], {"CS-004": 0}),
        ("critical-stop", [row("service_stopped", raw_metadata={"service_name": "audit-collector"})], {"CS-005": 0}),
        ("ordinary-stop", [row("service_stopped", raw_metadata={"service_name": "demo-preview"})], {}),
        ("new-source", [row(OK, 43200, username="demo-admin", source_ip="192.0.2.10"),
                        row(OK, 43201, username="demo-admin", source_ip="198.51.100.9")], {"CS-007": 1}),
        ("off-hours", [row(OK, 7200, username="demo-admin", source_ip="192.0.2.10")], {"CS-009": 0}),
        ("creation-burst", [row("user_created", 10+i, raw_metadata={"privileged": False, "authorization": "approved"}) for i in range(5)], {"CS-008": 4}),
        ("flapping", [row("service_stopped", i, raw_metadata={"service_name": "edge-proxy"}) for i in range(3)], {"CS-010": 2}),
        ("unidentified", [row(FAIL, i, username=None, source_ip=None) for i in range(5)], {}),
    ]

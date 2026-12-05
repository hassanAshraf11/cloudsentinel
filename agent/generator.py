"""Deterministic synthetic records only. No system log or account access."""
from datetime import UTC, datetime, timedelta
from uuid import NAMESPACE_URL, uuid5

# Each template defines type, severity, account, and a literal synthetic message.
TEMPLATES = {
    "login": ("authentication_success", "info", "demo-analyst", "Synthetic interactive login accepted"),
    "failure": ("authentication_failure", "medium", "demo-analyst", "Synthetic interactive login rejected"),
    "admin_failure": ("authentication_failure", "high", "demo-admin", "Synthetic privileged login rejected"),
    "new_admin": ("user_created", "high", "demo-new-admin", "Synthetic privileged account created"),
    "grant": ("privilege_granted", "high", "demo-new-admin", "Synthetic administrator role assigned"),
    "stop": ("service_stopped", "critical", None, "Synthetic audit collection service stopped"),
    "start": ("service_started", "info", None, "Synthetic audit collection service started"),
    "config": ("configuration_changed", "low", "demo-operator", "Synthetic logging setting changed"),
    "error": ("application_error", "medium", None, "Synthetic application task failed"),
}
SCENARIOS = {
    "normal-auth": ["login"],
    "repeated-failures": ["failure"] * 5,
    "success-after-failures": ["failure"] * 5 + ["login"],
    "privileged-failure": ["admin_failure"],
    "privileged-creation": ["new_admin", "grant"],
    "critical-service-stop": ["stop"],
    "mixed": ["login", "start", "failure", "config", "admin_failure", "new_admin", "grant", "error", "stop"],
}


def generate(scenario: str, count: int, source: str, run_id: str, start: datetime, authorization: str = "unexpected"):
    if start.utcoffset() is None:
        raise ValueError("Start time needs a UTC offset.")
    sequence = SCENARIOS[scenario]
    for index in range(count):
        kind = sequence[index % len(sequence)]
        event_type, severity, username, message = TEMPLATES[kind]
        metadata = {"synthetic": True, "scenario": scenario}
        if kind in ("new_admin", "grant"):
            metadata.update(privileged=True, authorization=authorization)
        if kind in ("stop", "start"):
            metadata["service_name"] = "audit-collector"
        yield {
            "source": source,
            "source_event_id": str(uuid5(NAMESPACE_URL, f"{run_id}/{scenario}/{index}")),
            "occurred_at": (start.astimezone(UTC) + timedelta(seconds=index)).isoformat(),
            "host": "demo-node.example", "event_type": event_type, "severity": severity,
            "username": username, "source_ip": "192.0.2.24" if username else None,
            "message": message, "raw_metadata": metadata,
        }

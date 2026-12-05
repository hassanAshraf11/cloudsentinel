"""Normalize selected native journal records without inferring authorization."""
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from ipaddress import ip_address
import re

SSH = re.compile(r"^(Accepted|Failed) [\w@.-]+ for (?:invalid user )?(\S+) from (\S+) port \d+")
SERVICE_IDS = {
    "39f53479d3a045ac8e11786248231fbf": "service_started",
    "9d1aaa27d60140bd96365438aad20286": "service_stopped",
}


def normalize(record, source, host, services, privileged):
    if not isinstance(record, dict):
        return None
    cursor, message = record.get("__CURSOR"), record.get("MESSAGE")
    if not isinstance(cursor, str) or not cursor or not isinstance(message, str) or not message:
        return None
    try:
        occurred = datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
            microseconds=int(record["__REALTIME_TIMESTAMP"]))
        message.encode("utf-8")
    except (KeyError, ValueError, TypeError, OverflowError):
        return None

    program = record.get("_COMM")
    username = address = None
    metadata = {}
    severity = "info"
    if program in ("sshd", "sshd-session"):
        match = SSH.match(message)
        if not match:
            return None
        result, username, address = match.groups()
        try:
            address = str(ip_address(address)) if "%" not in address else None
        except ValueError:
            address = None
        kind = "authentication_success" if result == "Accepted" else "authentication_failure"
        if result == "Failed":
            severity = "high" if username in privileged else "medium"
    elif program in ("useradd", "adduser"):
        match = re.match(r"^new user: name=([^,\s]+),", message)
        if not match:
            return None
        kind, username = "user_created", match[1]
    elif program in ("gpasswd", "usermod"):
        match = re.search(r"\badd ['\"]?([\w.-]+)['\"]? to (?:shadow )?group ['\"]?([\w.-]+)", message)
        if not match or match[2] not in ("sudo", "wheel"):
            return None
        kind, username = "privilege_granted", match[1]
        metadata = {"group": match[2]}
    elif record.get("_PID") == "1" and isinstance(record.get("MESSAGE_ID"), str):
        kind = SERVICE_IDS.get(record["MESSAGE_ID"])
        unit = record.get("UNIT")
        if kind is None or not isinstance(unit, str) or unit not in services:
            return None
        metadata = {"service_name": unit.removesuffix(".service")}
    else:
        return None
    if username and (len(username) > 128 or "\0" in username):
        username = None
    if isinstance(program, str):
        metadata["program"] = program
    if isinstance(record.get("_HOSTNAME"), str):
        metadata["journal_hostname"] = record["_HOSTNAME"][:253].replace("\0", "")
    if len(message) > 4096:
        metadata["message_truncated"] = True
    return dict(source=source, host=host, source_event_id=sha256(cursor.encode()).hexdigest(),
                occurred_at=occurred.isoformat(), event_type=kind, severity=severity,
                username=username, source_ip=address, message=message.replace("\0", "�")[:4096],
                raw_metadata=metadata)


AUTH_LINE = re.compile(r"^(\S+) (\S+) ([\w-]+)(?:\[\d+\])?: (.*)$")


def auth_record(line, cursor):
    """Parse RFC3339 rsyslog records with an explicit timezone."""
    match = AUTH_LINE.fullmatch(line.rstrip("\r\n"))
    if not match:
        return None
    stamp, hostname, program, message = match.groups()
    try:
        timestamp = datetime.fromisoformat(stamp)
        if timestamp.utcoffset() is None:
            return None
        delta = timestamp - datetime(1970, 1, 1, tzinfo=UTC)
        micros = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
    except (ValueError, OverflowError):
        return None
    return {"__CURSOR":cursor,"__REALTIME_TIMESTAMP":micros,"_HOSTNAME":hostname,
            "_COMM":program,"MESSAGE":message}

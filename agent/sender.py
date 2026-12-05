"""Send synthetic events using only the Python standard library."""
import argparse
import http.client
import json
import math
import sys
import time
from datetime import UTC, datetime
from uuid import uuid4

from agent.config import credential, endpoint
from agent.generator import SCENARIOS, generate

TRANSIENT = {408, 429, 500, 502, 503, 504}


class DeliveryError(Exception):
    pass


def submit(event, url, key, attempts=3, pause=time.sleep):
    if not 1 <= attempts <= 3:
        raise ValueError("Expected 1 to 3 attempts.")
    body = json.dumps(event, allow_nan=False).encode()
    headers = {"Content-Type": "application/json", "X-API-Key": key}
    for attempt in range(attempts):
        conn = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=5)
        try:
            conn.request("POST", url.path, body, headers)
            response = conn.getresponse()
            status = response.status
            if status in (200, 201):
                receipt = json.loads(response.read(1024))
                if (not isinstance(receipt, dict) or type(receipt.get("id")) is not int
                        or receipt.get("duplicate") is not (status == 200)):
                    raise DeliveryError("Invalid ingestion receipt.")
                return status, receipt
            if status not in TRANSIENT:
                raise DeliveryError(f"Ingestion rejected the event (HTTP {status}).")
            failure = f"HTTP {status}"
        except (OSError, http.client.HTTPException):
            failure = "connection failure"
        except (ValueError, UnicodeError):
            raise DeliveryError("Invalid ingestion receipt.") from None
        finally:
            conn.close()
        if attempt + 1 < attempts:
            pause(0.25 * 2**attempt)
    raise DeliveryError(f"Delivery failed after {attempts} attempts ({failure}).")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", choices=SCENARIOS, default="mixed")
    parser.add_argument("--count", type=int, help="Default: one complete scenario cycle")
    parser.add_argument("--interval", type=float, default=0)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--source", default="synthetic-agent")
    parser.add_argument("--authorization", choices=("approved", "unexpected"), default="unexpected",
                        help="Synthetic authorization context for privilege changes")
    parser.add_argument("--start", help="ISO timestamp with UTC offset")
    args = parser.parse_args()
    count = len(SCENARIOS[args.scenario]) if args.count is None else args.count
    if not 1 <= count <= 100000 or not math.isfinite(args.interval) or not 0 <= args.interval <= 3600:
        parser.error("Use a count of 1–100000 and an interval of 0–3600 seconds.")
    try:
        start = datetime.fromisoformat(args.start) if args.start else datetime.now(UTC)
        url, key = endpoint(), credential("INGEST_API_KEY")
        accepted = duplicates = 0
        events = generate(args.scenario, count, args.source, args.run_id or str(uuid4()), start, args.authorization)
        for index, event in enumerate(events):
            status, _ = submit(event, url, key)
            accepted += status == 201
            duplicates += status == 200
            if index + 1 < count and args.interval:
                time.sleep(args.interval)
        print(f"Accepted={accepted} duplicates={duplicates}")
    except DeliveryError as error:
        print(error, file=sys.stderr)
        return 1
    except (ValueError, OSError, OverflowError):
        print("Invalid agent configuration or event range.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

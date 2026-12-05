# Phase 3 verification and API contract

## Local ingestion contract

All routes below are on `http://127.0.0.1:8000`. Send one UTF-8 JSON object per POST with `Content-Type: application/json`. The API authenticates before reading the request stream, caps the accumulated body at 32 KiB, and validates before opening the write transaction.

| Field | Contract |
| --- | --- |
| `id` | Database-generated positive integer. Response only. |
| `source_event_id`, `source` | Required nonblank strings, up to 128 characters each. Whitespace at the ends is removed. Their case-sensitive pair identifies a source event. |
| `occurred_at` | Required ISO timestamp with date, `T`, seconds, an optional 1–6 digit fractional part, and `Z` or a numeric offset such as `+02:00`. Converted to UTC. |
| `host` | Required nonblank label, trimmed and lowercased, up to 253 characters. |
| `event_type` | One of `authentication_success`, `authentication_failure`, `user_created`, `privilege_granted`, `service_started`, `service_stopped`, `configuration_changed`, `application_error`. |
| `severity` | One of `info`, `low`, `medium`, `high`, `critical`. |
| `username` | Optional nonblank synthetic account label, up to 128 characters. Defaults to null. |
| `source_ip` | Optional IPv4 or IPv6 address without a zone or prefix, stored as PostgreSQL INET. Defaults to null. |
| `message` | Required text of 1–4096 characters. Stored as data, including literal markup. |
| `raw_metadata` | Optional JSON object, default `{}`. Supports JSON scalars, arrays and nested objects to eight levels below the root. Rejects non-finite numbers, NUL characters and invalid Unicode. |
| `received_at` | Server-generated UTC ingestion timestamp. Response only. |

Unknown input fields are rejected. Host and severity may be null when reading older Phase 2 rows. The new migration preserves those rows without inferring facts about their origin.

## Authentication and responses

| Operation | Credential in `X-API-Key` | Result |
| --- | --- | --- |
| `POST /api/v1/events` | `INGEST_API_KEY` | 201 for a new event. 200 with the existing ID and `duplicate: true` when the identity already exists. |
| `GET /api/v1/events` | `DEV_READ_API_KEY` | 200 and an array of matching events, including an empty array for no matches. |
| `GET /api/v1/events/{event_id}` | `DEV_READ_API_KEY` | 200 with the stored event or 404 for an absent ID. |
| `GET /health`, `GET /api/v1/health` | None | Process liveness and database readiness. |

The two generated API keys and database passwords are distinct. A constant-time comparison checks the key for the requested operation. Missing, invalid or wrong-role credentials return 401. Malformed and invalid event data returns 422, an oversized body returns 413 and an unsupported media type returns 415. Database errors return a generic 503. Error bodies contain an error code and message.

An atomic PostgreSQL insert uses the existing unique constraint. The first committed record for a source identity wins, even when two submissions race. A valid later submission with changed content returns the original ID and leaves the stored event intact. Receipts include only the ID and duplicate flag.

### Example requests

These illustrative HTTP excerpts use placeholder credentials and example IDs.

```http
POST /api/v1/events HTTP/1.1
Host: 127.0.0.1:8000
Content-Type: application/json
X-API-Key: <INGEST_API_KEY>

{"source":"demo-lab","source_event_id":"login-001","occurred_at":"2026-01-01T11:00:00+02:00","host":"LAB.EXAMPLE","event_type":"authentication_success","severity":"info","username":"demo-analyst","source_ip":"192.0.2.24","message":"Synthetic login accepted","raw_metadata":{"synthetic":true}}
```

A first submission could return HTTP 201 with `{"id":42,"duplicate":false}`. Repeating it would return HTTP 200 with `{"id":42,"duplicate":true}`.

```http
GET /api/v1/events/42 HTTP/1.1
Host: 127.0.0.1:8000
X-API-Key: <DEV_READ_API_KEY>
```

```json
{
  "id": 42, "source_event_id": "login-001", "source": "demo-lab",
  "occurred_at": "2026-01-01T09:00:00Z", "received_at": "2026-01-01T09:00:01Z",
  "host": "lab.example", "event_type": "authentication_success", "severity": "info",
  "username": "demo-analyst", "source_ip": "192.0.2.24",
  "message": "Synthetic login accepted", "raw_metadata": {"synthetic": true}
}
```

```http
GET /api/v1/events?source=demo-lab&host=lab.example&severity=info&limit=25&offset=0 HTTP/1.1
Host: 127.0.0.1:8000
X-API-Key: <DEV_READ_API_KEY>
```

The list endpoint combines exact matches for `source`, `host`, `event_type`, `severity`, `username` and `source_ip` with inclusive `start` and `end` bounds on `occurred_at`. Timestamp query values use the same format as ingestion. Percent-encode a positive offset's plus sign as `%2B`. Results sort by occurrence time descending, then ID descending. The default page size is 50, the allowed range is 1–100, and offsets range from 0–100000.

## Agent and verification commands

Run from the project root against the local Compose stack.

```bash
python3 -B -m agent.sender --scenario success-after-failures --count 4
python3 -B -m unittest discover -s tests -p test_phase3.py -v
bash tests/verify-foundation.sh
```

The seven scenario names are `normal-auth`, `repeated-failures`, `success-after-failures`, `privileged-failure`, `privileged-creation`, `critical-service-stop` and `mixed`. Each sequence generates records only. The [agent guide](../agent/README.md) covers source identity, deterministic timestamps, pacing, backoff and configurable counts. The restart verification briefly interrupts the local services.

## Observed results

The final Phase 3 suite passed all 10 test methods in 36.033 seconds. The independent foundation and restart script also exited successfully.

| Sequential 500-event test | Observed |
| --- | ---: |
| Submitted | 500 |
| Accepted with HTTP 201 | 500 |
| Rejected | 0 |
| Stored, independently counted in PostgreSQL | 500 |
| Mean response time | 10.433 ms |
| Total processing time for the submission loop | 5.267 s |
| Separate replay after timing | HTTP 200, duplicate true |
| Stored after replay | 500 |

The timer covers generation and sequential submissions. The per-request mean covers the agent call through receipt processing. The database count, replay and fixture cleanup were outside the timed interval.

- All seven scenario cycles delivered 22 additional synthetic records. These were measured separately from the 500-event run.
- Six concurrent deliveries of the same identity produced one 201, five 200 responses, one ID and one row. A later submission with a different message preserved the original message.
- Validation cases covered missing fields, unknown and server-owned fields, invalid timestamps, IPs and severities, excessive lengths, malformed JSON, invalid metadata and both fixed-length and chunked oversized bodies.
- Read checks covered UTC conversion, canonical IPv6 and host representation, exact filters, inclusive time ranges, pagination tie-breaking, bounds, empty results and a missing ID. Both operations rejected missing, invalid and wrong-role keys.
- Agent transport tests simulated a refused connection and a transient 503. Retries stopped at three attempts on repeated connection failure. HTTP 401, 413 and 422 each stopped after the first attempt.
- API-ingested event ID `537` survived a PostgreSQL stop/start and backend restart with its normalized time, host, severity and metadata intact. The recovery check returned 200 for liveness and 503 for readiness during the outage.
- Alembic reported `0002_event_fields (head)` and no pending schema differences. PostgreSQL used UTC and the application connected as the non-superuser `cloudsentinel_app`.
- Both containers ended healthy. Docker reported only `127.0.0.1:8000` published, no database host bindings, an internal-only database network and the existing named data volume. Backend UID/GID was 10001:10001, with all capabilities dropped and privilege escalation disabled.
- Cleanup checked for an empty test source before insertion and verified zero remaining rows for each generated source. The separate restart test removed its exact source/marker pair. The four independent secrets were confined to the private mode-0600 `.env` among project files and did not appear in the current project container logs.

Compose reported that the optional Bake builder was unavailable. Its existing Docker builder completed both builds using the cached dependency layers. No additional packages were installed.

## Limits of this phase

The development read key grants read access to all stored events. The shared ingestion key trusts senders to choose a source label. There is no per-source or per-analyst authorization yet. Offset pagination has a deterministic sort order, but concurrent inserts between page requests can shift results. The sender retries within a run and has no disk-backed delivery queue. This benchmark uses one sequential loopback sender and synthetic data. It measures local end-to-end delivery latency, including encoding, HTTP and the database commit. It does not establish production throughput or concurrency limits.

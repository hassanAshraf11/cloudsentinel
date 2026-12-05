# CloudSentinel architecture

## Local foundation

The Compose project `cloudsentinel` has two services. The browser or a local CLI reaches FastAPI through the loopback interface. The backend reaches PostgreSQL by its service name on the internal network.

```text
Host 127.0.0.1:8000 -> backend:8000 (Uvicorn / FastAPI)
                            |
                       private internal network
                            |
                         db:5432 -> cloudsentinel_pgdata
```

Only the backend joins the project frontend bridge used for port publishing. PostgreSQL joins only `cloudsentinel_private`, which has Docker's internal flag set. The database has no published port. The backend runs as UID 10001 with Linux capabilities dropped and privilege escalation disabled. PostgreSQL bootstraps a separate application role with schema creation rights for Alembic. The backend receives that role's password plus the separate machine ingestion key. An administrator with access to the Docker daemon can inspect container environments.

## Backend responsibilities

| Module | Responsibility |
| --- | --- |
| `app/main.py` | Configure FastAPI, install routes and exception handlers, dispose of the engine on shutdown |
| `app/config.py` | Validate environment settings using Pydantic Settings and build a structured connection URL |
| `app/database.py` | Own the engine, session factory and request-scoped session cleanup |
| `app/models.py` | Define typed SQLAlchemy models, relationships, constraints and lookup indexes |
| `app/auth.py` | Verify sender, reader and management credentials with constant-time comparison |
| `app/detection/registry.py`, `configure.py` | Register and seed rule definitions, validate operator settings and preserve overrides |
| `app/detection/engine.py`, `rules.py`, `correlation.py` | Serialize each context, dispatch applicable rules and query occurrence-time history |
| `app/detection/incidents.py` | Select or create an incident and insert unique evidence links |
| `app/alert_api.py` | Filter alerts, page evidence, validate status changes and summarize metrics |
| `app/events.py`, `app/event_schemas.py` | Bound streamed JSON, validate and normalize events, handle retry identities, filter and paginate reads |
| `agent/` | Generate synthetic scenario records and deliver them with bounded retries |
| `app/schemas.py` | Define public health and error response formats |
| `app/health.py`, `app/errors.py` | Separate process liveness from database readiness and return structured client errors |
| `migrations/` | Apply versioned schema changes using the application role before serving requests |

## PostgreSQL schema

Entity IDs are database-generated big integers. All event, receipt and creation times use PostgreSQL `timestamp with time zone`. Database and application sessions use UTC.

| Table | Keys, relationships and lookup behavior |
| --- | --- |
| `users` | Primary key `id`, unique username, password hash and creation time. Removing a user clears the optional alert assignee. |
| `events` | Primary key `id`, unique pair `(source, source_event_id)` for source retries. Stores type, message, occurrence and receipt times, normalized host, severity, optional username and INET address, and JSONB metadata. Indexes support time, type/time and host lookups. |
| `detection_rules` | Primary key `id`, unique rule code, description, enabled flag and creation time. A referenced rule must be retained. |
| `alerts` | Primary key `id`, required rule FK and optional assignee FK, both indexed. Database checks constrain severity and workflow status. The status/time index supports analyst queues. |
| `alert_events` | Composite primary key `(alert_id, event_id)` makes each evidence link unique. A reverse index supports lookups by event. Removing an alert removes its links. Referenced events are protected from deletion. |

Alembic uses a separate `alembic_version` bookkeeping table. Revision `0002_event_fields` extends `0001_foundation`. Revision `0003_detection` adds rule settings, alert investigation context, resolution time and indexes for scoped history and incident lookup. Existing rows retain their original event type, nullable host/severity and empty metadata when the source supplied none. The migration and the ORM models describe the same schema. Verification compares them against the running database.

## Event pipeline

1. The agent submits one synthetic JSON event with a stable source event ID and a sender key. The API authenticates before reading the body and enforces a 32 KiB streaming limit.
2. Pydantic validates identifiers, timestamps, IP addresses, event type, severity and metadata. The handler obtains the source/host transaction lock and attempts a parameterized insert using the source identity constraint. The first committed event wins. Authenticated readers can retrieve by ID or query with an occurrence-time range and exact-match filters.
3. A new insert evaluates enabled rules in the same transaction. Occurrence-time queries find matching failures and reconsider affected endpoints for late arrivals. Alert creation, deduplication and evidence linking finish before commit. On failure the sender can retry the entire event. The [rule guide](detection-rules.md) specifies incident boundaries and late-event behavior.
4. FastAPI serves Jinja2 views and local static assets under `/dashboard`. A dashboard session can call the protected aggregate endpoint or read HTML generated with the existing event, alert and evidence queries. Alert mutations additionally require an administrator or analyst role and same-origin CSRF checks. The existing state transition transaction is shared with the API. Browser credentials and API credentials are separate.
5. In a separately approved cloud phase, Nginx will terminate HTTPS on a VM in front of the application. Private database access, backups and recovery will be verified there.

Use synthetic account names and event details in fixtures. The API stores messages as untrusted data. Jinja2 autoescaping and DOM text rendering keep event text inert. Keep credentials and captured logs outside build contexts.

## Dashboard boundary

The backend mounts the project `dashboard/` directory read-only. PostgreSQL stores session digests and deadlines and links them to individual accounts. The application resolves permissions from the current role and active state. Sensitive mutations write audit rows. The browser receives no service keys. Overview polls database aggregates over bounded time ranges and serializes refresh requests. See the [dashboard guide](dashboard-guide.md) for the access contract and metric definitions.

## Operation and verification

The backend publishes one loopback port and PostgreSQL uses an internal-only network. During a database outage the API returned HTTP 200 for liveness and HTTP 503 for readiness.

The [local run instructions](../README.md) cover startup, shutdown, health endpoints and migrations. The [Phase 2 report](phase-2-verification.md) records foundation results. The [Phase 3 report](phase-3-verification.md) documents the event contract, performance and security checks. The [Phase 4 report](phase-4-verification.md) records detection and workflow results.

Phase 6 introduces the users, persistent sessions and audit relationships described in the [authentication guide](authentication.md).

## Linux collection

The Linux agent reads journal JSON or an explicitly zoned authentication file. SQLite atomically stores one pending event with its checkpoint and preserves it across delivery failures. The ingestion API still deduplicates receipts by source identity. Future VM connectivity uses an ingestion-only TLS boundary. See the [collector guide](linux-agent-guide.md).

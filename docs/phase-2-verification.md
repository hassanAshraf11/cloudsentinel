# Phase 2 verification

Verified locally on 30 November 2026 using Docker Engine 29.1.3 and Compose 2.40.3. The final run of `bash tests/verify-foundation.sh` exited with status 0.

| Check | Observed result |
| --- | --- |
| Configuration and startup | Compose configuration validated, the backend image built, and the official PostgreSQL 16 image initialized a fresh dedicated volume. Both services reached healthy status. |
| Runtime | Python 3.12.16, PostgreSQL 16.16, FastAPI 0.128.0, Uvicorn 0.40.0, SQLAlchemy 2.0.46, Pydantic 2.12.5, pydantic-settings 2.12.0, Alembic 1.18.3 and psycopg with binary driver 3.3.2. `pip check` found no broken requirements. |
| Liveness and readiness | `GET /health` returned 200 with `{"status":"ok"}`. `GET /api/v1/health` returned 200 with `{"status":"ok","database":"connected"}`. |
| Failure and recovery | With PostgreSQL stopped, liveness returned 200 and readiness returned 503 with error code `database_unavailable`. Both returned 200 after recovery. |
| API surface | Swagger documentation and the OpenAPI schema returned 200. The schema listed exactly the two health paths. An unimplemented event path returned a structured 404. |
| Migration | `alembic current --check-heads` reported `0001_foundation (head)`. `alembic check` reported `No new upgrade operations detected.` |
| Schema | Inspected `users`, `events`, `detection_rules`, `alerts`, `alert_events` and the separate Alembic bookkeeping table. PostgreSQL reported four foreign keys, both alert check constraints and five timezone-aware timestamp columns. The application session reported UTC. |
| Persistence | Inserted synthetic event ID `2` with marker `d3963d88-8938-414c-82c0-b39fa0ba31b5`. Stopped and started PostgreSQL, restarted the backend and recovered the same ID, marker and message. Cleaned up the fixture. The final event count was zero. |
| Exposure and storage | Docker reported only `127.0.0.1:8000->8000/tcp` on the backend. The host socket check confirmed a loopback listener. PostgreSQL had no host bindings, joined only the internal `cloudsentinel_private` network and used the named `cloudsentinel_pgdata` volume. |
| Identity and secrets | Backend UID 10001. Database login `cloudsentinel_app` is a non-superuser. The two distinct generated passwords appeared only in the project `.env` among project files. Its permissions were 0600. |
| Final state | `cloudsentinel-backend-1` and `cloudsentinel-db-1` were both running and healthy. |

The first verification run was interrupted by editing the shell script while it was executing. Its recovery handler restored the services and cleaned up its fixture. The final uninterrupted run produced the persistence evidence above.

All project file modifications were made inside `/home/sons/sons/uni/cloud/CloudSentinel`. No Git operations were performed. Docker mutations targeted the CloudSentinel stack and its required image downloads. No unrelated project resources were modified, no host packages were installed and no cloud resources were provisioned.

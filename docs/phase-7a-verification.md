# Phase 7A verification

## Dependencies

FastAPI was upgraded from 0.128.0 to **0.165.0**, and Starlette from 0.50.0 to **1.10.0** with an explicit pin. FastAPI's published metadata permits Starlette versions at or above 1.6.0. Pip resolved the pair inside the existing image and reported no broken requirements. No database migration was necessary. Alembic stayed at `0004_identity` and found no schema drift.

The repeat OSV query checked **32 package/version pairs** from the installed Python runtime and the three tracked vendored frontend dependencies. It returned **zero advisory records**, including zero for FastAPI and Starlette. This covers advisories returned for those package versions at scan time. It excludes the OS base image, Python interpreter and browser binaries.

## Tests

- All **30 automated tests** passed in 77.578 seconds. Six standalone collector checks covered OpenSSH and RFC3339 samples, IPv4 and IPv6, UTC normalization, malformed and missing input, checkpoint recovery, one-record buffer limits, retry and redacted error output.
- The live Linux test sent nine representative journal records to the actual ingestion API. The replay returned 200. The backend produced one CS-001, one CS-002, five CS-003 and one CS-005 alert. It produced no CS-004 alert from an unclassified privilege assignment.
- The 500-event ingestion regression stored all 500 records. A replay left the count at 500. The labeled detection regression returned eight expected alerts with no missed, unexpected or duplicate alerts.
- The foundation test recovered alert 2131 and its evidence event 5823 after the controlled restart of CloudSentinel services. Backend liveness returned 200 and readiness returned 503 during the database outage. Both returned 200 after recovery.

The collector was exercised with fixtures and a live backend. No host authentication logs were read, and no actual SSH failure, account change or host service stop was generated. The Ubuntu VM setup and HTTPS route remain unprovisioned.

## Changes

Added `agent/linux_agent.py`, `agent/linux_records.py`, Linux collector unit and live tests, a future systemd service and environment template under `deploy/linux-agent/`, and the [collector guide](linux-agent-guide.md) and [future VM procedure](vm-lab-setup.md). Updated the backend dependency pins, README, architecture and roadmap. The identity browser test now captures screenshots only when explicitly requested.

The journal is the normal source. File mode requires zoned RFC3339 lines and operator handling of rotated files. Native Linux privilege records have no inherent authorization decision. Long interruptions can exceed the source journal's retention. The one-event SQLite buffer preserves an accepted-for-delivery record and provides backpressure to the source reader.

Both Chromium suites passed. They exercised individual sign-in, user creation, profile, audit log, logout, overview refresh recovery, escaped log content, alerts, analyst transitions and mobile navigation. Final checks confirmed one active permanent administrator, 140 events and six alerts under the retained demo source, and both containers healthy. The backend remains loopback-only and PostgreSQL has no published host port. All project edits stayed inside the authorized directory. No Git operations were performed.

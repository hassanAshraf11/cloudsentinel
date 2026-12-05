# Implementation roadmap

Development proceeds locally with synthetic security events. Phase 7A is the current stopping point. Begin VM or cloud deployment only after explicit approval.

| Phase | Deliverables | Completion check |
| --- | --- | --- |
| 1 · Environment and scaffold | Inspect Ubuntu, Python, Git and container tooling. Create the directory layout, configuration example and design documents. | Verify all six directories and documentation files, confirm that the configuration example contains no credentials and report missing tools. |
| 2 · Local foundation | Define project dependencies, FastAPI settings and a health endpoint. Add private PostgreSQL 16 storage, SQLAlchemy, a baseline Alembic migration and local Compose configuration. | Start locally, confirm health on loopback, apply migrations to an empty database and verify that stored data survives a container restart. |
| 3 · Synthetic ingestion | Build the synthetic sender, authenticated ingestion endpoint, canonical event model and persistence path. | Accept a valid synthetic event, reject malformed and unauthorized input, normalize timestamps and verify that retrying a submission preserves one record. |
| 4 · Rule-based detection | Implement explicit thresholds and time windows. Store alert severity, reason and supporting event IDs. | Replay synthetic cases below, at and outside a threshold. Confirm the expected alerts and check replay and concurrent delivery for duplicates. |
| 5 · Analyst dashboard | Add temporary local dashboard sessions, event filters, alert evidence, charts and status changes using HTML, Bootstrap, JavaScript and Chart.js. | An analyst can locate a synthetic alert, inspect its events and acknowledge it. Unauthenticated requests to protected data are rejected. |
| 6 · Analyst authentication and local integration | Replace temporary dashboard access with analyst authentication and role-based access, exercise the entire Compose stack, record synthetic demo scenarios and document local operation. | Reproduce a known alert from a clean setup, verify restart persistence and demonstrate that only the intended loopback port is published. |
| 7A · Linux collection and dependencies | Add restartable Linux collection, remediate Starlette advisories and document future VM setup. | Verify native-format fixtures, runtime regression tests and dependency audit. |
| 7B · Cloud VM deployment | After approval, provision a VM, configure Nginx and HTTPS, restrict network access and document backup and recovery. | Verify TLS, private database access and recovery from a backup, then run the synthetic demonstration. |

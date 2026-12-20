# Implementation roadmap

Development began locally with synthetic security events. Phases 7B and 7C have now been completed in the lab VM (see `phase-7b-vm-deployment.md`). Phase 8 (public cloud) is planned, not started.

| Phase | Deliverables | Completion check |
| --- | --- | --- |
| 1 · Environment and scaffold | Inspect Ubuntu, Python, Git and container tooling. Create the directory layout, configuration example and design documents. | Verify all six directories and documentation files, confirm that the configuration example contains no credentials and report missing tools. |
| 2 · Local foundation | Define project dependencies, FastAPI settings and a health endpoint. Add private PostgreSQL 16 storage, SQLAlchemy, a baseline Alembic migration and local Compose configuration. | Start locally, confirm health on loopback, apply migrations to an empty database and verify that stored data survives a container restart. |
| 3 · Synthetic ingestion | Build the synthetic sender, authenticated ingestion endpoint, canonical event model and persistence path. | Accept a valid synthetic event, reject malformed and unauthorized input, normalize timestamps and verify that retrying a submission preserves one record. |
| 4 · Rule-based detection | Implement explicit thresholds and time windows. Store alert severity, reason and supporting event IDs. | Replay synthetic cases below, at and outside a threshold. Confirm the expected alerts and check replay and concurrent delivery for duplicates. |
| 5 · Analyst dashboard | Add temporary local dashboard sessions, event filters, alert evidence, charts and status changes using HTML, Bootstrap, JavaScript and Chart.js. | An analyst can locate a synthetic alert, inspect its events and acknowledge it. Unauthenticated requests to protected data are rejected. |
| 6 · Analyst authentication and local integration | Replace temporary dashboard access with analyst authentication and role-based access, exercise the entire Compose stack, record synthetic demo scenarios and document local operation. | Reproduce a known alert from a clean setup, verify restart persistence and demonstrate that only the intended loopback port is published. |
| 7A · Linux collection and dependencies | Add restartable Linux collection, remediate Starlette advisories and document future VM setup. | Verify native-format fixtures, runtime regression tests and dependency audit. |
| 7B · VM deployment | Completed — entire stack in the VirtualBox VM, nginx TLS reverse proxy, POST-only ingestion route, private database, backup timer. | HTTPS reachable from host, database unpublished, backup created, full reboot persistence verified. |
| 7C · Real VM validation | Completed for CS-001/002/003 using real SSH events from the VM journal; CS-004/005 remain synthetic-only. | Real alerts with evidence in the dashboard after host-generated logins. |
| 8 · Public cloud | Planned, not started. | Requires explicit provider/cost approval, production CA certificate, firewall hardening and restore drill. |
| 9 · Dashboard and detection upgrade | Completed — 11 rules, analytics page, CSV export, saved views, auto-refresh and modern SOC theme. | 24 phase tests + 7 agent tests + foundation script passed; browser walkthrough clean. |
| 10 · Architecture rebuild | Completed — layered backend (`domain/repositories/services/api`), React + TypeScript SPA, nginx static hosting, same PostgreSQL schema. | Data preserved; all tests passed; SPA walkthrough clean. See `architecture-v2.md`. |
| 11 · RBAC and Kubernetes | Owner/admin/analyst/viewer hierarchy, admin user management, minikube+kubectl deployment option. | Owner creates users, analyst is denied admin endpoints; K8s manifests and migration helper added. |

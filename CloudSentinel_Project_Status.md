# CloudSentinel — Project overview, progress and remaining roadmap

**Status date:** 1 December 2026  
**Course:** CET322 — Cloud Computing  
**Current stage:** Phase 7B — Virtual machine integration (in progress)  
**Workspace:** `/home/sons/sons/uni/cloud/CloudSentinel`

## 1. Project objective

CloudSentinel is a cloud-oriented security monitoring and threat detection platform, designed as a small Security Information and Event Management (SIEM) system. It collects security logs from monitored machines, converts them into a consistent event format, stores them, evaluates detection rules, and presents alerts and supporting evidence to SOC analysts through a web dashboard.

The project demonstrates cloud deployment, centralized monitoring, secure APIs, persistent storage, authentication, authorization and security event correlation. It uses deterministic detection rules rather than machine learning. It detects and reports suspicious activity; automatic attack blocking is not currently implemented.

## 2. Architecture and data flow

```mermaid
flowchart TD
    A[Synthetic Python agent] --> C[Authenticated ingestion API]
    B[Ubuntu VM journal and SSH logs] --> L[Linux collection agent]
    L --> P[Private HTTPS ingestion proxy - planned]
    P --> C
    C --> V[Validate and normalize events]
    V --> D[(PostgreSQL)]
    V --> R[Detection engine]
    D --> R
    R --> D
    D --> Q[Role-protected query API]
    Q --> U[SOC dashboard]
    U --> W[Alert investigation and resolution]
    W --> D
```

The synthetic agent and central platform are implemented and tested locally. The Linux agent is implemented and tested with representative fixtures, but live VM collection and the HTTPS proxy are still pending. Event insertion, detection and evidence creation are performed transactionally. The dashboard retrieves data through authenticated application endpoints.

### Example: repeated SSH authentication failures

1. A user attempts to authenticate to the monitored VM with an incorrect password five times within five minutes.
2. OpenSSH writes authentication failure records to the system journal.
3. The Linux agent reads the records and extracts timestamps, host identity, username and source IP where available.
4. The agent sends normalized JSON events to CloudSentinel using its ingestion API key.
5. The backend validates and stores the events and evaluates historical activity.
6. CS-001 detects the repeated failures and creates a high-severity alert with evidence.
7. An analyst reviews, acknowledges and resolves the alert; the system records the action.

This is the intended live demonstration. Until Phase 7B/7C is complete, existing alerts originate from synthetic events or test fixtures, not a continuously monitored VM. Failed dashboard logins are audited separately and are not automatically equivalent to monitored SSH events.

## 3. Technology stack

| Component | Technology |
|---|---|
| Development host | Main Ubuntu laptop |
| Backend | Python 3.12 in Docker, FastAPI 0.165.0, Starlette 1.10.0 |
| Database | PostgreSQL 16, SQLAlchemy, psycopg |
| Schema migrations | Alembic |
| Validation | Pydantic |
| Dashboard | Jinja2, Bootstrap, vanilla JavaScript, Chart.js |
| Password hashing | Argon2id |
| Agent | Python, systemd journal, SQLite checkpoint and pending-event storage |
| Deployment | Docker Compose; private HTTPS reverse proxy and cloud VM planned |
| Monitored endpoint | VirtualBox Ubuntu VM; Ubuntu Desktop 24.04 LTS selected |

## 4. Completed phases

### Phase 1 — Environment and project structure

Verified the local Ubuntu development environment, Python, Docker and Docker Compose. Created a dedicated workspace and documented architecture and development stages. Established permanent constraints: work only inside the authorized project directory, no Git operations until explicitly approved, no unrelated Docker changes, no unauthorized host configuration changes or public exposure.

```text
CloudSentinel/
├── agent/       # Synthetic generator and Linux collector
├── backend/     # API, identity, database and detection engine
├── dashboard/   # Templates, scripts, styles and local assets
├── deploy/      # Compose and Linux agent deployment templates
├── tests/       # Automated, integration and browser tests
├── docs/        # Architecture, guides and verification reports
├── AGENTS.md
├── README.md
├── .env         # Private configuration; never publish
└── .env.example
```

### Phase 2 — Backend and database foundation

Built the FastAPI application and PostgreSQL database as two Docker containers. The backend is published only on `127.0.0.1:8000`; PostgreSQL has no published host port and communicates over a private Docker network. Persistent database storage survives container restarts. The application uses a non-superuser database role and a non-root backend container with dropped capabilities.

Created the initial database schema for users, events, detection rules, alerts and alert-event evidence links. Added liveness and readiness endpoints, migrations and foundation tests. Verified readiness returns HTTP 503 during a database outage while liveness remains available. Initial migration: `0001_foundation`.

### Phase 3 — Event ingestion and synthetic agent

Implemented authenticated `POST /api/v1/events`, event validation, UTC timestamps, host/source identities, username, IP address, severity and JSON metadata. Added event search, filters, pagination and individual event retrieval. Duplicate submissions return the original event identity without creating another record. Request body size is limited to 32 KiB.

Implemented synthetic scenarios for normal authentication, repeated failures, success after failures, privileged failure, privileged creation, critical service stop and mixed activity. Migration: `0002_event_fields`.

Reported verification: 10 tests passed; 500/500 events accepted in 5.267 seconds (mean 10.433 ms); six concurrent duplicate submissions produced one stored record; restart persistence verified.

### Phase 4 — Detection engine

Implemented five deterministic detection rules:

| Rule | Detection condition | Severity |
|---|---|---|
| CS-001 | At least five authentication failures within five minutes, correlated by username OR source IP within source/host context | High |
| CS-002 | Successful authentication after five failures in the same account/context | High |
| CS-003 | Failed authentication targeting a privileged account | Medium |
| CS-004 | Explicitly unexpected privileged account creation or privilege grant | High |
| CS-005 | Critical service stopped outside approved maintenance | Medium |

The engine links alerts to evidence, handles concurrent submissions and reconsiders affected event windows for late-arriving records. Event and alert writes are transactional. Alert workflow: open → acknowledged → resolved. Added alerts, rule and summary API endpoints. Migration: `0003_detection`.

Reported verification: 17 tests passed; 38 synthetic events across 14 scenarios produced all eight expected alerts with no unexpected or duplicate alerts. Synthetic labeled precision and recall were both 100% (8/8); false positives 0/62 negative scenario-rule pairs. These are controlled test results, not real-world accuracy guarantees. Mixed ingestion stored 500/500 events; mean request latency 20.364 ms, p95 46.815 ms; mean detection latency 6.349 ms. Concurrent evidence and rollback/retry tests passed.

### Phase 5 — SOC dashboard

Built a browser-based monitoring interface with overview metrics, event and alert trends, severity distribution, active hosts, recent alerts, event filtering, investigation evidence, rule views and system status. Added configurable refresh, responsive layout and theme support.

Dashboard pages: `/dashboard`, `/dashboard/events`, `/dashboard/alerts`, `/dashboard/rules`, `/dashboard/status`.

Retained a demonstration dataset of 140 synthetic events across four hosts, six alerts covering all five rules, and 15 evidence links. Alert states: four open, one acknowledged and one resolved at creation. Replaying all 140 events created no duplicates. Reported 21 automated tests passed and Chromium checks covered login, rendering, filtering, evidence, management and mobile layout. The initial shared-password model was temporary and replaced in Phase 6.

### Phase 6 — Authentication, RBAC and security hardening

Replaced shared human credentials with individual accounts and role-checked sessions. Added administrator, SOC analyst and viewer roles.

| Role | Permissions |
|---|---|
| Administrator | Investigate alerts, manage alert state and assignment, configure rules, administer users, view audit log |
| SOC analyst | Investigate alerts, manage alert state and assignment, read rules |
| Viewer | Read-only dashboard, events, alerts and rules |

Passwords use Argon2id. Session tokens are hashed in PostgreSQL, with 30-minute idle and eight-hour absolute expiration. Password resets require a password change; role, password and activation changes revoke affected sessions. Added login cooldown, CSRF protection, audit records, user management, profile management, assignment and resolution notes. The ingestion API key is separate from human access. Retired shared credentials no longer authorize human endpoints. Migration: `0004_identity`.

Reported verification: 22 HTTP/regression tests and five identity tests passed; 500-event ingestion and eight-alert detection regressions passed. Chromium role and account checks passed; viewer session survived a backend restart. Login rate limiting returned HTTP 429. Limitations: process-local cooldown and audit records within the database trust boundary.

The permanent administrator was created successfully after an initial validation error. No credentials are included here. Bootstrap command (only for a deployment without an active administrator):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec backend python -m app.identity_admin
```

### Phase 7A — Dependency remediation and real Linux collector

Upgraded FastAPI to 0.165.0 and Starlette to 1.10.0 to address outstanding package advisories. The reported OSV scan returned zero advisory records across 32 checked Python and frontend package versions; `pip check` and schema drift checks passed. This scan did not cover the OS image, interpreter or browser binaries and does not establish that the system is vulnerability-free.

Implemented `agent/linux_agent.py` and `agent/linux_records.py`. The agent reads structured systemd journal records and optionally RFC3339 authentication log files with explicit time zones. It supports successful and failed SSH authentication, failures targeting configured privileged accounts, account creation, explicit group grants and selected service start/stop events. Missing fields and unknown authorization context are not fabricated.

The collector stores its checkpoint and pending event together in SQLite. It pauses collection while delivery is pending, retries transient failures with capped backoff and clears the event after successful or duplicate acknowledgment. Journal retention limits outage recovery; optional file rotation/truncation requires operator handling.

Added systemd service and configuration templates under `deploy/linux-agent/`, plus installation and VM setup documentation. Proposed a non-root collector and a certificate-verified HTTPS proxy exposing only `POST /api/v1/events` over a private network.

Reported verification: 30 automated tests and both Chromium suites passed. All 500 regression submissions and eight expected regression alerts were produced. Nine native-format fixtures submitted to the live API triggered CS-001, CS-002, CS-003 and CS-005. CS-004 correctly did not trigger for a privilege change with unknown authorization. Duplicate and restart recovery checks passed. Actual VM journal collection remains unverified.

## 5. Current local system status

At the Phase 7A completion report, both containers were healthy, the backend remained loopback-only, PostgreSQL remained private, and the permanent administrator and 140-event/six-alert demonstration dataset were preserved. No Git operations were performed. No cloud resources or public endpoints have been created.

Dashboard: http://127.0.0.1:8000/dashboard

Useful commands (run from the project root):

```bash
cd /home/sons/sons/uni/cloud/CloudSentinel
docker compose --env-file .env -f deploy/docker-compose.yml ps
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/api/v1/health
```

To generate synthetic test activity (adds test events to the database):

```bash
python3 -B -m agent.sender --scenario repeated-failures
python3 -B -m agent.sender --scenario success-after-failures
```

## 6. Remaining work

### Phase 7B — VM installation and integration (current)

The existing VirtualBox VM is named `cloudproject`. VirtualBox 7.2.6 was reported, with two CPUs, approximately 6 GB RAM, 128 MB video memory, VMSVGA, disabled 3D acceleration and NAT networking. Ubuntu Desktop 26.04.1 repeatedly displayed a black screen after boot, including safe graphics. The available log tail did not identify the root cause. We selected Ubuntu Desktop 24.04.5.1 AMD64 as an alternative; successful download and installation have not yet been confirmed. The Linux agent was originally prepared for Ubuntu Server 24.04 LTS, so Desktop compatibility must be verified in practice.

**User tasks:**

- [ ] Download `ubuntu-24.04.5.1-desktop-amd64.iso` from https://releases.ubuntu.com/24.04/ and verify its checksum against the official SHA256SUMS.
- [ ] Replace the existing ISO in the powered-off VM; reuse its virtual disk.
- [ ] Install Ubuntu onto the VM's virtual disk and boot the installed system.
- [ ] Install and enable OpenSSH inside the guest, if needed.
- [ ] Confirm guest OS version, network interfaces and SSH service status.

Guest-only commands after installation:

```bash
sudo apt update
sudo apt install openssh-server -y
sudo systemctl enable --now ssh
systemctl status ssh --no-pager
ip -br addr
cat /etc/os-release
```

**Integration tasks after VM installation:**

- [ ] Review `docs/vm-lab-setup.md` and `docs/linux-agent-guide.md`.
- [ ] Give Codex a scoped Phase 7B prompt to prepare the proxy, certificates and agent package within the project directory.
- [ ] Approve and configure a private host-only network alongside NAT, or another justified private connectivity method.
- [ ] Keep the dashboard on loopback and PostgreSQL private. Bind the ingestion-only HTTPS proxy to the approved private interface; restrict route and method and apply appropriate firewall controls.
- [ ] Configure TLS certificates with matching hostname/IP and trusted CA on the guest. Do not disable certificate verification.
- [ ] Install the Linux agent in the VM as a dedicated non-root service with minimum journal access and protected ingestion credentials.
- [ ] Verify agent service health, API connectivity, live journal event delivery, timestamps, source identity, duplicate prevention and restart recovery.

The host-only network and proxy are proposed designs, not existing configuration. Exact addresses and commands will depend on the installed VM and reviewed deployment files. Host and guest configuration changes require explicit approval.

### Phase 7C — Real security and integration testing

Perform controlled tests exclusively against the authorized lab VM and CloudSentinel instance. Use a dedicated lab account and harmless test service; do not disrupt production services or weaken host security.

| Test | Expected result |
|---|---|
| Normal SSH authentication | Event stored; no repeated-failure alert by itself |
| Five failed SSH logins within five minutes | CS-001 high alert with evidence |
| Successful login after qualifying failures | CS-002 high alert |
| Failure targeting configured privileged account | CS-003 medium alert |
| Privilege grant with unknown authorization | Event stored; no unsupported CS-004 alert |
| Explicitly unexpected privilege grant with reliable authorization context | CS-004 high alert, if suitable audit/configuration source is available |
| Stop a designated critical lab service outside maintenance | CS-005 medium alert |
| Analyst acknowledges/resolves alert | State, actor, evidence and audit history recorded |
| Temporary connectivity loss and recovery | Pending event retried without duplicate storage, within retention limits |
| Backend restart | Stored events, alerts and valid sessions persist |

Also verify direct API role enforcement, CSRF, request limits, safe rendering, invalid ingestion keys, private database access, TLS validation and dependency/image security. Measure real ingestion and detection latency, record expected versus actual results, capture screenshots and document limitations. Do not report unexecuted tests as passed.

### Phase 8 — Cloud deployment

Select an approved cloud provider and VM within the available budget. A small VM with approximately two vCPUs and 4 GB RAM is an initial sizing proposal, not a measured capacity requirement.

- Deploy the central FastAPI/PostgreSQL stack with Docker Compose and persistent storage.
- Configure HTTPS, certificate renewal, restricted firewall rules, private database networking and protected secrets.
- Establish secure administrator access and remote agent ingestion; do not expose unnecessary management endpoints.
- Configure database backups and verify restoration, monitoring and restart behavior.
- Connect the local monitored VM to the cloud ingestion endpoint and repeat the live alert demonstration.
- Review operating costs and tear-down procedures before creating resources.

No provider, domain, budget or deployment credentials have been finalized. Cloud resources must not be created without approval.

### Final delivery

Prepare the final technical report, architecture and data-flow diagrams, database ER diagram, API documentation, detection-rule descriptions, installation instructions, threat model, security controls, test results, screenshots, limitations and presentation. Demonstrate a real SSH failure sequence from the VM to the cloud-hosted dashboard. Review the official course rubric with the instructor; the project guide is a proposed plan rather than confirmed grading criteria. Publish to Git only after the user explicitly authorizes it and secrets have been excluded.

## 7. Key project documentation

| File | Purpose |
|---|---|
| `README.md` | Project introduction and setup |
| `AGENTS.md` | Permanent development constraints |
| `docs/architecture.md` | Architecture and data flow |
| `docs/roadmap.md` | Development stages |
| `docs/detection-rules.md` | Detection conditions and evidence |
| `docs/dashboard-guide.md` | Dashboard operation |
| `docs/authentication.md` | Account and session management |
| `docs/access-control-matrix.md` | Role permissions |
| `docs/security-controls.md` | Security design and limitations |
| `docs/linux-agent-guide.md` | Linux collector deployment and operation |
| `docs/vm-lab-setup.md` | Proposed VM integration procedure |
| `docs/phase-2-verification.md` through `docs/phase-6-verification.md` | Reported phase verification |
| `docs/phase-7a-verification.md` | Latest collector and dependency verification |

## 8. Progress summary and limitations

| Stage | Status |
|---|---|
| Phase 1 — Environment | Complete |
| Phase 2 — Backend/database | Complete |
| Phase 3 — Ingestion | Complete |
| Phase 4 — Detection | Complete |
| Phase 5 — Dashboard | Complete |
| Phase 6 — Identity/security | Complete |
| Phase 7A — Linux collector/dependencies | Complete on fixtures |
| Phase 7B — VM integration | In progress; VM boot issue under resolution |
| Phase 7C — Real security tests | Pending |
| Phase 8 — Cloud deployment | Pending |
| Final delivery | Pending |

Seven of ten implementation stages (counting Phase 7A/B/C separately) are complete by reported stage count, not by measured engineering effort. The central application is working locally; the major remaining milestones are live monitoring, real-world verification and cloud deployment.

This document consolidates the project conversation and Codex completion reports. It is not an independent source-code audit or a fresh runtime verification. Reported test counts and package versions are reproduced from those reports; live VM functionality, cloud readiness, the precise VirtualBox failure cause and full-system vulnerability status remain unverified.

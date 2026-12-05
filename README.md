# CloudSentinel

**A cloud-oriented Security Information and Event Management (SIEM) platform**

CloudSentinel collects security events from Linux systems, validates and stores them centrally, correlates events using deterministic detection rules, and presents evidence-backed alerts to security analysts through a SOC-style dashboard.

> **Project status:** Phases 1–7A have been implemented. Phase 7B (real VirtualBox VM integration) is the next milestone. Phase 7C (real lab validation) and Phase 8 (cloud deployment) are planned, not completed. The project must not be described as having verified live VM monitoring or a cloud deployment yet.

---

## Table of contents

1. [Project goals](#1-project-goals)
2. [Architecture and data flow](#2-architecture-and-data-flow)
3. [Technology stack](#3-technology-stack)
4. [Development history and phases](#4-development-history-and-phases)
5. [Detection rules](#5-detection-rules)
6. [Security design](#6-security-design)
7. [Linux collection agent](#7-linux-collection-agent)
8. [Testing and verification status](#8-testing-and-verification-status)
9. [Current limitations](#9-current-limitations)
10. [Roadmap through Phase 8](#10-roadmap-through-phase-8)
11. [Run CloudSentinel locally](#11-run-cloudsentinel-locally)
12. [Stop CloudSentinel](#12-stop-cloudsentinel)
13. [Useful operational commands](#13-useful-operational-commands)
14. [Project structure](#14-project-structure)

---

## 1. Project goals

A company may operate several Linux servers. Each server generates security-relevant records, such as:

- Successful and failed SSH authentication attempts.
- Account creation and privilege changes.
- Critical systemd service events.
- Other supported authentication and system events.

CloudSentinel is intended to centralize these events so that an analyst can identify suspicious patterns instead of manually inspecting logs on every machine.

The platform has four main responsibilities:

1. **Event collection** — collect security logs from monitored Linux systems.
2. **Event processing** — authenticate, validate, normalize, and store events.
3. **Threat detection** — correlate events and generate alerts when configured rules match.
4. **SOC dashboard** — let authorized analysts review events, investigate alerts, and track their status.

CloudSentinel is a monitoring and detection platform. It does not automatically block attackers or replace endpoint protection.

## 2. Architecture and data flow

### Intended end-to-end flow

```text
Monitored Linux machine
  ├── SSH / authentication logs
  ├── systemd journal
  └── supported account and service events
             |
             v
CloudSentinel Linux agent
  ├── Collects records
  ├── Parses and normalizes events
  └── SQLite checkpoint and pending-event queue
             |
             | Authenticated HTTPS
             | POST /api/v1/events
             v
CloudSentinel FastAPI backend
  ├── Authenticates the agent
  ├── Validates incoming event data
  ├── Handles duplicate submissions
  └── Stores and processes events
             |
             v
PostgreSQL database
  ├── Events
  ├── Alerts and evidence
  ├── Users and sessions
  └── Audit records and application data
             |
             v
Deterministic detection engine
  ├── Evaluates detection rules
  ├── Correlates historical events
  └── Creates alerts with evidence links
             |
             v
SOC dashboard
  ├── Overview and event trends
  ├── Event search and filtering
  ├── Alert investigation and workflow
  ├── Detection rules
  └── User administration and audit history
```

The central application and synthetic event pipeline have been implemented. The real VirtualBox VM-to-host connection and live journal collection still need to be verified during Phase 7B.

### Backend services

The local development stack is defined in:

```text
deploy/docker-compose.yml
```

It contains the backend and PostgreSQL services.

The backend is configured to bind to `127.0.0.1:8000` on the host. PostgreSQL does not publish a host port; the backend reaches it over a private Docker network. The database uses a persistent Docker volume.

Health endpoints:

- `GET /health` — backend process health.
- `GET /api/v1/health` — application readiness, including database connectivity.

Useful local pages:

- Dashboard: `http://127.0.0.1:8000/dashboard`
- API documentation: `http://127.0.0.1:8000/docs`
- OpenAPI schema: `http://127.0.0.1:8000/openapi.json`

## 3. Technology stack

| Technology | Purpose |
|---|---|
| Python | Backend, detection engine, and agents |
| FastAPI | HTTP API and application backend |
| PostgreSQL | Persistent central data store |
| SQLAlchemy | Database interaction and ORM |
| Pydantic | Request and data validation |
| Alembic | Versioned database schema migrations |
| Docker | Application containerization |
| Docker Compose | Local multi-service orchestration |
| SQLite | Linux agent checkpoint and pending-event storage |
| Jinja2 | Dashboard templates |
| Bootstrap 5 | Dashboard styling and responsive layout |
| Vanilla JavaScript | Dashboard interactions |
| Chart.js | Dashboard charts |
| systemd | Intended Linux agent service manager |

The backend runtime reported during development used Python 3.12. Dependency versions have changed during the project; the current dependency files and container image are the source of truth.

## 4. Development history and phases

### Phase 1 — Development environment and project structure

**Status: Completed**

Created the project workspace:

```text
/home/sons/sons/uni/cloud/CloudSentinel
```

Initial structure:

```text
CloudSentinel/
├── agent/
├── backend/
├── dashboard/
├── deploy/
├── tests/
├── docs/
├── README.md
├── AGENTS.md
├── .env.example
└── .gitignore
```

The environment was checked for Ubuntu, Python, Docker, Docker Compose, Git, and OpenSSL availability.

`AGENTS.md` established development boundaries, including:

- Work only inside the CloudSentinel project directory.
- Do not run Git commands or initialize a repository unless the user explicitly authorizes it after the project is finished.
- Do not install system packages or change the host operating system without approval.
- Do not modify unrelated Docker resources.
- Do not create public or cloud services without approval.
- Ask before accessing resources outside the workspace or using existing Docker resources beyond the project's defined stack.

These restrictions remain in force.

### Phase 2 — Backend and database foundation

**Status: Completed**

Created the FastAPI backend and PostgreSQL database as Docker Compose services.

Implemented:

- Backend-to-database connectivity.
- Health and readiness endpoints.
- Database migrations using Alembic.
- Persistent database storage.
- A private Docker network for application services.
- Local-only backend host binding.
- Non-root backend container execution and reduced container capabilities.

The initial schema migration was named `0001_foundation`.

The purpose of this phase was to establish a reliable central platform before adding event collection and detection.

### Phase 3 — Event ingestion and synthetic agent

**Status: Completed**

Implemented the authenticated event ingestion endpoint:

```http
POST /api/v1/events
```

The ingestion pipeline includes:

- Machine/API-key authentication.
- Event schema validation.
- Event normalization and storage.
- Event retrieval, filtering, and pagination.
- Duplicate-submission handling.
- A request body size limit.

An illustrative event payload is:

```json
{
  "event_type": "authentication_failure",
  "username": "labuser",
  "source_ip": "192.168.56.10",
  "hostname": "cloudproject",
  "severity": "medium"
}
```

This is an example of the event information, not a guarantee of the complete API schema.

#### Synthetic event generator

A synthetic agent was added so the backend and detection engine could be tested before a real monitored VM was available.

Supported scenarios:

| Scenario | Simulated behavior |
|---|---|
| `normal-auth` | Normal authentication activity |
| `repeated-failures` | Repeated failed logins |
| `success-after-failures` | Successful login after repeated failures |
| `privileged-failure` | Failed login targeting a privileged account |
| `privileged-creation` | Privileged account creation scenario |
| `critical-service-stop` | Critical service interruption |
| `mixed` | Multiple event types |

Example, when the project's Python dependencies and environment are available to the invoking Python interpreter:

```bash
python3 -B -m agent.sender --scenario repeated-failures
```

A larger mixed run can be generated with:

```bash
python3 -B -m agent.sender --scenario mixed --count 50 --interval 0.1
```

Duplicate protection matters because a network response may be lost after the backend has stored an event. If the agent retries, the backend should not store the same event again and accidentally inflate detection counts.

**Reported verification at this stage:** 500/500 event submissions succeeded, duplicate handling was tested, and persistence after restart was tested. These figures are development test results, not a production performance guarantee.

### Phase 4 — Deterministic detection engine

**Status: Completed**

Implemented five detection rules. The engine evaluates incoming events and correlates them with relevant historical events.

| Rule | Description | Severity |
|---|---|---|
| CS-001 | Repeated authentication failures | High |
| CS-002 | Successful login after repeated failures | High |
| CS-003 | Failed authentication targeting a privileged account | Medium |
| CS-004 | Explicitly unexpected privileged account creation or privilege grant | High |
| CS-005 | Critical service stopped outside approved maintenance | Medium |

For example, CS-001 evaluates relevant authentication failures in a five-minute window. It correlates by username or source IP within the relevant host/source context and raises an alert when the configured threshold is reached.

The engine also implements:

- Historical event correlation.
- Late-arriving event reconsideration.
- Concurrent event handling and per-context coordination.
- Transactional alert and evidence creation.
- Evidence retrieval and pagination.
- Detection rule and metrics APIs.
- Alert state management.

An alert is linked to the events that caused it. This evidence allows an analyst to understand why the rule matched.

Alert workflow:

```text
OPEN
  |
  v
ACKNOWLEDGED
  |
  v
RESOLVED
```

CS-004 is deliberately conservative: an account or privilege change is not automatically considered unauthorized when the system has no information about whether it was approved. The rule requires explicit evidence that the action was unexpected.

**Reported verification:** 17 tests passed at that phase, and the labeled synthetic test produced eight expected alerts with no unexpected alerts in that test set. This small synthetic result does not establish real-world detection accuracy.

### Phase 5 — SOC dashboard

**Status: Completed**

Created a browser-based SOC dashboard integrated with the backend.

Technologies:

- Jinja2 templates.
- Bootstrap 5.
- Vanilla JavaScript.
- Chart.js.
- FastAPI backend integration.

Dashboard areas:

- **Overview:** event totals, alert totals, event trends, severity distribution, active hosts, and detection statistics.
- **Events:** search and filter collected events.
- **Alerts:** review alerts, inspect evidence, and manage alert workflow.
- **Rules:** view configured detection rules.
- **Status:** inspect backend and database health.

A retained synthetic demonstration dataset was reported to contain:

- 140 events.
- 6 alerts.
- 4 represented hosts.
- 15 evidence links.

This dataset allows the dashboard to be demonstrated before real VM integration is complete.

### Phase 6 — Authentication, authorization, and audit logging

**Status: Completed**

Implemented role-based access control (RBAC).

| Role | Permissions |
|---|---|
| Administrator | Full application control, user management, rule management, and audit access |
| SOC analyst | View and investigate events/alerts; acknowledge and resolve alerts |
| Viewer | Read-only access to dashboard, events, alerts, and rules |

Security features reported as implemented:

- Argon2id password hashing.
- PostgreSQL-backed sessions with hashed session tokens.
- 30-minute idle timeout.
- Eight-hour absolute session lifetime.
- Session revocation after important account changes.
- Password reset behavior requiring a password change.
- No public self-registration.
- Administrator bootstrap CLI.
- CSRF protection.
- Login rate limiting and cooldown.
- Role-based API authorization.
- Audit logging for important user actions.
- Separate machine ingestion authentication.
- User profile and administration pages.
- Alert assignment and resolution notes.
- Administrative detection-rule controls.

The administrator bootstrap command used during development was:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec backend python -m app.identity_admin
```

Use the command from the project root after the backend is running. The CLI validates the username and password; the password must meet the application's current requirements. The development flow reported a minimum password length of 12 characters.

### Phase 7A — Linux collection agent implementation

**Status: Implemented; real VM integration pending**

Created the Linux agent modules:

```text
agent/
├── linux_agent.py
└── linux_records.py
```

The agent is designed to collect supported records from:

- Structured systemd journal entries.
- OpenSSH authentication logs.
- Authentication failures and successful SSH logins.
- Privileged account authentication failures.
- Account creation.
- Explicit group/privilege grants.
- Selected systemd service start/stop events.

#### Collection and normalization

Linux services can record similar activity in different formats. The agent parses supported records and normalizes them into a common CloudSentinel event structure, including fields such as event type, username, source IP, hostname, timestamp, and severity where available.

The central detection engine can then evaluate normalized events without needing to understand every original log format.

Useful Linux inspection commands include:

```bash
journalctl
```

```bash
sudo journalctl -u ssh
```

#### SQLite reliability queue

The agent uses SQLite to persist:

- Collection checkpoints.
- Events waiting to be delivered.

This protects events when the backend is temporarily unavailable:

1. The agent reads a new record.
2. It stores the pending event and checkpoint transactionally.
3. It attempts delivery.
4. If delivery fails transiently, it retries with capped backoff.
5. After the backend confirms a new or duplicate event, the pending item is cleared.

The agent pauses collection while pending delivery is outstanding, helping preserve ordering and avoid advancing the checkpoint past undelivered data.

There are operational limits: journal records can be lost if the source journal rotates before recovery, and file-based collection stops on rotation/truncation and requires operator handling.

#### Phase 7A verification

Codex reported:

- 30 automated tests passed.
- Nine native-format Linux log fixtures submitted to the live backend.
- CS-001, CS-002, CS-003, and CS-005 triggered from those fixtures.
- Duplicate delivery was handled.
- Restart/recovery was tested.
- The 500-event ingestion regression passed.
- CS-004 did not trigger when authorization was unknown, which is the intended conservative behavior.

**Important:** these tests used representative fixtures. They did not prove that the agent can yet collect from the actual VirtualBox VM, communicate across the VM/host network, or detect a real SSH attack in that VM.

### Dependency security remediation

During development, open security advisories were identified for an earlier Starlette dependency. The dependency set was updated and the container image rebuilt.

The reported updated versions included:

| Package | Reported version |
|---|---|
| FastAPI | 0.165.0 |
| Starlette | 1.10.0 |

Codex reported a clean compatibility check and zero advisory records across the 32 checked Python/frontend package versions.

This scan scope does **not** prove that the complete operating system, container base image, browser assets, application, or eventual deployment is vulnerability-free. Dependency versions in the current lock/configuration files take precedence over historical version notes in this README.

## 5. Detection rules

The five current rule concepts are:

- **CS-001 — Repeated authentication failures:** detects a threshold of failures in a five-minute window, correlated by username or source IP within the relevant host/source context.
- **CS-002 — Successful login after failures:** detects a successful login after the relevant repeated failures for the same account/context.
- **CS-003 — Privileged account login failure:** detects failed authentication targeting a configured privileged account.
- **CS-004 — Unexpected privileged account change:** detects account creation or privilege grants only when the event is explicitly identified as unexpected.
- **CS-005 — Critical service stopped:** detects a configured critical service stopping outside approved maintenance.

These are deterministic rules, not machine-learning models. Their effectiveness depends on event quality, configuration, thresholds, and the environment being monitored.

## 6. Security design and boundaries

The current local design includes several important boundaries:

- The backend is intended to bind to localhost for local development.
- PostgreSQL is not exposed through a published host port in the described Compose setup.
- Database traffic uses the private Compose network.
- Machine ingestion authentication is separate from human dashboard authentication.
- Dashboard permissions are role-based.
- Important user actions are audited.
- Passwords are hashed rather than stored in plaintext.
- The Linux agent is intended to run as a dedicated, non-root systemd service.
- Remote agent-to-backend communication for the VM lab is planned to use a restricted HTTPS ingestion route.

Do not expose the development dashboard or database directly to the public internet. Phase 8 must introduce an intentionally designed deployment boundary, HTTPS, firewall restrictions, secure secrets, and backups before any public deployment.

## 7. Linux collection agent

The Linux agent is separate from the central backend. Its job is to read supported local logs and deliver normalized events to the ingestion API.

The agent's local SQLite state is important: it records where collection has reached and which events still need delivery. Protect the SQLite database and its containing directory with appropriate filesystem permissions.

The systemd unit and configuration template are located under:

```text
deploy/linux-agent/
```

The actual installation path, service account, permissions, configuration values, and service commands must be confirmed during Phase 7B using the current guide and unit file. Do not copy a configuration template into a privileged system location or enable a service until its values have been reviewed.

## 8. Testing and verification status

Development reports describe automated tests, API/integration tests, browser checks, ingestion regressions, concurrency tests, persistence checks, and Linux log fixture tests across the phases.

The following distinctions are important:

| Area | Status |
|---|---|
| Backend API and database pipeline | Implemented; development tests reported |
| Synthetic event ingestion | Implemented; regression tests reported |
| Detection rules and evidence | Implemented; synthetic tests reported |
| Dashboard and alert workflow | Implemented; browser tests reported |
| Authentication and RBAC | Implemented; tests reported |
| Linux agent parsing and queue | Implemented; fixture/recovery tests reported |
| Actual VirtualBox journal collection | Not yet verified |
| VM-to-host network delivery | Not yet verified |
| Real SSH attack scenario in the VM | Not yet verified |
| Public cloud deployment | Not started |

Test counts and results above are historical reports from the development workflow. Rerun the current test suite and review the current implementation before treating those results as independently revalidated.

## 9. Current limitations

1. Real VM integration has not yet been demonstrated.
2. The synthetic dataset is not evidence of real endpoint activity.
3. Detection is rule-based and only covers the five implemented rule concepts.
4. The system detects and reports; it does not automatically prevent or contain attacks.
5. Agent recovery is constrained by source log retention and rotation behavior.
6. The dependency scan covered a defined set of packages, not every component in the eventual system.
7. No cloud provider, public endpoint, production TLS termination, production backup plan, or production monitoring has been completed.

## 10. Roadmap through Phase 8

### Phase 7B — Install and integrate the real Ubuntu VM

**Next milestone**

The selected installer image is:

```text
ubuntu-24.04.5.1-desktop-amd64.iso
```

Planned tasks:

1. Install Ubuntu in the existing VirtualBox VM.
2. Confirm that the VM boots and is stable.
3. Install and configure OpenSSH.
4. Inspect the VM's network interfaces and addresses.
5. Configure private host-to-VM connectivity.
6. Configure a restricted HTTPS route that permits event ingestion only.
7. Install and configure the CloudSentinel Linux agent.
8. Run the agent as a dedicated, non-root systemd service.
9. Verify that real journal/SSH events from the VM arrive in the central backend.

Do not expose PostgreSQL or the full dashboard to the VM just to make ingestion work. The network design should expose only the required ingestion path.

### Phase 7C — Real security-event validation

After Phase 7B succeeds, perform controlled tests in the lab VM:

- Normal SSH authentication.
- Repeated failed SSH authentication.
- Successful authentication after repeated failures.
- Failed authentication targeting a privileged account.
- Controlled account creation and privilege changes with explicit authorization context.
- Stopping a designated non-production service used for testing.

For each scenario, verify:

1. The source record exists in the VM's logs.
2. The agent collects and normalizes it.
3. The backend receives and stores it.
4. The expected rule does or does not trigger.
5. The alert contains the correct evidence.
6. The analyst can investigate and update the alert.
7. The relevant user action appears in the audit history.

Only claim real VM detection after these end-to-end checks have passed.

### Phase 8 — Cloud deployment

Cloud deployment begins only after local VM integration and validation.

Planned work:

1. Select an affordable cloud provider and VM size.
2. Design the public/private network boundary.
3. Deploy the backend and database securely.
4. Configure HTTPS and certificate renewal.
5. Restrict inbound traffic with firewall rules.
6. Keep PostgreSQL private.
7. Configure secure secrets and administrator access.
8. Configure persistent storage, backups, and restore testing.
9. Connect remote Linux agents through the restricted ingestion endpoint.
10. Add operational monitoring, logs, and deployment documentation.
11. Verify the deployed system with controlled end-to-end tests.

No cloud resources should be created until the user explicitly approves the provider, cost, and deployment plan.

## 11. Run CloudSentinel locally

The commands below are for the local Docker Compose stack and should be run from the project root.

### 11.1 Prerequisites

- Ubuntu or another supported Docker host.
- Docker Engine.
- Docker Compose plugin (`docker compose`).
- The CloudSentinel project files.
- A configured `.env` file based on `.env.example`.

Check the tools:

```bash
docker --version
docker compose version
```

Move to the project directory:

```bash
cd /home/sons/sons/uni/cloud/CloudSentinel
```

### 11.2 Configure environment variables

If `.env` does not exist, create it from the example:

```bash
cp .env.example .env
chmod 600 .env
```

Edit it:

```bash
nano .env
```

Set the required secrets and configuration values according to the comments and variable names in `.env.example`. Use strong, unique secrets. Do not commit or share `.env`.

If `.env` already exists, do not overwrite it with the example. Review it and keep the existing values unless you intentionally need to rotate or change them.

### 11.3 Build and start the services

From the project root:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
```

This builds the backend image if needed and starts the services in the background.

Check service state:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml ps
```

View recent logs:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml logs --tail=100
```

Follow logs continuously:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml logs -f
```

Press `Ctrl+C` to stop following the log output. This does **not** stop the containers.

### 11.4 Check application health

Check backend process health:

```bash
curl -fsS http://127.0.0.1:8000/health
```

Check application readiness and database connectivity:

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
```

If either request fails, inspect the service state and logs before proceeding:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml ps
docker compose --env-file .env -f deploy/docker-compose.yml logs --tail=200 backend
docker compose --env-file .env -f deploy/docker-compose.yml logs --tail=200 db
```

### 11.5 Open the dashboard and API documentation

Once the backend is healthy, open:

- Dashboard: <http://127.0.0.1:8000/dashboard>
- API documentation: <http://127.0.0.1:8000/docs>
- OpenAPI schema: <http://127.0.0.1:8000/openapi.json>

Sign in using an administrator account created for this installation. If no administrator exists, use the bootstrap command below.

### 11.6 Create the first administrator

Run from the project root while the backend container is running:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec backend python -m app.identity_admin
```

Follow the CLI prompts. Use a unique username and a strong password that satisfies the application's current validation rules. The development flow reported a minimum of 12 characters.

Then sign in through the dashboard.

### 11.7 Send synthetic test events

The synthetic sender is useful for exercising ingestion and detection without waiting for the VirtualBox VM.

From the project root, if the Python interpreter being used has the project's required Python dependencies and configuration available:

```bash
python3 -B -m agent.sender --scenario normal-auth
```

Test repeated authentication failures:

```bash
python3 -B -m agent.sender --scenario repeated-failures
```

Test a successful login after failures:

```bash
python3 -B -m agent.sender --scenario success-after-failures
```

Test the mixed scenario:

```bash
python3 -B -m agent.sender --scenario mixed --count 50 --interval 0.1
```

Other available scenarios:

```text
privileged-failure
privileged-creation
critical-service-stop
```

If the sender reports missing Python modules or configuration, do not install packages globally as a workaround. Inspect the project's current dependency and execution instructions and use its intended Python environment. The backend container's Python environment is not automatically guaranteed to be available to the host shell.

### 11.8 Run the automated tests

The exact test command and test working directory should follow the current project test configuration and development instructions. Inspect the repository's current test configuration before running tests. Do not assume that historical test counts mean the current test suite has just been run.

## 12. Stop CloudSentinel

### 12.1 Stop the project containers and preserve database data

From the project root:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml down
```

This stops and removes the Compose containers and network. The named PostgreSQL data volume is normally preserved, so the database data remains available the next time the stack is started.

Start it again later with:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d
```

### 12.2 Stop containers without removing them

If you only want to stop the running containers:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml stop
```

Start the stopped containers again:

```bash
docker compose --env-file .env -f deploy/docker-compose.yml start
```

### 12.3 Remove database data — destructive

**Warning: this permanently deletes the Compose-managed database volume and its stored events, alerts, users, and other database data. Do not run this unless you intentionally want to reset the local database and have any required backups.**

```bash
docker compose --env-file .env -f deploy/docker-compose.yml down -v
```

Do not use `-v` for normal shutdown.

## 13. Useful operational commands

Run these from the project root.

| Task | Command |
|---|---|
| Start/build stack | `docker compose --env-file .env -f deploy/docker-compose.yml up -d --build` |
| Show service status | `docker compose --env-file .env -f deploy/docker-compose.yml ps` |
| Follow logs | `docker compose --env-file .env -f deploy/docker-compose.yml logs -f` |
| Show backend logs | `docker compose --env-file .env -f deploy/docker-compose.yml logs -f backend` |
| Check backend health | `curl -fsS http://127.0.0.1:8000/health` |
| Check application readiness | `curl -fsS http://127.0.0.1:8000/api/v1/health` |
| Stop containers | `docker compose --env-file .env -f deploy/docker-compose.yml stop` |
| Stop and remove containers/network, preserve volumes | `docker compose --env-file .env -f deploy/docker-compose.yml down` |
| Start stopped containers | `docker compose --env-file .env -f deploy/docker-compose.yml start` |

## 14. Project structure

The high-level structure is:

```text
CloudSentinel/
├── agent/                  # Synthetic sender and Linux collection agent
├── backend/                # FastAPI application, database and detection logic
├── dashboard/              # SOC dashboard assets/templates
├── deploy/                 # Docker Compose and Linux agent deployment files
│   └── linux-agent/        # systemd unit and agent configuration template
├── tests/                  # Automated tests
├── docs/                   # Guides, verification reports and lab documentation
├── AGENTS.md               # Project-specific development constraints
├── .env.example            # Environment configuration template
├── .gitignore
└── README.md               # This document
```

---

## Project status at a glance

| Phase | Scope | Status |
|---|---|---|
| 1 | Development environment and structure | Completed |
| 2 | Backend and PostgreSQL foundation | Completed |
| 3 | Event ingestion and synthetic sender | Completed |
| 4 | Detection engine and evidence | Completed |
| 5 | SOC dashboard | Completed |
| 6 | Authentication, RBAC, and audit logging | Completed |
| 7A | Linux agent implementation and fixture tests | Implemented |
| 7B | Real VirtualBox VM installation and integration | Next |
| 7C | Real security-event testing in the VM | Pending |
| 8 | Secure cloud deployment | Pending |

**The immediate next milestone is Phase 7B: boot the Ubuntu 24.04.5 Desktop VM, connect it to the host through a private network, and verify that real VM journal events reach CloudSentinel through the restricted ingestion API.**

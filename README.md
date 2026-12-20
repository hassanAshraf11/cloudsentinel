# CloudSentinel

**A cloud-oriented Security Information and Event Management (SIEM) platform with a modern analyst console.**

CloudSentinel collects security events from Linux systems, validates and stores them centrally, correlates them with deterministic detection rules, and presents evidence-backed alerts to analysts through a modern React console.

The current build is a full architectural rebuild: a **layered backend** and a **React + TypeScript single-page application**, served over HTTPS by nginx, with the entire stack deployable inside a virtual machine.

> **Status:** Phases 1–7 and 9 are complete, and the architecture has been rebuilt (Phase 10). The stack runs inside a lab VM reachable from the host over HTTPS. Phase 8 (public cloud) is planned, not started.

---

## Table of contents

1. [Features](#1-features)
2. [Architecture](#2-architecture)
3. [Repository structure](#3-repository-structure)
4. [Quick start — local development](#4-quick-start--local-development)
5. [Deploy on a VM (nginx + HTTPS)](#5-deploy-on-a-vm-nginx--https)
6. [Linux collection agent](#6-linux-collection-agent)
7. [Detection rules](#7-detection-rules)
8. [API reference](#8-api-reference)
9. [Security model](#9-security-model)
10. [Operations and backups](#10-operations-and-backups)
11. [Testing and verification](#11-testing-and-verification)
12. [Documentation and roadmap](#12-documentation-and-roadmap)

---

## 1. Features

**Analyst console (React SPA)**
- Security overview: live KPIs, activity timeline, severity ring, most-active hosts/accounts/source IPs.
- Event explorer with full-text search, filters and pagination.
- Alert queue with an investigation drawer (evidence, acknowledge, resolve, assign).
- Triage board with open / acknowledged / resolved lanes.
- Threat-hunt console with query console and quick pivots.
- Detection analytics: per-rule activity, event types, top talkers.
- Detection-rule catalog with enable/disable and configuration.
- System status, user administration, audit log, and a full user profile with password change.
- `Ctrl+K` command palette, live open-alert badge, responsive layout.

**Detection and ingestion**
- Authenticated machine ingestion (`POST /api/v1/events`) separate from human sessions.
- Deterministic, configurable detection engine with 11 rules and transaction-safe evidence linking.
- Duplicate-safe event identity and late-arrival re-evaluation.

**Operations**
- Role-based access (admin / analyst / viewer), Argon2id passwords, PostgreSQL sessions.
- Daily database backups with retention, systemd auto-start, and a Linux journal agent.

## 2. Architecture

```
                         Host workstation / browser
                                   │  https://127.0.0.1:8080
                                   ▼
                    VirtualBox NAT  8080 → guest 8080
                                   │
   ┌───────────────────────────── VM ──────────────────────────────┐
   │  nginx (TLS termination, static SPA, reverse proxy)            │
   │     ├── /                → React SPA (frontend/dist)           │
   │     ├── /api/v2/*        → Uvicorn 127.0.0.1:8000  (new API)   │
   │     └── /api/v1/*, /docs → Uvicorn 127.0.0.1:8000  (legacy)    │
   │                                                                │
   │  backend/app/v2/  layered backend                              │
   │     api.py         → transport, auth guards                    │
   │     services.py    → use cases                                 │
   │     repositories.py→ SQLAlchemy queries                        │
   │     domain.py      → view models                               │
   │                                                                │
   │  cloudsentinel-agent.service (non-root)                        │
   │     reads the VM journal → POST /api/v1/events                 │
   │                                                                │
   │  PostgreSQL 16  (private Docker network, no host port)         │
   └────────────────────────────────────────────────────────────────┘
```

- **Frontend:** React 18 + TypeScript + Vite + Chart.js, built to static assets and served by nginx.
- **Backend:** FastAPI, with logic split into `domain → repositories → services → api`.
- **Database:** PostgreSQL 16 on a private Docker network; the schema is unchanged across the rebuild so existing data is preserved.
- **Ingress:** only nginx is exposed; Uvicorn binds to loopback and PostgreSQL has no host port.

Details: [`docs/architecture-v2.md`](docs/architecture-v2.md).

## 3. Repository structure

```
cloudsentinel/
├── frontend/                 # React + TypeScript SPA (Vite)
│   ├── src/                  # App.tsx, api.ts, styles.css
│   └── package.json
├── backend/
│   ├── app/
│   │   ├── v2/               # layered architecture (domain/repositories/services/api)
│   │   ├── detection/        # rule registry, executors, engine, incidents
│   │   ├── events.py         # v1 ingestion + event API
│   │   ├── alert_api.py      # alert + metrics API
│   │   ├── dashboard*.py     # v1 server-rendered dashboard (legacy)
│   │   └── main.py           # FastAPI app factory
│   ├── migrations/           # Alembic versions
│   ├── Dockerfile
│   └── requirements.txt
├── agent/                    # Linux collection agent + synthetic sender
├── dashboard/                # legacy templates/static (not served at the ingress)
├── deploy/
│   ├── docker-compose.yml
│   ├── init-db.sh
│   ├── init-env.py
│   └── linux-agent/          # systemd unit + agent env template
├── docs/                     # architecture, phases, rule reference, roadmap
├── tests/                    # live HTTP + detection + agent tests
├── .env.example
└── README.md
```

## 4. Quick start — local development

### 4.1 Prerequisites
- Docker Engine and the Docker Compose plugin
- Python 3.12 (for the sender/tests), Node.js 20+ (for the SPA)

### 4.2 Configure environment

```bash
cp .env.example .env
chmod 600 .env
python3 deploy/init-env.py        # fills POSTGRES_* and INGEST_API_KEY with strong secrets
```

Key variables (see `.env.example`): `POSTGRES_DB`, `POSTGRES_ADMIN_PASSWORD`, `POSTGRES_PASSWORD`, `INGEST_API_KEY`, `DASHBOARD_ORIGIN`, `DASHBOARD_SECURE_COOKIE`.

### 4.3 Start the backend + database

```bash
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
curl -fsS http://127.0.0.1:8000/health
curl -fsS http://127.0.0.1:8000/api/v1/health
```

Create the first administrator (only while no active admin exists):

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec backend python -m app.identity_admin
```

### 4.4 Run the frontend

Development (proxies `/api` to the backend):

```bash
cd frontend
npm install
npm run dev          # http://127.0.0.1:5173
```

Production build:

```bash
cd frontend && npm run build      # outputs frontend/dist
```

Serve `frontend/dist` with any static server, or use the nginx deployment below.

### 4.5 Send synthetic events

```bash
EVENT_API_URL=http://127.0.0.1:8000/api/v1/events python3 -B -m agent.sender --scenario mixed --count 50
```

## 5. Deploy on a VM (nginx + HTTPS)

This is the reference deployment used in the lab: the full stack inside a Linux VM, reached from the host through VirtualBox NAT.

### 5.1 Provision the VM
- Ubuntu 24.04/26.04, 4 GB RAM, ~25 GB disk, 4 vCPU recommended.
- Install Docker: `sudo apt-get install -y docker.io` and add the Compose plugin (or use the Docker apt repository).
- Optional: a host-only network or NAT port forwarding.

### 5.2 Deploy the stack in the VM

```bash
sudo mkdir -p /opt/cloudsentinel-app && sudo chown "$USER" /opt/cloudsentinel-app
# copy the project into /opt/cloudsentinel-app
cd /opt/cloudsentinel-app
cp .env.example .env && chmod 600 .env && python3 deploy/init-env.py
# point the app at the address analysts use (through nginx)
sed -i 's|^DASHBOARD_ORIGIN=.*|DASHBOARD_ORIGIN=https://127.0.0.1:8080|' .env
docker compose --env-file .env -f deploy/docker-compose.yml up -d --build
```

Keep the backend on loopback (default `127.0.0.1:8000`) so only nginx is exposed.

### 5.3 Build and host the SPA

```bash
cd /opt/cloudsentinel-app/frontend
npm ci && npm run build
sudo mkdir -p /opt/cloudsentinel-app/frontend-dist
cp -r dist/* /opt/cloudsentinel-app/frontend-dist/
```

### 5.4 nginx TLS reverse proxy

Generate a certificate (use a real CA in production):

```bash
sudo mkdir -p /etc/ssl/cloudsentinel
sudo openssl req -x509 -nodes -days 365 -newkey rsa:2048 \
  -keyout /etc/ssl/cloudsentinel/cloudsentinel.key \
  -out    /etc/ssl/cloudsentinel/cloudsentinel.crt \
  -subj "/CN=127.0.0.1" -addext "subjectAltName=IP:127.0.0.1"
```

`/etc/nginx/sites-available/cloudsentinel`:

```nginx
server { listen 80 default_server; return 301 https://127.0.0.1:8080$request_uri; }

server {
    listen 443 ssl default_server;
    listen 8080 ssl;
    server_name _;
    ssl_certificate     /etc/ssl/cloudsentinel/cloudsentinel.crt;
    ssl_certificate_key /etc/ssl/cloudsentinel/cloudsentinel.key;

    root  /opt/cloudsentinel-app/frontend-dist;
    index index.html;
    client_max_body_size 2m;

    location /api/ { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $http_host; }
    location = /health { proxy_pass http://127.0.0.1:8000; }
    location /docs   { proxy_pass http://127.0.0.1:8000; proxy_set_header Host $http_host; }
    location /dashboard { return 301 https://127.0.0.1:8080/; }
    location / { try_files $uri /index.html; }
}
```

```bash
sudo ln -sf /etc/nginx/sites-available/cloudsentinel /etc/nginx/sites-enabled/cloudsentinel
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```

### 5.5 Reach it from the host
With VirtualBox NAT, forward host `8080` to guest `8080` (and `2222` → `22` for SSH):

```bash
VBoxManage modifyvm "<vm>" --natpf1 "web,tcp,127.0.0.1,8080,,8080"
VBoxManage modifyvm "<vm>" --natpf1 "ssh,tcp,127.0.0.1,2222,,22"
```

Then open **https://127.0.0.1:8080/** on the host (accept the self-signed certificate).

### 5.6 Auto-start and backups (systemd)

`/etc/systemd/system/cloudsentinel.service`:

```ini
[Unit]
Description=CloudSentinel Docker Compose stack
Requires=docker.service
After=docker.service network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/cloudsentinel-app
ExecStart=/usr/bin/docker compose --env-file .env -f deploy/docker-compose.yml up -d --wait --wait-timeout 120
ExecStop=/usr/bin/docker compose --env-file .env -f deploy/docker-compose.yml down

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cloudsentinel.service
```

Daily database backup (`deploy/backup.sh` writes `pg_dump | gzip` to `/var/backups/cloudsentinel`, 14-day retention) can be scheduled with a systemd timer. See [Operations](#10-operations-and-backups).

### 5.7 Kubernetes (minikube) alternative

The same stack can run inside a local minikube cluster. Install minikube/kubectl in the VM, start the cluster, then run `bash k8s/deploy.sh`; the script creates secrets from `.env`, migrates data from the Compose database, builds both images and applies the manifests. The frontend NodePort `30080` is forwarded from host `8090`, so the console is at **https://127.0.0.1:8090/**.

```bash
minikube start --driver=docker --cpus=2 --memory=3072
bash k8s/deploy.sh
kubectl -n cloudsentinel get pods
```

See [`docs/kubernetes.md`](docs/kubernetes.md) for details and operational commands.

## 6. Linux collection agent

The agent reads the host journal and delivers normalized events to the ingestion API.

```bash
sudo groupadd --system cloudsentinel-agent
sudo useradd --system --gid cloudsentinel-agent --no-create-home --shell /usr/sbin/nologin cloudsentinel-agent
sudo install -d -m 0755 /opt/cloudsentinel/agent
sudo install -m 0644 agent/*.py /opt/cloudsentinel/agent/
sudo install -d -m 0750 /etc/cloudsentinel
sudo install -m 0640 deploy/linux-agent/agent.env.example /etc/cloudsentinel/agent.env
sudoedit /etc/cloudsentinel/agent.env        # set AGENT_* and INGEST_API_KEY
sudo install -m 0644 deploy/linux-agent/cloudsentinel-agent.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now cloudsentinel-agent
```

The unit runs unprivileged with the `systemd-journal` group and persists its checkpoint in a SQLite state file. See [`docs/linux-agent-guide.md`](docs/linux-agent-guide.md).

## 7. Detection rules

| Code | Severity | Condition |
|---|---|---|
| CS-001 | High | Repeated authentication failures (threshold in a window) for one account or source |
| CS-002 | High | Successful login after repeated failures |
| CS-003 | Medium | Authentication failure against a configured privileged account |
| CS-004 | High | Explicitly unexpected privileged account creation or privilege grant |
| CS-005 | Medium | Critical service stopped outside approved maintenance |
| CS-006 | High | Distributed failures for one account from several source addresses |
| CS-007 | High | Privileged account login from a new source address |
| CS-008 | Medium | Burst of account creation |
| CS-009 | Medium | Privileged activity outside approved hours |
| CS-010 | Medium | Critical service flapping |
| CS-011 | High | One source failing against several accounts |

Rules are deterministic and configurable through the API/console. Full reference: [`docs/detection-rules.md`](docs/detection-rules.md).

## 8. API reference

**v2 (used by the console)** — cookie session auth, `X-CS-Action: dashboard` header on mutations.

| Method | Path | Role |
|---|---|---|
| POST | `/api/v2/auth/login` · `/api/v2/auth/logout` | public / session |
| GET | `/api/v2/me` | viewer |
| GET | `/api/v2/overview?hours=` · `/api/v2/analytics?hours=` | viewer |
| GET | `/api/v2/events` · `/api/v2/events/{id}` | viewer |
| GET | `/api/v2/alerts` · `/api/v2/alerts/{id}` | viewer |
| PATCH | `/api/v2/alerts/{id}` | analyst/admin |
| GET | `/api/v2/profile` · `/api/v2/profile/activity` | session |
| POST | `/api/v2/profile/password` | session |
| GET | `/api/v2/rules` | viewer |
| PATCH | `/api/v2/rules/{code}` | admin |
| GET | `/api/v2/users` · `/api/v2/audit` | admin |

**v1 (ingestion + compatibility)** — `POST /api/v1/events` (machine API key), `GET /api/v1/events`, `GET/PATCH /api/v1/alerts`, `GET /api/v1/detection-rules`, `GET /api/v1/metrics/summary`.

Interactive schema at `/docs` and `/openapi.json` (development mode).

## 9. Security model

- Uvicorn and PostgreSQL stay on loopback / a private Docker network; only nginx is exposed.
- Machine ingestion authentication is separate from human session authentication.
- Argon2id password hashing; PostgreSQL-backed sessions with hashed tokens; 30-minute idle and 8-hour absolute lifetime.
- CSRF protection via exact `Origin` match plus an `X-CS-Action` header on all mutations.
- Role-based access control (`admin` / `analyst` / `viewer`) with audit logging of privileged actions.
- The agent runs as a dedicated non-root systemd service with no capabilities.
- Do not expose the dashboard directly to the public internet; Phase 8 defines the production boundary (HTTPS, firewall, secrets, backups).

### 9.1 Roles

| Role | Capabilities |
|---|---|
| **Owner** | Full control; create and manage accounts including other owners, promote roles, manage rules, audit access |
| **Admin** | Application control, user management (not owners), rule management, audit access |
| **Security Analyst** | View and investigate events/alerts, acknowledge and resolve alerts, assign alerts |
| **Viewer** | Read-only access to events, alerts and rules |

Administrators and owners create users from **Users** in the console (`POST /api/v2/users`); passwords are temporary and force a change on first use. Only an owner can create or promote another owner, and the last active owner/admin cannot be demoted.

## 10. Operations and backups

```bash
# lifecycle
docker compose --env-file .env -f deploy/docker-compose.yml ps
docker compose --env-file .env -f deploy/docker-compose.yml logs -f backend
docker compose --env-file .env -f deploy/docker-compose.yml down      # keeps the volume

# backup (run in the VM)
sudo /opt/cloudsentinel-app/deploy/backup.sh
```

Recovery outline: stop the stack, recreate the database if the volume was removed, then
`gunzip -c /var/backups/cloudsentinel/<file>.sql.gz | docker compose exec -T db psql -U postgres -d cloudsentinel`, and start the stack again.

## 11. Testing and verification

```bash
# backend contract + detection tests (against the running stack)
EVENT_API_URL=http://127.0.0.1:8000/api/v1/events python3 -B -m unittest discover -s tests -p 'test_phase*.py' -v
python3 -B -m unittest discover -s tests -p 'test_linux*.py' -v
bash tests/verify-foundation.sh
```

The suite covers ingestion, duplicate handling, all 11 detection rules with labeled datasets, RBAC, the dashboard API, and the Linux agent. The deployed build passed 24 phase tests, 7 agent tests and the foundation script, and the React console was validated in a real browser.

## 12. Documentation and roadmap

- [`docs/architecture-v2.md`](docs/architecture-v2.md) — layered backend + React SPA design.
- [`docs/phase-7b-vm-deployment.md`](docs/phase-7b-vm-deployment.md) — VM deployment, TLS ingress, backups.
- [`docs/phase-9-enhancement-plan.md`](docs/phase-9-enhancement-plan.md) — detection and dashboard upgrade.
- [`docs/detection-rules.md`](docs/detection-rules.md) — rule reference and configuration.
- [`docs/roadmap.md`](docs/roadmap.md) — phase status.

| Phase | Scope | Status |
|---|---|---|
| 1–6 | Foundation, ingestion, detection engine, dashboard, authentication | Completed |
| 7A–7C | Linux agent and real VM integration | Completed |
| 9 | 11 detection rules, analytics, exports | Completed |
| 10 | Layered backend + React SPA rebuild | Completed |
| 8 | Public cloud deployment | Planned |

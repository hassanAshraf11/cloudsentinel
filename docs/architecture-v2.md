# CloudSentinel v2 architecture

Status: implemented and deployed in the lab VM (December 2026).

## Goals

Replace the monolithic server-rendered application with a layered backend and a real single-page application, without changing the PostgreSQL schema so existing events, alerts, evidence and users are preserved.

## Layers

```text
frontend/  React + TypeScript SPA (Vite)
   |
   | HTTPS  /api/v2/*
   v
nginx (TLS, static SPA, reverse proxy)
   |
   v
backend/app/v2/
   api.py          HTTP transport: /api/v2 router, validation, auth guard
   services.py     use cases: auth, events, alerts, rules, analytics
   repositories.py SQLAlchemy queries and ORM-to-domain mapping
   domain.py       framework-free view models
   schemas.py      transport contracts (filters, updates, login)
   |
   v
PostgreSQL (unchanged schema: events, alerts, alert_events, detection_rules, users, ...)
```

The original v1 modules remain in place under `backend/app/` and continue to serve the legacy `/dashboard` pages and the alert/detection APIs. The v2 layer reuses the same session store, CSRF check and detection engine, so both frontends share one source of truth and one database.

## Frontend

- `frontend/` — React 18, TypeScript, Vite, Chart.js, lucide icons.
- Build output is deployed to `/opt/cloudsentinel-app/frontend-dist` on the VM and served by nginx.
- Pages: Overview, Events, Alerts, Triage board, Threat hunt, Analytics, Detection rules, System status, Users, Audit log.
- Design system v3: a single dark theme — obsidian background with a gradient mesh, glassmorphism panels, cyan/violet accents, Space Grotesk headings and JetBrains Mono data.
- Full **user profile** page: account details, role permissions, session policy, password change and recent audit activity. An open-alert badge and a profile chip live in the top bar.
- The legacy server-rendered `/dashboard` is **retired at the ingress**: nginx redirects it to the SPA root. It remains callable directly on the backend port for regression tests only.
- Cookie session auth with `X-CS-Action: dashboard` CSRF header; same `DASHBOARD_ORIGIN` policy as v1.
- Capabilities: KPI cards, line/doughnut charts, alert detail drawer with acknowledge/resolve/assign, server-side filtering and pagination, triage lanes, hunt pivots, rule enable/disable, role-gated admin pages, `Ctrl+K` command palette, responsive layout.

## API surface

| Method | Path | Role |
|---|---|---|
| POST | `/api/v2/auth/login` | public (CSRF headers required) |
| POST | `/api/v2/auth/logout` | authenticated |
| GET | `/api/v2/me` | viewer |
| GET | `/api/v2/overview?hours=` | viewer |
| GET | `/api/v2/analytics?hours=` | viewer |
| GET | `/api/v2/events`, `/api/v2/events/{id}` | viewer |
| GET | `/api/v2/alerts`, `/api/v2/alerts/{id}` | viewer |
| PATCH | `/api/v2/alerts/{id}` | analyst / admin |
| GET | `/api/v2/rules` | viewer |
| PATCH | `/api/v2/rules/{code}` | admin |
| GET | `/api/v2/users`, `/api/v2/audit` | admin |

Legacy v1 endpoints remain available for compatibility and tests.

## Deployment

- nginx listens on `8080` (and `443` internally) with the lab self-signed certificate.
- `/` serves the SPA (`try_files $uri /index.html`), `/api/` and `/dashboard` proxy to Uvicorn on `127.0.0.1:8000`.
- VirtualBox NAT maps host `8080 → guest 8080`; SSH remains `2222 → 22`.
- PostgreSQL stays on the private Docker network with no host port.
- `cloudsentinel.service`, `cloudsentinel-agent.service` and the backup timer are unchanged.

## RBAC and user management

Roles form a hierarchy: **owner → admin → security analyst → viewer**. `Access.manager` covers owner/admin/analyst, `Access.admin` covers owner/admin, and `Access.owner` is owner-only. The v2 API exposes `POST /api/v2/users`, `PATCH /api/v2/users/{id}` and `POST /api/v2/users/{id}/reset`; owner creation/promotion is restricted and the last active owner/admin cannot be demoted. The Users page in the SPA provides create, edit and reset actions.

A `0005_roles` Alembic migration widened the database role check constraint to include `owner` without changing any other schema.

## Kubernetes option

The same containers can be deployed to minikube using the manifests in `k8s/` and `k8s/deploy.sh`. PostgreSQL becomes a StatefulSet with a PVC, the backend and frontend become Deployments, and the frontend Service exposes NodePort 30080. See [`kubernetes.md`](kubernetes.md).

## Data preservation

The rebuild did not alter the database schema. Before and after the cut-over the deployment reported the same stored events, alerts and users; the v2 API reads the existing tables directly.

## Verification

- 24 phase tests, 7 Linux-agent tests and `tests/verify-foundation.sh` passed after the rebuild.
- All 11 rules still validate with `missed=0 unexpected=0 duplicates=0`.
- Recorded data counts before cut-over: 270 events / 37 alerts; v2 API returned both totals.
- Real Chromium walkthrough of the SPA: login, overview, triage, rules and analytics loaded with no page errors.
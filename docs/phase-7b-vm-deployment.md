# Phase 7B/7C — VM-hosted CloudSentinel deployment

Status: **implemented and validated in the lab** (December 2026).

This phase moved the **entire CloudSentinel stack** into the existing VirtualBox VM `cloud` and made it reachable from the host over HTTPS. It completes the roadmap's VM deployment item (reverse proxy, TLS, restricted ingress, backups) and validates real journal collection from the VM itself.

## Architecture

```text
Host browser / operator
   |  https://127.0.0.1:8080  (self-signed lab certificate)
   |  VirtualBox NAT: 8080 -> guest 8080
   v
VM "cloud" (Ubuntu 26.04.1 LTS, 4 GB RAM)
   |
   +-- nginx 1.28.3 (TLS termination, reverse proxy, POST-only ingestion route)
   |      |
   |      v  127.0.0.1:8000 (loopback only)
   |   FastAPI / Uvicorn backend
   |      |
   |      v  private Docker network (no host port)
   |   PostgreSQL 16 (named volume cloudsentinel_pgdata)
   |
   +-- cloudsentinel-agent.service (dedicated non-root user, systemd-journal group)
          reads ssh.service journal -> POST /api/v1/events on 127.0.0.1:8000
```

Boundaries:
- Uvicorn and PostgreSQL bind to loopback / private Docker network only.
- Only nginx is exposed to the host, on HTTPS 8080.
- `/api/v1/events` permits POST only; other paths pass through for the analyst dashboard.
- The agent uses a dedicated `cloudsentinel-agent` account, no capabilities, and its own SQLite checkpoint under `/var/lib/cloudsentinel-agent`.

## Host access

| Service | URL |
|---|---|
| Dashboard | https://127.0.0.1:8080/dashboard |
| Login | https://127.0.0.1:8080/dashboard/login |
| API docs | https://127.0.0.1:8080/docs |
| Health | https://127.0.0.1:8080/api/v1/health |

The browser will warn about the self-signed certificate; accept it for the lab. nginx listens on `8080` (and `443` internally) inside the VM, so the **same URL** `https://127.0.0.1:8080/dashboard` works from the host (via NAT 8080→8080) and from a browser running inside the VM. Administrator credentials are created with `docker compose ... exec backend python -m app.identity_admin`.

VM SSH for operators: host `127.0.0.1:2222` → guest `22`, user `kera`.

## Host NAT rules

| Name | Host | Guest |
|---|---|---|
| WebServer | 127.0.0.1:8080 | 8080 (nginx HTTPS) |
| cs-ssh | 127.0.0.1:2222 | 22 |

## Automatic startup and backup

- `cloudsentinel.service` — systemd oneshot that runs `docker compose up -d --wait`; enabled.
- `cloudsentinel-agent.service` — journal collector; enabled.
- `cloudsentinel-backup.timer` — daily `pg_dump | gzip` into `/var/backups/cloudsentinel`, 14-day retention; enabled.
- Manual backup: `sudo /opt/cloudsentinel-app/deploy/backup.sh`.

Recovery outline:
1. Stop the stack: `sudo systemctl stop cloudsentinel.service`.
2. Preserve the existing volume or remove it only when intentionally rebuilding.
3. Start only the database, recreate the `cloudsentinel_app` role if the volume was removed, then load the dump with `gunzip -c <backup> | docker compose exec -T db psql -U postgres -d cloudsentinel`.
4. Start the full stack and confirm `/api/v1/health` and the dashboard.

## Validation performed in the VM

- `bash tests/verify-foundation.sh` — passed (migrations, schema, DB outage/recovery, loopback-only binding).
- 23 phase tests — passed (ingestion, detection, RBAC, dashboard).
- 7 Linux agent tests — passed.
- Real events: the agent collected the VM's own `ssh.service` journal. Host-generated SSH logins produced:
  - CS-001 repeated authentication failures (`kera`)
  - CS-002 successful login after failures (`kera`)
  - CS-003 privileged account failure (`root`, after aligning the rule's account list)
- CS-004 and CS-005 were validated with synthetic fixtures, not real VM actions.
- Full VM reboot: stack, agent, nginx and backup timer all started automatically; alerts and events persisted.

## Files added/changed in the VM

- `/opt/cloudsentinel-app` — full project copy (port reverted to loopback 8000, fresh `.env`, `DASHBOARD_ORIGIN=https://127.0.0.1:8080`, secure cookies enabled).
- `/etc/nginx/sites-available/cloudsentinel` — TLS reverse proxy.
- `/etc/ssl/cloudsentinel/` — self-signed certificate and key.
- `/etc/cloudsentinel/agent.env` — private agent configuration (mode 0640).
- `/opt/cloudsentinel/agent/` — installed agent package.
- `/etc/systemd/system/cloudsentinel.service`, `cloudsentinel-backup.service`, `cloudsentinel-backup.timer`.
- `/opt/cloudsentinel-app/deploy/backup.sh`.

## Scope

Phase 8 (public cloud deployment, production CA certificate, firewall hardening beyond the lab, off-VM monitoring) is **not** part of this phase.

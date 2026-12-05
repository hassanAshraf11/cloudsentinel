# Phase 5 verification

**Retained workspace:** [local dashboard](http://127.0.0.1:8000/dashboard). Application version 0.5.0. Schema revision `0003_detection` remained at head and Alembic reported no drift.

## Acceptance results

| Check | Observed result |
| --- | --- |
| Combined HTTP and regression suite | 21 tests passed in 81.631 seconds. All 500 mixed submissions persisted, replay preserved the count, and the 38-event labeled evaluation returned all eight expected alerts with zero missed, unexpected or duplicate alerts. Covered prior ingestion, detection, configuration, evidence, failure recovery and a separate set of dashboard HTTP contracts. |
| Foundation and restart | PostgreSQL and the backend restarted. Alert 906 and linked event 2930 survived. Liveness stayed at HTTP 200 and readiness returned 503 during the controlled database outage. Both returned 200 after recovery. |
| Temporary access | Protected pages redirected anonymous requests to sign-in. Anonymous or API-key-only Overview requests returned 401. Session cookies alone could not access the service API. Wrong Host values were rejected. |
| Management and CSRF | Viewer-only mutations, missing action headers, missing or foreign origins and unauthorized elevation were rejected. Elevation rotated and invalidated the previous cookie. A skipped transition returned 409, an authorized acknowledgement succeeded, and logout revoked the session. |
| Metrics and explorers | Three isolated events causing three alerts produced exact count deltas. Time-series totals and severity totals reconciled; unsupported ranges were rejected. Source filters, search, deterministic paged results and specific linked evidence were verified. |
| Safe content and credentials | Inert angle-bracket log strings rendered as text. Chromium found no injected element. Tests scanned dashboard HTML, returned JSON and JavaScript for the configured service/database credentials, dashboard passwords and current session identifier. |
| Empty workspace | Before loading the demo, the live browser showed zero events and the appropriate empty alert queue. Five registered rules were available. |
| Polling and recovery | A browser-controlled outstanding request exposed the busy state and disabled refresh. A simulated network failure produced a visible error. Manual retry restored the workspace. |
| Browser rendering | Playwright 1.62.0 drove Chromium 151.0.7922.34 against the real local stack. The browser exercised viewer sign-in, theme switching, time ranges, event and alert navigation, metadata, evidence, confirmation and status feedback. Desktop was 1440×960; laptop 1024×768 and mobile 390×844 passed viewport overflow checks. Mobile menu navigation worked. |
| Network and runtime | The backend remained bound to 127.0.0.1:8000, PostgreSQL had no host binding, and its existing data volume and internal network remained in use. Backend UID/GID was 10001:10001 with capabilities dropped. The dashboard was served by the existing FastAPI container. |

## Demonstration evidence

The retained run ID is **`20261130T2223Z`**, source **`dashboard-demo-20261130T2223Z`**. It contains **140 events across four synthetic hosts** and **six alerts**. CS-001, CS-002, CS-003 and CS-005 each produced one alert. CS-004 produced two distinct alerts, one for the reported privileged creation and one for the grant. Four alerts are open, one is acknowledged and one is resolved. Four are high severity and two are medium.

Replay returned 140 duplicate receipts and created zero new events. A separate run, `20261130T2023Z`, was loaded and cleaned with its own run ID. Cleanup removed exactly its 140 events and six alerts. Automated fixtures used separate generated sources and were removed. All five detection rules remain enabled.

```bash
# Reproduce the retained run without adding duplicate records.
python3 -B -m agent.dashboard_demo load --run 20261130T2223Z

# Remove only the retained demonstration when it is no longer needed.
python3 -B -m agent.dashboard_demo clean --run 20261130T2223Z
```

## Screenshots

Screenshots were captured from the actual Chromium renderer. The sign-in capture precedes credential entry, and populated screens use the retained demo.

| View | Screenshot |
| --- | --- |
| Sign in | [Login](screenshots/login.png) |
| Security overview | [Desktop](screenshots/overview.png) and [mobile](screenshots/overview-mobile.png) |
| Event explorer | [Event list](screenshots/events.png) and [event details](screenshots/event-details.png) |
| Alert queue | [Alerts](screenshots/alerts.png) |
| Alert investigation | [Evidence timeline](screenshots/investigation.png) |
| Detection rules | [Rule catalog](screenshots/rules.png) |
| System status | [Readiness and totals](screenshots/status.png) |

## Reproduction

Run from the project root against the built local stack. The empty check is intended for a genuinely empty event/alert workspace. It does not erase existing records.

```bash
bash tests/verify-foundation.sh
python3 -B -m unittest discover -s tests -p 'test_phase*.py' -v
python3 -B -m tests.dashboard_browser --screenshots 20261130T2223Z
```

The host already had the Playwright Python package but lacked its compatible browser binary. Headless Chromium and its helper were installed under ignored project directory `.browser-test/`. Browser tests direct temporary files and XDG cache/config paths there. On a fresh machine, use an existing Playwright installation or a project-isolated Python environment. For the matching pinned runtime, set `PLAYWRIGHT_BROWSERS_PATH="$PWD/.browser-test/browsers"` before `python3 -m playwright install chromium --only-shell`. No host-wide browser package was installed. Compose selected its installed Docker builder when Bake was unavailable.

## Implementation inventory and limits

| Area | Files |
| --- | --- |
| Backend | New `backend/app/dashboard.py`, `dashboard_headers.py`, `dashboard_sessions.py`, `dashboard_metrics.py`. Updated `main.py`, `config.py`, `events.py`, `event_schemas.py` and `alert_api.py`. Added `backend/dashboard-requirements.txt` and adjusted the Dockerfile and build-context allowlist. |
| Dashboard | Jinja2 templates in `dashboard/templates/`, first-party styling, JavaScript and branding in `dashboard/static/`. Bootstrap 5.3.8, Chart.js 4.5.1 and Barlow 5.2.8 assets with licenses under `dashboard/static/vendor/`. Jinja2 3.1.6 runs in the backend image. |
| Configuration and demo | Updated Compose configuration, credential initializer, private `.env`, `.env.example` and `.gitignore`. Added `agent/dashboard_demo.py`. |
| Tests and documentation | Added `tests/test_phase5.py`, `tests/dashboard_browser.py` and `tests/__init__.py`. Updated README, architecture and roadmap. Added the dashboard guide, this verification report and nine screenshots. |

Shared temporary passwords provide local workspace access. Sessions are single-process and expire on restart. A modern browser with Secure-cookie support on loopback is required. Polling provides periodic snapshots, and separate queries can observe concurrent commits during a refresh. Time-limited views age naturally; the event and alert explorers keep the retained records accessible. Mobile tables scroll horizontally.

All project modifications remained inside the authorized CloudSentinel directory. No Git operations were performed. No host packages, cloud resources or unrelated Docker resources were modified.

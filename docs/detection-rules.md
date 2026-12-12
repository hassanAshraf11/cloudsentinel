# Detection rules and investigation API

## Rule catalog

Each rule has a stable code, display name, description, severity, enabled flag and validated JSON configuration in PostgreSQL. Startup inserts missing definitions and fills absent name/severity on older matching rows. It preserves operator settings and disabled flags. Changes apply to subsequent evaluations.

| Code | Default severity | Condition and evidence |
| --- | --- | --- |
| CS-001 | High | Within one source and normalized host, five authentication failures in an inclusive 300-second occurrence-time window qualify by the same IP **or** the same username. Each dimension must independently reach the threshold. The evidence is the union of all failures in qualifying groups. |
| CS-002 | High | A successful login for the same source, host and username follows at least five failures in the preceding 300 seconds. The lower bound is inclusive and the success timestamp is exclusive for failures. Evidence includes the success and every qualifying failure. The alert invites investigation of the sequence. |
| CS-003 | Medium | A failure targets an account listed in `accounts`, initially `["demo-admin"]`. Evidence is the failed login. |
| CS-004 | High | A `privilege_granted` event explicitly specifies `authorization: "unexpected"`, or a `user_created` event supplies both that context and the boolean `privileged: true`. Evidence is the reported change. |
| CS-005 | Medium | A `service_stopped` event names a configured critical service, initially `audit-collector`, outside an approved host/service maintenance interval. Evidence is the reported stop. The default maintenance list is empty. |
| CS-006 | High | Five authentication failures for one account from at least three distinct source addresses in 300 seconds. Evidence is every failure in the window. |
| CS-007 | High | A configured privileged account succeeds from a source address absent from its earlier successful logins in the baseline window (default 30 days). Evidence includes the baseline successes and the new-source success. |
| CS-008 | Medium | Five `user_created` events in one source/host context within 600 seconds. Evidence is every creation in the burst. |
| CS-009 | Medium | A configured privileged account succeeds outside approved hours (default 08:00–24:00 UTC). Evidence is the success. |
| CS-010 | Medium | A configured critical service, initially `audit-collector` or `edge-proxy`, stops three times in one source/host context within 900 seconds. Evidence is every stop in the interval. |
| CS-011 | High | One source address fails authentication against five distinct accounts in 300 seconds. Evidence is every failure from that source. |

Ingestion trims usernames and retains case and domain prefixes. The detector uses exact account identity. It does not equate `Demo-Admin`, `demo-admin` and `DOMAIN\demo-admin`. A missing username disables that comparison only. IP comparisons use PostgreSQL INET. Source and normalized host establish the monitoring context.

CS-004 treats `raw_metadata.authorization` as a sender assertion. Valid values are `approved` and `unexpected`; omission supplies no evidence of unexpected authorization. `privileged`, when present on these event types, must be a JSON boolean. An ordinary account creation, an approved grant or an absent authorization value produces no CS-004 alert. Service names are trimmed, case-sensitive strings up to 128 characters. Free-text messages and event severity do not decide these rules.

## Configuration

Use the `dc` function from the [project README](../README.md). The operator CLI runs inside the backend and applies validated changes in one transaction. `--config` reads a replacement configuration object from stdin. CS-001 and CS-002 each accept an integer threshold of 2–100 and window of 1–3600 seconds. CS-003 accepts an account list. CS-004 accepts an empty configuration object. CS-005 accepts service names and UTC-normalized, timezone-aware maintenance intervals. CS-006 accepts `threshold`, `sources` and `window_seconds`; CS-007 accepts `accounts` and a baseline `window_seconds`; CS-008 accepts `threshold` and `window_seconds`; CS-009 accepts `accounts`, `start_hour` and `end_hour`; CS-010 accepts `services`, `threshold` and `window_seconds`; CS-011 accepts `threshold` and `window_seconds`. All new settings are validated with the same strict, extra-forbidding schema as the original rules.

```bash
dc exec -T backend python -m app.detection.configure CS-001 --config <<'JSON'
{"threshold":5,"window_seconds":300}
JSON
dc exec -T backend python -m app.detection.configure CS-005 --config <<'JSON'
{"services":["audit-collector"],"maintenance":[{"host":"demo-node.example","service":"audit-collector","start":"2026-01-01T01:00:00Z","end":"2026-01-01T02:00:00Z"}]}
JSON
```

A maintenance interval includes its start and excludes its end. It must have a positive duration and match both the monitored host and service. The agent cannot grant a maintenance exemption. To exercise the example configuration, generate a synthetic stop at each boundary on separate sources.

```bash
python3 -B -m agent.sender --scenario critical-service-stop --source demo-maintenance --start 2026-01-01T01:00:00Z
python3 -B -m agent.sender --scenario critical-service-stop --source demo-after-maintenance --start 2026-01-01T02:00:00Z
```

Use `--enabled false` or `--enabled true` on the CLI to disable or enable a rule. Disabled rules create no alerts during ingestion. Re-enabling a rule allows subsequent events to use stored history in their correlation windows. A settings change alone does not initiate a historical scan.

## Transactions, late arrivals and deduplication

A new event, all matching alerts and all evidence links commit together before the 201 response. A transaction-scoped PostgreSQL advisory lock serializes ingestion within each source/host context. Independent contexts can proceed concurrently. Under PostgreSQL's default read-committed isolation, the next lock holder sees the previous holder's committed history. An event-identity conflict returns the existing receipt and skips detection.

Failures roll back the entire ingestion transaction. A missing applicable rule, invalid active configuration or database error produces a retryable error. Reusing the same source event identity permits safe retry after recovery, including when the first HTTP acknowledgement was lost.

CS-001 uses the configured window as an incident inactivity gap. A qualifying endpoint extends an incident for the same context if it shares a qualifying account/IP key and falls within one gap of the incident's match interval. Both keys reaching threshold together open one incident. Continuing matches extend the interval and accumulate unique evidence links. A later burst beyond that gap opens another incident. If a late event bridges separately opened cases, the most recently matched eligible case receives the evidence. Existing case IDs and analyst decisions are retained. The alert's username/IP fields record the initial triggering endpoint; the complete membership is visible in the supporting events.

CS-002 and CS-007 identify an alert by the successful login and its correlation keys. CS-003, CS-004, CS-005 and CS-009 identify an alert by the individual triggering event. CS-006, CS-008, CS-010 and CS-011 group related events by account, service or source key. Two distinct unexpected grants can therefore create two alerts. All rules reuse the composite primary key on `alert_events` to make repeat evidence linking idempotent.

A late failure is evaluated at its own occurrence time and causes already stored, potentially affected failure/success endpoints up to one configured window ahead to be checked again. In-order traffic and a success arriving before its failures are both supported. Equal-time failures can count toward CS-001. A failure with the same time as a success cannot establish that it preceded the success for CS-002. There is no wall-clock lateness cutoff or startup backfill. History must still be present. Configuration at evaluation time applies.

## Alert API

Human endpoints use the dashboard session cookie. An administrator or analyst can manage alerts with same-origin CSRF headers. The ingestion key permits event submission only.

| Endpoint | Contract |
| --- | --- |
| `GET /api/v1/alerts` | Filter by `severity`, `status`, rule code (`rule`), normalized `host`, `source`, and inclusive `start` / `end` on alert creation time. Newest creation time first, then descending ID. |
| `GET /api/v1/alerts/{id}` | Alert description, rule, severity, status, initial identity, assignee ID, resolution time, first/last occurrence match times, evidence count and a page of stored events. Evidence sorts by occurrence time then ID, ascending. |
| `PATCH /api/v1/alerts/{id}` | Accepts `{"status":"acknowledged"}` or another valid target state. An administrator or analyst session is required. |
| `GET /api/v1/detection-rules` | Rule definitions, settings and enabled status ordered by stable code. |
| `GET /api/v1/metrics/summary` | Total events, total alerts and alert counts by workflow status from one database statement. |

Lists and alert evidence use `limit` (default 50, maximum 100) and `offset` (0–100000). Open → acknowledged → resolved are the allowed forward transitions. Repeating the current state is idempotent. A skipped or backward transition returns 409, malformed input returns 422 and an unknown alert returns 404. Row locks serialize competing status updates. Resolution records its UTC time, assignee and optional notes. Additional evidence can attach to a resolved incident without reopening it. Analyst assignment, resolution notes and audit records are available from the investigation page.

Example requests with placeholder credentials:

```http
GET /api/v1/alerts?rule=CS-001&severity=high&status=open&limit=10 HTTP/1.1
Host: 127.0.0.1:8000
Cookie: cs_dashboard=<SESSION_TOKEN>
```

```http
PATCH /api/v1/alerts/42 HTTP/1.1
Host: 127.0.0.1:8000
Content-Type: application/json
Cookie: cs_dashboard=<SESSION_TOKEN>
Origin: http://127.0.0.1:8000
X-CS-Action: dashboard

{"status":"acknowledged"}
```

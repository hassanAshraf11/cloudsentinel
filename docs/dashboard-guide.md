# CloudSentinel dashboard

## Start and sign in

Use the [authentication guide](authentication.md) for bootstrap, individual sign-in and role permissions.

## Pages

| Route | Tasks |
| --- | --- |
| `/dashboard` | Choose the last 1, 6, 24 or 168 hours. Inspect totals, activity, severity, workflow, rules, monitored hosts and the six latest alerts. Set polling to 10, 30 or 60 seconds, disable it, or refresh manually. |
| `/dashboard/events` | Search message, source, host, account, type or source event ID. Filter by source, host, type, severity, account, address and inclusive UTC occurrence-time range. Follow an event ID to see all normalized fields and formatted metadata. |
| `/dashboard/alerts` | Search title, description, host, account or rule code. Filter by severity, status, rule, source, host and inclusive UTC creation-time range. Open a detection to investigate. |
| `/dashboard/alerts/{id}` | Review the stored reason, rule settings, identities and match times. Observed evidence uses the actual alert/event links, oldest first, with expandable raw metadata. Authorized sessions can move open alerts to acknowledged and acknowledged alerts to resolved. |
| `/dashboard/rules` | Inspect the five definitions, enabled states, severities, thresholds, windows, configuration and associated all-time alert counts. This page is read-only. |
| `/dashboard/status` | Inspect backend availability, database readiness, version, enabled rules, all-time event/alert totals and snapshot refresh time. |

Lists default to 20 records per page. Event and alert lists retain the API's descending timestamp and ID order. Evidence uses ascending occurrence time and ID. Search is a parameterized, case-insensitive literal substring. Percent and underscore in a search are literal characters. The dark theme is the default. The theme button switches palettes. At narrow widths, use the navigation menu and scroll tables horizontally.

## Metrics and refresh

The Overview JSON route requires a valid dashboard session. PostgreSQL groups events by occurrence time and alerts by creation time into 24 equal intervals. Severity distribution, current alert workflow counts and alerts grouped by rule use the selected creation-time range. High severity counts the exact `high` value. Host activity is the five busiest hosts by event count. Active rules are the current enabled count. Status uses all-time totals. A late synthetic event can appear in an older activity interval while its newly created alert appears near the current time.

Only one Overview request is active at a time. A successful response updates the displayed refresh time. A failed refresh shows an error, retains previously loaded results and allows retry. A successful database-backed query verifies connectivity. The status page can still report a database failure while the backend serves the page.

## Synthetic demonstration

```bash
python3 -B -m agent.dashboard_demo load
python3 -B -m agent.dashboard_demo load --run YYYYMMDDTHHMMZ
python3 -B -m agent.dashboard_demo clean --run YYYYMMDDTHHMMZ
```

Use the exact UTC run identifier printed by the first command in place of the placeholder. Each run uses `dashboard-demo-<run>` as its source and records the run and dataset identifier in event metadata. It spreads normal synthetic logins across four hosts and adds failure/success sequences, a privileged login failure, privilege changes and a stopped critical service. Use an analyst account to update alert status. The same run reproduces event payloads and identities; replay preserves existing workflow changes. Alert creation times reflect actual ingestion.

Cleanup is a local operator command. It restricts deletion to that run's source and marked records, checks evidence ownership, then removes related alerts and events in one transaction. Automated tests use separate random sources. Old runs remain in the explorers after they age out of the Overview time range.

## Access model

See the [security controls](security-controls.md) and [access matrix](access-control-matrix.md).

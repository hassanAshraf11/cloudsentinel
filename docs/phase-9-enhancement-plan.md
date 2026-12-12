# Phase 9 — dashboard and detection enhancement plan

Status: **implemented and verified in the lab VM** (December 2026).

Verification: 24 live phase tests, 7 Linux-agent tests and the foundation script all passed in the VM; a real Chromium walkthrough of the overview and analytics pages produced no page errors.

## Goals

1. Modern, faster SOC dashboard (dark analyst theme, live refresh, better information density).
2. Six additional deterministic detection rules with configurable thresholds and evidence.
3. Stronger analyst workflow: triage, assignment, resolution notes, filtering, export, audit visibility.

## Proposed detection rules

| Rule | Concept | Default config |
|---|---|---|
| CS-006 | Distributed authentication failures across several source IPs for one account | 5 failures, 3 sources, 300 s — **implemented** |
| CS-007 | New source IP for a privileged account after a successful login | privileged accounts, 30-day baseline — **implemented** |
| CS-008 | Burst of account creation | 5 creations, 600 s — **implemented** |
| CS-009 | Privileged activity outside approved hours | privileged accounts, 08:00–24:00 UTC — **implemented** |
| CS-010 | Repeated critical service stops (service flapping) | 3 stops, 900 s, audit-collector/edge-proxy — **implemented** |
| CS-011 | Source IP sweeping multiple accounts | 5 distinct usernames, 300 s — **implemented** |

Each rule must: emit evidence links, respect enabled/config state through the rules API, be covered by unittest cases, and remain conservative (no alert when context is unknown).

## Dashboard enhancements

- Dark SOC theme with clearer severity and status styling.
- Auto-refresh of overview, events and alerts (configurable, with pause control).
- KPI cards, severity distribution, event timeline and top-host/source panels.
- Alert triage drawer: evidence, assignee, resolution notes, state transitions.
- Saved filters and CSV export for events and alerts.
- Quick filters by severity, status, rule, source and time range.
- Responsive layout verified at desktop and mobile widths.

## Non-goals for this phase

- No public cloud deployment or production CA certificate (Phase 8).
- No machine-learning detection; rules stay deterministic.
- No automatic blocking or containment.

## Delivered

- 11 deterministic rules total, each with validated configuration, evidence links, rules-API visibility and labeled test cases.
- New `/dashboard/analytics` page with trend, severity, per-rule activity, event-type, account, source and host panels; data endpoint `/dashboard/data/analytics`.
- CSV export for events and alerts (`/dashboard/events/export.csv`, `/dashboard/alerts/export.csv`) respecting current filters.
- Saved filters and 30-second auto-refresh toggles on the event and alert explorers.
- Modernized dark SOC theme with gradients, refined panels, hover states and responsive layout.
- **UI v2 redesign:** rebuilt design system (new sidebar, sticky command bar, live status pill, card system, sparklines, toast notifications), plus two new analyst workspaces:
  - **Triage board** (`/dashboard/triage`) — open / acknowledged / resolved lanes with inline acknowledge and resolve actions.
  - **Threat hunt** (`/dashboard/hunt`) — query console, quick pivots, latest normalized events and detection coverage map.
  - **Command palette** — `Ctrl+K` or the top-bar search button for navigation and actions.
- Application version `0.7.0`.

All changes are deployed in the VM at `/opt/cloudsentinel-app`.

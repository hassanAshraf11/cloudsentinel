# Phase 6 verification

Migration `0004_identity` adds account role, activation and first-use controls, login time, persistent sessions, audit rows, and acknowledgement and resolution fields. The original demonstration source remains `dashboard-demo-20261130T2223Z`.

The initial foundation test reached the migration head with no schema drift and recovered alert 1532 and event 4600 following the database stop/start and backend restart. The initial Chromium run verified sign-in, creating a viewer, profile, audit navigation and logout. Browser screenshots are available for [sign-in](screenshots/login.png), [users](screenshots/users.png), [profile](screenshots/profile.png) and [audit](screenshots/audit.png).

## Dependency review

A local script queried OSV for 31 installed Python and vendored frontend package/version pairs. The initial findings were:

| Package | Observed version | Fixes reported and outcome |
| --- | --- | --- |
| pip | 25.0.1 | Advisory fixes range from 25.3 to 26.2. The image now pins 26.2.0. |
| pydantic-settings | 2.12.0 | GHSA-4xgf-cpjx-pc3j lists 2.14.2. The image now pins that version. |
| Starlette | 0.50.0 | GHSA-86qp-5c8j-p5mr lists 1.0.1, GHSA-wqp7-x3pw-xc5r and GHSA-x746-7m8f-x49c list 1.1.0, GHSA-jp82-jpqv-5vv3 lists 1.3.0, and GHSA-82w8-qh3p-5jfq lists 1.3.1. The installed FastAPI pin requires Starlette below 0.51. These findings remain open pending a compatible framework upgrade. |

OSV returned no matches for the three queried frontend versions. The scan covers package advisories and does not cover the OS image or rule out application vulnerabilities.

## Operational notes

See [bootstrap and sessions](authentication.md), [role permissions](access-control-matrix.md) and [security controls](security-controls.md). Account fixtures use operator-only database access and real sign-in. The application exposes no testing bypass. Session expiry cleanup runs at sign-in. The process-local login limit is shared across login attempts and resets with the process. Audit records live within the application's database trust boundary.

New backend files include the identity administration module and additive migration. Updated modules cover authentication, sessions, alert accountability, configuration, models, routing and response headers. The dashboard gained users, profile and audit views, role-aware navigation, rule editing and assignment. Tests, the demo loader, Compose, Docker dependencies and project documentation were updated.

## Final verification evidence

The rebuilt image passed 22 HTTP and regression tests in 89.099 seconds. The ingestion regression stored all 500 submissions. The 38-event detection set produced eight expected alerts with zero missed, unexpected or duplicate alerts. The Phase 5 browser suite was adapted to operator-provisioned accounts and verified the real dashboard, including viewer restrictions, an analyst status transition, escaped log content, refresh recovery and mobile navigation. The separate individual sign-in browser test exercised user creation and confirmed that logout revoked access.

A viewer session authorized a read before and after a backend restart. Post-cleanup verification found zero accounts and sessions and exactly 140 events and six alerts under the retained demo source. Bootstrap is left for the operator to complete interactively. Anonymous failed sign-in audit entries from verification can remain as security records.

An initial run overlapped the controlled database outage and a later run overlapped image replacement. The interrupted attempts left two precisely identified test accounts and one test event source. They were removed by exact identity, and the full suite was rerun against the healthy updated image.

An administrator can assign alerts by eligible user ID. The prototype has no analyst directory picker. Application permissions and audit data still share one database trust boundary. The Starlette findings remain open. No host packages or cloud resources were created. All project edits stayed in the authorized directory and no Git operations were performed.

The supplemental five-test identity suite passed, including a direct rule update check that rejected analysts and viewers and rejected an invalid threshold from an administrator. A bounded local login probe hit HTTP 429 after 20 additional failed attempts within the configured window. The final OSV rescan returned ten Starlette records, including aliases, and returned no matches for the updated pip and pydantic-settings versions.

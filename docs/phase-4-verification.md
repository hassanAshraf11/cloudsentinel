# Phase 4 verification

## Result

The final combined run passed all 17 unittest methods (10 Phase 3 regressions and seven Phase 4 checks) in 55.731 seconds. The separate foundation, outage and restart script exited successfully. The targeted transaction test also passed inside the final backend image.

| Check | Observed evidence |
| --- | --- |
| Schema and seed | Alembic reported `0003_detection (head)` with no ORM/schema drift. All five stable rule codes were present after restart. An isolated test restored missing legacy rule metadata while preserving disabled status and operator configuration. |
| Rolling windows | Four failures produced zero alerts. Five matched by IP across different users or by user across different IPs. Separate hosts, absent correlation fields and a fifth failure outside the window did not combine. |
| Late events | A success arrived first. Four failures still produced zero alerts. The fifth arrived late at the inclusive lower boundary, producing one CS-001 and one CS-002 with the exact expected evidence IDs. A later burst beyond the incident gap opened a new case. |
| Concurrency and replay | Eight concurrent failures produced one CS-001 case referencing all eight events. A retry returned 200 and preserved the single case. |
| Configuration and metadata | Privileged and ordinary identity cases, explicit approved/unexpected changes, ordinary account creation, critical/noncritical services and malformed metadata behaved as specified. The isolated maintenance test suppressed the stop at the inclusive start and alerted at the exclusive end. A disabled rule produced no alert. |
| Failure recovery | Tests exercised the ingestion transaction under invalid active configuration and an injected evidence-insert failure after alert creation. Both rolled back. After correction, retry inserted one event, one alert and one evidence link. A subsequent replay was idempotent. The injected failure and rule edits existed only inside a rollback-isolated test connection. |
| Lifecycle and APIs | Tests covered all new endpoints, pagination, host/rule/severity/status/time filters, evidence contents, status transitions, idempotent PATCH, resolution time and consistent summary counts. Missing and wrong-purpose keys returned 401. |
| Restart and outage | Alert ID `604` and evidence event ID `2310` survived a PostgreSQL stop/start and backend restart. Liveness returned 200 and database readiness 503 during the outage. Both returned 200 after recovery. |
| Isolation and cleanup | Each fixture source was generated uniquely. Its own alerts were deleted before its events. Every per-source cleanup assertion passed. The restart script reported both project containers healthy, and the live API served the subsequent acceptance suite. |

## Labeled end-to-end evaluation

`tests/detection_dataset.py` defines 14 deterministic scenario hosts. A generated source isolates each run; timestamps, event sequences and labels stay fixed. For each of five rules on each host, the dataset independently specifies whether one alert is expected and which submitted event first makes the condition observable. Negative examples include ordinary creation, an approved grant, a noncritical stop, missing identities, a below-threshold sequence and a failure outside the window.

| Rule | Expected alerts | Actual alerts |
| --- | ---: | ---: |
| CS-001 | 3 | 3 |
| CS-002 | 1 | 1 |
| CS-003 | 1 | 1 |
| CS-004 | 2 | 2 |
| CS-005 | 1 | 1 |
| **Total** | **8** | **8** |

All **38 events** were submitted through HTTP, accepted with 201 and counted in PostgreSQL. There were **zero missed, unexpected or duplicate alerts**. Across the 70 labeled (scenario host, rule) pairs, TP=8, TN=62, FP=0 and FN=0. On these fixtures precision was 8/8, recall was 8/8 and false-positive rate was 0/62.

| Labeled-run timing | Observed |
| --- | ---: |
| Mean ingestion response | 11.116 ms |
| p95 ingestion response | 14.786 ms |
| Mean database detection latency | 6.349 ms |
| p95 database detection latency | 7.998 ms |
| Total sequential submission loop | 0.423 s |

Response timing runs from the local client's request preparation through receipt processing. Detection latency uses the database clock, from the decisive event's transaction-start receipt timestamp to the new alert's creation timestamp inside the same transaction. This excludes subsequent commit and HTTP return. Percentiles use nearest rank. Total loop time excludes result queries and cleanup.

## Comparable 500-event benchmark

The Phase 3 regression sent 500 sequential mixed events over loopback using the same standard-library agent and nine-event type sequence. The Phase 4 generator also supplies privilege and service metadata used by the active rules. All 500 were accepted and stored. A subsequent duplicate returned HTTP 200 and left 500 stored events before cleanup.

| Metric | Phase 3 reference | Phase 4 observed |
| --- | ---: | ---: |
| Mean ingestion response | 10.433 ms | 20.364 ms |
| p95 ingestion response | Unrecorded | 46.815 ms |
| Total for 500 | 5.267 s | 10.232 s |

In this run, the mean increased by 9.931 ms (1.95× baseline), and the submission loop took 4.965 s longer. Phase 4 includes synchronous history queries and transactional evidence writes. The timing does not isolate the cost of individual rules. It is a sequential local observation, not a capacity measurement.

## Security, problems and limitations

- The backend bound only to `127.0.0.1:8000`. PostgreSQL had no host port and used its internal network and existing volume. Backend UID/GID was 10001:10001, with all capabilities dropped and privilege escalation disabled. Database sessions used UTC and a non-superuser.
- The management, read and ingestion keys and both database passwords were distinct. Project `.env` permissions were 0600. No secret values appeared in other project files or the inspected project container logs.
- A legacy-seeding regression test initially failed because the ORM kept the pre-upsert rule in its identity map. Reloading the stored rows before validation corrected it. Compose used its installed Docker builder when the optional Bake builder was unavailable; existing layers supplied the dependencies.
- Per-source credentials, individual analyst identities, bulk historical backfill and automated remediation are outside Phase 4. Shared credentials and sender-reported privilege authorization limit attribution. Case-sensitive usernames and source/host scoping can separate observations that belong together in a different identity model.
- Large late-arriving bursts can revisit many stored endpoints and evidence links. The prototype serializes each monitoring context and performs correlation synchronously. The labeled fixtures and the single-host benchmark do not estimate real-world detection accuracy or sustained production throughput.

## Reproduce

From the authorized project root, start the stack using the [README](../README.md), with the default rule configuration. Run the following commands sequentially. The foundation verification briefly restarts the two local project services.

```bash
bash tests/verify-foundation.sh
python3 -B -m unittest discover -s tests -p 'test_phase*.py' -v
```

The [rule and API guide](detection-rules.md) documents configuration, maintenance examples, evidence paging, late arrivals, alert transitions and placeholder credentials.

## Implementation inventory

| Area | New files | Updated files |
| --- | --- | --- |
| Detection | `backend/app/detection/{__init__,registry,configure,engine,rules,correlation,incidents}.py` | `backend/app/{events,event_schemas,models,main,errors}.py` |
| Alert API and credentials | `backend/app/alert_api.py` | `backend/app/{auth,config}.py`, `deploy/docker-compose.yml`, `deploy/init-env.py`, `.env.example`, private `.env` |
| Database | `backend/migrations/versions/0003_detection.py` | Earlier revisions preserved |
| Synthetic agent | — | `agent/generator.py`, `agent/sender.py`, `agent/README.md` |
| Verification | `tests/detection_dataset.py`, `tests/detection_transaction.py`, `tests/test_phase4.py` | `tests/check_database.py`, `tests/test_phase3.py` |
| Documentation | `docs/detection-rules.md`, `docs/phase-4-verification.md` | `README.md`, `docs/architecture.md`, `docs/roadmap.md` |

All project modifications were confined to `/home/sons/sons/uni/cloud/CloudSentinel`. No Git operations were performed. Work stopped at Phase 4.

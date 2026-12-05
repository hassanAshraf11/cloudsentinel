# Synthetic log agent

Run from the CloudSentinel project root with Python 3.11 or newer. The agent uses the standard library. It generates event dictionaries in memory and never opens host authentication logs.

```bash
python3 -B -m agent.sender --scenario success-after-failures
python3 -B -m agent.sender --scenario mixed --count 50 --interval 0.1
```

The default endpoint is `http://127.0.0.1:8000/api/v1/events`. To select another loopback port, set `EVENT_API_URL` with the same scheme, IPv4 loopback address and event path. The agent reads `INGEST_API_KEY` from the process environment or the protected project `.env`. It connects directly without proxies or redirects.

| Scenario | One cycle |
| --- | --- |
| `normal-auth` | One successful login for demo-analyst |
| `repeated-failures` | Five rejected logins for the same synthetic user and address |
| `success-after-failures` | Five failures followed by a successful login |
| `privileged-failure` | One rejected login for demo-admin |
| `privileged-creation` | Creation of demo-new-admin followed by a synthetic privilege grant |
| `critical-service-stop` | A critical event describing a synthetic stopped audit service |
| `mixed` | Nine records covering all eight canonical types |

By default the sender emits one cycle. `--count` repeats or truncates the cycle, and `--interval` sets wall-clock seconds between deliveries. Generated timestamps advance by one second per record. Synthetic login activity uses the documentation address `192.0.2.24`.

### Detection examples

Use a fresh source for each independent case. `--count 4` with `repeated-failures` stays below the default threshold. A complete five-event cycle reaches it. The privilege scenario explicitly marks changes as unexpected by default. To generate approved changes, run `python3 -B -m agent.sender --scenario privileged-creation --authorization approved --source demo-approved`. The service-stop scenario supplies `service_name: "audit-collector"`. The [rule guide](../docs/detection-rules.md) gives a maintenance configuration and two fixed-time sender commands to exercise its boundaries.

### Reproduce a run

```bash
python3 -B -m agent.sender --scenario repeated-failures --source demo-lab \
  --run-id lesson-01 --start 2026-01-01T09:00:00Z
```

Run the same command twice to receive five new receipts on the first run and five duplicates on replay for a fresh source/run combination. A new run uses a random identifier by default. IDs are derived from run ID, scenario and sequence position. Fixed start time makes the entire payload reproducible.

Each request has a five-second socket timeout and at most three delivery attempts. Connection failures and HTTP 408, 429, 500, 502, 503 and 504 trigger bounded backoff of 0.25 and 0.5 seconds. Retries reuse the original event ID. Permanent rejections such as 401 or 422 stop the run with a nonzero exit status.

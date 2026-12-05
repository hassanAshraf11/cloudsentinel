# Linux collector

The Python standard-library collector targets Ubuntu Server 24.04 LTS. It reads structured records from `journalctl` by default. Use `--auth-file` for an RFC3339 authentication log with explicitly zoned timestamps. Choose one input for an overlapping log stream. Journal and file identities differ, so collecting both can submit the same observation twice.

```bash
python3 -B -m agent.linux_agent --source lab-node-01 --host lab-node-01.example \
  --state ./lab-node-01.sqlite --unit ssh.service --privileged root --since '1 hour ago'
```

Supply the ingestion key through the protected environment configuration. The sample command targets the existing local ingestion endpoint. Start a distinct collector with a distinct checkpoint for each configured source/host. Use `--unit` and `--privileged` repeatedly for additional service names and account labels. The agent keeps the original occurrence time in UTC and records the journal hostname separately from the configured monitored host. The synthetic generator still runs through `python3 -B -m agent.sender`.

| Observation | Event type and evidence |
| --- | --- |
| OpenSSH accepted or failed authentication | `authentication_success` or `authentication_failure` with username and IPv4/IPv6 when available. A configured privileged username receives high event severity on failure. |
| Explicit user creation from a supported account utility | `user_created` with the account name. |
| Explicit addition to sudo or wheel by a supported group utility | `privilege_granted` with group metadata. Authorization stays unknown. |
| systemd start/stop message ID for a selected unit | `service_started` or `service_stopped` with the systemd service name. |

The journal cursor or file identity and byte position determine each source-event ID. SQLite commits the checkpoint and pending payload atomically. The journal or file reader pauses while the one-record buffer is occupied. HTTP 201 and valid duplicate HTTP 200 receipts clear it. Connection failures and transient status codes retry with exponential backoff capped at 60 seconds. Permanent HTTP 4xx responses stop the collector with the record queued for operator investigation. Interrupting the process leaves the checkpoint and pending event available for restart.

CS-001 and CS-002 use native SSH observations. CS-003 also requires the backend rule's configured account list. The agent's severity setting has no effect on that rule. CS-005 needs the service name in the backend critical-service config and checks the backend maintenance intervals. CS-004 requires a separate trustworthy source of authorization context. A native grant or creation log alone cannot establish that a change was unexpected.

Journal readers depend on host retention. Keep enough history for expected outages and monitor cursor failures. File input stops on rotation or truncation. Preserve the old file and checkpoint, drain any pending event, then start a fresh checkpoint for the replacement file. Traditional syslog timestamps without timezone or year are skipped. PAM-only failures, distro-specific message formats and incomplete privilege records may be unsupported. Messages over 4,096 characters are truncated and marked. The checkpoint contains pending log content and belongs in a private directory.

See the [VM procedure](vm-lab-setup.md) and [verification report](phase-7a-verification.md).

# Individual accounts

Run this command in a terminal from the project root after startup and migration.

```bash
docker compose --env-file .env -f deploy/docker-compose.yml exec backend python -m app.identity_admin
```

Enter a unique administrator username and a password of 12–256 characters. The interactive password prompt hides input. Bootstrap stops when an active administrator already exists. Sign in at the local dashboard and use **Users** to create accounts with temporary passwords. Initial and reset passwords require a change before workspace access.

Passwords use Argon2id. PostgreSQL stores SHA-256 digests of randomly generated session tokens with 30-minute idle and eight-hour absolute deadlines. Successful sign-in rotates the current token. Password changes revoke all prior sessions and issue a new token. Resets, role changes and account activation changes revoke affected sessions. Successful sign-in sweeps expired sessions.

The machine ingestion key authorizes only event submission. Human API reads use the same authenticated session as the dashboard. Mutations require the role and CSRF checks. Legacy shared credential variables are ignored.

See the [access matrix](access-control-matrix.md) and [security controls](security-controls.md).

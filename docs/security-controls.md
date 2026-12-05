# Security controls

CloudSentinel binds to loopback and uses a private PostgreSQL network. The backend retains its non-root user and dropped capabilities. Dashboard and API responses use cache and browser hardening headers. Browser mutations check the exact origin and a custom header, and consume bounded JSON. Event content uses escaped templates and text rendering. Queries bind parameters.

The dashboard cookie is HttpOnly and SameSite Strict. Local HTTP defaults to a cookie without the Secure flag. Production mode requires an HTTPS dashboard origin and Secure cookies and disables interactive API documentation. Configure `APP_ENV=production`, `DASHBOARD_ORIGIN` and `DASHBOARD_SECURE_COOKIE=true` when preparing a separately approved TLS deployment.

The login limit defaults to 30 attempts per 60 seconds in each backend process and can be tuned through Compose. Generic responses cover invalid and inactive identities and unknown names. A shared local limit can temporarily throttle other operators. Sessions persist across backend restarts.

The audit explorer restricts access to administrators. Records carry action, actor where known, target, outcome, transport peer and selected change details. Audit writes for successful sensitive mutations share the mutation transaction. The application database role can modify the audit table. External tamper protection requires a separate logging boundary.

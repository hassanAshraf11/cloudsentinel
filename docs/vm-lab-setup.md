# Future Ubuntu Server lab collector

This is a deployment procedure for a later approved VM setup. The agent uses Ubuntu's Python 3 and `journalctl`, with no third-party Python packages. Transfer the project `agent/` package and the two files in `deploy/linux-agent/` using the approved lab file-transfer method. Keep the application database and dashboard on the CloudSentinel host.

On the future VM, place the package in `/opt/cloudsentinel/agent/`, owned by root and readable by the service account. Create a dedicated system user and group named `cloudsentinel-agent`, with a non-login shell and no home directory. Install the unit into `/etc/systemd/system/cloudsentinel-agent.service`. Copy the example to a root-owned mode-0600 `/etc/cloudsentinel/agent.env`. Edit it privately to set the verified HTTPS ingestion URL, source, host, monitored service, privileged username and ingestion key.

Run the following setup on the future VM from the directory holding the transferred files.

```bash
sudo groupadd --system cloudsentinel-agent
sudo useradd --system --gid cloudsentinel-agent --no-create-home --shell /usr/sbin/nologin cloudsentinel-agent
sudo install -d -m 0755 /opt/cloudsentinel/agent
sudo install -m 0644 agent/*.py /opt/cloudsentinel/agent/
sudo install -d -m 0700 /etc/cloudsentinel
sudo install -m 0600 deploy/linux-agent/agent.env.example /etc/cloudsentinel/agent.env
sudo install -m 0644 deploy/linux-agent/cloudsentinel-agent.service /etc/systemd/system/
sudoedit /etc/cloudsentinel/agent.env
```

The unit runs without root or Linux capabilities. The `systemd-journal` supplementary group grants read access to the system journal on Ubuntu. It can expose records beyond the selected units, so dedicate the account to this service. A filtered, separately provisioned journal would support a narrower read boundary. The optional authentication file mode requires read permission to that specific file and directory traversal permissions. The default unit uses journald and does not request the broader `adm` group.

Once the connection is approved and available, use:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now cloudsentinel-agent
sudo systemctl status cloudsentinel-agent
sudo journalctl -u cloudsentinel-agent --no-pager
sudo systemctl stop cloudsentinel-agent
```

Verify connectivity by reviewing service status and checking for a naturally occurring supported record under the configured source in the authenticated Events explorer. Verify the endpoint certificate chain and hostname before starting. An HTTP 401 indicates a credential problem. For repeated journal reconnects, inspect journal permissions and retention without deleting the checkpoint. For delivery errors, check certificate trust, routing and endpoint configuration. The agent checks certificates using the standard trust store and does not follow redirects.

For future lab connectivity, use a private VM network or an approved VPN between the agent and a dedicated HTTPS reverse proxy. Allow only the VM address or VPN identity. At the proxy, permit only `POST /api/v1/events` and forward to the loopback backend. Use a narrowly scoped ingestion credential, trusted TLS certificate and firewall rules. Do not route the dashboard, other API paths or PostgreSQL through this ingress. No network connection, proxy or VM has been configured during Phase 7A.

To uninstall in the future, stop and disable the unit, drain or privately retain the state directory, then remove the unit and reload systemd. Remove the copied code, private configuration and dedicated user only after verifying they serve no other purpose. Revoke or rotate the transferred ingestion credential through the operator procedure when appropriate.

# Kubernetes (minikube) deployment

The lab VM can run CloudSentinel either as the Docker Compose stack or inside a local Kubernetes cluster. Both use the same images and PostgreSQL schema, so data can be migrated between them.

## What minikube adds

- **Declarative deployment** — the whole stack is described in `k8s/*.yaml` instead of ad-hoc `docker run` commands.
- **Self-healing** — Deployments/StatefulSets restart failed pods; readiness and liveness probes gate traffic.
- **Scalable API** — the FastAPI backend can be scaled with `kubectl scale deployment/cs-backend -n cloudsentinel --replicas=N`.
- **Persistent storage** — PostgreSQL uses a StatefulSet with a PersistentVolumeClaim.
- **Realistic ingress** — an nginx service terminates TLS and proxies `/api/` to the backend, mirroring production.
- **Operational tooling** — `kubectl logs`, `kubectl describe`, `kubectl get` and rollouts replace manual container inspection.

## Install in the VM

minikube and kubectl are not in the Ubuntu repository. Install the upstream binaries:

```bash
KV=$(curl -fsSL https://dl.k8s.io/release/stable.txt)
curl -fL -o /tmp/kubectl "https://dl.k8s.io/release/${KV}/bin/linux/amd64/kubectl"
curl -fL -o /tmp/minikube https://github.com/kubernetes/minikube/releases/latest/download/minikube-linux-amd64
sudo install -m 0755 /tmp/kubectl /tmp/minikube /usr/local/bin/
minikube start --driver=docker --cpus=2 --memory=3072 --kubernetes-version="${KV}"
```

The VM needs at least 6 GB RAM so minikube and the Compose stack can coexist.

## Deploy

```bash
cd /opt/cloudsentinel-app
bash k8s/deploy.sh
```

The script:
1. Creates the `cloudsentinel` namespace, secrets (from `.env`) and the TLS secret.
2. Creates the database init ConfigMap from `deploy/init-db.sh`.
3. Applies the PostgreSQL StatefulSet and waits for it.
4. Migrates data from the running Compose database with `pg_dump` (skipped if Compose is stopped).
5. Builds the backend and frontend images inside minikube's Docker daemon.
6. Applies the backend and frontend manifests and waits for rollout.

Access from the host: **https://127.0.0.1:8090/** through a VirtualBox NAT rule forwarding host `8090` to guest `30080` (the frontend NodePort).

## Useful commands

```bash
kubectl -n cloudsentinel get pods
kubectl -n cloudsentinel logs -f deployment/cs-backend
kubectl -n cloudsentinel logs -f statefulset/cs-db
kubectl -n cloudsentinel port-forward --address 0.0.0.0 svc/cs-frontend 8443:8080
kubectl -n cloudsentinel scale deployment/cs-backend --replicas=2
kubectl -n cloudsentinel exec -it cs-db-0 -- psql -U postgres -d cloudsentinel
minikube dashboard
```

## Files

| Path | Purpose |
|---|---|
| `k8s/namespace.yaml` | `cloudsentinel` namespace |
| `k8s/configmap.yaml` | non-secret application settings |
| `k8s/postgres.yaml` | PostgreSQL StatefulSet + headless Service |
| `k8s/backend.yaml` | FastAPI Deployment + Service |
| `k8s/frontend.yaml` | nginx/SPA Deployment + NodePort Service |
| `k8s/deploy.sh` | one-shot deployment and data migration helper |
| `frontend/Dockerfile`, `frontend/nginx.conf` | SPA image with TLS and API proxy |

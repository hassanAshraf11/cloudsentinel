#!/usr/bin/env bash
# Deploy CloudSentinel to minikube. Run from the project root on the VM.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
NS=cloudsentinel
source .env

kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -

kubectl -n "$NS" create secret generic cs-secrets \
  --from-literal=POSTGRES_ADMIN_PASSWORD="$POSTGRES_ADMIN_PASSWORD" \
  --from-literal=POSTGRES_PASSWORD="$POSTGRES_PASSWORD" \
  --from-literal=INGEST_API_KEY="$INGEST_API_KEY" \
  --dry-run=client -o yaml | kubectl apply -f -

TLS_DIR="${TLS_DIR:-/tmp/cloudsentinel-tls}"
kubectl -n "$NS" create secret generic cs-tls \
  --from-file=tls.crt="$TLS_DIR/tls.crt" \
  --from-file=tls.key="$TLS_DIR/tls.key" \
  --dry-run=client -o yaml | kubectl apply -f -

kubectl -n "$NS" create configmap cs-db-init \
  --from-file=10-cloudsentinel.sh=deploy/init-db.sh \
  --dry-run=client -o yaml | kubectl apply -f -

# Database first, so existing data can be restored before the backend starts.
kubectl apply -f k8s/configmap.yaml -f k8s/postgres.yaml
kubectl -n "$NS" rollout status statefulset/cs-db --timeout=600s

# Migrate data from the running Docker Compose database, if present.
if docker compose --env-file .env -f deploy/docker-compose.yml ps db 2>/dev/null | grep -q "Up"; then
  echo "Migrating database from Docker Compose into Kubernetes…"
  docker compose --env-file .env -f deploy/docker-compose.yml exec -T db \
    pg_dump --clean --if-exists -U postgres -d "$POSTGRES_DB" > /tmp/cloudsentinel-migrate.sql
  kubectl -n "$NS" exec -i cs-db-0 -- psql -U postgres -d "$POSTGRES_DB" < /tmp/cloudsentinel-migrate.sql
else
  echo "Compose database not running — starting Kubernetes with a fresh database."
fi

# Build images inside minikube's Docker daemon.
eval "$(minikube docker-env)"
docker build -t cloudsentinel-backend:v2 backend
docker build -t cloudsentinel-frontend:v2 frontend
eval "$(minikube docker-env -u)"

kubectl apply -f k8s/backend.yaml -f k8s/frontend.yaml
kubectl -n "$NS" rollout status deployment/cs-backend --timeout=600s
kubectl -n "$NS" rollout status deployment/cs-frontend --timeout=600s

echo "Deployed. Access: https://127.0.0.1:8091/"
kubectl -n "$NS" get pods

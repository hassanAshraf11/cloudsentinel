#!/usr/bin/env bash
# Run from the CloudSentinel project root. Briefly interrupts its two services.
set -euo pipefail
dc=(docker compose --env-file .env -f deploy/docker-compose.yml)
marker=$(python3 -c 'import uuid; print(uuid.uuid4())')
db_check() {
    "${dc[@]}" exec -T backend python - "$1" "$marker" < tests/check_database.py
}
get() {
    curl --noproxy '*' --connect-timeout 2 --max-time 12 -fsS "http://127.0.0.1:8000$1"
}
check_health() {
    get /health | python3 -c 'import json,sys; data=json.load(sys.stdin); assert data == {"status":"ok"}; print("/health", data)'
    get /api/v1/health | python3 -c 'import json,sys; data=json.load(sys.stdin); assert data == {"status":"ok","database":"connected"}; print("/api/v1/health", data)'
}
"${dc[@]}" config --quiet
"${dc[@]}" up --no-build --wait --wait-timeout 90
check_health
get /docs > /dev/null
get /openapi.json | python3 -c 'import json,sys; paths=json.load(sys.stdin)["paths"]; assert {"/health","/api/v1/health"} <= set(paths); print("OpenAPI paths:", *paths)'
"${dc[@]}" exec -T backend alembic current --check-heads
"${dc[@]}" exec -T backend alembic check
"${dc[@]}" exec -T backend python -m pip --no-cache-dir check
test "$("${dc[@]}" exec -T backend id -u)" = 10001
api=$("${dc[@]}" ps -q backend)
db=$("${dc[@]}" ps -q db)
docker inspect -f '{{json .HostConfig.PortBindings}}' "$api" | python3 -c 'import json,sys; p=json.load(sys.stdin); assert p=={"8000/tcp":[{"HostIp":"127.0.0.1","HostPort":"8000"}]}; print("Backend bindings:",p)'
docker inspect -f '{{json .HostConfig.PortBindings}}' "$db" | python3 -c 'import json,sys; p=json.load(sys.stdin); assert not p; print("PostgreSQL host bindings: none")'
test "$(docker network inspect -f '{{.Internal}}' cloudsentinel_private)" = true
test "$(docker inspect -f '{{range $network, $_ := .NetworkSettings.Networks}}{{$network}}{{end}}' "$db")" = cloudsentinel_private
test "$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql/data"}}{{.Name}}{{end}}{{end}}' "$db")" = cloudsentinel_pgdata

db_check insert
recover() {
    "${dc[@]}" up --no-build --wait --wait-timeout 90 && db_check cleanup
}
trap recover EXIT
"${dc[@]}" stop db
get /health > /dev/null
failure=$(curl --noproxy '*' -sS --max-time 15 -w '\n%{http_code}' http://127.0.0.1:8000/api/v1/health)
python3 -c 'import json,sys; body,code=sys.argv[1].rsplit("\n",1); assert code=="503" and json.loads(body)["error"]["code"]=="database_unavailable"; print("Database offline: liveness 200, readiness",code)' "$failure"
"${dc[@]}" up --no-build --wait --wait-timeout 90 db
"${dc[@]}" restart backend
"${dc[@]}" up --no-build --wait --wait-timeout 90
check_health
db_check verify
db_check cleanup
trap - EXIT
"${dc[@]}" ps

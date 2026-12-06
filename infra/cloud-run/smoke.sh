#!/usr/bin/env bash
# Local production-image checks. No cloud calls or host port bindings.
set -euo pipefail
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/../.."

scope="ledgerguard-day19-$$-${RANDOM}"
api="$scope-api"
web="$scope-web"
db="$scope-db"
network="$scope-net"
cleanup() {
  docker rm -f "$api" "$web" "$db" >/dev/null 2>&1 || true
  docker network rm "$network" >/dev/null 2>&1 || true
}
trap cleanup EXIT
# Dummy credentials exist only inside this disposable Docker network.
owner_url="postgresql+psycopg://ledgerguard:smoke-owner-only@$db/ledgerguard?connect_timeout=2"
runtime_url="postgresql+psycopg://ledgerguard_app:smoke-runtime-only@$db/ledgerguard?connect_timeout=2"

docker build --target production -t ledgerguard-api:day19-smoke backend
docker build --target migration -t ledgerguard-migration:day19-smoke backend
docker build --target production -t ledgerguard-frontend:day19-smoke frontend
docker network create --internal "$network" >/dev/null
docker run -d --name "$db" --network "$network" --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_DB=ledgerguard -e POSTGRES_USER=ledgerguard \
  -e POSTGRES_PASSWORD=smoke-owner-only postgres:16.4-alpine >/dev/null

wait_for() {
  for ((attempt=0; attempt<45; attempt++)); do
    if "$@" >/dev/null 2>&1; then return; fi
    sleep 1
  done
  echo "Timed out waiting for $*" >&2
  return 1
}
wait_for docker exec "$db" pg_isready -h 127.0.0.1 -U ledgerguard -d ledgerguard
for attempt in 1 2; do
  docker run --rm --network "$network" \
    -e APP_ENV=production -e "DATABASE_URL=$owner_url" \
    -e DATABASE_RUNTIME_PASSWORD=smoke-runtime-only ledgerguard-migration:day19-smoke
done
grant_check=$(docker exec "$db" psql -AtX -U ledgerguard -d ledgerguard -c \
  "SELECT version_num, has_table_privilege('ledgerguard_app','audit_events','INSERT'), has_table_privilege('ledgerguard_app','audit_events','UPDATE') FROM alembic_version")
test "$grant_check" = '20261016_0009|t|f'

docker run -d --name "$api" --network "$network" \
  -e PORT=9081 -e APP_ENV=production -e "DATABASE_URL=$runtime_url" \
  -e AUTH_SECRET_KEY=synthetic-smoke-value-for-disposable-container-only \
  -e DEMO_USER_PASSWORD=unused-smoke-password -e RATE_LIMIT_ENABLED=true \
  -e 'ALLOWED_HOSTS=["ledgerguard.example"]' -e 'CORS_ORIGINS=["https://ledgerguard.example"]' \
  -e REDIS_URL=rediss://127.0.0.1:6379/0 \
  -e CELERY_BROKER_URL='rediss://127.0.0.1:6379/0?ssl_cert_reqs=required' \
  -e CELERY_RESULT_BACKEND='rediss://127.0.0.1:6379/1?ssl_cert_reqs=required' \
  ledgerguard-api:day19-smoke >/dev/null
docker run -d --name "$web" --network "$network" -e PORT=8080 \
  ledgerguard-frontend:day19-smoke >/dev/null

wait_for docker exec "$api" python -c \
  'from urllib.request import Request, urlopen; urlopen(Request("http://127.0.0.1:9081/health/live", headers={"Host": "ledgerguard.example"}), timeout=2)'
docker exec -i "$api" python - <<'PY'
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen

assert os.getuid() != 0
base = "http://127.0.0.1:9081"
for path, status in [("/docs", 404), ("/health/ready", 503), ("/api/v1/meta", 503)]:
    try:
        urlopen(Request(base + path, headers={"Host": "ledgerguard.example"}), timeout=15)
    except HTTPError as error:
        assert error.code == status, (path, error.code)
        if path == "/health/ready":
            deps = json.load(error)["detail"]["dependencies"]
            assert deps["database"]["status"] == "up"
            assert deps["redis"]["status"] == "down"
    else:
        raise AssertionError(f"Expected HTTP {status} for {path}")
try:
    urlopen(Request(base + "/health/live", headers={"Host": "invalid.example"}), timeout=5)
except HTTPError as error:
    assert error.code == 400
else:
    raise AssertionError("Unexpected host was accepted")
PY

wait_for docker exec "$web" wget -qO- http://127.0.0.1:8080/healthz
docker exec "$web" sh -ec '
  wget -qO- http://127.0.0.1:8080/ | grep -q "<title>LedgerGuard</title>"
  asset=$(find /usr/share/nginx/html/assets -name "*.js" | head -n 1)
  test -s "$asset"
  if grep -q "http://localhost:8000" "$asset"; then
    echo "Production bundle contains the development API origin" >&2
    exit 1
  fi
  wget -qO- "http://127.0.0.1:8080/assets/${asset##*/}" >/dev/null
  for path in /metrics /api/v1/meta /assets/missing.js; do
    wget -SO /dev/null "http://127.0.0.1:8080$path" 2>&1 | grep -q "404 Not Found"
  done
'
docker exec "$api" celery -A ledgerguard.worker.celery_app report >/dev/null
echo "Production smoke passed: three images, repeatable migration, DB grants, API, frontend and worker entry point."

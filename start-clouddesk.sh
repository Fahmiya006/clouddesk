#!/usr/bin/env bash
# Start CloudDesk on this computer, without Docker.
#
#   ./start-clouddesk.sh            everything: API, background jobs and the website
#   ./start-clouddesk.sh --no-jobs  skip the background jobs (uses less memory; no
#                                   uptime checks or alert emails)
#
# Press Ctrl+C to stop it all. PostgreSQL, Redis and Mailpit keep running in the
# background (they are small); ./stop-clouddesk.sh stops those too.
# First time? Run ./setup-mac.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

JOBS=1
[ "${1:-}" = "--no-jobs" ] && JOBS=0

[ -f .env ] && [ -x backend/.venv/bin/python ] && [ -d frontend/node_modules ] \
  || { echo "Run ./setup-mac.sh first." >&2; exit 1; }

if command -v brew >/dev/null; then
  services="postgresql@17 mailpit"
  [ "$JOBS" = 1 ] && services="$services redis"
  for s in $services; do brew services start "$s" >/dev/null 2>&1 || true; done
fi

# Redis is only needed by the background jobs. Without them the API uses its
# in-memory cache and rate limits.
[ "$JOBS" = 1 ] || export REDIS_URL=

PIDS=()
stop_all() {
  trap - INT TERM EXIT
  echo
  echo "Stopping CloudDesk..."
  for pid in ${PIDS[@]+"${PIDS[@]}"}; do pkill -TERM -P "$pid" 2>/dev/null; kill "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap stop_all INT TERM EXIT

# Prefixes each output line with a name, e.g. "[api] ...".
prefix() { while IFS= read -r line; do printf '[%s] %s\n' "$1" "$line"; done; }

# Runs a command in the background; $! is the command itself, so Ctrl+C stops it.
run() {
  local name="$1"; shift
  "$@" > >(prefix "$name") 2>&1 &
  PIDS+=("$!")
}

(cd backend && .venv/bin/alembic upgrade head)

cd backend
run api .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload --no-access-log
if [ "$JOBS" = 1 ]; then
  run worker .venv/bin/celery -A app.workers.celery_app worker --loglevel=INFO --concurrency=2
  run beat .venv/bin/celery -A app.workers.celery_app beat --loglevel=INFO --schedule /tmp/clouddesk-celerybeat
fi
cd "$ROOT/frontend"
run web ./node_modules/.bin/next dev
cd "$ROOT"

cat <<'EOF'

  CloudDesk is starting (give it ~20 seconds):
    Website      http://localhost:3000
    API docs     http://localhost:8000/docs
    Emails       http://localhost:8025
  Press Ctrl+C to stop.

EOF
wait

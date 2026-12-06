#!/usr/bin/env bash
# Stop the background services CloudDesk uses (PostgreSQL, Redis, Mailpit) to free
# their memory. Your data is kept. ./start-clouddesk.sh starts them again.
set -uo pipefail
for s in postgresql@17 redis mailpit; do brew services stop "$s" >/dev/null 2>&1 || true; done
echo "PostgreSQL, Redis and Mailpit are stopped. Your data is kept."

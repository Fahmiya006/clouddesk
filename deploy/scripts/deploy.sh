#!/usr/bin/env bash
# Builds and (re)starts the production stack, then waits until it is healthy.
# Usage: bash deploy/scripts/deploy.sh                 # runs predeploy checks first
#        SKIP_CHECKS=1 bash deploy/scripts/deploy.sh   # skip tests (not recommended)
source "$(dirname "$0")/_common.sh"

bash "$ROOT/deploy/scripts/check-env.sh"
if [ "${SKIP_CHECKS:-0}" != "1" ]; then
  bash "$ROOT/deploy/scripts/predeploy.sh"
else
  say "Skipping tests because SKIP_CHECKS=1"
fi

say "Building production images"
prod build

say "Starting (database migrations run first, in the 'migrate' service)"
prod up -d --remove-orphans --wait --wait-timeout 180 \
  || { prod ps; prod logs --tail 50 migrate api; fail "Stack did not become healthy"; }

prod ps
site="$(env_value SITE_ADDRESS)"; port="$(env_value HTTPS_PORT)"
url="https://${site:-localhost}"; [ -n "$port" ] && [ "$port" != "443" ] && url="$url:$port"
ok "CloudDesk is running at $url  (health: $url/api/v1/health/ready)"

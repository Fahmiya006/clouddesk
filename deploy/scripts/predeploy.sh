#!/usr/bin/env bash
# Runs EVERY test suite and the production builds. Deploy only if this passes.
# Needs only Docker. Takes a few minutes the first time (downloads images).
# Usage: bash deploy/scripts/predeploy.sh
source "$(dirname "$0")/_common.sh"
T="docker compose -f $ROOT/deploy/compose.test.yml"

cleanup() { $T down -v --remove-orphans >/dev/null 2>&1 || true; }
trap cleanup EXIT

say "1/4 Backend: lint + tests (temporary PostgreSQL and Redis)"
$T run --rm backend-tests || fail "Backend checks failed"
ok "Backend"

say "2/4 Agent: tests"
$T run --rm --no-deps agent-tests || fail "Agent tests failed"
ok "Agent"

say "3/4 Dashboard: lint + type check"
$T run --rm --no-deps frontend-checks || fail "Dashboard checks failed"
ok "Dashboard"

say "4/4 Production images: docker build (runs 'next build' too)"
docker build -q -f "$ROOT/deploy/backend.Dockerfile" -t clouddesk-api:predeploy "$ROOT/backend" >/dev/null \
  || fail "API production build failed"
docker build -q -f "$ROOT/deploy/frontend.Dockerfile" -t clouddesk-web:predeploy "$ROOT/frontend" >/dev/null \
  || fail "Dashboard production build failed"
ok "Production images built"

say "All checks passed. Safe to deploy."

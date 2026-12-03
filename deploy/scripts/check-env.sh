#!/usr/bin/env bash
# Checks .env.production before a deploy. Prints only variable NAMES, never values.
# Usage: bash deploy/scripts/check-env.sh
source "$(dirname "$0")/_common.sh"

[ -f "$ENV_FILE" ] || fail "$ENV_FILE not found. Run: cp .env.production.example .env.production"

problems=0
need() { # name  min_length
  local v; v="$(env_value "$1")"
  if [ -z "$v" ]; then echo "  - $1 is empty"; problems=$((problems+1))
  elif echo "$v" | grep -qi 'change_me\|change-me'; then echo "  - $1 still has the placeholder value"; problems=$((problems+1))
  elif [ "${#v}" -lt "$2" ]; then echo "  - $1 is too short (use at least $2 characters)"; problems=$((problems+1))
  fi
}
need POSTGRES_USER 3
need POSTGRES_DB 3
need POSTGRES_PASSWORD 20
need REDIS_PASSWORD 20
need JWT_SECRET_KEY 32
need SITE_ADDRESS 3

if ! env_value REDIS_PASSWORD | grep -qE '^[A-Za-z0-9]*$'; then
  echo "  - REDIS_PASSWORD must be letters and digits only (try: openssl rand -hex 32)"; problems=$((problems+1))
fi
[ "$(env_value ENVIRONMENT)" = "production" ] || { echo "  - ENVIRONMENT must be production"; problems=$((problems+1)); }

# The secrets file must never be tracked by git.
if git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  if git -C "$ROOT" ls-files --error-unmatch "$ENV_FILE" >/dev/null 2>&1; then
    echo "  - $ENV_FILE is tracked by git! Run: git rm --cached .env.production"; problems=$((problems+1))
  fi
fi

[ "$problems" -eq 0 ] || fail "Fix the $problems problem(s) above in $ENV_FILE"
ok "Production settings look complete"

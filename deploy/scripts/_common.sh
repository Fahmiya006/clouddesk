# Shared helpers for the deploy scripts. Not meant to be run directly.
# Works with the bash that ships with macOS (3.2) and with Linux.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ENV_FILE="${ENV_FILE:-$ROOT/.env.production}"
COMPOSE_FILE="$ROOT/docker-compose.prod.yml"

prod() { docker compose -f "$COMPOSE_FILE" --env-file "$ENV_FILE" "$@"; }

say()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()   { printf '\033[1;32m OK\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31mERR\033[0m %s\n' "$*" >&2; exit 1; }

# Read one value from the env file without "source"-ing it (so nothing in it runs).
env_value() { grep -E "^$1=" "$ENV_FILE" | tail -n 1 | cut -d= -f2- || true; }

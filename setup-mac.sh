#!/usr/bin/env bash
# One-time setup to run CloudDesk on a Mac WITHOUT Docker.
#
#   ./setup-mac.sh
#
# Installs (with Homebrew) PostgreSQL, Redis, Mailpit and Python 3.12, creates the
# database, and installs the Python and Node packages. Safe to run again: steps
# that are already done are skipped. Then start everything with ./start-clouddesk.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31m%s\033[0m\n' "$*" >&2; exit 1; }

command -v brew >/dev/null || fail "Homebrew is needed. Install it from https://brew.sh, then run this again."
command -v node >/dev/null || fail "Node.js is needed. Install it with: brew install node"

say "Installing PostgreSQL, Redis, Mailpit and Python (skipped if already installed)"
for pkg in postgresql@17 redis mailpit python@3.12; do
  brew list --formula "$pkg" >/dev/null 2>&1 || brew install "$pkg"
done
PG_BIN="$(brew --prefix postgresql@17)/bin"
PYTHON="$(brew --prefix python@3.12)/bin/python3.12"

# --- Settings file ------------------------------------------------------------------
if [ ! -f .env ]; then
  say "Creating .env with random secrets"
  cp .env.example .env
  pw="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(24))')"
  jwt="$("$PYTHON" -c 'import secrets; print(secrets.token_urlsafe(48))')"
  sed -i '' "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$pw|; s|^JWT_SECRET_KEY=.*|JWT_SECRET_KEY=$jwt|" .env
fi
# Without Docker everything runs on this computer.
sed -i '' 's|^POSTGRES_HOST=.*|POSTGRES_HOST=localhost|; s|^SMTP_HOST=.*|SMTP_HOST=localhost|' .env

env_value() { grep -E "^$1=" .env | tail -1 | cut -d= -f2-; }
DB_USER="$(env_value POSTGRES_USER)"
DB_PASS="$(env_value POSTGRES_PASSWORD)"
DB_NAME="$(env_value POSTGRES_DB)"
DB_PORT="$(env_value POSTGRES_PORT)"
DB_PORT="${DB_PORT:-5432}"

if [ ! -f frontend/.env.local ]; then
  say "Creating frontend/.env.local (the website uses the real API)"
  printf 'NEXT_PUBLIC_USE_API=true\nAPI_URL=http://localhost:8000\n' > frontend/.env.local
fi

# --- Database -----------------------------------------------------------------------
say "Starting PostgreSQL and creating the '$DB_NAME' database"
brew services start postgresql@17 >/dev/null
for _ in $(seq 1 30); do "$PG_BIN/pg_isready" -q -h localhost -p "$DB_PORT" && break; sleep 1; done
"$PG_BIN/pg_isready" -q -h localhost -p "$DB_PORT" || fail "PostgreSQL didn't start. Check: brew services list"

psql_admin() { "$PG_BIN/psql" -h localhost -p "$DB_PORT" -d postgres -v ON_ERROR_STOP=1 -qtA "$@"; }
if [ "$(psql_admin -c "SELECT 1 FROM pg_roles WHERE rolname = '$DB_USER'")" != "1" ]; then
  psql_admin -c "CREATE ROLE \"$DB_USER\" LOGIN CREATEDB PASSWORD '$DB_PASS'"
else
  psql_admin -c "ALTER ROLE \"$DB_USER\" LOGIN CREATEDB PASSWORD '$DB_PASS'"
fi
if [ "$(psql_admin -c "SELECT 1 FROM pg_database WHERE datname = '$DB_NAME'")" != "1" ]; then
  psql_admin -c "CREATE DATABASE \"$DB_NAME\" OWNER \"$DB_USER\""
fi

# --- Python and Node packages ---------------------------------------------------------
say "Installing the backend's Python packages"
[ -x backend/.venv/bin/python ] || "$PYTHON" -m venv backend/.venv
backend/.venv/bin/pip install -q --upgrade pip
backend/.venv/bin/pip install -q -r backend/requirements-dev.txt

say "Installing the agent's Python packages"
[ -x agent/.venv/bin/python ] || "$PYTHON" -m venv agent/.venv
agent/.venv/bin/pip install -q -r agent/requirements.txt

say "Installing the website's Node packages"
(cd frontend && npm install --no-audit --no-fund)

say "Applying database migrations"
(cd backend && .venv/bin/alembic upgrade head)

say "All set. Start CloudDesk with: ./start-clouddesk.sh"

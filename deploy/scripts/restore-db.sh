#!/usr/bin/env bash
# Restores a backup made by backup-db.sh. REPLACES the current data.
# Usage: bash deploy/scripts/restore-db.sh backups/clouddesk-YYYYMMDD-HHMMSS.dump
source "$(dirname "$0")/_common.sh"
[ $# -eq 1 ] && [ -f "$1" ] || fail "Usage: $0 backups/<file>.dump"
name="$(basename "$1")"
[ -f "$ROOT/backups/$name" ] || fail "Put the file in $ROOT/backups/ first"
printf 'This replaces ALL current CloudDesk data with %s. Type "restore" to continue: ' "$name"
read -r answer; [ "$answer" = "restore" ] || fail "Cancelled"
prod stop api worker beat
prod exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists /backups/'"$name"
prod up -d --wait
ok "Restored $name"

#!/usr/bin/env bash
# Saves a compressed copy of the production database to ./backups/.
# Usage: bash deploy/scripts/backup-db.sh
source "$(dirname "$0")/_common.sh"
mkdir -p "$ROOT/backups"
file="clouddesk-$(date +%Y%m%d-%H%M%S).dump"
say "Backing up database to backups/$file"
prod exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc -f /backups/'"$file"
ok "Saved backups/$file  (keep a copy somewhere other than this computer)"

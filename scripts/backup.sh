#!/usr/bin/env bash
# PostgreSQL backup. Usage: DATABASE_URL=... scripts/backup.sh [directory]
set -euo pipefail
umask 077
dir="${1:-backups}"
mkdir -p "$dir"
out="$dir/raad-$(date -u +%Y%m%dT%H%M%SZ).dump"
pg_dump -Fc --dbname="${DATABASE_URL/postgresql+psycopg/postgresql}" -f "$out.part"
pg_restore --list "$out.part" >/dev/null
mv "$out.part" "$out"
echo "$out"

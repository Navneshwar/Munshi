#!/bin/sh
set -eu

retention_days=${BACKUP_RETENTION_DAYS:-30}
case "$retention_days" in
  ''|*[!0-9]*) echo "BACKUP_RETENTION_DAYS must be a positive integer" >&2; exit 2 ;;
esac
if [ "$retention_days" -lt 1 ]; then
  echo "BACKUP_RETENTION_DAYS must be at least 1" >&2
  exit 2
fi

while :; do
  timestamp=$(date -u +%Y%m%dT%H%M%SZ)
  temporary="/backups/.munshi-${timestamp}.dump.tmp"
  backup="/backups/munshi-${timestamp}.dump"

  if pg_dump --no-password --format=custom --no-owner --no-privileges --file="$temporary"; then
    mv "$temporary" "$backup"
    echo "Database backup completed: $(basename "$backup")"
    find /backups -maxdepth 1 -type f -name 'munshi-*.dump' -mtime "+${retention_days}" -delete
  else
    rm -f "$temporary"
    echo "Database backup failed; the next attempt will run in 24 hours" >&2
  fi

  sleep 86400
done

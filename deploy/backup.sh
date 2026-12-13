#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p backups
compose=(docker compose --env-file .env.cloud -f deploy/compose.yaml)
# Stop the service for a consistent SQLite and media backup. Run only when idle.
"${compose[@]}" stop studio
trap '"${compose[@]}" start studio' EXIT
name="backups/studio-$(date -u +%Y%m%dT%H%M%SZ).tar.gz"
"${compose[@]}" run --rm --no-deps -T --entrypoint tar studio -C /app/data -czf - . > "$name"
echo "Backup saved locally: $name. Copy it off the VM securely."

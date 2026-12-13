#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
test -f .env.cloud || { echo "Run bash deploy/init-env.sh first"; exit 1; }
chmod 600 .env.cloud
docker compose --env-file .env.cloud -f deploy/compose.yaml config -q
docker compose --env-file .env.cloud -f deploy/compose.yaml up -d --build
echo "Check service logs and HTTPS /health with owner credentials. No cloud provisioning performed."

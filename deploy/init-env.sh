#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
if [[ -e .env.cloud ]]; then echo "Existing .env.cloud left unchanged"; exit 1; fi
read -r -p "DNS hostname you control (no https://): " domain
[[ "$domain" =~ ^[a-zA-Z0-9][a-zA-Z0-9.-]*\.[a-zA-Z]{2,}$ ]] || { echo "Invalid hostname"; exit 1; }
password=$(python3 -c 'import secrets; print(secrets.token_urlsafe(36))')
token=$(python3 -c 'import secrets; print(secrets.token_urlsafe(36))')
cat > .env.cloud <<EOF
CREATOR_DOMAIN=$domain
CREATOR_ORIGIN=https://$domain
CREATOR_OWNER_PASSWORD=$password
CREATOR_MCP_TOKEN=$token
CREATOR_DAILY_RENDERS=3
CREATOR_DAILY_STOCK=40
CREATOR_DATA_MB=4096
CREATOR_RESOLUTION=720
CREATOR_JOB_TIMEOUT=900
CREATOR_ENABLE_KOKORO=0
PEXELS_API_KEY=
EOF
echo "Created .env.cloud (mode 600); keep it secret."

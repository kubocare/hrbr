#!/usr/bin/env bash
# ============================================================
# Quick redeploy dashboard to Cloudflare Pages
# Uses saved config from deploy.sh
# ============================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
CONFIG_FILE="$PROJECT_ROOT/scripts/.deploy-config"

RED='\033[0;31m'
GREEN='\033[0;32m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

load_config() {
    local key="$1" default="${2:-}"
    if [ -f "$CONFIG_FILE" ] && grep -q "^${key}=" "$CONFIG_FILE" 2>/dev/null; then
        grep "^${key}=" "$CONFIG_FILE" | cut -d'=' -f2-
    else
        echo "$default"
    fi
}

# Load saved config
HIVEMQ_CLUSTER=$(load_config "HIVEMQ_CLUSTER" "")
HIVEMQ_DASHBOARD_USER=$(load_config "HIVEMQ_DASHBOARD_USER" "")
HIVEMQ_DASHBOARD_PASS=$(load_config "HIVEMQ_DASHBOARD_PASS" "")
RAILWAY_URL=$(load_config "RAILWAY_URL" "")
CF_PROJECT_NAME=$(load_config "CF_PROJECT_NAME" "hrbr-sleep")

if [ -z "$HIVEMQ_CLUSTER" ] || [ -z "$RAILWAY_URL" ]; then
    echo -e "${RED}Missing config. Run ./scripts/deploy.sh first.${NC}"
    exit 1
fi

echo -e "${CYAN}${BOLD}Redeploying dashboard to Cloudflare Pages...${NC}"

# Generate production config
cat > "$PROJECT_ROOT/dashboard/config.json" << CONFIGEOF
{
  "mqtt": {
    "url": "wss://${HIVEMQ_CLUSTER}:8884/mqtt",
    "username": "${HIVEMQ_DASHBOARD_USER}",
    "password": "${HIVEMQ_DASHBOARD_PASS}",
    "clientIdPrefix": "hrbr-dashboard"
  },
  "api": {
    "baseUrl": "${RAILWAY_URL}/api"
  }
}
CONFIGEOF

# Deploy
wrangler pages deploy "$PROJECT_ROOT/dashboard" --project-name "$CF_PROJECT_NAME" --branch main

# Restore local config
cat > "$PROJECT_ROOT/dashboard/config.json" << 'LOCALEOF'
{
  "mqtt": {
    "url": "ws://localhost:9001",
    "username": "",
    "password": "",
    "clientIdPrefix": "hrbr-dashboard"
  },
  "api": {
    "baseUrl": "http://localhost:8081/api"
  }
}
LOCALEOF

echo -e "${GREEN}${BOLD}Dashboard deployed: https://${CF_PROJECT_NAME}.pages.dev${NC}"

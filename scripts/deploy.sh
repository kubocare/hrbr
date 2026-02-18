#!/usr/bin/env bash
# ============================================================
# HRBR V2.0 — Automated Web Deployment Script
#
# Deploys the full stack using free-tier cloud services:
#   - HiveMQ Cloud  (MQTT broker)
#   - Railway       (Backend + PostgreSQL)
#   - Cloudflare Pages (Dashboard)
#
# Usage:
#   ./scripts/deploy.sh              # Full deployment
#   ./scripts/deploy.sh --step 3     # Start from step 3
#   ./scripts/deploy.sh --local-only # Docker Compose only
#
# All services use Google login: aravind@kubocare.com
# ============================================================

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPTS_DIR="$PROJECT_ROOT/scripts"
CONFIG_FILE="$SCRIPTS_DIR/.deploy-config"

# Detect docker compose variant (set properly in step 1, default here for --step skips)
if docker compose version &>/dev/null 2>&1; then
    DOCKER_COMPOSE="docker compose"
elif command -v docker-compose &>/dev/null 2>&1; then
    DOCKER_COMPOSE="docker-compose"
else
    DOCKER_COMPOSE="docker compose"
fi

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
BOLD='\033[1m'
NC='\033[0m'

# ---- Utility Functions ----

info()    { echo -e "${BLUE}[INFO]${NC} $*"; }
success() { echo -e "${GREEN}[OK]${NC} $*"; }
warn()    { echo -e "${YELLOW}[WARN]${NC} $*"; }
error()   { echo -e "${RED}[ERROR]${NC} $*"; }
header()  { echo -e "\n${BOLD}${CYAN}═══════════════════════════════════════════${NC}"; echo -e "${BOLD}${CYAN}  $*${NC}"; echo -e "${BOLD}${CYAN}═══════════════════════════════════════════${NC}\n"; }
prompt()  { echo -en "${YELLOW}▸ $*${NC}"; }

save_config() {
    local key="$1" value="$2"
    # Create or update key in config file
    if [ -f "$CONFIG_FILE" ] && grep -q "^${key}=" "$CONFIG_FILE" 2>/dev/null; then
        sed -i "s|^${key}=.*|${key}=${value}|" "$CONFIG_FILE"
    else
        echo "${key}=${value}" >> "$CONFIG_FILE"
    fi
}

load_config() {
    local key="$1" default="${2:-}"
    if [ -f "$CONFIG_FILE" ] && grep -q "^${key}=" "$CONFIG_FILE" 2>/dev/null; then
        grep "^${key}=" "$CONFIG_FILE" | cut -d'=' -f2-
    else
        echo "$default"
    fi
}

ask() {
    local var_name="$1" prompt_text="$2" default="$3"
    local input saved
    saved=$(load_config "$var_name" "$default")
    if [ -n "$saved" ] && [ "$saved" != "$default" ]; then
        read -rp "$(echo -e "${YELLOW}▸ ${prompt_text} [${saved}]: ${NC}")" input
        input="${input:-$saved}"
    else
        read -rp "$(echo -e "${YELLOW}▸ ${prompt_text}${default:+ [${default}]}: ${NC}")" input
        input="${input:-$default}"
    fi
    save_config "$var_name" "$input"
    eval "$var_name=\"$input\""
}

ask_secret() {
    local var_name="$1" prompt_text="$2"
    local input saved
    saved=$(load_config "$var_name" "")
    if [ -n "$saved" ]; then
        read -rsp "$(echo -e "${YELLOW}▸ ${prompt_text} [****saved****]: ${NC}")" input
        echo
        input="${input:-$saved}"
    else
        read -rsp "$(echo -e "${YELLOW}▸ ${prompt_text}: ${NC}")" input
        echo
    fi
    save_config "$var_name" "$input"
    eval "$var_name=\"$input\""
}

confirm() {
    prompt "$1 [Y/n]: "
    read -r yn
    case "$yn" in
        [nN]*) return 1 ;;
        *) return 0 ;;
    esac
}

check_command() {
    if command -v "$1" &>/dev/null; then
        success "$1 found: $(command -v "$1")"
        return 0
    else
        return 1
    fi
}

wait_for_url() {
    local url="$1" max_attempts="${2:-30}" attempt=0
    info "Waiting for $url to respond..."
    while [ $attempt -lt $max_attempts ]; do
        if curl -sf "$url" -o /dev/null 2>/dev/null; then
            success "Service is live!"
            return 0
        fi
        attempt=$((attempt + 1))
        sleep 5
    done
    warn "Service did not respond after $max_attempts attempts"
    return 1
}

# ---- Parse Arguments ----

START_STEP=1
LOCAL_ONLY=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --step)       START_STEP="$2"; shift 2 ;;
        --local-only) LOCAL_ONLY=true; shift ;;
        --help|-h)
            echo "Usage: $0 [--step N] [--local-only]"
            echo "  --step N      Start from step N (1-6)"
            echo "  --local-only  Only run Docker Compose local test"
            exit 0
            ;;
        *) error "Unknown option: $1"; exit 1 ;;
    esac
done

# ============================================================
# STEP 1: Install Prerequisites
# ============================================================

step1_prerequisites() {
    header "Step 1: Checking & Installing Prerequisites"

    info "Checking required tools..."

    # Git
    if ! check_command git; then
        error "git is not installed. Install it first: sudo apt install git"
        exit 1
    fi

    # Docker
    if ! check_command docker; then
        error "docker is not installed. Install from https://docs.docker.com/get-docker/"
        exit 1
    fi

    # Docker Compose — detect which variant is available
    if docker compose version &>/dev/null; then
        DOCKER_COMPOSE="docker compose"
        success "docker compose (plugin) found"
    elif command -v docker-compose &>/dev/null; then
        DOCKER_COMPOSE="docker-compose"
        success "docker-compose (standalone) found"
    else
        error "docker compose is not installed"
        exit 1
    fi

    # Node.js & npm
    if ! check_command node; then
        error "node.js is not installed. Install from https://nodejs.org/"
        exit 1
    fi

    # GitHub CLI
    if ! check_command gh; then
        warn "GitHub CLI (gh) not found. Installing..."
        sudo apt install -y gh 2>/dev/null || {
            error "Failed to install gh. Install manually: https://cli.github.com/"
            exit 1
        }
    fi

    # Railway CLI
    if ! check_command railway; then
        info "Installing Railway CLI..."
        npm install -g @railway/cli
        success "Railway CLI installed"
    fi

    # Wrangler CLI (Cloudflare)
    if ! check_command wrangler; then
        info "Installing Wrangler CLI (Cloudflare)..."
        npm install -g wrangler
        success "Wrangler CLI installed"
    fi

    # mosquitto-clients (for testing)
    if ! check_command mosquitto_pub; then
        warn "mosquitto-clients not found. Installing for MQTT testing..."
        sudo apt install -y mosquitto-clients 2>/dev/null || warn "Could not install mosquitto-clients (optional)"
    fi

    echo
    success "All prerequisites ready!"
}

# ============================================================
# STEP 2: Local Docker Compose Test
# ============================================================

step2_local_test() {
    header "Step 2: Local Docker Compose Test"

    cd "$PROJECT_ROOT"

    if confirm "Start local Docker stack (Mosquitto + PostgreSQL + sleep-service)?"; then
        info "Starting $DOCKER_COMPOSE..."
        $DOCKER_COMPOSE up -d

        info "Waiting for services to start..."
        sleep 8

        # Test API health
        info "Testing API health endpoint..."
        if curl -sf http://localhost:8081/api/health | python3 -m json.tool 2>/dev/null; then
            success "API is responding!"
        else
            warn "API not responding yet. Check logs: $DOCKER_COMPOSE logs sleep-service"
        fi

        # Test MQTT
        if command -v mosquitto_pub &>/dev/null; then
            info "Publishing test MQTT message..."
            mosquitto_pub -h localhost -p 1883 -t vitals -m \
                '{"board":"KC2507V005","hr":72,"rr":16,"distance":0.9,"presence":true,"lux":35}'
            sleep 2

            info "Checking PostgreSQL for data..."
            $DOCKER_COMPOSE exec -T postgres psql -U hrbr -d hrbr -c "SELECT count(*) as rows FROM vitals;"
        fi

        echo
        if confirm "Local test passed. Shut down Docker stack?"; then
            $DOCKER_COMPOSE down
            success "Docker stack stopped"
        else
            info "Docker stack left running. Stop with: $DOCKER_COMPOSE down"
        fi
    else
        info "Skipping local test"
    fi

    if $LOCAL_ONLY; then
        success "Local-only mode complete!"
        exit 0
    fi
}

# ============================================================
# STEP 3: HiveMQ Cloud Setup
# ============================================================

step3_hivemq() {
    header "Step 3: HiveMQ Cloud Setup (MQTT Broker)"

    echo -e "${BOLD}HiveMQ Cloud requires manual account creation.${NC}"
    echo
    echo "  1. Open: https://console.hivemq.cloud/"
    echo "  2. Click 'Sign Up' → 'Continue with Google'"
    echo "  3. Use: aravind@kubocare.com"
    echo "  4. A free cluster is auto-created"
    echo "  5. Note your Cluster URL (e.g., abc123.s1.eu.hivemq.cloud)"
    echo "  6. Go to 'Access Management' → create credentials:"
    echo "     - Username: hrbr-service   (for backend)"
    echo "     - Username: hrbr-dashboard (for dashboard)"
    echo

    if confirm "Open HiveMQ Cloud in browser now?"; then
        xdg-open "https://console.hivemq.cloud/" 2>/dev/null || \
            open "https://console.hivemq.cloud/" 2>/dev/null || \
            info "Open manually: https://console.hivemq.cloud/"
    fi

    echo
    info "Enter your HiveMQ Cloud details below (saved for later steps):"
    echo

    ask HIVEMQ_CLUSTER "HiveMQ Cluster URL (without wss:// prefix)" ""
    ask HIVEMQ_SERVICE_USER "Backend MQTT username" "hrbr-service"
    ask_secret HIVEMQ_SERVICE_PASS "Backend MQTT password"
    ask HIVEMQ_DASHBOARD_USER "Dashboard MQTT username" "hrbr-dashboard"
    ask_secret HIVEMQ_DASHBOARD_PASS "Dashboard MQTT password"

    # Verify connection (optional)
    echo
    if confirm "Test MQTT connection to HiveMQ Cloud?"; then
        info "Testing MQTT connection..."
        if command -v mosquitto_pub &>/dev/null; then
            if mosquitto_pub -h "$HIVEMQ_CLUSTER" -p 8883 \
                -u "$HIVEMQ_SERVICE_USER" -P "$HIVEMQ_SERVICE_PASS" \
                --capath /etc/ssl/certs/ \
                -t "hrbr/deploy-test" -m '{"test":true}' 2>/dev/null; then
                success "MQTT connection successful!"
            else
                warn "MQTT connection failed. Check your cluster URL and credentials."
                warn "The deployment will continue — you can fix credentials later."
            fi
        else
            warn "mosquitto_pub not available, skipping connection test"
        fi
    fi

    success "HiveMQ config saved!"
}

# ============================================================
# STEP 4: Push to GitHub
# ============================================================

step4_github() {
    header "Step 4: Push to GitHub"

    cd "$PROJECT_ROOT"

    # Check gh auth
    if ! gh auth status &>/dev/null 2>&1; then
        info "Logging into GitHub CLI..."
        echo "  Select: Login with a web browser"
        echo "  Use Google login: aravind@kubocare.com"
        echo
        gh auth login --web --git-protocol https
    else
        success "GitHub CLI already authenticated"
    fi

    # Initialize git if needed
    if [ ! -d "$PROJECT_ROOT/.git" ]; then
        info "Initializing git repository..."
        git init

        # Create .gitignore
        cat > "$PROJECT_ROOT/.gitignore" << 'GITIGNORE'
__pycache__/
*.pyc
*.pyo
data/hrbr_sleep.db
build/
dist/
.env
dashboard/config.json
scripts/.deploy-config
*.egg-info/
.DS_Store
Thumbs.db
GITIGNORE
        success "Created .gitignore"
    fi

    # Check if remote exists
    ask GITHUB_REPO "GitHub repository name" "hrbr-v2"

    if ! git remote get-url origin &>/dev/null 2>&1; then
        info "Creating GitHub repository: $GITHUB_REPO"
        if confirm "Create as private repository?"; then
            gh repo create "$GITHUB_REPO" --private --source=. --push
        else
            gh repo create "$GITHUB_REPO" --public --source=. --push
        fi
        success "Repository created and pushed!"
    else
        REMOTE_URL=$(git remote get-url origin)
        info "Remote already set: $REMOTE_URL"
        if confirm "Push latest changes?"; then
            git add -A
            git commit -m "Deployment: add web deployment infrastructure" 2>/dev/null || info "Nothing new to commit"
            git push -u origin main 2>/dev/null || git push -u origin master 2>/dev/null || {
                # Fresh repo might need initial branch setup
                git branch -M main
                git push -u origin main
            }
            success "Pushed to GitHub!"
        fi
    fi

    # Save repo URL for later
    GITHUB_REPO_URL=$(gh repo view --json url -q '.url' 2>/dev/null || echo "")
    if [ -n "$GITHUB_REPO_URL" ]; then
        save_config "GITHUB_REPO_URL" "$GITHUB_REPO_URL"
        info "Repo URL: $GITHUB_REPO_URL"
    fi
}

# ============================================================
# STEP 5: Deploy Backend to Railway
# ============================================================

step5_railway() {
    header "Step 5: Deploy Backend to Railway"

    # Login to Railway
    if ! railway whoami &>/dev/null 2>&1; then
        info "Logging into Railway..."
        echo "  This opens a browser. Use Google login: aravind@kubocare.com"
        echo
        railway login --browserless 2>/dev/null || railway login
    else
        success "Railway CLI already authenticated: $(railway whoami 2>/dev/null)"
    fi

    # Load HiveMQ config
    HIVEMQ_CLUSTER=$(load_config "HIVEMQ_CLUSTER" "")
    HIVEMQ_SERVICE_USER=$(load_config "HIVEMQ_SERVICE_USER" "")
    HIVEMQ_SERVICE_PASS=$(load_config "HIVEMQ_SERVICE_PASS" "")

    if [ -z "$HIVEMQ_CLUSTER" ]; then
        warn "HiveMQ config not found. Run step 3 first or enter now:"
        ask HIVEMQ_CLUSTER "HiveMQ Cluster URL" ""
        ask HIVEMQ_SERVICE_USER "Backend MQTT username" "hrbr-service"
        ask_secret HIVEMQ_SERVICE_PASS "Backend MQTT password"
    fi

    cd "$PROJECT_ROOT"

    # Create or link Railway project
    info "Setting up Railway project..."
    echo
    echo "  Railway CLI will now create/link a project."
    echo "  If prompted, select 'Create new project'."
    echo

    if ! railway status &>/dev/null 2>&1; then
        railway init 2>/dev/null || {
            warn "Auto-init failed. Trying interactive link..."
            railway link
        }
    else
        success "Railway project already linked"
    fi

    # Add PostgreSQL
    echo
    info "Adding PostgreSQL database..."
    echo
    echo "  ${BOLD}Manual step in Railway dashboard:${NC}"
    echo "  1. Open your project at: https://railway.app/dashboard"
    echo "  2. Click 'New' → 'Database' → 'PostgreSQL'"
    echo "  3. Once created, the DATABASE_URL will be auto-available"
    echo
    if confirm "Open Railway dashboard in browser?"; then
        xdg-open "https://railway.app/dashboard" 2>/dev/null || \
            open "https://railway.app/dashboard" 2>/dev/null || \
            info "Open manually: https://railway.app/dashboard"
    fi

    prompt "Press Enter once PostgreSQL is added..."
    read -r

    # Deploy the service
    info "Deploying sleep-service to Railway..."

    # Set environment variables
    info "Setting environment variables..."
    railway variables set \
        MQTT_BROKER="$HIVEMQ_CLUSTER" \
        MQTT_PORT="8883" \
        MQTT_USE_TLS="true" \
        MQTT_USERNAME="$HIVEMQ_SERVICE_USER" \
        MQTT_PASSWORD="$HIVEMQ_SERVICE_PASS" \
        DEVICE_BOARD_ID="KC2507V005" \
        2>/dev/null || {
        warn "Could not set variables via CLI. Set them manually in Railway dashboard:"
        echo "  MQTT_BROKER=$HIVEMQ_CLUSTER"
        echo "  MQTT_PORT=8883"
        echo "  MQTT_USE_TLS=true"
        echo "  MQTT_USERNAME=$HIVEMQ_SERVICE_USER"
        echo "  MQTT_PASSWORD=****"
        echo "  DEVICE_BOARD_ID=KC2507V005"
    }

    # Deploy from sleep_service directory
    info "Deploying from sleep_service/ directory..."
    cd "$PROJECT_ROOT/sleep_service"
    railway up --detach 2>/dev/null || {
        warn "CLI deploy failed. Railway will auto-deploy from GitHub if connected."
        info "Alternatively, connect your repo in Railway dashboard → Settings → Source"
    }
    cd "$PROJECT_ROOT"

    # Get the domain
    echo
    info "Generating public domain..."
    echo
    echo "  ${BOLD}If not auto-generated, do this in Railway dashboard:${NC}"
    echo "  1. Click your service → Settings → Networking"
    echo "  2. Click 'Generate Domain'"
    echo
    ask RAILWAY_DOMAIN "Enter your Railway domain (e.g., hrbr-sleep-production.up.railway.app)" ""

    if [ -n "$RAILWAY_DOMAIN" ]; then
        RAILWAY_URL="https://${RAILWAY_DOMAIN}"
        save_config "RAILWAY_URL" "$RAILWAY_URL"

        # Verify
        info "Verifying Railway deployment..."
        if wait_for_url "${RAILWAY_URL}/api/health" 12; then
            curl -s "${RAILWAY_URL}/api/health" | python3 -m json.tool
        else
            warn "Service not responding yet. It may take a few minutes after first deploy."
            info "Check logs at: https://railway.app/dashboard"
        fi
    fi

    success "Railway deployment configured!"
}

# ============================================================
# STEP 6: Deploy Dashboard to Cloudflare Pages
# ============================================================

step6_cloudflare() {
    header "Step 6: Deploy Dashboard to Cloudflare Pages"

    # Load saved config
    HIVEMQ_CLUSTER=$(load_config "HIVEMQ_CLUSTER" "")
    HIVEMQ_DASHBOARD_USER=$(load_config "HIVEMQ_DASHBOARD_USER" "")
    HIVEMQ_DASHBOARD_PASS=$(load_config "HIVEMQ_DASHBOARD_PASS" "")
    RAILWAY_URL=$(load_config "RAILWAY_URL" "")

    if [ -z "$HIVEMQ_CLUSTER" ] || [ -z "$RAILWAY_URL" ]; then
        warn "Missing config from previous steps."
        ask HIVEMQ_CLUSTER "HiveMQ Cluster URL" "$HIVEMQ_CLUSTER"
        ask HIVEMQ_DASHBOARD_USER "Dashboard MQTT username" "hrbr-dashboard"
        ask_secret HIVEMQ_DASHBOARD_PASS "Dashboard MQTT password"
        ask RAILWAY_URL "Railway API URL (https://...)" "$RAILWAY_URL"
    fi

    # Login to Cloudflare
    if ! wrangler whoami &>/dev/null 2>&1; then
        info "Logging into Cloudflare..."
        echo "  This opens a browser. Use Google login: aravind@kubocare.com"
        echo
        wrangler login
    else
        success "Wrangler CLI already authenticated"
    fi

    # Generate production config.json
    info "Generating production config.json..."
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
    success "Production config.json generated"

    # Deploy to Cloudflare Pages
    ask CF_PROJECT_NAME "Cloudflare Pages project name" "hrbr-sleep"

    info "Deploying dashboard to Cloudflare Pages..."
    cd "$PROJECT_ROOT"

    wrangler pages project create "$CF_PROJECT_NAME" --production-branch main 2>/dev/null || \
        info "Project may already exist (this is fine)"

    wrangler pages deploy "$PROJECT_ROOT/dashboard" --project-name "$CF_PROJECT_NAME" --branch main

    CF_URL="https://${CF_PROJECT_NAME}.pages.dev"
    save_config "CF_URL" "$CF_URL"

    # Restore local config.json
    info "Restoring local dev config.json..."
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
    success "Local config.json restored"

    echo
    success "Dashboard deployed to: $CF_URL"
}

# ============================================================
# STEP 7: Final Verification & Summary
# ============================================================

step7_verify() {
    header "Step 7: Verification & Summary"

    HIVEMQ_CLUSTER=$(load_config "HIVEMQ_CLUSTER" "")
    RAILWAY_URL=$(load_config "RAILWAY_URL" "")
    CF_URL=$(load_config "CF_URL" "")

    # Verify API
    if [ -n "$RAILWAY_URL" ]; then
        info "Testing API..."
        if curl -sf "${RAILWAY_URL}/api/health" | python3 -m json.tool 2>/dev/null; then
            success "API is live!"
        else
            warn "API not responding. Check Railway dashboard for logs."
        fi
    fi

    # Print summary
    echo
    echo -e "${BOLD}${GREEN}╔═══════════════════════════════════════════════════╗${NC}"
    echo -e "${BOLD}${GREEN}║       HRBR V2.0 Deployment Complete!             ║${NC}"
    echo -e "${BOLD}${GREEN}╚═══════════════════════════════════════════════════╝${NC}"
    echo
    echo -e "  ${BOLD}Dashboard:${NC}    ${CF_URL:-not deployed}"
    echo -e "  ${BOLD}API:${NC}          ${RAILWAY_URL:-not deployed}/api"
    echo -e "  ${BOLD}MQTT Broker:${NC}  ${HIVEMQ_CLUSTER:-not configured}"
    echo -e "  ${BOLD}MQTT (WSS):${NC}   wss://${HIVEMQ_CLUSTER:-???}:8884/mqtt"
    echo -e "  ${BOLD}MQTT (TLS):${NC}   ${HIVEMQ_CLUSTER:-???}:8883"
    echo
    echo -e "  ${BOLD}Account:${NC}      aravind@kubocare.com (Google login on all services)"
    echo
    echo -e "  ${BOLD}Service Dashboards:${NC}"
    echo -e "    HiveMQ:     https://console.hivemq.cloud/"
    echo -e "    Railway:    https://railway.app/dashboard"
    echo -e "    Cloudflare: https://dash.cloudflare.com/"
    echo

    if [ -n "$CF_URL" ]; then
        echo -e "  ${CYAN}Open your dashboard:${NC} $CF_URL"
        echo
        if confirm "Open dashboard in browser now?"; then
            xdg-open "$CF_URL" 2>/dev/null || open "$CF_URL" 2>/dev/null || info "Open: $CF_URL"
        fi
    fi

    echo
    echo -e "  ${BOLD}Next Steps:${NC}"
    echo "    1. Publish test vitals via HiveMQ Web Client to verify end-to-end"
    echo "    2. Set up UptimeRobot (free) to ping ${RAILWAY_URL:-API}/api/health every 5 min"
    echo "    3. Update ESP32 firmware for TLS to connect to cloud broker"
    echo
    echo -e "  ${BOLD}To redeploy dashboard after changes:${NC}"
    echo "    ./scripts/deploy.sh --step 6"
    echo
    echo -e "  ${BOLD}Config saved to:${NC} $CONFIG_FILE"
    echo
}

# ============================================================
# Main
# ============================================================

main() {
    echo
    echo -e "${BOLD}${CYAN}  HRBR V2.0 — Automated Web Deployment${NC}"
    echo -e "${BOLD}${CYAN}  Account: aravind@kubocare.com${NC}"
    echo

    [ "$START_STEP" -le 1 ] && step1_prerequisites
    [ "$START_STEP" -le 2 ] && step2_local_test
    [ "$START_STEP" -le 3 ] && step3_hivemq
    [ "$START_STEP" -le 4 ] && step4_github
    [ "$START_STEP" -le 5 ] && step5_railway
    [ "$START_STEP" -le 6 ] && step6_cloudflare
    step7_verify
}

main

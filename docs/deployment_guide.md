# HRBR V2.0 — Web Deployment Guide

A step-by-step guide to deploy the HRBR Sleep Monitoring System to the web using free-tier cloud services.

**Account**: All services use Google login with `aravind@kubocare.com`

---

## Automated Deployment

The entire deployment can be run with a single script:

```bash
# Full deployment (walks through all steps interactively)
./scripts/deploy.sh

# Start from a specific step (e.g., skip to Cloudflare)
./scripts/deploy.sh --step 6

# Local Docker test only
./scripts/deploy.sh --local-only
```

The script handles:
1. Installing CLI tools (Railway, Wrangler, gh)
2. Local Docker Compose testing
3. HiveMQ Cloud setup (guided — opens browser for Google login)
4. GitHub push
5. Railway deployment (backend + PostgreSQL)
6. Cloudflare Pages deployment (dashboard)
7. End-to-end verification

For quick dashboard redeployments after code changes:
```bash
./scripts/redeploy-dashboard.sh
```

All credentials are saved to `scripts/.deploy-config` (gitignored) so subsequent runs reuse them.

---

## Manual Step-by-Step Guide

If you prefer to deploy manually, follow the steps below.

---

## Architecture Overview

```
┌──────────────┐        MQTT (TLS)        ┌──────────────────────┐
│  ESP32C6     │ ──────────────────────►  │  HiveMQ Cloud        │
│  (Device)    │                          │  (MQTT Broker)       │
└──────────────┘                          │  Port 8883 / 8884    │
                                          └──────┬───────┬───────┘
                                                 │       │
                                          MQTT   │       │  WSS
                                                 ▼       ▼
                              ┌──────────────┐     ┌──────────────────┐
                              │  Railway     │     │  Cloudflare      │
                              │  (Backend)   │     │  Pages           │
                              │              │     │  (Dashboard)     │
                              │  sleep_svc   │     │                  │
                              │  + FastAPI   │◄────│  fetch /api/*    │
                              │  + Postgres  │     │                  │
                              └──────────────┘     └──────────────────┘
```

| Component         | Service              | Free Tier                        |
|-------------------|----------------------|----------------------------------|
| MQTT Broker       | HiveMQ Cloud         | 100 connections, 10 GB/month     |
| Backend + API     | Railway              | $5/month credit                  |
| Database          | Railway PostgreSQL   | Included with Railway            |
| Dashboard (static)| Cloudflare Pages     | Unlimited bandwidth              |
| Domain            | Platform subdomains  | `*.pages.dev`, `*.up.railway.app`|

---

## Prerequisites

- **Git** installed locally
- **Docker** and **Docker Compose** installed (for local testing)
- **GitHub account** (Railway and Cloudflare connect via GitHub)
- **Mosquitto clients** installed for MQTT testing:
  ```bash
  sudo apt install mosquitto-clients
  ```

---

## Step 1: Test Locally with Docker Compose

Before deploying to the cloud, verify the full stack works locally.

### 1.1 Start the stack

```bash
cd "/home/labpc/Projects/HRBR V2.0"
docker-compose up -d
```

This starts three containers:
- **mosquitto** — MQTT broker on ports 1883 (MQTT) and 9001 (WebSocket)
- **postgres** — PostgreSQL database on port 5432
- **sleep-service** — Python backend on port 8081

### 1.2 Verify services are running

```bash
docker-compose ps
```

All three services should show status `Up`.

### 1.3 Test the API

```bash
curl http://localhost:8081/api/health
```

Expected response:
```json
{"status": "ok", "timestamp": 1739800000.0, "device": "KC2507V005"}
```

### 1.4 Test MQTT message flow

Publish a fake vitals message:
```bash
mosquitto_pub -h localhost -p 1883 -t vitals -m \
  '{"board":"KC2507V005","hr":68,"rr":16,"distance":0.85,"presence":true,"lux":42}'
```

### 1.5 Verify data reached PostgreSQL

```bash
docker-compose exec postgres psql -U hrbr -d hrbr -c "SELECT count(*) FROM vitals;"
```

Should return `1` (or more if you published multiple messages).

### 1.6 Test the dashboard

Open `dashboard/index.html` in a browser (or serve it):
```bash
cd dashboard && python3 -m http.server 8080
```

Then open http://localhost:8080. You should see:
- Broker status: **Connected** (green dot)
- Publishing more vitals messages should update the live charts

### 1.7 Shut down when done

```bash
docker-compose down
```

Add `-v` to also remove the PostgreSQL data volume:
```bash
docker-compose down -v
```

---

## Step 2: Create HiveMQ Cloud Account (MQTT Broker)

### 2.1 Sign up

1. Go to https://www.hivemq.com/mqtt-cloud-broker/
2. Click **"Get Started Free"**
3. Sign up with email or GitHub

### 2.2 Note your cluster URL

Once logged in, a free serverless cluster is auto-created. On the overview page, find the **Cluster URL**:
```
abc123def456.s1.eu.hivemq.cloud
```

> Save this — you'll need it for both the backend and dashboard configuration.

### 2.3 Create MQTT credentials

1. Go to the **"Access Management"** tab
2. Click **"Add Credentials"**
3. Create two sets of credentials:

| Username          | Purpose                        |
|-------------------|--------------------------------|
| `hrbr-service`    | Used by the Python backend     |
| `hrbr-dashboard`  | Used by the browser dashboard  |

Choose strong passwords for each. Save them securely.

### 2.4 Connection reference

| Use             | Protocol   | Host                                   | Port   |
|-----------------|------------|----------------------------------------|--------|
| Backend (Python)| MQTT + TLS | `<cluster>.s1.eu.hivemq.cloud`         | **8883** |
| Dashboard (JS)  | WSS        | `wss://<cluster>.s1.eu.hivemq.cloud`   | **8884** |

### 2.5 Quick test (optional)

Use HiveMQ's built-in **Web Client** (available in their dashboard) to connect and publish a test message to the `vitals` topic to confirm the cluster works.

---

## Step 3: Push Project to GitHub

Railway and Cloudflare Pages both deploy from a GitHub repository.

### 3.1 Initialize git (if not already)

```bash
cd "/home/labpc/Projects/HRBR V2.0"
git init
```

### 3.2 Create a .gitignore

Ensure sensitive and unnecessary files are excluded. At minimum:
```
__pycache__/
*.pyc
data/hrbr_sleep.db
build/
dist/
.env
dashboard/config.json
```

> **Important**: `dashboard/config.json` is the LOCAL dev config. It should not be deployed to production — `config.production.json` is used for that via the build step.

### 3.3 Commit and push

```bash
git add -A
git commit -m "Initial commit for web deployment"
gh repo create hrbr-v2 --private --source=. --push
```

If you don't have the `gh` CLI, create the repo on github.com manually and push:
```bash
git remote add origin https://github.com/YOUR_USERNAME/hrbr-v2.git
git branch -M main
git push -u origin main
```

---

## Step 4: Deploy Backend to Railway

### 4.1 Create Railway account

1. Go to https://railway.app
2. Sign up with **GitHub**

### 4.2 Create a new project

1. Click **"New Project"** from the Railway dashboard

### 4.3 Add PostgreSQL database

1. Click **"New"** → **"Database"** → **"PostgreSQL"**
2. Railway creates a PostgreSQL instance automatically
3. Click on the database service and go to the **"Variables"** tab
4. Note that `DATABASE_URL` is available — Railway will auto-inject this into linked services

### 4.4 Deploy the sleep service

1. Click **"New"** → **"GitHub Repo"**
2. Select your `hrbr-v2` repository
3. Go to the service **Settings** tab:
   - Set **Root Directory** to: `sleep_service`
   - Builder should auto-detect as **Nixpacks** (which reads `nixpacks.toml`)

### 4.5 Configure environment variables

Go to the **Variables** tab and add:

| Variable           | Value                                        |
|--------------------|----------------------------------------------|
| `MQTT_BROKER`      | `<your-cluster>.s1.eu.hivemq.cloud`          |
| `MQTT_PORT`        | `8883`                                       |
| `MQTT_USE_TLS`     | `true`                                       |
| `MQTT_USERNAME`    | `hrbr-service`                               |
| `MQTT_PASSWORD`    | `<your-password>`                            |
| `DEVICE_BOARD_ID`  | `KC2507V005`                                 |

> **Note**: `DATABASE_URL` is auto-injected when you link the PostgreSQL service. `PORT` is auto-injected by Railway.

### 4.6 Link PostgreSQL to the service

1. Click on the sleep-service
2. Go to **Variables** → **"Add Reference Variable"**
3. Select the PostgreSQL service's `DATABASE_URL`

### 4.7 Generate a public domain

1. Go to **Settings** → **Networking**
2. Click **"Generate Domain"**
3. Note the URL, e.g.: `https://hrbr-sleep-production.up.railway.app`

### 4.8 Deploy and verify

Railway auto-deploys on push. Once deployed, verify:

```bash
curl https://hrbr-sleep-production.up.railway.app/api/health
```

Expected:
```json
{"status": "ok", "timestamp": 1739800000.0, "device": "KC2507V005"}
```

Check Railway logs for: `MQTT connected to <cluster>:8883`

---

## Step 5: Deploy Dashboard to Cloudflare Pages

### 5.1 Update production config

Edit `dashboard/config.production.json` with your real values:

```json
{
  "mqtt": {
    "url": "wss://YOUR_CLUSTER.s1.eu.hivemq.cloud:8884/mqtt",
    "username": "hrbr-dashboard",
    "password": "YOUR_DASHBOARD_PASSWORD",
    "clientIdPrefix": "hrbr-dashboard"
  },
  "api": {
    "baseUrl": "https://YOUR_RAILWAY_APP.up.railway.app/api"
  }
}
```

Commit and push:
```bash
git add dashboard/config.production.json
git commit -m "Update production config with cloud service URLs"
git push
```

### 5.2 Create Cloudflare account

1. Go to https://dash.cloudflare.com
2. Create a free account

### 5.3 Create a Pages project

1. In the sidebar, click **"Workers & Pages"**
2. Click **"Create"** → **"Pages"** → **"Connect to Git"**
3. Select your `hrbr-v2` GitHub repository
4. Configure the build:

| Setting                  | Value                                                  |
|--------------------------|--------------------------------------------------------|
| **Project name**         | `hrbr-sleep` (becomes `hrbr-sleep.pages.dev`)          |
| **Production branch**    | `main`                                                 |
| **Build command**        | `cp dashboard/config.production.json dashboard/config.json` |
| **Build output directory** | `dashboard`                                          |

5. Click **"Save and Deploy"**

### 5.4 Verify

Open **https://hrbr-sleep.pages.dev** in your browser.

1. Open browser DevTools (F12) → Console tab
2. You should see:
   - `Config loaded from config.json`
   - MQTT broker status should show **Connected** (green dot)

---

## Step 6: End-to-End Verification

### 6.1 Publish a test message

Use the HiveMQ Cloud **Web Client** (in your HiveMQ dashboard):

1. Connect with your `hrbr-service` credentials
2. Publish to topic `vitals`:
```json
{
  "board": "KC2507V005",
  "hr": 72,
  "rr": 15,
  "distance": 0.9,
  "presence": true,
  "lux": 30
}
```

### 6.2 Check the dashboard

Open `https://hrbr-sleep.pages.dev`:
- HR should show **72 BPM**
- BR should show **15 RPM**
- Distance should show **0.9 m**
- Presence dot should be green

### 6.3 Check data persistence

```bash
curl https://YOUR_RAILWAY_APP.up.railway.app/api/vitals?limit=5
```

Should return your test message stored in PostgreSQL.

### 6.4 Test playback

1. Publish several test messages via HiveMQ Web Client (wait a few seconds between each)
2. On the dashboard, click **"History"**
3. Select a custom time range covering the last hour
4. Click **"Load Range"** — you should see the vitals in playback mode

---

## Step 7: (Optional) Free Custom Domain

### Option A: Use platform subdomains (zero effort)

Already done — your URLs are:
- Dashboard: `https://hrbr-sleep.pages.dev`
- API: `https://hrbr-sleep-production.up.railway.app`

### Option B: Register a free `.is-a.dev` domain

1. Go to https://github.com/is-a-dev/register
2. Fork the repository
3. Create a file `domains/hrbr.json`:
```json
{
  "owner": {
    "username": "YOUR_GITHUB_USERNAME",
    "email": "your@email.com"
  },
  "record": {
    "CNAME": "hrbr-sleep.pages.dev"
  }
}
```
4. Submit a Pull Request
5. Wait 1–3 days for approval
6. Once approved, add the custom domain in Cloudflare Pages:
   - Go to your project → **Custom Domains** → add `hrbr.is-a.dev`
7. Your dashboard is now at: **https://hrbr.is-a.dev**

---

## Keeping the Service Alive

Railway's free tier may put services to sleep after ~30 minutes of inactivity (no incoming HTTP requests). Since the sleep service needs to stay connected to MQTT, set up a free uptime monitor:

1. Go to https://uptimerobot.com (free account)
2. Add a new monitor:
   - **Monitor Type**: HTTP(s)
   - **URL**: `https://YOUR_RAILWAY_APP.up.railway.app/api/health`
   - **Monitoring Interval**: 5 minutes
3. This pings the health endpoint every 5 minutes, preventing Railway from sleeping the service

---

## Troubleshooting

### Dashboard shows "Broker: Reconnecting..."
- Check browser console for WebSocket errors
- Verify the MQTT URL in `config.production.json` uses `wss://` and port `8884`
- Confirm HiveMQ credentials are correct

### Railway deploy fails
- Check Railway build logs for errors
- Ensure `Root Directory` is set to `sleep_service`
- Verify `nixpacks.toml` is in the `sleep_service/` folder

### API returns errors
- Check Railway runtime logs for Python traceback
- Verify `DATABASE_URL` is injected (check Variables tab)
- Test locally first with `docker-compose up`

### MQTT not connecting from backend
- Check Railway logs for `MQTT connect failed`
- Verify `MQTT_USE_TLS=true` is set (HiveMQ Cloud requires TLS)
- Verify port is `8883` (not `1883`)

### Data not showing in dashboard playback
- Ensure the API URL in `config.production.json` matches your Railway domain
- Check browser console for CORS errors
- The API has `allow_origins=["*"]` so CORS should work for testing

---

## Environment Variables Reference

| Variable           | Default        | Description                                     |
|--------------------|----------------|-------------------------------------------------|
| `MQTT_BROKER`      | `localhost`    | MQTT broker hostname                            |
| `MQTT_PORT`        | `1883`         | MQTT broker port (8883 for TLS)                 |
| `MQTT_USERNAME`    | (empty)        | MQTT auth username                              |
| `MQTT_PASSWORD`    | (empty)        | MQTT auth password                              |
| `MQTT_USE_TLS`     | `false`        | Enable TLS (`true` for HiveMQ Cloud)            |
| `MQTT_CLIENT_ID`   | `hrbr-sleep-service` | MQTT client identifier                    |
| `DEVICE_BOARD_ID`  | `KC2507V005`   | Target device board ID                          |
| `DATABASE_URL`     | (empty)        | PostgreSQL URL; empty = use SQLite              |
| `PORT`             | `8081`         | API server port (Railway auto-injects this)     |

---

## File Reference

| File                              | Purpose                                  |
|-----------------------------------|------------------------------------------|
| `dashboard/config.json`           | Local dev config (not deployed)          |
| `dashboard/config.production.json`| Production config template               |
| `sleep_service/storage_pg.py`     | PostgreSQL storage backend               |
| `sleep_service/storage_factory.py`| Selects SQLite or PostgreSQL             |
| `sleep_service/Procfile`          | Railway entry point                      |
| `sleep_service/nixpacks.toml`     | Railway build configuration              |
| `docker-compose.yml`              | Local development stack                  |
| `docker/mosquitto/mosquitto.conf` | Local Mosquitto configuration            |
| `docker/sleep-service/Dockerfile` | Sleep service container image            |
| `.env.example`                    | Environment variable documentation       |

---

## Future Steps

- **ESP32 Firmware TLS**: Update firmware to connect to HiveMQ Cloud using `WiFiClientSecure` with TLS on port 8883. This enables the physical device to publish vitals directly to the cloud broker.
- **MQTT ACLs**: When upgrading HiveMQ, add topic-level permissions so the dashboard can only subscribe (not publish to device commands without auth).
- **API Authentication**: Add JWT or API key auth to the FastAPI endpoints.
- **CORS Tightening**: Replace `allow_origins=["*"]` with specific dashboard domain.

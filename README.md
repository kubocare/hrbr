# HRBR V2.0 — Radar-Based Sleep Monitor

A non-contact sleep monitoring system using a 60 GHz mmWave radar sensor. Captures heart rate, breathing rate, body movement, and ambient light — then classifies sleep stages (Awake / Light / Deep / REM) in real time via a cloud backend and web dashboard.

![Architecture](docs/architecture-overview.svg)

## System Architecture

```
ESP32C6 + Radar ──MQTT/TLS──▶ HiveMQ Cloud ──┬──MQTT──▶ Railway Backend
                                               │                │
                                               │          Sleep Classifier
                                               │          PostgreSQL
                                               │                │
                                               └──WSS───▶ Cloudflare Pages
                                                         (Dashboard)
                                                          fetch /api/*
```

| Component | Technology | Purpose |
|-----------|-----------|---------|
| **Device** | XIAO ESP32C6 + Seeed MR60BHA2 (60 GHz) + BH1750 | Radar vitals sensing + ambient light |
| **Broker** | HiveMQ Cloud (free tier) | Managed MQTT with TLS + WebSocket |
| **Backend** | Python + FastAPI on Railway | Sleep classification, session management, REST API |
| **Database** | PostgreSQL (Railway) | Vitals, epochs, and session storage |
| **Dashboard** | Static HTML/JS on Cloudflare Pages | Real-time charts, playback, CSV export |

## Features

- **Real-time vitals** — Heart rate, breathing rate, distance, presence, ambient light displayed live on the dashboard
- **Sleep stage classification** — Rule-based classifier using HR baseline delta, HR variability, phase movement, and breath regularity
- **Sleep session tracking** — Automatic onset/wake detection with efficiency scores and stage breakdowns
- **Historical playback** — Browse past sessions or custom time ranges with scrubber and speed controls
- **CSV export** — Download raw vitals data from any time range or loaded playback session
- **Remote device control** — Ping, reboot, WiFi config, and publish interval changes via MQTT commands
- **Sub-millimeter movement detection** — Radar phase data captures micro-movements invisible to accelerometers
- **Breath regularity analysis** — FFT-based autocorrelation (Wiener-Khinchin) measures breathing periodicity
- **In-app manual** — Comprehensive documentation covering all features, algorithms, and infrastructure

## Project Structure

```
├── firmware/HRBR_V4.0/        # ESP32 Arduino firmware (V4.2.0)
│   └── HRBR_V4.0.ino          #   WiFiClientSecure, EMA filtering, MQTT/TLS
│
├── sleep_service/              # Python backend (Railway deployment)
│   ├── sleep_service.py        #   Main entry: MQTT listener + API server
│   ├── sleep_classifier.py     #   Rule-based sleep stage classifier
│   ├── data_buffer.py          #   Circular buffer + phase feature extraction
│   ├── session_manager.py      #   Sleep onset/wake detection + summaries
│   ├── api.py                  #   FastAPI REST endpoints
│   ├── storage_pg.py           #   PostgreSQL storage adapter
│   ├── config.py               #   Thresholds and environment config
│   ├── Procfile                #   Railway entrypoint
│   └── requirements.txt        #   Python dependencies
│
├── dashboard/                  # Static web dashboard (Cloudflare Pages)
│   ├── index.html              #   Main dashboard UI
│   ├── manual.html             #   In-app technical manual
│   ├── validation-note.html    #   Algorithm validation status document
│   ├── js/
│   │   ├── app.js              #   MQTT connection, vitals rendering
│   │   ├── charts.js           #   Chart.js setup and updates
│   │   └── playback.js         #   History, session browser, CSV export
│   └── css/style.css           #   Dark-theme styling
│
├── scripts/
│   ├── deploy.sh               #   Full deployment (Railway + Cloudflare)
│   └── redeploy-dashboard.sh   #   Quick dashboard redeploy
│
├── docker-compose.yml          # Local dev stack (Mosquitto + PostgreSQL)
└── docs/                       # Technical documentation and PDFs
```

## Quick Start

### Prerequisites

- [Arduino CLI](https://arduino.github.io/arduino-cli/) with ESP32 board support
- Python 3.10+
- Docker & Docker Compose (for local development)
- [Wrangler CLI](https://developers.cloudflare.com/workers/wrangler/) (for Cloudflare Pages deployment)
- [Railway CLI](https://docs.railway.com/guides/cli) (for backend deployment)

### Local Development

```bash
# Start local MQTT broker + PostgreSQL
docker compose up -d

# Install backend dependencies
pip install -r sleep_service/requirements.txt

# Run the sleep service (MQTT listener + API)
python sleep_service/sleep_service.py --api

# Verify API
curl http://localhost:8081/api/health

# Serve dashboard locally
cd dashboard && python3 -m http.server 8080
# Open http://localhost:8080
```

### Flash Firmware

```bash
# Compile
arduino-cli compile --fqbn esp32:esp32:XIAO_ESP32C6 firmware/HRBR_V4.0/HRBR_V4.0.ino

# Upload
arduino-cli upload --fqbn esp32:esp32:XIAO_ESP32C6 --port /dev/ttyACM0 firmware/HRBR_V4.0/HRBR_V4.0.ino

# Monitor serial output
arduino-cli monitor --port /dev/ttyACM0 --config baudrate=115200
```

### Deploy to Cloud

```bash
# Full deployment (interactive — sets up Railway + Cloudflare)
./scripts/deploy.sh

# Quick dashboard redeploy (after code changes)
./scripts/redeploy-dashboard.sh
```

## Sleep Classification Algorithm

The classifier is a **rule-based decision tree** that evaluates features every 30 seconds:

1. **Movement** → AWAKE (phase_movement > 0.5 rad or distance_std > 0.05 m)
2. **HR above baseline** → AWAKE (HR delta < 3%)
3. **HR deep drop + regular** → DEEP (HR delta ≥ 10% AND hr_cv < 4%)
4. **HR variable** → REM (hr_cv > 8%)
5. **Default** → LIGHT

Each stage includes a confidence score boosted by secondary features: breathing regularity, breath amplitude, BR variability, and HRV proxy.

> **Note:** This classifier has not been clinically validated. See the [Validation Note](https://hrbr-kc.pages.dev/validation-note.html) for a detailed analysis of capabilities, limitations, and recommended validation steps.

## Live Deployment

| Service | URL |
|---------|-----|
| Dashboard | https://hrbr-kc.pages.dev |
| API Health | https://hrbr-v2-production.up.railway.app/api/health |
| Manual | https://hrbr-kc.pages.dev/manual.html |
| Validation Note | https://hrbr-kc.pages.dev/validation-note.html |

## MQTT Topics

| Topic | Direction | Description |
|-------|-----------|-------------|
| `vitals` | Device → Cloud | HR, BR, distance, presence, lux, phase data |
| `target` | Device → Cloud | Radar target tracking (x, y, speed) |
| `status` | Device → Cloud | Firmware version, WiFi, uptime |
| `cmd/{device_id}` | Cloud → Device | Commands (ping, reboot, set_wifi, set_config) |
| `sleep/{device_id}` | Backend → Cloud | Sleep stage classifications |
| `sleep/{device_id}/summary` | Backend → Cloud | Session summaries |

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/api/health` | Service health check |
| GET | `/api/sessions` | List sleep sessions |
| GET | `/api/sessions/{id}` | Session details with epochs |
| GET | `/api/vitals?start=...&end=...` | Raw vitals for a time range |
| GET | `/api/vitals/latest` | Most recent vitals reading |

## Hardware

- **Radar:** [Seeed MR60BHA2](https://www.seeedstudio.com/MR60BHA2-60GHz-mmWave-Sensor-Breathing-and-Heartbeat-Module-p-5945.html) — 60 GHz FMCW, HR/BR/presence/phase, 0–1.5 m range
- **MCU:** [XIAO ESP32C6](https://www.seeedstudio.com/Seeed-Studio-XIAO-ESP32C6-p-5884.html) — WiFi 6, BLE 5.3, RISC-V
- **Light Sensor:** [BH1750](https://www.mouser.com/datasheet/2/348/bh1750fvi-e-186247.pdf) — I2C, 1–65535 lux

## Environment Variables (Backend)

| Variable | Default | Description |
|----------|---------|-------------|
| `MQTT_BROKER` | localhost | MQTT broker hostname |
| `MQTT_PORT` | 1883 | MQTT port (8883 for TLS) |
| `MQTT_USERNAME` | — | MQTT auth username |
| `MQTT_PASSWORD` | — | MQTT auth password |
| `MQTT_USE_TLS` | false | Enable TLS |
| `DEVICE_BOARD_ID` | KC2507V005 | Target device ID |
| `DATABASE_URL` | — | PostgreSQL URL (empty = SQLite) |
| `PORT` | 8081 | API server port |

## License

Internal use only — KuboCare.

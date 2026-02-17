# ============================================================
# HRBR Sleep Service — Configuration Constants
# ============================================================

import os as _os

# ---- MQTT ----
MQTT_BROKER = _os.environ.get("MQTT_BROKER", "localhost")
MQTT_PORT = int(_os.environ.get("MQTT_PORT", "1883"))
MQTT_CLIENT_ID = _os.environ.get("MQTT_CLIENT_ID", "hrbr-sleep-service")
MQTT_USERNAME = _os.environ.get("MQTT_USERNAME", "")
MQTT_PASSWORD = _os.environ.get("MQTT_PASSWORD", "")
MQTT_USE_TLS = _os.environ.get("MQTT_USE_TLS", "false").lower() in ("true", "1", "yes")

# Topics to subscribe
TOPIC_VITALS = "vitals"
TOPIC_TARGET = "target"

# Topics to publish (short ID derived from DEVICE_BOARD_ID)
DEVICE_BOARD_ID = _os.environ.get("DEVICE_BOARD_ID", "KC2507V005")
DEVICE_SHORT_ID = DEVICE_BOARD_ID.replace("KC2507", "") if DEVICE_BOARD_ID.startswith("KC") else DEVICE_BOARD_ID
TOPIC_SLEEP_STAGE = f"sleep/{DEVICE_SHORT_ID}"
TOPIC_SLEEP_SUMMARY = f"sleep/{DEVICE_SHORT_ID}/summary"

# ---- Data Buffer ----
BUFFER_WINDOW_SEC = 300       # 5-minute sliding window
VITALS_INTERVAL_SEC = 1       # Expected interval between vitals messages
BUFFER_MAX_SAMPLES = BUFFER_WINDOW_SEC // VITALS_INTERVAL_SEC  # 300 samples

# ---- Classifier ----
CLASSIFY_INTERVAL_SEC = 30    # Run classifier every 30 seconds
MIN_SAMPLES_FOR_CLASSIFY = 60 # Need at least 1 minute of data (60 samples at 1s)

# Baseline calibration
BASELINE_DURATION_SEC = 600   # First 10 minutes used for baseline (assumed awake)
BASELINE_MIN_SAMPLES = BASELINE_DURATION_SEC // VITALS_INTERVAL_SEC  # 600 samples

# Outlier rejection (same as firmware)
HR_MIN = 40.0
HR_MAX = 200.0
BR_MIN = 5.0
BR_MAX = 40.0

# Classification thresholds
MOVEMENT_THRESHOLD = 0.05       # Distance std dev (m) — above this = moving (fallback)
HR_DEEP_DROP_PCT = 0.10         # HR >10% below baseline → deep candidate
HR_LIGHT_DROP_PCT = 0.03        # HR >3% below baseline → light candidate
HR_CV_REGULAR = 0.04            # CV < 4% = very regular (deep)
HR_CV_VARIABLE = 0.08           # CV > 8% = variable (REM)
BR_CV_REGULAR = 0.06            # BR CV < 6% = regular
BR_CV_IRREGULAR = 0.10          # BR CV > 10% = irregular (REM)

# Phase-derived thresholds
PHASE_MOVEMENT_THRESHOLD = 0.5  # phase_movement std > 0.5 rad → moving
BREATH_REG_DEEP = 0.7           # breath_regularity > 0.7 → deep candidate
BREATH_REG_REM = 0.4            # breath_regularity < 0.4 → REM candidate
BREATH_AMP_DEEP = 1.0           # breath_amplitude > 1.0 rad → deep breathing
HRV_DEEP_LOW = 1.5              # hr_std < 1.5 BPM → very stable (deep)
HRV_REM_HIGH = 3.0              # hr_std > 3.0 BPM → variable (REM)

# ---- Session Manager ----
SLEEP_ONSET_EPOCHS = 6          # 6 consecutive non-awake epochs (3 min) → sleep onset
WAKE_DETECT_EPOCHS = 10         # 10 consecutive awake epochs (5 min) → wake
NO_PRESENCE_TIMEOUT_SEC = 300   # 5 min without presence → session end

# ---- Storage ----
DATABASE_URL = _os.environ.get("DATABASE_URL", "")  # PostgreSQL; empty = use SQLite
_PROJECT_ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
DB_PATH = _os.path.join(_PROJECT_ROOT, "data", "hrbr_sleep.db")  # SQLite fallback

# ---- API ----
API_HOST = "0.0.0.0"
API_PORT = int(_os.environ.get("PORT", _os.environ.get("API_PORT", "8081")))

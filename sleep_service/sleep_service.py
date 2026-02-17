#!/usr/bin/env python3
# ============================================================
# HRBR Sleep Service — Main Entry Point
#
# Subscribes to MQTT vitals, classifies sleep stages every 30s,
# publishes results, and stores everything in SQLite.
#
# Usage:
#   python3 sleep_service.py          (MQTT only)
#   python3 sleep_service.py --api    (MQTT + REST API on port 8081)
# ============================================================

import argparse
import json
import logging
import signal
import sys
import threading
import time

from config import (
    DEVICE_BOARD_ID, CLASSIFY_INTERVAL_SEC,
    TOPIC_SLEEP_STAGE, TOPIC_SLEEP_SUMMARY,
    API_HOST, API_PORT
)
from data_buffer import DataBuffer, VitalsSample
from mqtt_client import MQTTClient
from sleep_classifier import SleepClassifier
from session_manager import SessionManager
from storage_factory import create_storage

# ---- Logging ----
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    datefmt="%H:%M:%S"
)
log = logging.getLogger("sleep_service")

# ---- Global State ----
data_buffer = DataBuffer()
classifier = SleepClassifier()
storage = create_storage()
mqtt = None  # Set in main()
session_mgr = None

# Baseline collection buffer (separate from sliding window)
baseline_buffer_hr = []
baseline_buffer_br = []

running = True
vitals_count = 0


def on_vitals(data):
    """Handle incoming vitals message from MQTT."""
    global vitals_count

    # Filter by board ID
    board = data.get("board")
    if board != DEVICE_BOARD_ID:
        return

    vitals_count += 1
    now = time.time()

    hr = data.get("hr")
    br = data.get("rr")  # Firmware sends as "rr" (respiratory rate)
    distance = data.get("distance")
    presence = data.get("presence", False)
    lux = data.get("lux")

    # Add to sliding window buffer
    sample = VitalsSample(
        timestamp=now, hr=hr, br=br,
        distance=distance, presence=presence, lux=lux,
        total_phase=data.get("total_phase"),
        breath_phase=data.get("breath_phase"),
        heart_phase=data.get("heart_phase")
    )
    data_buffer.add(sample)

    # Update session manager presence tracking
    session_mgr.update_presence(presence)

    # Accumulate baseline samples
    if not classifier.baseline_ready:
        if sample.hr is not None:
            baseline_buffer_hr.append(sample.hr)
        if sample.br is not None:
            baseline_buffer_br.append(sample.br)
        classifier.update_baseline(baseline_buffer_hr, baseline_buffer_br)
        if classifier.baseline_ready:
            log.info("Baseline calibrated: HR=%.1f, BR=%.1f",
                     classifier.hr_baseline, classifier.br_baseline or 0)

    # Store raw vitals in DB
    storage.insert_vitals(
        board_id=board, hr=hr, br=br, distance=distance,
        presence=presence, lux=lux,
        total_phase=data.get("total_phase"),
        breath_phase=data.get("breath_phase"),
        heart_phase=data.get("heart_phase"),
        uptime_ms=data.get("uptime_ms"),
        timestamp=now
    )

    if vitals_count % 12 == 0:  # Log every ~60s
        log.info("Vitals #%d: HR=%.1f BR=%.1f Dist=%.2f Presence=%s (buffer: %d samples)",
                 vitals_count, hr or 0, br or 0, distance or 0,
                 presence, data_buffer.count)


def classify_loop():
    """Periodic classification loop — runs every CLASSIFY_INTERVAL_SEC."""
    global running

    log.info("Classification loop started (interval=%ds)", CLASSIFY_INTERVAL_SEC)

    while running:
        time.sleep(CLASSIFY_INTERVAL_SEC)
        if not running:
            break

        if not data_buffer.has_enough_data:
            continue

        # Extract features from sliding window
        features = data_buffer.get_window_features()
        if features is None:
            continue

        # Classify
        stage, stage_num, confidence = classifier.classify(features)

        # Publish via MQTT
        pm = features.get('phase_movement')
        ba = features.get('breath_amplitude')
        br_reg = features.get('breath_regularity')
        hrv = features.get('hr_std', 0)

        stage_msg = {
            "stage": stage,
            "stage_num": stage_num,
            "confidence": round(confidence, 2),
            "hr_mean": round(features['hr_mean'], 1),
            "br_mean": round(features['br_mean'], 1) if features.get('br_mean') else None,
            "movement": round(features.get('movement', 0), 4),
            "phase_movement": round(pm, 4) if pm is not None else None,
            "breath_amplitude": round(ba, 3) if ba is not None else None,
            "breath_regularity": round(br_reg, 3) if br_reg is not None else None,
            "hrv": round(hrv, 2) if hrv else None,
            "timestamp": time.time(),
            "board": DEVICE_BOARD_ID,
        }

        if mqtt and mqtt.connected:
            mqtt.publish(TOPIC_SLEEP_STAGE, stage_msg)

        log.info("Stage: %-5s (conf=%.0f%%) HR=%.1f BR=%s Mov=%.4f PMov=%s BReg=%s",
                 stage, confidence * 100,
                 features['hr_mean'],
                 f"{features['br_mean']:.1f}" if features.get('br_mean') else "N/A",
                 features.get('movement', 0),
                 f"{pm:.3f}" if pm is not None else "N/A",
                 f"{br_reg:.2f}" if br_reg is not None else "N/A")

        # Update session manager
        summary = session_mgr.on_epoch(
            stage, stage_num, confidence, features,
            hr_baseline=classifier.hr_baseline,
            br_baseline=classifier.br_baseline
        )

        if summary:
            publish_summary(summary)

        # Check presence timeout
        timeout_summary = session_mgr.check_presence_timeout()
        if timeout_summary:
            publish_summary(timeout_summary)


def publish_summary(summary):
    """Publish sleep session summary via MQTT."""
    if mqtt and mqtt.connected:
        mqtt.publish(TOPIC_SLEEP_SUMMARY, summary)
    log.info("Session summary published: %.1f min sleep, %.1f%% efficiency",
             summary.get('sleep_time_min', 0), summary.get('efficiency', 0))


def run_api():
    """Run FastAPI server in a separate thread."""
    import uvicorn
    from api import app
    log.info("Starting REST API on %s:%d", API_HOST, API_PORT)
    uvicorn.run(app, host=API_HOST, port=API_PORT, log_level="warning")


def signal_handler(sig, frame):
    global running
    log.info("Shutting down...")
    running = False


def main():
    global mqtt, session_mgr, running

    parser = argparse.ArgumentParser(description="HRBR Sleep Analysis Service")
    parser.add_argument("--api", action="store_true", help="Enable REST API on port 8081")
    args = parser.parse_args()

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    log.info("=" * 60)
    log.info("HRBR Sleep Service starting")
    log.info("Device: %s", DEVICE_BOARD_ID)
    log.info("Classify every: %ds", CLASSIFY_INTERVAL_SEC)
    log.info("MQTT publish: %s, %s", TOPIC_SLEEP_STAGE, TOPIC_SLEEP_SUMMARY)
    log.info("=" * 60)

    # Initialize session manager
    session_mgr = SessionManager(storage, on_session_end=publish_summary)

    # Initialize MQTT
    mqtt = MQTTClient(on_vitals=on_vitals)
    mqtt.connect()
    mqtt.loop_start()

    # Start classification thread
    classify_thread = threading.Thread(target=classify_loop, daemon=True)
    classify_thread.start()

    # Optionally start API server
    if args.api:
        api_thread = threading.Thread(target=run_api, daemon=True)
        api_thread.start()

    log.info("Service running. Press Ctrl+C to stop.")

    # Main loop — just keep alive
    try:
        while running:
            time.sleep(1)
    except KeyboardInterrupt:
        pass

    # Cleanup
    log.info("Stopping MQTT...")
    mqtt.stop()
    log.info("Closing database...")
    storage.close()
    log.info("Sleep service stopped.")


if __name__ == "__main__":
    main()

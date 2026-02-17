#!/bin/bash
# ============================================================
# HRBR MQTT Monitor — Subscribe to all topics and display
# Usage: ./mqtt_monitor.sh [local|remote]
# ============================================================

BROKER="${1:-local}"

if [ "$BROKER" = "remote" ]; then
  HOST="3.108.50.162"
  echo "=== Subscribing to REMOTE broker ($HOST:1883) ==="
else
  HOST="localhost"
  echo "=== Subscribing to LOCAL broker ($HOST:1883) ==="
fi

echo "Topics: vitals, target, status, lwt, cmd/V005, sleep/#"
echo "Press Ctrl+C to stop"
echo "=============================================="
echo ""

mosquitto_sub -h "$HOST" -p 1883 -t "vitals" -t "target" -t "status" -t "lwt" -t "cmd/V005" -t "sleep/#" -v -F '%I | %t | %p'

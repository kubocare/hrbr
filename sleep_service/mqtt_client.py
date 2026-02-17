# ============================================================
# HRBR Sleep Service — MQTT Client Wrapper (paho-mqtt 2.x)
# ============================================================

import json
import logging
import ssl

import paho.mqtt.client as mqtt

from config import (MQTT_BROKER, MQTT_PORT, MQTT_CLIENT_ID,
                    MQTT_USERNAME, MQTT_PASSWORD, MQTT_USE_TLS)

log = logging.getLogger(__name__)


class MQTTClient:
    """Wrapper around paho-mqtt v2 for subscribe + publish."""

    def __init__(self, on_vitals=None, on_target=None):
        self.on_vitals = on_vitals
        self.on_target = on_target
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=MQTT_CLIENT_ID,
            clean_session=True
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.on_disconnect = self._on_disconnect
        self.connected = False

        # Authentication (required for HiveMQ Cloud, etc.)
        if MQTT_USERNAME:
            self.client.username_pw_set(MQTT_USERNAME, MQTT_PASSWORD)

        # TLS (required for cloud MQTT brokers)
        if MQTT_USE_TLS:
            self.client.tls_set(tls_version=ssl.PROTOCOL_TLS_CLIENT)

    def connect(self):
        log.info("Connecting to MQTT broker %s:%d (TLS=%s)", MQTT_BROKER, MQTT_PORT, MQTT_USE_TLS)
        self.client.connect(MQTT_BROKER, MQTT_PORT, keepalive=60)

    def loop_start(self):
        self.client.loop_start()

    def loop_forever(self):
        self.client.loop_forever()

    def stop(self):
        self.client.loop_stop()
        self.client.disconnect()

    def publish(self, topic, payload):
        """Publish a JSON payload to a topic."""
        if isinstance(payload, dict):
            payload = json.dumps(payload)
        result = self.client.publish(topic, payload, qos=0)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            log.warning("Publish to %s failed: rc=%d", topic, result.rc)

    def _on_connect(self, client, userdata, flags, reason_code, properties=None):
        if reason_code == 0:
            log.info("MQTT connected to %s:%d", MQTT_BROKER, MQTT_PORT)
            self.connected = True
            client.subscribe("vitals", qos=0)
            client.subscribe("target", qos=0)
            log.info("Subscribed to: vitals, target")
        else:
            log.error("MQTT connect failed: %s", reason_code)

    def _on_message(self, client, userdata, msg):
        try:
            data = json.loads(msg.payload.decode())
        except (json.JSONDecodeError, UnicodeDecodeError):
            return

        if msg.topic == "vitals" and self.on_vitals:
            self.on_vitals(data)
        elif msg.topic == "target" and self.on_target:
            self.on_target(data)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties=None):
        self.connected = False
        if reason_code != 0:
            log.warning("MQTT disconnected unexpectedly: %s", reason_code)
        else:
            log.info("MQTT disconnected cleanly")

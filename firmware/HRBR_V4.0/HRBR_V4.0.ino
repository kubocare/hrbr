#include <Arduino.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>

// Sensor & LED Libraries
#include "Seeed_Arduino_mmWave.h"
#include <hp_BH1750.h>
#include <Adafruit_NeoPixel.h>

//----------- Custom Device Configuration -----------
const char* deviceId = "KC2507V005";
const char* firmwareVersion = "4.2.0";
//----------------------------------------------------

//----------- RGB LED Configuration -----------
const int pixelPin = D1; // Pin for the onboard NeoPixel on XIAO ESP32C6
Adafruit_NeoPixel pixels = Adafruit_NeoPixel(1, pixelPin, NEO_GRB + NEO_KHZ800);
#define COLOR_GREEN pixels.Color(0, 150, 0)
#define COLOR_RED   pixels.Color(150, 0, 0)
#define COLOR_BLUE  pixels.Color(0, 0, 150)
#define COLOR_WHITE pixels.Color(150, 150, 150)
#define COLOR_YELLOW pixels.Color(150, 150, 0)
#define COLOR_PURPLE pixels.Color(128, 0, 128)
#define COLOR_OFF   pixels.Color(0, 0, 0)
uint32_t currentStatusColor = COLOR_OFF;
//----------------------------------------------------

//----------- Wi-Fi Configuration (for WiFiMulti) -----------
WiFiMulti wifiMulti;
Preferences preferences;
//----------------------------------------------------

//----------- MQTT Configuration -----------
const char* mqtt_server = "a72b76649f1e4fd9b6309654288a8e5e.s1.eu.hivemq.cloud";
const int mqtt_port = 8883;
const char* mqtt_username = "hrbr-service";
const char* mqtt_password = "HrbrService2026!";
const char* dataTopic = "vitals";
const char* statusTopic = "status";
const char* commandTopic = "cmd/V005";
const char* lwtTopic = "lwt";
const char* targetTopic = "target";
//----------------------------------------------------

// WiFi and MQTT Clients
WiFiClientSecure espClient;
PubSubClient client(espClient);

// Sensor Setup
HardwareSerial mmWaveSerial(0);
SEEED_MR60BHA2 mmWave;
hp_BH1750 BH1750;

// Device Identifier
String macAddress = "";

// Radar firmware version (queried at startup)
String radarFirmwareVersion = "unknown";

// WiFi credential tracking
bool usingStoredWifi = false;    // True when connected via NVS-stored custom credentials
const int WIFI_RESET_PIN = 9;   // BOOT button on XIAO ESP32C6 — hold on startup to clear WiFi

// Timers for non-blocking publishing
unsigned long lastMsgTime = 0;
unsigned long lastTargetTime = 0;
unsigned long msg_delay = 5000;  // Publish vitals every 5 seconds (was 30s in V3.0)
unsigned long target_delay = 5000; // Publish target data every 5 seconds

//----------- EMA Filtering & Outlier Rejection -----------
const float EMA_ALPHA = 0.2f;
const float HR_MIN = 40.0f;
const float HR_MAX = 200.0f;
const float BR_MIN = 5.0f;
const float BR_MAX = 40.0f;
const float VITALS_MAX_DISTANCE = 1.5f; // Only publish vitals within 1.5m
const unsigned long WARMUP_MS = 60000;   // 60s warmup after presence detected

float ema_hr = 0.0f;
float ema_br = 0.0f;
bool ema_initialized = false;

// Presence warmup tracking
unsigned long presenceStartTime = 0;
bool presenceActive = false;
//----------------------------------------------------

//----------- Cached Sensor Data -----------
// Single mmWave.update() per loop iteration; cache all one-shot values immediately
bool humanPresent = false;
unsigned long lastPresenceDetectTime = 0; // Last time isHumanDetected() returned true
const unsigned long PRESENCE_TIMEOUT_MS = 3000; // 3s without positive detection = no presence

float cached_hr = 0.0f;
float cached_br = 0.0f;
float cached_dist = 0.0f;
HeartBreath cached_phases = {0.0f, 0.0f, 0.0f};
PeopleCounting cached_targets;

bool has_hr = false;       // Transient: true only on the update cycle that got new HR
bool has_br = false;
bool has_dist = false;
bool has_phases = false;
bool has_targets = false;

// Persistent flags: true once we've received at least one valid reading in this session
bool got_hr = false;
bool got_br = false;
bool got_dist = false;
//----------------------------------------------------

// Forward declaration
void mqtt_callback(char* topic, byte* payload, unsigned int length);

// --- Non-blocking blink state ---
unsigned long blinkStartTime = 0;
bool isBlinking = false;

// --- Function to set the RGB LED status color ---
void setRgbStatus(uint32_t color) {
  currentStatusColor = color;
  pixels.setPixelColor(0, currentStatusColor);
  pixels.show();
}

// --- Function to blink the RGB LED on MQTT publish (non-blocking) ---
void blinkOnPublish(uint32_t color) {
  pixels.setPixelColor(0, color);
  pixels.show();
  blinkStartTime = millis();
  isBlinking = true;
}

// --- Function to set up WiFi connection with proper fallback ---
void setup_wifi() {
  delay(10);
  Serial.println("\nInitializing WiFi...");
  setRgbStatus(COLOR_RED); // Red while connecting
  WiFi.mode(WIFI_STA);

  // --- 1. Attempt to connect with stored credentials ---
  preferences.begin("wifi-creds", true);
  String stored_ssid = preferences.getString("ssid", "");
  String stored_pass = preferences.getString("password", "");
  preferences.end();

  if (stored_ssid.length() > 0) {
    Serial.print("Attempting connection to stored WiFi: ");
    Serial.println(stored_ssid);
    WiFi.begin(stored_ssid.c_str(), stored_pass.c_str());

    unsigned long connectStart = millis();
    while (WiFi.status() != WL_CONNECTED) {
      delay(500);
      Serial.print(".");
      if (millis() - connectStart > 20000) {
        Serial.println("\nConnection with stored credentials failed.");
        break;
      }
    }
  }

  // If stored credentials worked, mark it
  if (WiFi.status() == WL_CONNECTED && stored_ssid.length() > 0) {
    usingStoredWifi = true;
    Serial.println("Connected via stored (custom) WiFi credentials.");
  }

  // --- 2. If not connected, use fallback and clear bad credentials ---
  if (WiFi.status() != WL_CONNECTED) {
    if (stored_ssid.length() > 0) {
      Serial.println("Clearing invalid stored WiFi credentials.");
      preferences.begin("wifi-creds", false);
      preferences.clear();
      preferences.end();
    }

    Serial.println("Using hardcoded fallback WiFi networks.");
    wifiMulti.addAP("Airtel_KuboCareLab", "SavingSeniors24x7");

    unsigned long fallbackStart = millis();
    while (wifiMulti.run() != WL_CONNECTED) {
      delay(500);
      Serial.print(".");
      if (millis() - fallbackStart > 20000) {
        Serial.println("\nFallback WiFi connection failed. Rebooting...");
        delay(1000);
        ESP.restart();
      }
    }
  }

  // --- 3. Connection Successful ---
  Serial.println("\nWiFi connected!");
  Serial.print("Connected to SSID: "); Serial.println(WiFi.SSID());
  Serial.print("IP address: "); Serial.println(WiFi.localIP());
  Serial.print("RSSI: "); Serial.println(WiFi.RSSI());
  macAddress = WiFi.macAddress();
  macAddress.replace(":", "");
  Serial.print("Device MAC Address: "); Serial.println(macAddress);
}

// --- Function to reconnect to MQTT Broker ---
void reconnect_mqtt() {
  unsigned long connectStart = millis();
  while (!client.connected()) {
    setRgbStatus(COLOR_BLUE);
    Serial.print("Attempting MQTT connection...");

    JsonDocument lwtDoc;
    lwtDoc["board"] = deviceId;
    lwtDoc["status"] = "offline";
    char lwtBuffer[128];
    serializeJson(lwtDoc, lwtBuffer, sizeof(lwtBuffer));

    if (client.connect(macAddress.c_str(), mqtt_username, mqtt_password, lwtTopic, 0, true, lwtBuffer)) {
      Serial.println("connected");
      client.subscribe(commandTopic);
      Serial.print("Subscribed to command topic: "); Serial.println(commandTopic);

      // Publish "reconnected" status
      JsonDocument reconnDoc;
      reconnDoc["board"] = deviceId;
      reconnDoc["status"] = "reconnected";
      char reconnBuffer[128];
      serializeJson(reconnDoc, reconnBuffer, sizeof(reconnBuffer));
      client.publish(lwtTopic, reconnBuffer, true);
    } else {
      Serial.print("failed, rc="); Serial.print(client.state());
      Serial.println(" try again in 2 seconds");
      delay(2000);
    }
    if (millis() - connectStart > 30000) {
      if (usingStoredWifi) {
        Serial.println("\nMQTT broker unreachable on custom WiFi. Reverting to default...");
        preferences.begin("wifi-creds", false);
        preferences.clear();
        preferences.end();
        usingStoredWifi = false;
      } else {
        Serial.println("\nFailed to connect to MQTT. Rebooting...");
      }
      delay(1000);
      ESP.restart();
    }
  }
}

// --- Function to handle incoming MQTT messages ---
void mqtt_callback(char* topic, byte* payload, unsigned int length) {
  Serial.print("Message arrived ["); Serial.print(topic); Serial.print("] ");

  char message[256];
  if (length >= sizeof(message)) {
    Serial.println("Payload too large, ignoring.");
    return;
  }
  memcpy(message, payload, length);
  message[length] = '\0';
  Serial.println(message);

  if (strcmp(topic, commandTopic) == 0 && (strcmp(message, "ping") == 0 || strcmp(message, "status") == 0)) {
    Serial.println("Status ping received. Publishing response...");
    blinkOnPublish(COLOR_PURPLE);

    JsonDocument statusDoc;
    statusDoc["board"] = deviceId;
    statusDoc["mac_address"] = macAddress;
    statusDoc["wifi_ssid"] = WiFi.SSID();
    statusDoc["wifi_rssi"] = WiFi.RSSI();
    statusDoc["ip_address"] = WiFi.localIP().toString();
    statusDoc["firmware_version"] = firmwareVersion;
    statusDoc["radar_firmware"] = radarFirmwareVersion;
    statusDoc["vitals_interval"] = msg_delay;
    statusDoc["targets_interval"] = target_delay;
    statusDoc["ema_alpha"] = EMA_ALPHA;
    statusDoc["uptime_s"] = millis() / 1000;

    char buffer[512];
    serializeJson(statusDoc, buffer, sizeof(buffer));

    client.publish(statusTopic, buffer);
    Serial.print("Published status to "); Serial.println(statusTopic);
    return;
  }

  if (strcmp(topic, commandTopic) == 0 && strcmp(message, "reboot") == 0) {
    Serial.println("Reboot command received. Restarting in 3 seconds...");
    client.publish(statusTopic, "{\"status\":\"rebooting\"}");
    delay(3000);
    ESP.restart();
    return;
  }

  // --- Handle Remote Configuration ---
  if (strcmp(topic, commandTopic) == 0) {
    JsonDocument configDoc;
    DeserializationError error = deserializeJson(configDoc, payload, length);

    if (error) {
      Serial.print("deserializeJson() failed: ");
      Serial.println(error.c_str());
      return;
    }

    // --- Handle Wi-Fi Configuration ---
    if (configDoc.containsKey("set_wifi")) {
      JsonObject wifiConfig = configDoc["set_wifi"];
      if (wifiConfig.containsKey("ssid") && wifiConfig.containsKey("password")) {
        String new_ssid = wifiConfig["ssid"];
        String new_pass = wifiConfig["password"];

        Serial.println("Received new WiFi credentials.");
        Serial.print("New SSID: "); Serial.println(new_ssid);

        preferences.begin("wifi-creds", false);
        preferences.putString("ssid", new_ssid);
        preferences.putString("password", new_pass);
        preferences.end();

        Serial.println("Credentials saved. Rebooting in 3 seconds to apply changes...");
        client.publish(statusTopic, "{\"status\":\"wifi_update_received\", \"rebooting\":true}");

        delay(3000);
        ESP.restart();
      }
    }

    // --- Handle Clear WiFi Command ---
    if (configDoc.containsKey("clear_wifi")) {
      Serial.println("Clear WiFi command received. Reverting to default...");
      preferences.begin("wifi-creds", false);
      preferences.clear();
      preferences.end();

      client.publish(statusTopic, "{\"status\":\"wifi_cleared\", \"rebooting\":true}");
      delay(3000);
      ESP.restart();
    }

    if (configDoc.containsKey("set_config")) {
      JsonObject config = configDoc["set_config"];
      Serial.println("Received remote configuration command.");

      if (config.containsKey("vitals_interval")) {
        unsigned long new_vitals_delay = config["vitals_interval"];
        if (new_vitals_delay >= 1000) {
          msg_delay = new_vitals_delay;
          preferences.begin("device-config", false);
          preferences.putULong("vitals_interval", msg_delay);
          preferences.end();
          Serial.print("Updated and saved vitals interval to: ");
          Serial.println(msg_delay);
        }
      }

      if (config.containsKey("targets_interval")) {
        unsigned long new_target_delay = config["targets_interval"];
        if (new_target_delay >= 500) {
          target_delay = new_target_delay;
          preferences.begin("device-config", false);
          preferences.putULong("targets_interval", target_delay);
          preferences.end();
          Serial.print("Updated and saved targets interval to: ");
          Serial.println(target_delay);
        }
      }
    }
  }
}

void setup() {
  Serial.begin(115200);

  preferences.begin("device-config", true);
  msg_delay = preferences.getULong("vitals_interval", 5000);
  target_delay = preferences.getULong("targets_interval", 5000);
  preferences.end();
  Serial.println("Loaded persistent configuration.");
  Serial.print("Current Vitals Interval: "); Serial.println(msg_delay);
  Serial.print("Current Targets Interval: "); Serial.println(target_delay);

  // --- Initialize RGB LED ---
  pixels.begin();
  pixels.clear();
  pixels.show();

  Serial.print("Device ID: "); Serial.println(deviceId);
  Serial.print("Firmware Version: "); Serial.println(firmwareVersion);

  // --- Check BOOT button for WiFi reset (Option A) ---
  // Hold BOOT button (GPIO9) for 3 seconds during startup to clear stored WiFi
  pinMode(WIFI_RESET_PIN, INPUT_PULLUP);
  if (digitalRead(WIFI_RESET_PIN) == LOW) {
    Serial.println("BOOT button held — checking for WiFi reset...");
    setRgbStatus(COLOR_YELLOW);
    delay(3000);
    if (digitalRead(WIFI_RESET_PIN) == LOW) {
      Serial.println("WiFi reset confirmed! Clearing stored credentials...");
      preferences.begin("wifi-creds", false);
      preferences.clear();
      preferences.end();
      // Flash yellow rapidly to confirm reset
      for (int i = 0; i < 6; i++) {
        setRgbStatus(i % 2 == 0 ? COLOR_YELLOW : COLOR_OFF);
        delay(200);
      }
      Serial.println("Stored WiFi credentials cleared. Will use default.");
    }
  }

  // --- Activate External Antenna ---
  Serial.println("Activating external antenna...");
  pinMode(3, OUTPUT);
  digitalWrite(3, LOW);
  delay(100);
  pinMode(14, OUTPUT);
  digitalWrite(14, HIGH);

  // 1. Initialize Lux Sensor
  if (!BH1750.begin(BH1750_TO_GROUND)) {
    Serial.println("CRITICAL: No BH1750 sensor found! Halting.");
    setRgbStatus(COLOR_YELLOW);
    while(true) { delay(1000); }
  } else {
    Serial.println("BH1750 sensor initialized.");
    BH1750.start();
  }

  // 2. Initialize mmWave Sensor
  mmWave.begin(&mmWaveSerial);
  Serial.println("mmWave sensor initialized.");

  // 3. Connect to WiFi (takes 5-20s, giving radar time to boot)
  setup_wifi();

  // 4. Set up MQTT server and callback (TLS for HiveMQ Cloud)
  espClient.setInsecure();  // Skip certificate verification (HiveMQ uses trusted CA)
  client.setBufferSize(1024);
  client.setServer(mqtt_server, mqtt_port);
  client.setCallback(mqtt_callback);

  // 5. Connect to MQTT
  reconnect_mqtt();

  // 6. Query radar firmware version (radar has had 20+ seconds to boot by now)
  //    First drain any buffered frames, then actively request firmware info
  mmWave.update(1000);
  mmWave.send(0xFFFF);  // Send firmware version query (TYPE=0xFFFF, no payload)
  mmWave.update(2000);  // Wait for response
  {
    FirmwareInfo fwInfo;
    if (mmWave.getFirmwareInfo(fwInfo)) {
      radarFirmwareVersion = String(fwInfo.firmware_verson.major_version) + "."
                           + String(fwInfo.firmware_verson.sub_version) + "."
                           + String(fwInfo.firmware_verson.modified_version);
      Serial.print("Radar Firmware: "); Serial.println(radarFirmwareVersion);
    } else {
      Serial.println("Radar firmware not yet available — will retry in loop.");
    }
  }

  // 7. Publish initial status (populates dashboard device info)
  {
    JsonDocument statusDoc;
    statusDoc["board"] = deviceId;
    statusDoc["mac_address"] = macAddress;
    statusDoc["wifi_ssid"] = WiFi.SSID();
    statusDoc["wifi_rssi"] = WiFi.RSSI();
    statusDoc["ip_address"] = WiFi.localIP().toString();
    statusDoc["firmware_version"] = firmwareVersion;
    statusDoc["radar_firmware"] = radarFirmwareVersion;
    statusDoc["vitals_interval"] = msg_delay;
    statusDoc["targets_interval"] = target_delay;
    statusDoc["ema_alpha"] = EMA_ALPHA;
    statusDoc["uptime_s"] = 0;
    char buffer[512];
    serializeJson(statusDoc, buffer, sizeof(buffer));
    client.publish(statusTopic, buffer);
    Serial.println("Published boot status to dashboard.");
  }
}

void loop() {

  if (WiFi.status() != WL_CONNECTED) {
    Serial.println("WiFi connection lost. Reconnecting...");
    delay(1000);
    ESP.restart();
  }

  if (!client.connected()) {
    reconnect_mqtt();
  }
  client.loop();

  // Set LED to solid Green when fully connected
  if (currentStatusColor != COLOR_GREEN) {
    setRgbStatus(COLOR_GREEN);
  }

  // Handle non-blocking blink restoration
  if (isBlinking && (millis() - blinkStartTime >= 100)) {
    pixels.setPixelColor(0, currentStatusColor);
    pixels.show();
    isBlinking = false;
  }

  // ============================================================
  // SINGLE mmWave.update() per loop — cache all one-shot values
  // ============================================================
  // FIX for V3.0 bug: previously update() was called separately in
  // vitals block (line 397) and target block (line 431), causing
  // the second call to starve the first since getters are one-shot
  // (flag cleared after read).
  // ============================================================
  bool sensorUpdated = mmWave.update(100);

  // Retry radar firmware query if startup attempt failed (every 10s)
  static unsigned long lastFwRetry = 0;
  if (radarFirmwareVersion == "unknown" && millis() - lastFwRetry > 10000) {
    lastFwRetry = millis();
    mmWave.send(0xFFFF);  // Actively request firmware version
    mmWave.update(500);   // Wait for response
    FirmwareInfo fwInfo;
    if (mmWave.getFirmwareInfo(fwInfo)) {
      radarFirmwareVersion = String(fwInfo.firmware_verson.major_version) + "."
                           + String(fwInfo.firmware_verson.sub_version) + "."
                           + String(fwInfo.firmware_verson.modified_version);
      Serial.print("Radar Firmware (retry): "); Serial.println(radarFirmwareVersion);

      // Republish status with updated firmware info
      JsonDocument statusDoc;
      statusDoc["board"] = deviceId;
      statusDoc["mac_address"] = macAddress;
      statusDoc["wifi_ssid"] = WiFi.SSID();
      statusDoc["wifi_rssi"] = WiFi.RSSI();
      statusDoc["ip_address"] = WiFi.localIP().toString();
      statusDoc["firmware_version"] = firmwareVersion;
      statusDoc["radar_firmware"] = radarFirmwareVersion;
      statusDoc["vitals_interval"] = msg_delay;
      statusDoc["targets_interval"] = target_delay;
      statusDoc["ema_alpha"] = EMA_ALPHA;
      statusDoc["uptime_s"] = millis() / 1000;
      char buffer[512];
      serializeJson(statusDoc, buffer, sizeof(buffer));
      client.publish(statusTopic, buffer);
    }
  }

  if (sensorUpdated) {
    // Read all one-shot values immediately before they're consumed
    // NOTE: isHumanDetected() IS one-shot in this library version
    //       (clears _isHumanDetectionValid after read), so cache it here.
    //       We latch ON immediately but require a timeout to go OFF,
    //       since the sensor doesn't send detection frames every cycle.
    bool newPresence = mmWave.isHumanDetected();
    if (newPresence) {
      humanPresent = true;
      lastPresenceDetectTime = millis();
    } else if (humanPresent && (millis() - lastPresenceDetectTime > PRESENCE_TIMEOUT_MS)) {
      humanPresent = false;  // No positive detection for 3s = truly gone
    }

    has_hr = mmWave.getHeartRate(cached_hr);
    has_br = mmWave.getBreathRate(cached_br);
    has_dist = mmWave.getDistance(cached_dist);
    if (has_dist) cached_dist /= 100.0f;  // Sensor returns cm, convert to meters
    has_phases = mmWave.getHeartBreathPhases(cached_phases.total_phase, cached_phases.breath_phase, cached_phases.heart_phase);
    has_targets = mmWave.getPeopleCountingTargetInfo(cached_targets);

    // --- EMA Filtering & Outlier Rejection ---
    if (has_hr) {
      if (cached_hr >= HR_MIN && cached_hr <= HR_MAX) {
        if (!ema_initialized) {
          ema_hr = cached_hr;
        } else {
          ema_hr = EMA_ALPHA * cached_hr + (1.0f - EMA_ALPHA) * ema_hr;
        }
        got_hr = true;  // Persistent: we have a valid HR value to publish
      } else {
        has_hr = false; // Reject outlier
      }
    }

    if (has_br) {
      if (cached_br >= BR_MIN && cached_br <= BR_MAX) {
        if (!ema_initialized) {
          ema_br = cached_br;
        } else {
          ema_br = EMA_ALPHA * cached_br + (1.0f - EMA_ALPHA) * ema_br;
        }
        got_br = true;  // Persistent: we have a valid BR value to publish
      } else {
        has_br = false; // Reject outlier
      }
    }

    if (has_dist) {
      got_dist = true;  // Persistent: we have a valid distance
    }

    // Mark EMA as initialized once we've seen at least one valid HR and BR
    // Use persistent got_* flags — HR and BR may arrive on different update cycles
    if (!ema_initialized && got_hr && got_br) {
      ema_initialized = true;
    }
  }

  // --- Track presence warmup ---
  if (humanPresent) {
    if (!presenceActive) {
      presenceActive = true;
      presenceStartTime = millis();
      ema_initialized = false; // Reset EMA on new presence session
      Serial.println("Presence detected — starting warmup...");
    }
  } else {
    if (presenceActive) {
      presenceActive = false;
      ema_initialized = false;
      got_hr = false;   // Reset persistent flags — stale values from previous session
      got_br = false;
      got_dist = false;
      Serial.println("Presence lost.");
    }
  }

  bool warmupComplete = presenceActive && (millis() - presenceStartTime >= WARMUP_MS);

  // ============================================================
  // Publish vitals data
  // ============================================================
  unsigned long now = millis();
  if (now - lastMsgTime > msg_delay) {
    lastMsgTime = now;

    JsonDocument dataDoc;
    dataDoc["board"] = deviceId;
    dataDoc["uptime_ms"] = now;
    dataDoc["presence"] = humanPresent;

    // Only publish vitals when presence confirmed, within range, and warmup done
    // Use persistent got_* flags so values are included even when publish timer
    // doesn't align with the exact sensor update cycle
    if (humanPresent && got_dist && cached_dist <= VITALS_MAX_DISTANCE && warmupComplete) {
      if (got_hr && ema_initialized) dataDoc["hr"] = round(ema_hr * 10.0f) / 10.0f;
      if (got_br && ema_initialized) dataDoc["rr"] = round(ema_br * 10.0f) / 10.0f;
    }

    // Distance is useful even during warmup
    if (got_dist) dataDoc["distance"] = round(cached_dist * 100.0f) / 100.0f;

    // Phase data — publish whenever available (useful for backend analysis)
    if (has_phases) {
      dataDoc["total_phase"] = cached_phases.total_phase;
      dataDoc["breath_phase"] = cached_phases.breath_phase;
      dataDoc["heart_phase"] = cached_phases.heart_phase;
    }

    // --- Read Lux Sensor Data ---
    if (BH1750.hasValue()) {
      int lux = BH1750.getLux();
      dataDoc["lux"] = lux;
      BH1750.start();
    }

    if (dataDoc.size() > 2) { // board + uptime_ms always present, need at least one more
      char buffer[384];
      serializeJson(dataDoc, buffer, sizeof(buffer));

      if(client.publish(dataTopic, buffer)) {
          Serial.print("Published vitals: "); Serial.println(buffer);
          blinkOnPublish(COLOR_OFF);
      } else {
          Serial.println("Failed to publish vitals message.");
      }
    }
  }

  // ============================================================
  // Publish target data (uses cached values from same update())
  // ============================================================
  if (now - lastTargetTime > target_delay) {
    lastTargetTime = now;

    if (humanPresent && has_targets && !cached_targets.targets.empty()) {
      JsonDocument targetDoc;
      targetDoc["board"] = deviceId;
      targetDoc["uptime_ms"] = now;
      targetDoc["target_count"] = cached_targets.targets.size();

      JsonArray targetsArray = targetDoc["targets"].to<JsonArray>();

      for (size_t i = 0; i < cached_targets.targets.size(); ++i) {
        const auto& target = cached_targets.targets[i];
        JsonObject targetObj = targetsArray.add<JsonObject>();
        targetObj["target_num"] = i + 1;
        targetObj["x"] = target.x_point;
        targetObj["y"] = target.y_point;
        targetObj["speed"] = target.dop_index * RANGE_STEP;
        targetObj["dop_index"] = target.dop_index;
        targetObj["cluster_index"] = target.cluster_index;
      }

      char buffer[512];
      serializeJson(targetDoc, buffer, sizeof(buffer));

      if(client.publish(targetTopic, buffer)) {
          Serial.print("Published targets: "); Serial.println(buffer);
          blinkOnPublish(COLOR_OFF);
      } else {
          Serial.println("Failed to publish target message.");
      }
    }
  }
}

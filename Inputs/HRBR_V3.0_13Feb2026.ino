#include <Arduino.h>
#include <WiFi.h>
#include <WiFiMulti.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Preferences.h>

// Sensor & LED Libraries
#include "Seeed_Arduino_mmWave.h"
#include <hp_BH1750.h>
#include <Adafruit_NeoPixel.h>

//----------- Custom Device Configuration -----------
const char* deviceId = "KC2507V005";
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
uint32_t currentStatusColor = COLOR_OFF; // Stores the current color of the LED
//----------------------------------------------------

//----------- Wi-Fi Configuration (for WiFiMulti) -----------
WiFiMulti wifiMulti;
Preferences preferences; 
//----------------------------------------------------

//----------- MQTT Configuration -----------
const char* mqtt_server = "3.108.50.162";
const int mqtt_port = 1883;
const char* dataTopic = "vitals";
const char* statusTopic = "status";
const char* commandTopic = "cmd/V005";
const char* lwtTopic = "lwt";
const char* targetTopic = "target"; 
//----------------------------------------------------

// WiFi and MQTT Clients
WiFiClient espClient;
PubSubClient client(espClient);

// Sensor Setup
HardwareSerial mmWaveSerial(0);
SEEED_MR60BHA2 mmWave;
hp_BH1750 BH1750;

// Device Identifier
String macAddress = "";

// Timers for non-blocking publishing
unsigned long lastMsgTime = 0;
unsigned long lastTargetTime = 0;
unsigned long msg_delay = 30000; // Publish vitals data every 30 seconds
unsigned long target_delay = 5000; // Publish target data every 5 second

// Forward declaration
void mqtt_callback(char* topic, byte* payload, unsigned int length);

// --- Function to set the RGB LED status color ---
void setRgbStatus(uint32_t color) {
  currentStatusColor = color;
  pixels.setPixelColor(0, currentStatusColor);
  pixels.show();
}

// --- Non-blocking blink state ---
unsigned long blinkStartTime = 0;
bool isBlinking = false;

// --- Function to blink the RGB LED on MQTT publish (non-blocking) ---
void blinkOnPublish(uint32_t color) {
  pixels.setPixelColor(0, color);
  pixels.show();
  blinkStartTime = millis();
  isBlinking = true;
}

// --- [CORRECTED] Function to set up WiFi connection with proper fallback ---
void setup_wifi() {
  delay(10);
  Serial.println("\nInitializing WiFi...");
  setRgbStatus(COLOR_RED); // Red while connecting
  WiFi.mode(WIFI_STA);

  // --- 1. Attempt to connect with stored credentials ---
  preferences.begin("wifi-creds", true); // Open preferences in read-only mode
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
      // Wait for 20 seconds for the connection to succeed
      if (millis() - connectStart > 20000) {
        Serial.println("\nConnection with stored credentials failed.");
        break; // Exit loop to proceed to fallback
      }
    }
  }

  // --- 2. If not connected, use fallback and clear bad credentials ---
  if (WiFi.status() != WL_CONNECTED) {
    // If we failed, it means stored credentials were bad or non-existent.
    // Clear any potentially bad credentials to prevent getting stuck.
    if (stored_ssid.length() > 0) {
      Serial.println("Clearing invalid stored WiFi credentials.");
      preferences.begin("wifi-creds", false); // Re-open in read-write mode
      preferences.clear(); // Clear the entire namespace
      preferences.end();
    }
    
    Serial.println("Using hardcoded fallback WiFi networks.");
    //wifiMulti.addAP("Jio_2.4G_KuboCareLab", "SavingSeniors24x7");
    wifiMulti.addAP("Airtel_KuboCareLab", "SavingSeniors24x7");

    unsigned long fallbackStart = millis();
    while (wifiMulti.run() != WL_CONNECTED) {
      delay(500);
      Serial.print(".");
      // If fallback also fails after 20 seconds, reboot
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
    setRgbStatus(COLOR_BLUE); // Blue while connecting to MQTT
    Serial.print("Attempting MQTT connection...");
    
    JsonDocument lwtDoc;
    lwtDoc["board"] = deviceId;
    lwtDoc["status"] = "offline";
    char lwtBuffer[128];
    serializeJson(lwtDoc, lwtBuffer, sizeof(lwtBuffer));

    if (client.connect(macAddress.c_str(), nullptr, nullptr, lwtTopic, 0, true, lwtBuffer)) {
      Serial.println("connected");
      client.subscribe(commandTopic);
      Serial.print("Subscribed to command topic: "); Serial.println(commandTopic);

      // Publish "reconnected" status (complement to the "offline" LWT)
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
    if (millis() - connectStart > 20000) {
      Serial.println("\nFailed to connect to MQTT. Rebooting...");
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
    blinkOnPublish(COLOR_PURPLE);// Blink LED on successful publish

    JsonDocument statusDoc;
    statusDoc["board"] = deviceId;
    statusDoc["mac_address"] = macAddress;
    statusDoc["wifi_ssid"] = WiFi.SSID();
    statusDoc["wifi_rssi"] = WiFi.RSSI();
    statusDoc["ip_address"] = WiFi.localIP().toString();
    statusDoc["firmware_version"] = "1.5.0"; 
    statusDoc["vitals_interval"] = msg_delay;
    statusDoc["targets_interval"] = target_delay;
    statusDoc["uptime_s"] = millis() / 1000; 

    char buffer[512];
    serializeJson(statusDoc, buffer, sizeof(buffer));

    client.publish(statusTopic, buffer);
    Serial.print("Published status to "); Serial.println(statusTopic);
    return; // Exit after handling ping
  }

  if (strcmp(topic, commandTopic) == 0 && strcmp(message, "reboot") == 0) {
    Serial.println("Reboot command received. Restarting in 3 seconds...");
    client.publish(statusTopic, "{\"status\":\"rebooting\"}");
    delay(3000);
    ESP.restart();
    return; // Stop processing further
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

        // Save new credentials to Preferences
        preferences.begin("wifi-creds", false);
        preferences.putString("ssid", new_ssid);
        preferences.putString("password", new_pass);
        preferences.end();

        Serial.println("Credentials saved. Rebooting in 3 seconds to apply changes...");
        
        // Optional: Publish a confirmation message before rebooting
        client.publish(statusTopic, "{\"status\":\"wifi_update_received\", \"rebooting\":true}");

        delay(3000);
        ESP.restart();
      }
    }

    if (configDoc.containsKey("set_config")) {
      JsonObject config = configDoc["set_config"];
      Serial.println("Received remote configuration command.");
      
      // --- MODIFIED: Vitals Interval ---
      if (config.containsKey("vitals_interval")) {
        unsigned long new_vitals_delay = config["vitals_interval"];
        if (new_vitals_delay >= 1000) {
          msg_delay = new_vitals_delay;

          // --- NEW: Save the setting ---
          preferences.begin("device-config", false);
          preferences.putULong("vitals_interval", msg_delay);
          preferences.end();
          // --- END OF NEW CODE ---

          Serial.print("Updated and saved vitals interval to: ");
          Serial.println(msg_delay);
        }
      }

      // --- MODIFIED: Targets Interval ---
      if (config.containsKey("targets_interval")) {
        unsigned long new_target_delay = config["targets_interval"];
        if (new_target_delay >= 500) {
          target_delay = new_target_delay;

          // --- NEW: Save the setting ---
          preferences.begin("device-config", false);
          preferences.putULong("targets_interval", target_delay);
          preferences.end();
          // --- END OF NEW CODE ---

          Serial.print("Updated and saved targets interval to: ");
          Serial.println(target_delay);
        }
      }
    }    

  }  
}

void setup() {
  Serial.begin(115200);

  preferences.begin("device-config", true); // Open preferences in read-only mode
  msg_delay = preferences.getULong("vitals_interval", 30000); // Default to 30000ms if not set
  target_delay = preferences.getULong("targets_interval", 5000); // Default to 5000ms if not set
  preferences.end();
  Serial.println("Loaded persistent configuration.");
  Serial.print("Current Vitals Interval: "); Serial.println(msg_delay);
  Serial.print("Current Targets Interval: "); Serial.println(target_delay);

  // --- Initialize RGB LED ---
  pixels.begin();
  pixels.clear();
  pixels.show();
  
  Serial.print("Device ID: "); Serial.println(deviceId);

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
    setRgbStatus(COLOR_YELLOW); // Yellow for sensor error  
    Serial.println("No BH1750 sensor found!");
    while(true) { delay(1000); } // Stop execution
  } else {
    Serial.println("BH1750 sensor initialized.");
    BH1750.start();
  }

  // 2. Initialize mmWave Sensor
  mmWave.begin(&mmWaveSerial);
  Serial.println("mmWave sensor initialized.");

  // 3. Connect to WiFi
  setup_wifi();
  
  // 4. Set up MQTT server and callback
  client.setBufferSize(1024);
  client.setServer(mqtt_server, mqtt_port);
  client.setCallback(mqtt_callback);
}

void loop() {

  if (WiFi.status() != WL_CONNECTED) { // <-- CORRECTED LINE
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

  unsigned long now = millis();
  if (now - lastMsgTime > msg_delay) {
    lastMsgTime = now;

    JsonDocument dataDoc;
    dataDoc["board"] = deviceId;

    // --- Read mmWave Sensor Data (Vitals + Presence) ---
    if (mmWave.update(100)) {
      // Add human presence status
      dataDoc["presence"] = mmWave.isHumanDetected();
      
      float heart_rate, breath_rate, distance;
      if (mmWave.getHeartRate(heart_rate)) dataDoc["hr"] = heart_rate;
      if (mmWave.getBreathRate(breath_rate)) dataDoc["rr"] = breath_rate;
      if (mmWave.getDistance(distance)) dataDoc["distance"] = distance;
    }

    // --- Read Lux Sensor Data ---
    if (BH1750.hasValue()) {
      int lux = BH1750.getLux();
      dataDoc["lux"] = lux;
      BH1750.start(); // Start next conversion
    }
    
    if (dataDoc.size() > 1) {
      char buffer[256];
      serializeJson(dataDoc, buffer, sizeof(buffer));

      if(client.publish(dataTopic, buffer)) {
          Serial.print("Published vitals: "); Serial.println(buffer);
          blinkOnPublish(COLOR_OFF);// Blink LED on successful publish
      } else {
          Serial.println("Failed to publish vitals message.");
      }
    }
  }

  // --- Publish target data every 1 second if human is present ---
  if (now - lastTargetTime > target_delay) {
    lastTargetTime = now;
    
    if (mmWave.update(100) && mmWave.isHumanDetected()) {
        PeopleCounting target_info;
        if (mmWave.getPeopleCountingTartgetInfo(target_info) && !target_info.targets.empty()) {
            JsonDocument targetDoc;
            targetDoc["board"] = deviceId;
            targetDoc["target_count"] = target_info.targets.size();

            // This creates a JSON array named "targets"
            JsonArray targetsArray = targetDoc["targets"].to<JsonArray>();

            // Use an indexed for-loop to get the target number
            for (size_t i = 0; i < target_info.targets.size(); ++i) {
                const auto& target = target_info.targets[i];
                JsonObject targetObj = targetsArray.add<JsonObject>();
                targetObj["target_num"] = i + 1; // ADDED: Target number (1-based)
                targetObj["x"] = target.x_point;
                targetObj["y"] = target.y_point;
                targetObj["speed"] = target.dop_index * RANGE_STEP;
                targetObj["dop_index"] = target.dop_index;
                targetObj["cluster_index"] = target.cluster_index;
            }

            char buffer[512]; // Increased buffer size for potentially more data
            serializeJson(targetDoc, buffer, sizeof(buffer));

            if(client.publish(targetTopic, buffer)) {
                Serial.print("Published targets: "); Serial.println(buffer);
                blinkOnPublish(COLOR_OFF);// Blink LED on successful publish
            } else {
                Serial.println("Failed to publish target message.");
            }
        }
    }
  }  
}

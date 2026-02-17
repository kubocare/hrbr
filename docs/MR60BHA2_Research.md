# MR60BHA2 60GHz mmWave Breathing & Heartbeat Sensor - Research Document

## 1. Hardware Overview

### Core Module: MR60BHA2
- **Radar Chip**: ADT6101P (integrates RF transceiver, signal processing unit, ARM Cortex-M3 core, 1MB flash)
- **Technology**: 60GHz FMCW (Frequency Modulated Continuous Wave) radar
- **Frequency Range**: 57–64 GHz
- **Antenna**: 2T2R PCB microstrip antenna
- **Module Size**: 25 x 31.5mm
- **IO Voltage**: 3.3V
- **Connection**: Pin header or patch connection

### Kit Components (MR60BHA2 mmWave Kit)
- **MCU**: Seeed Studio XIAO ESP32C6
- **Wireless**: Wi-Fi, Bluetooth LE, Zigbee, Thread
- **Light Sensor**: BH1750 (1–65,535 lux range, I2C address 0x23)
- **LED**: WS2812 RGB LED (GPIO 1)
- **GPIO**: 1x Grove-compatible port (D0, D10) with 2.54mm pin header
- **Power Input**: 5V / 1A
- **Power Consumption**:
  - Standby: 0.5W
  - Active: 0.8W
  - With Grove Relay: 1.4W

---

## 2. Detection Capabilities & Accuracy

| Parameter | Range | Claimed Accuracy |
|---|---|---|
| Breathing Rate | ≤ 1.5m from chest | ~90% detection accuracy |
| Heart Rate | ≤ 1.5m from chest | ~85% detection accuracy |
| Static Presence | Up to 6m | High reliability |
| People Counting | Up to 6m | Up to 3 targets (still in optimization) |
| Distance Measurement | Continuous | Straight-line to target |

### Real-World Accuracy Notes
- **SmartHomeScene Review**: When cross-referenced against a Garmin watch at ~1m, heart rate difference was only 1–2%.
- **Seeed Forum Benchmark (vs. Polar H10)**: Showed correlation of ~0.33 for minute-by-minute heart rate comparison - NOT suitable for hospital-grade monitoring.
- **Seeed Official Statement**: This is consumer-grade, suitable for "non-medical health reference scenarios" only. Cannot obtain medical device certification.
- **Breathing Rate**: Manual breath-counting validation showed values "lined up very closely" with sensor output.
- **People Counting**: Currently unreliable - consistently returns 0 or 1, never detecting 2+ individuals. Feature is "in algorithm optimization stage."

### Key Takeaway on Accuracy
The sensor works well for **trend monitoring** (is heart rate elevated? is breathing normal?) but should NOT be relied upon for clinical-grade precision. For sleep monitoring use-cases (detecting sleep stages via breathing/heart rate patterns), this level of accuracy is generally acceptable.

---

## 3. Installation & Mounting for Sleep Monitoring

### Method 1: Side-Mounted (General Use)
- Mount at **chest height** of the monitored person
- Distance: **≤ 1.5m** from subject's chest
- Radar normal (front face) pointing toward the subject

### Method 2: Inclined (Sleep Monitoring - Recommended)
- Mount **1m above the head of the bed**
- Tilt **downward at 45°** toward the center of the bed
- Distance from radar to chest cavity: **≤ 1.5m**
- Radar normal aligned with the main detection position

### Interference to Avoid
- Multiple radars in close proximity
- Wind-blown curtains or plants in detection zone
- Water flow (pipes, fountains)
- Large metal surfaces or mirrors
- Thin barriers (may detect through them causing false readings)
- Vibration-prone mounting locations
- Low-quality or noisy power supplies

---

## 4. UART Communication Protocol

### Serial Configuration
| Parameter | Value |
|---|---|
| Interface Level | TTL (3.3V) |
| Baud Rate | 115,200 bps |
| Data Bits | 8 |
| Stop Bits | 1 |
| Parity | None |

### Frame Structure
```
┌──────────┬──────────────┬──────────────┬────────────────┬───────────┬──────────┬──────────────┐
│ Header   │ Control Word │ Command Word │ Length (2B)     │ Data      │ Checksum │ End of Frame │
│ 0x53 0x59│ 1 Byte       │ 1 Byte       │ DA data length │ 0-2048 B  │ 1 Byte   │ 0x54 0x43    │
└──────────┴──────────────┴──────────────┴────────────────┴───────────┴──────────┴──────────────┘
```

### Control Words
| Hex | Function |
|---|---|
| 0x01 | Heartbeat packet (keep-alive, sent every ~1 minute) |
| 0x02 | Product information |
| 0x03 | OTA upgrade |
| 0x05 | Operation status |
| 0x07 | Radar detection range information |
| 0x80 | Human presence detection |
| 0x81 | Breath detection |
| 0x84 | Sleep monitoring |
| 0x85 | Heart rate monitoring |

### Checksum Calculation
Sum of all preceding bytes, take lower 2 hex digits (modulo 256).

### Example Commands
```
Query Device ID:  0x53 0x59 0x02 0xA1 0x00 0x01 0x0F 0x5F 0x54 0x43
Reset Radar:      0x53 0x59 0x01 0x02 0x00 0x01 0x0F 0xBF 0x54 0x43
Real-time Mode:   0x53 0x59 0x84 0x0F 0x00 0x01 0x00 0x40 0x54 0x43
Sleep Mode:       0x53 0x59 0x84 0x0F 0x00 0x01 0x01 0x41 0x54 0x43
```

### Data Output Fields
The sensor returns:
- **`total_phase`**: Combined physiological signal phase
- **`breath_phase`**: Respiratory signal phase component
- **`heart_phase`**: Cardiac signal phase component
- **`breathing_rate`**: Breaths per minute
- **`heart_rate`**: Beats per minute
- **`distance`**: Distance to target in meters
- **`num_targets`**: Number of detected humans
- **Target coordinates**: `x_point`, `y_point` (meters), `dop_index` (Doppler/velocity), `cluster_index`

---

## 5. Arduino Library & API

### Primary Library: Seeed-mmWave-library
- **Repository**: https://github.com/Love4yzp/Seeed-mmWave-library
- **License**: MIT
- **Language**: C++ (98.6%)
- **Include**: `#include "Seeed_Arduino_mmWave.h"`

### Installation
1. Download ZIP from GitHub
2. Arduino IDE → Sketch → Include Library → Add .ZIP Library
3. Or search "Seeed mmWave" in Arduino Library Manager

### Key API Methods
```cpp
// Initialization
HardwareSerial mmWaveSerial(1);           // Create hardware serial
mmWaveSerial.begin(115200, SERIAL_8N1, RX_PIN, TX_PIN);
mmWave.begin(&mmWaveSerial);              // Initialize sensor

// Main loop - call with timeout in ms
mmWave.update(100);                       // Poll sensor data (100ms timeout)

// Data retrieval
float hr = mmWave.getHeartRate();          // Heart rate (BPM)
float br = mmWave.getBreathRate();         // Breathing rate (BPM)
float dist = mmWave.getDistance();         // Distance to target (m)
bool present = mmWave.isHumanDetected();   // Presence detection
auto phases = mmWave.getHeartBreathPhases(); // Phase data (total, breath, heart)
auto targets = mmWave.getPeopleCountingTargetInfo(); // Up to 3 targets with coordinates
```

### Available Example Sketches
| Example | Description |
|---|---|
| `mmWaveBreath` | Breathing & heartbeat data acquisition |
| `mmWaveFall` | Fall detection alerts (MR60FDA2) |
| `GroveU8x8` | Grove OLED display interface |
| `LightRGB` | RGB LED control |
| `ReadByte` | Raw UART data debugging |
| `ReadLuxValue` | BH1750 light sensor readings |

### Alternative Library: SeeedHeartBreathRadar
- **Repository**: https://github.com/AronRubin/SeeedHeartBreathRadar
- **Target**: MR60BHA1 (protocol-compatible with MR60BHA2)
- **License**: MIT
- May provide different API abstractions

### Older Library (MR60BHA1): Seeed-Studio-MR60BHA1-Sensor
- **Repository**: https://github.com/limengdu/Seeed-Studio-MR60BHA1-Sensor
- **Target**: MR60BHA1 predecessor module
- Useful for protocol reference as BHA1 and BHA2 share similar UART protocol

---

## 6. ESP32C6 UART Pin Configuration

### Default UART Pins (MR60BHA2 Kit)
| Function | GPIO |
|---|---|
| UART RX | GPIO 17 |
| UART TX | GPIO 16 |
| I2C SDA | GPIO 22 |
| I2C SCL | GPIO 23 |
| WS2812 LED | GPIO 1 |

---

## 7. Firmware Versions & Updates

| Version | Changes |
|---|---|
| v1.6.4 | Initial release |
| v1.6.5 | Added personnel detection feature (up to 3 people within 6m) |
| v1.6.10 | Optimized breathing mechanics; added data collection functionality |
| v1.6.12 (Latest) | Fixed target loss in stationary detection; optimized tracking stability 0–3m; improved breathing/heart rate algorithms |

### Firmware Update Method
- Web-based flasher: https://limengdu.github.io/MR60BHA2_ESPHome_external_components/
- J-Link recovery method available for bricked devices (limited support)
- **Note**: Radar firmware (ADT6101P chip) is proprietary and locked. Only ESP32C6 firmware is user-flashable.

---

## 8. ESPHome Integration (Reference for Data Entities)

### YAML Configuration
```yaml
uart:
  rx_pin: GPIO17
  tx_pin: GPIO16
  baud_rate: 115200
  parity: NONE
  stop_bits: 1

seeed_mr60bha2:

binary_sensor:
  - platform: seeed_mr60bha2
    has_target:
      name: "Person Detected"

sensor:
  - platform: seeed_mr60bha2
    breath_rate:
      name: "Breathing Rate"
    heart_rate:
      name: "Heart Rate"
    distance:
      name: "Target Distance"
    num_targets:
      name: "Number of Targets"
```

### ESPHome External Components Repository
- https://github.com/limengdu/MR60BHA2_ESPHome_external_components

---

## 9. Recommended Architecture: Arduino + MQTT + Dashboard

### Data Pipeline
```
MR60BHA2 ──UART──▶ ESP32C6 ──MQTT──▶ Broker ──▶ Node-RED ──▶ InfluxDB ──▶ Grafana
                     │                  │
                     └── WiFi ──────────┘
```

### Component Stack
| Layer | Technology | Purpose |
|---|---|---|
| Sensor | MR60BHA2 via UART | Vital signs acquisition |
| MCU | XIAO ESP32C6 (Arduino) | Data collection, WiFi, MQTT publish |
| Protocol | MQTT (PubSubClient library) | Lightweight IoT messaging |
| Broker | Mosquitto | MQTT message routing |
| Processing | Node-RED | Data transformation, rules, alerts |
| Storage | InfluxDB | Time-series database for vitals |
| Dashboard | Grafana | Real-time graphs and analytics |

### MQTT Topic Structure (Suggested)
```
vitals/room1/heart_rate        → float (BPM)
vitals/room1/breath_rate       → float (BPM)
vitals/room1/distance          → float (meters)
vitals/room1/presence          → bool (true/false)
vitals/room1/num_targets       → int
vitals/room1/phases/total      → float
vitals/room1/phases/breath     → float
vitals/room1/phases/heart      → float
```

### Arduino Libraries Needed
| Library | Purpose |
|---|---|
| `Seeed_Arduino_mmWave` | MR60BHA2 sensor communication |
| `WiFi` (built-in ESP32) | WiFi connectivity |
| `PubSubClient` | MQTT client |
| `ArduinoJson` | JSON payload formatting |
| `BH1750` (optional) | Light sensor readings |
| `Adafruit_NeoPixel` (optional) | RGB LED control |

---

## 10. Signal Processing Tips for Better Accuracy

### Software-Side Filtering (on ESP32 or Dashboard)
1. **Moving Average Filter**: Smooth heart_rate and breath_rate over 5–10 readings to reduce jitter
2. **Outlier Rejection**: Discard readings outside physiological range (HR: 40–200 BPM, BR: 5–40 BPM)
3. **Exponential Moving Average (EMA)**: `filtered = alpha * new_reading + (1-alpha) * previous_filtered` with alpha ~0.2
4. **Presence Gating**: Only record vitals when `isHumanDetected() == true` and `distance < 1.5m`
5. **Stabilization Window**: Discard first 60 seconds of readings after detection starts (sensor needs warmup)

### Hardware-Side Best Practices
- Ensure stable 5V power supply (use capacitor on power rail)
- Mount sensor rigidly (vibration causes false readings)
- Shield from direct airflow (fans, HVAC vents)
- Use the recommended 45° downward angle for bed mounting
- Keep metal objects and mirrors away from the detection field

### Advanced Techniques (from Research Literature)
- **Adaptive Kalman Filtering**: Phase differencing to eliminate static clutter and breathing harmonics
- **Discrete Wavelet Transform**: Further noise suppression on raw phase data
- **MUSIC/Prony Algorithms**: Spectral estimation achieving MAE of 0.81 BPM for heart rate
- **RLS Adaptive Noise Cancellation**: Suppress respiratory harmonics in heartbeat signal

---

## 11. Sleep Monitoring Architecture

### Sleep Stage Classification (Algorithmic Approach)
Since the MR60BHA2 does NOT natively output sleep stages, you can derive them:

| Sleep Stage | Heart Rate Pattern | Breathing Pattern |
|---|---|---|
| Awake | Variable, higher | Irregular |
| Light Sleep (N1/N2) | Slightly decreased | Regular, slower |
| Deep Sleep (N3) | Lowest, steady | Very slow, regular |
| REM Sleep | Variable, may increase | Irregular, faster |

### Implementation Strategy
1. **Collect** HR and BR every 1–5 seconds via MQTT
2. **Store** in InfluxDB with timestamps
3. **Process** in sliding windows (e.g., 5-minute epochs) to classify sleep stage
4. **Features to extract per epoch**:
   - Mean HR, HR variability (std dev)
   - Mean BR, BR variability
   - Movement indicator (from distance changes)
5. **Classification**: Rule-based thresholds initially, upgrade to ML model later
6. **Dashboard**: Show sleep hypnogram, total sleep time, sleep efficiency

---

## 12. Key Resources & Links

### Official Documentation
- [Getting Started Guide](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/)
- [Home Assistant Integration](https://wiki.seeedstudio.com/ha_with_mr60bha2/)
- [MR60BHA2 Datasheet PDF](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf)
- [MR60BHA1 User Manual (protocol reference)](https://files.seeedstudio.com/wiki/60GHzradar/new_res/MR60BHA1_userManual_V2.3.pdf)
- [Product Page](https://www.seeedstudio.com/MR60BHA2-60GHz-mmWave-Sensor-Breathing-and-Heartbeat-Module-p-5945.html)

### Arduino Libraries
- [Seeed-mmWave-library (Primary)](https://github.com/Love4yzp/Seeed-mmWave-library)
- [SeeedHeartBreathRadar (Alternative)](https://github.com/AronRubin/SeeedHeartBreathRadar)
- [MR60BHA1-Sensor (Older, protocol reference)](https://github.com/limengdu/Seeed-Studio-MR60BHA1-Sensor)

### ESPHome
- [ESPHome MR60BHA2 Component](https://esphome.io/components/seeed_mr60bha2/)
- [ESPHome External Components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)
- [Firmware Flasher](https://limengdu.github.io/MR60BHA2_ESPHome_external_components/)

### Community & Reviews
- [SmartHomeScene Review](https://smarthomescene.com/reviews/seeed-studio-60ghz-mmwave-sensors-review/)
- [MESH Smart Home Review](https://meshsmarthome.com/review-seeed-studio-xiao-mr60bha2-60ghz-mmwave-human-breathing-heartbeat-sensor/)
- [Benchmark vs Polar H10 (Forum)](https://forum.seeedstudio.com/t/benchmark-results-for-mr60bha2-with-esp32c6-vs-polar-h10-heartbeat-accuracy-concerns/292559)
- [CNX Software Overview](https://www.cnx-software.com/2024/10/21/seeed-studio-esp32-c6-60ghz-mmwave-human-fall-detection-and-breathing-heartbeat-detection-sensor-kits/)
- [Electronics Lab Overview](https://www.electronics-lab.com/seeed-studio-mr60bha2-and-mr60fda2-60ghz-mmwave-sensor-kits-with-xiao-esp32c6-for-fall-breathing-and-heartbeat-detection/)
- [Seeed Studio Wiki Documents (GitHub)](https://github.com/Seeed-Studio/wiki-documents/blob/docusaurus-version/docs/Sensor/mmWave_radar_sensor/mr60bha2-mmwave-kit/getting_started_with_mr60bha2.md)

### Dashboard Stack References
- [ESP32 → MQTT → Node-RED → InfluxDB → Grafana](https://community.influxdata.com/t/project-esp32-mqtt-node-red-influxdb-grafana/33082)
- [Real-time MQTT to Grafana Streaming](https://grafana.com/blog/2021/08/12/streaming-real-time-sensor-data-to-grafana-using-mqtt-and-grafana-live/)
- [ESP32 MQTT Publish Tutorial](https://randomnerdtutorials.com/esp32-mqtt-publish-subscribe-arduino-ide/)
- [ESP32 InfluxDB Getting Started](https://randomnerdtutorials.com/esp32-influxdb/)

### Research Papers (Signal Processing)
- [High Precision Vital Signs via mmWave (Nature)](https://www.nature.com/articles/s41598-024-77683-1)
- [FMCW Contactless Heart Rate Monitoring (Nature)](https://www.nature.com/articles/s41598-025-86438-5)
- [mmWave Vital Signs & Arrhythmia Detection (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC9104941/)
- [Vital Sign & Sleep Monitoring Using mmWave (ACM)](https://dl.acm.org/doi/10.1145/3051124)
- [Non-contact Cardiorespiratory During Sleep (ScienceDirect)](https://www.sciencedirect.com/science/article/abs/pii/S0263224124020293)

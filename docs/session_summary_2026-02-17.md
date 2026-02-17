# HRBR V1.0 — Session Summary (17 Feb 2026)

## Session Overview

This session continued from a previous conversation and covered three main areas:
1. **Phase 7 implementation** — Phase-Derived Features & Improved Sleep Classification (carried over, completed)
2. **WiFi Configuration via MQTT** — New feature allowing remote WiFi credential management
3. **Bug fixes** — Radar firmware display and WiFi SSID visibility on dashboard

---

## 1. Phase 7: Phase-Derived Features & Improved Sleep Classification (COMPLETE)

Carried over from the previous session. All 6 enhancements were implemented and verified.

### Enhancement 1 — DataBuffer Phase Features
- **File**: `sleep_service/data_buffer.py`
- Added phase fields (`total_phase`, `breath_phase`, `heart_phase`) to `VitalsSample.__slots__`
- Added `scipy.signal.detrend` import
- New computed features in `get_window_features()`:
  - `phase_movement`: `np.std(detrend(np.unwrap(total_phase)))` — sub-mm movement sensitivity
  - `breath_amplitude`: `np.ptp(detrend(np.unwrap(breath_phase)))` — breathing depth
  - `breath_regularity`: Wiener-Khinchin autocorrelation (0–1 score)
- Added `_breath_regularity()` helper using FFT-based autocorrelation

### Enhancement 2 — Classifier Upgrade
- **File**: `sleep_service/sleep_classifier.py`
- **File**: `sleep_service/config.py` — 6 new threshold constants
- Phase features boost confidence for DEEP and REM stages
- Backward compatible — works without phase data (checks `if phase_movement is not None`)

### Enhancement 3 — Schema & Storage
- **File**: `sleep_service/schema.sql` — 4 new columns: `phase_movement`, `breath_amplitude`, `breath_regularity`, `hrv_proxy`
- **File**: `sleep_service/storage.py` — Added `_migrate()` for idempotent ALTER TABLE; extended `insert_epoch()` to 18 columns

### Enhancement 4 — Service Wiring
- **File**: `sleep_service/sleep_service.py` — VitalsSample receives phase data from MQTT; stage_msg includes new features
- **File**: `sleep_service/session_manager.py` — Updated `insert_epoch()` call

### Enhancement 5 — Dashboard Phase Waveform Charts
- **File**: `dashboard/js/charts.js` — Added `breathPhaseBuffer`/`heartPhaseBuffer` and chart instances
- **File**: `dashboard/index.html` — Added Phase Waveform Charts section with two-column layout
- **File**: `dashboard/js/mobile.js` — Added phase charts to collapsed sections and resize handling

### Enhancement 6 — Dashboard Derived Metrics
- **File**: `dashboard/index.html` — 4 new stat cards (Movement, HRV, Breath Amp, Breath Reg)
- **File**: `dashboard/js/sleep-display.js` — Populates new cards from sleep stage data
- **File**: `dashboard/js/app.js` — Clears new cards on UI reset

---

## 2. WiFi Configuration via MQTT (COMPLETE)

### Firmware Changes (`firmware/HRBR_V4.0/HRBR_V4.0.ino`)

Firmware bumped from **v4.0.0 → v4.1.0**.

#### Already Existed (from earlier session)
- `Preferences` library for NVS storage
- `set_wifi` MQTT command — saves SSID/password to NVS, reboots
- `setup_wifi()` — tries stored credentials first (20s timeout), falls back to `Airtel_KuboCareLab`
- Clears bad credentials if stored WiFi fails to connect

#### New: `clear_wifi` MQTT Command
- Receives `{"clear_wifi": true}` on command topic
- Clears NVS stored credentials
- Publishes `{"status":"wifi_cleared", "rebooting":true}` to status topic
- Reboots to default WiFi

#### New: Option A — GPIO Boot-Hold Reset
- Hold BOOT button (GPIO9) for 3 seconds during startup
- Clears stored WiFi credentials from NVS
- Yellow LED flashes rapidly to confirm reset
- Device proceeds to connect to default WiFi
- No MQTT or network required — works even if device can't connect

#### New: Option B — MQTT Auto-Revert
- Tracks `usingStoredWifi` flag when connected via custom credentials
- If device connects to custom WiFi but MQTT broker is unreachable for 30 seconds:
  - Automatically clears stored credentials
  - Reboots to fall back to default `Airtel_KuboCareLab`
- If on default WiFi and MQTT fails, just reboots (no credential clearing)

### Dashboard Changes

#### HTML (`dashboard/index.html`)
- Added WiFi Configuration section in Device Commands panel:
  - SSID text input field
  - Password input field (masked)
  - "Set WiFi" button
  - "Reset to Default" button
  - Separated from other controls with an `<hr>` divider

#### JavaScript (`dashboard/js/app.js`)
- `sendSetWifi()` — Publishes `{"set_wifi":{"ssid":"...","password":"..."}}` to device command topic
  - Validates SSID is not empty
  - Shows confirmation dialog before sending
  - Clears input fields after sending
- `sendClearWifi()` — Publishes `{"clear_wifi":true}` to device command topic
  - Shows confirmation dialog before sending

### WiFi Configuration Flow
```
Set New WiFi:
  Dashboard → MQTT set_wifi → Device saves to NVS → Reboots →
  Tries new WiFi (20s) → If MQTT unreachable (30s) → Clears NVS → Reboots to default

Reset to Default:
  Dashboard → MQTT clear_wifi → Device clears NVS → Reboots → Connects to Airtel_KuboCareLab

Physical Reset:
  Hold BOOT button 3s on power-up → Clears NVS → Connects to default
```

---

## 3. Bug Fixes

### Radar Firmware Showing "unknown" on Dashboard

**Root Cause**: The MR60BHA2 radar does NOT spontaneously broadcast firmware version. The library's `ReportFirmware = 0xFFFF` type requires an active query — `mmWave.send(0xFFFF)` must be called to request the firmware info frame.

**Fix Applied**:
1. Moved firmware query from early in `setup()` (where radar hadn't booted yet) to after WiFi+MQTT connection (20+ seconds later)
2. Added active query: `mmWave.send(0xFFFF)` before `mmWave.update()` to request firmware info
3. Loop retry: sends query every 10 seconds if still unknown (rate-limited to avoid blocking)
4. On successful retry, republishes full status message to update dashboard

**Result**: Radar firmware now shows `1.6.5` correctly.

### WiFi SSID Not Showing on Dashboard

**Root Cause**: Dashboard only received WiFi SSID from the `status` topic, which was published on boot (non-retained). If the dashboard connected after boot, it missed the message.

**Fix Applied**:
- Added auto-ping in `registerDevice()` (`dashboard/js/app.js`): when a device is first discovered, automatically sends a ping after 500ms to trigger a status response
- This populates all Device Info fields (WiFi SSID, firmware versions, IP, RSSI, etc.) immediately

---

## Files Modified

### Firmware
| File | Changes |
|------|---------|
| `firmware/HRBR_V4.0/HRBR_V4.0.ino` | WiFi config (NVS, set/clear commands, GPIO reset, auto-revert), radar FW active query, version bump to 4.1.0 |

### Sleep Service (Python)
| File | Changes |
|------|---------|
| `sleep_service/data_buffer.py` | Phase feature extraction (movement, breath amp, breath regularity) |
| `sleep_service/config.py` | 6 new phase-derived threshold constants |
| `sleep_service/sleep_classifier.py` | Phase-aware classification with confidence boosting |
| `sleep_service/schema.sql` | 4 new columns in sleep_epochs table |
| `sleep_service/storage.py` | Schema migration + extended insert_epoch |
| `sleep_service/sleep_service.py` | Phase data wiring in MQTT handler and classify loop |
| `sleep_service/session_manager.py` | Updated insert_epoch call with new features |

### Dashboard (JS/HTML)
| File | Changes |
|------|---------|
| `dashboard/index.html` | Phase charts section, derived metrics cards, WiFi config UI |
| `dashboard/js/charts.js` | Phase waveform chart buffers and initialization |
| `dashboard/js/sleep-display.js` | Derived metrics population and clearing |
| `dashboard/js/app.js` | WiFi set/clear functions, auto-ping on discovery, UI clearing |
| `dashboard/js/mobile.js` | Phase charts in collapsed sections and resize handling |

---

## Current System State

| Component | Status | Version |
|-----------|--------|---------|
| ESP Firmware | Flashed & running | 4.1.0 |
| Radar Firmware | Detected | 1.6.5 |
| WiFi | Connected to Airtel_KuboCareLab | — |
| MQTT Broker | Running (Mosquitto snap) | Port 1883 + WS 9001 |
| Dashboard | Serving on localhost:8080 | — |
| Sleep Service | Available on port 8081 | — |
| Device IP | 192.168.1.16 | — |
| Broker IP | 192.168.1.17 | — |

---

## Key Technical Insights

1. **MR60BHA2 Firmware Query Protocol**: The `ReportFirmware = 0xFFFF` type in the Seeed library doubles as a wildcard value. The radar responds to a query frame with TYPE=0xFFFF and no payload. The library's `send(0xFFFF)` method constructs and sends this query correctly.

2. **Wiener-Khinchin Autocorrelation**: Used for breath regularity scoring. Computes autocorrelation via FFT (`fft → multiply by conjugate → ifft`), then measures peak correlation in the 3–8 lag window (corresponding to normal breathing periodicity at 1Hz sampling).

3. **ESP32 NVS (Preferences)**: Separate namespaces used for `"wifi-creds"` (SSID/password) and `"device-config"` (intervals). Read-only mode (`true`) for reading, read-write (`false`) for writing. `preferences.clear()` wipes all keys in the current namespace.

4. **One-Shot Getter Pattern**: All MR60BHA2 library getters clear their valid flag after read. Firmware version is no exception — must be cached immediately after successful `getFirmwareInfo()`.

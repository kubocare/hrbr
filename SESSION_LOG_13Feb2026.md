# HRBR V1.0 - Session Log: 13 Feb 2026 (Thursday)

## What Was Done Today

### 1. Research & Data Gathering
- Scraped and compiled comprehensive research on MR60BHA2 60GHz mmWave sensor
- Created **`MR60BHA2_Research.md`** (381 lines) covering:
  - Hardware specs (ADT6101P chip, 57-64GHz FMCW, 2T2R antenna)
  - UART protocol (frame format, control words, checksums)
  - Arduino library API (Seeed-mmWave-library full method reference)
  - Installation guidelines for sleep monitoring (1m above bed, 45° tilt)
  - Signal processing techniques (EMA, outlier rejection, Kalman filtering)
  - Sleep stage classification approach from HR/BR patterns
  - Firmware versions (v1.6.4 → v1.6.12)
  - 30+ reference links (datasheets, papers, reviews, libraries)

### 2. Apple Watch vs MR60BHA2 Comparison
- Researched Apple Watch HR accuracy (meta-analysis, clinical studies)
- Researched Apple Watch respiratory rate accuracy and sleep staging
- Created **`MR60BHA2_vs_AppleWatch_Comparison.html`** — styled dark-theme HTML with:
  - Quick stat cards, 3 detailed comparison tables, summary scorecard
  - Conclusion: MR60BHA2 is better for passive IoT sleep monitoring use case

### 3. Firmware Review
- Reviewed both `Inputs/HRBR_V2.2.0_24Jul2025.ino` (V2.2) and `Inputs/HRBR_V3.0_13Feb2026.ino` (V3.0)
- Identified V3.0 improvements over V2.2: non-blocking blink, proper LWT, safe buffers, modern ArduinoJson API, unsigned long types
- Identified bugs and gaps in V3.0 (see below)

### 4. mmWave Library Deep Dive
- Mapped the full SEEED_MR60BHA2 class API:
  - `getHeartBreathPhases(HeartBreath&)` → `total_phase`, `breath_phase`, `heart_phase` (NOT used in current firmware)
  - `getFirmwareInfo(FirmwareInfo&)` → radar firmware version (NOT used)
  - One-shot getter pattern (flags cleared after read)
  - TinyFrame UART protocol: `[SOF 0x01][ID][LEN][TYPE][HCKSUM][DATA][DCKSUM]`
  - Message types: 0x0A13 (heart phase), 0x0A14 (breath phase), 0x0A15 (HR), 0x0A16 (BR)
  - `RANGE_STEP = 17.28f` for velocity conversion

### 5. Full Implementation Plan
- Created and approved **implementation roadmap** at `.claude/plans/prancy-herding-clock.md`
- 5 phases, 18 files to create, 1 file to modify

---

## Bugs Found in V3.0 Firmware
1. **Double `mmWave.update()` call** (lines 397 + 431) — second call starves the first due to one-shot flags
2. **No data filtering** — raw values published directly (jitter, outliers)
3. **Phase data not captured** — `getHeartBreathPhases()` never called
4. **No timestamps** in MQTT payloads
5. **Hardcoded firmware version** "1.5.0" doesn't match actual
6. **30s vitals interval** too coarse for live dashboard

---

## Approved Plan Summary (for Monday)

### Phase 1: Firmware V4.0
- Fix double update() bug → single update + cached values
- Add EMA smoothing (alpha=0.2) + outlier rejection (HR 40-200, BR 5-40)
- Add phase data, uptime_ms, radar firmware version
- Default vitals interval → 5s

### Phase 2: MQTT Bridge
- Bridge remote broker (3.108.50.162) → local Mosquitto (already has WebSocket on :9001)

### Phase 3: Web Dashboard
- Single-page HTML/JS app with MQTT.js over WebSocket
- Chart.js real-time graphs (HR, BR, distance, phases)
- Device status panel, command panel
- Dark theme matching existing comparison HTML

### Phase 4: Python Sleep Service
- MQTT subscriber → circular buffer → rule-based sleep classifier
- Sleep stages: Awake / Light / Deep / REM (from HR/BR patterns + movement)
- Session manager (detect onset, wake, generate summaries)
- SQLite storage (vitals, epochs, sessions)
- Publishes to `sleep/V005` topic

### Phase 5: Dashboard Analytics
- Sleep hypnogram (stepped chart)
- Session summary display
- Optional: FastAPI for historical data

---

## Project File Tree (as of today)
```
/home/labpc/Projects/HRBR V1.0/
├── Inputs/
│   ├── HRBR_V2.2.0_24Jul2025.ino    (previous firmware)
│   └── HRBR_V3.0_13Feb2026.ino      (current firmware)
├── MR60BHA2_Research.md               (NEW - research document)
├── MR60BHA2_vs_AppleWatch_Comparison.html  (NEW - comparison)
├── SESSION_LOG_13Feb2026.md           (NEW - this file)
└── .claude/
    └── plans/
        └── prancy-herding-clock.md    (NEW - implementation plan)
```

## Monday Pickup Point
Start with **Phase 1: Firmware V4.0** — create `firmware/HRBR_V4.0.ino` from V3.0 base.

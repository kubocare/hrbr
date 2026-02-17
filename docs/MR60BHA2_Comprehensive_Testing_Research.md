# MR60BHA2 60GHz mmWave Sensor — Comprehensive Testing & Validation Research

**Document Purpose**: Exhaustive reference for sensor accuracy, detection characteristics, known issues, mitigations, and testing methodology. This document serves as the foundation for all testing and validation of the HRBR sleep monitoring system.

**Date**: 16 Feb 2026
**Sensor**: Seeed Studio MR60BHA2 (ADT6101P, 57–64 GHz FMCW, 2T2R)
**Kit**: MR60BHA2 mmWave Kit with XIAO ESP32C6

---

## Table of Contents
1. [Physics of 60GHz Vital Signs Detection](#1-physics-of-60ghz-vital-signs-detection)
2. [Accuracy — Heart Rate](#2-accuracy--heart-rate)
3. [Accuracy — Breathing Rate](#3-accuracy--breathing-rate)
4. [Accuracy — Presence Detection](#4-accuracy--presence-detection)
5. [Accuracy — Distance Measurement](#5-accuracy--distance-measurement)
6. [Accuracy — People Counting](#6-accuracy--people-counting)
7. [Detection Range & Beam Pattern](#7-detection-range--beam-pattern)
8. [Mounting, Alignment & Positioning](#8-mounting-alignment--positioning)
9. [Environmental Factors](#9-environmental-factors)
10. [Known Issues & Bugs](#10-known-issues--bugs)
11. [Firmware Version History](#11-firmware-version-history)
12. [Mitigations — Signal Processing](#12-mitigations--signal-processing)
13. [Mitigations — Hardware](#13-mitigations--hardware)
14. [Mitigations — Software](#14-mitigations--software)
15. [Mitigations — Mounting & Installation](#15-mitigations--mounting--installation)
16. [Testing Methodology](#16-testing-methodology)
17. [Competitor Comparison](#17-competitor-comparison)
18. [Sleep Staging via Radar](#18-sleep-staging-via-radar)
19. [References](#19-references)

---

## 1. Physics of 60GHz Vital Signs Detection

### 1.1 How FMCW Radar Detects Chest Micro-Motion

FMCW radar transmits a linearly frequency-swept chirp and mixes the echo with the transmitted signal. For vital signs, the critical quantity is the **phase of the beat signal**, which encodes sub-millimeter displacement:

```
Δφ = (4π × f_c × x(t)) / c
```

At 60 GHz (λ = 5 mm), a 0.3 mm heartbeat displacement produces:

```
Δφ = 4π × (0.3e-3) / (5e-3) = 0.75 radians (43°)
```

This extraordinary phase sensitivity is why mmWave radar can detect sub-millimeter cardiac chest motion.

### 1.2 Chest Displacement Magnitudes

| Motion Source | Displacement (peak-to-peak) | Frequency |
|---|---|---|
| Normal tidal breathing | 4–12 mm | 0.15–0.5 Hz (9–30 BPM) |
| Deep breathing | up to 25 mm | — |
| Shallow breathing (deep sleep) | 1–4 mm | 0.2–0.25 Hz (12–15 BPM) |
| Heartbeat (precordial wall) | 0.2–0.5 mm | 0.8–2.0 Hz (48–120 BPM) |
| Heartbeat during sleep | 0.2–0.4 mm | 0.8–1.2 Hz (48–72 BPM) |

**The heartbeat displacement is 10–50x smaller than breathing**, making cardiac extraction the primary engineering challenge.

### 1.3 Why 60 GHz?

| Parameter | 24 GHz | 60 GHz | 77 GHz |
|---|---|---|---|
| Wavelength | 12.5 mm | **5 mm** | 3.9 mm |
| Phase sensitivity per mm | 1.01 rad | **2.51 rad** | 3.23 rad |
| Typical ISM bandwidth | 250 MHz | **7 GHz** | 4 GHz |
| Range resolution | ~60 cm | **~2.1 cm** | ~3.75 cm |
| Atmospheric attenuation | 0.2 dB/km | 10–15 dB/km (O₂ absorption) | 0.4 dB/km |
| Regulatory status | ISM | **ISM (57–71 GHz, unlicensed)** | Automotive (restricted) |

**Key advantages of 60 GHz**:
1. **2.5x higher phase sensitivity than 24 GHz** — directly improves heartbeat SNR
2. **Wide bandwidth (7 GHz)** — 2 cm range resolution allows isolating the target from clutter
3. **Compact antennas** — 2T2R array fits in 25×31 mm
4. **Natural room isolation** — O₂ absorption limits through-wall interference
5. **Globally unlicensed** — no regulatory barriers for indoor use

### 1.4 Atmospheric Absorption — Negligible Indoors

At 1.5 m range (3 m round-trip): Loss = 15 dB/km × 0.003 km = **0.045 dB** — completely negligible.

### 1.5 Harmonic Interference — The Fundamental Challenge

Breathing harmonics (3rd, 4th) overlap spectrally with the heartbeat fundamental:
- Breathing at 15 BPM (0.25 Hz), 4th harmonic at 1.0 Hz
- Heartbeat at 60 BPM (1.0 Hz)
- The breathing 4th harmonic amplitude (~0.5 mm) can **exceed** the heartbeat amplitude (~0.3 mm)

**This is the primary reason HR accuracy is worse than BR accuracy and why the MR60BHA2 sometimes shows large HR errors** — the on-chip algorithm may lock onto a breathing harmonic instead of the true cardiac signal.

---

## 2. Accuracy — Heart Rate

### 2.1 Claimed vs Real-World

| Source | Method | HR Accuracy | Notes |
|---|---|---|---|
| **Seeed Official** | Spec sheet | ~85% detection rate | Detection rate, not measurement accuracy |
| **SmartHomeScene** (Oct 2025) | vs Garmin at ~1 m | **1–2% error** | Short-duration spot check, stationary subject, optimal conditions |
| **Seeed Forum** (May 2025) | vs Polar H10, minute-by-minute | **r = 0.33 correlation** | Very poor; explains only 11% of HR variance |
| **MESH Smart Home** (Nov 2025) | vs Apple Watch | "Fairly accurate" at <1.5 m | No specific error; noted inconsistency |
| **Reddit HA** (Oct 2025) | Newborn monitoring | "Semi-reliably detects" | Many small gaps in detection |
| **Reddit HA** (Oct 2025) | Wall-mount, bed | "Random flat lines, distance jumps" | Multiple users report unreliability |

### 2.2 Academic Benchmarks (60 GHz FMCW, NOT MR60BHA2-specific)

| Study | HR MAE (BPM) | Range | Method |
|---|---|---|---|
| Liang et al. (2022) | **0.81** | 1 m | 1D-CNN deep learning |
| Mercuri et al. (2019) | **1.2** | 0.5–2 m | MUSIC algorithm |
| Wang et al. (2024) | **1.8–2.4** | 0.3–1.5 m | Adaptive filter |
| Zhao et al. (2023) | **1.5–5.8** | 0.5–3 m | FFT + peak detection |

**Critical note**: Academic results use custom DSP pipelines on raw IQ data from research-grade radar. The MR60BHA2 uses proprietary locked firmware on the ADT6101P with less sophisticated algorithms. You receive only processed HR/BR values, not raw data.

### 2.3 Distance Degradation

| Distance | Typical HR MAE | Degradation |
|---|---|---|
| 0.3–0.5 m | 1.0–1.5 BPM | Baseline |
| 0.5–1.0 m | 1.2–2.0 BPM | 1.2–1.5× |
| 1.0–1.5 m | 1.5–3.0 BPM | 1.5–2.0× |
| 1.5–2.0 m | 2.5–4.0 BPM | 2.0–3.0× |
| 2.0–3.0 m | 4.0–6.0 BPM | 3.0–5.0× |
| > 3.0 m | > 5 BPM, often fails | Unreliable |

### 2.4 Body Orientation Effects

| Orientation | HR Error Multiplier | Notes |
|---|---|---|
| Facing radar (anterior chest) | 1.0× (best) | Maximum projected displacement |
| Supine (radar above, 45°) | 1.2× | Best for sleep monitoring |
| Facing away (posterior) | 1.3–1.8× | Less cardiac motion visible |
| Side-lying (lateral) | 1.5–2.0× | 40–80% HR error increase |
| Prone (face down) | 2.0–3.0× | Cardiac motion attenuated |

### 2.5 Blanket/Clothing Attenuation (60 GHz, Round-Trip)

| Material | Attenuation | HR Impact |
|---|---|---|
| Cotton T-shirt | 0.2–0.6 dB | Negligible |
| Cotton blanket (single) | 0.6–2.0 dB | +0.3–0.8 BPM MAE (~20–40% degradation) |
| Fleece blanket | 1.0–4.0 dB | Noticeable degradation |
| Thick comforter/duvet | 4–12 dB | +1.5–3.0 BPM MAE (~100–200% degradation) |
| Multiple blanket layers | 10–30 dB | HR detection often fails |

### 2.6 Firmware Impact on HR

| Version | HR Quality | Notes |
|---|---|---|
| v1.6.3 | Best raw phase signals | Clear, stable, up to 25 Hz phase retrieval |
| v1.6.4 | **Severely degraded** | Phase signals "very slow and very incorrect" |
| v1.6.5 | Improved | Fixed non-detection during rest |
| v1.6.10 | Better | "Optimized breathing mechanics" |
| v1.6.12 | Current best | Tracking improved 0–3 m; HR/BR ML training ongoing |

### 2.7 Key Takeaway

The sensor works for **trend monitoring** (HR elevated/normal/low) but NOT for clinical precision. The wide gap between SmartHomeScene (1–2% error) and Polar H10 benchmark (r=0.33) reflects the sensitivity to distance, alignment, firmware, and test methodology. **For sleep stage classification, trend accuracy is sufficient.**

---

## 3. Accuracy — Breathing Rate

### 3.1 Claimed vs Real-World

| Source | BR Accuracy | Notes |
|---|---|---|
| **Seeed Official** | ~90% detection rate | Detection rate, not accuracy |
| **SmartHomeScene** | "Spot on" vs manual counting | Close match at ~1 m |
| **MESH Smart Home** | "Fairly accurate" at <1.5 m | Stationary subjects |
| **Academic (60 GHz)** | 0.2–0.5 BPM MAE at 1 m | Multiple peer-reviewed studies |

### 3.2 BR Across Breathing Patterns

| Pattern | Detection Quality | Notes |
|---|---|---|
| Normal (12–20 BPM) | Excellent | Well within design parameters |
| Deep/slow (6–12 BPM) | Good | Larger amplitude, easier to detect |
| Rapid/shallow (20–30+ BPM) | Moderate | May approach cardiac band, causing confusion |
| Irregular (Cheyne-Stokes) | Poor | Algorithms assume periodic signals |
| Apnea (breath hold) | v1.6.10 fixed false reporting during apnea | Earlier firmware continued reporting during apnea |

### 3.3 Bland-Altman (Academic 60 GHz)

- Bias: +0.1 BPM, 95% LoA: [−1.2, +1.4] BPM (Wang et al., 2024)
- Bias: +0.05 BPM, 95% LoA: [−0.7, +0.8] BPM (Mercuri et al., 2019)

**BR is the sensor's strongest metric.** Chest displacement from breathing (4–12 mm) produces ~10× stronger signal than heartbeat (0.2–0.5 mm).

---

## 4. Accuracy — Presence Detection

### 4.1 Detection Performance

| Parameter | Value | Source |
|---|---|---|
| Static presence range | Up to 6 m | Official spec |
| Detection latency (entry) | ~1 second | SmartHomeScene |
| Clearance latency (exit) | ~5 seconds | SmartHomeScene |
| Field of View | **80° × 80°** | SmartHomeScene (cf. MR60FDA2 at 120° × 100°) |
| Selectivity | Not triggered by hand wave; needs face/body | SmartHomeScene |

### 4.2 False Positives

- **MESH Smart Home**: "Sensor sometimes reports occupancy when everyone has moved out of detection range"
- **Environmental sources**: Wind-moving curtains, water flow, through-wall detection, metal reflections, vibrating mounts, noisy power supplies
- **Through-wall**: 60 GHz penetrates drywall, thin wood, and glass — **can detect people in adjacent rooms**
- **No configurable detection zones** in current firmware

### 4.3 False Negatives

- v1.6.12 fixed "target loss when stationary within 1.5 m"
- Earlier firmware had bugs where HR/BR not detected when body at rest (fixed v1.6.5)
- **In vitals mode** (person within 1.5 m), presence sensitivity **may decrease** (per Seeed wiki)

---

## 5. Accuracy — Distance Measurement

### 5.1 Specifications

| Parameter | Value |
|---|---|
| Theoretical range resolution | ~2.14 cm (c / 2×7GHz) |
| Practical accuracy | ±5–10 cm at close range |
| Reliable reporting range | 0–3 m |
| RANGE_STEP (velocity) | 17.28 (dop_index × RANGE_STEP = cm/s) |

### 5.2 Known Issues

- **MESH Smart Home**: Distance "did not go beyond the 2–3 meter mark" even though presence works to 6 m
- **Reddit**: "Distance jumps oddly from time to time"
- **v1.6.3**: Distance "doesn't work well with the mmWave library"
- **v1.6.4+**: Distance capture improved but phase data degraded
- **v1.6.12**: Improved 0–3 m tracking stability but "reporting refresh rate has decreased"

---

## 6. Accuracy — People Counting

### 6.1 Current State: NON-FUNCTIONAL

- Added in firmware v1.6.5, claimed up to 3 targets within 6 m
- **Consistently returns 0 or 1** — never detects 2+ people (Seeed Forum, May 2025)
- Seeed official: "Feature is in algorithm optimization stage. Results should be reference only."
- Works better when all people are "clearly moving" — useless for sleep monitoring
- **Do not rely on this feature.**

---

## 7. Detection Range & Beam Pattern

### 7.1 Range Summary

| Function | Claimed Range | Real-World Range | Optimal Range |
|---|---|---|---|
| Presence detection | 6 m | 2–6 m (reliable) | 1–3 m |
| Vital signs (HR/BR) | 1.5 m | 0.4–1.5 m | **0.5–1.0 m** |
| Distance reporting | Continuous | 0–3 m reliable | 0.5–2 m |
| People counting | 6 m | Non-functional | N/A |

### 7.2 Beam Pattern

| Parameter | Value | Notes |
|---|---|---|
| Field of View | 80° × 80° | Confirmed by SmartHomeScene |
| Estimated 3dB beamwidth | 50–60° | Based on 2T2R antenna physics (not officially published) |
| Beam symmetry | Approximately symmetric | 2T2R PCB microstrip |
| Beam pattern diagram | **Not publicly available** | Seeed says it requires "customised services" |

### 7.3 Near-Field Limitations

- Estimated minimum distance: ~0.3 m (based on near-field antenna calculations)
- Performance degrades at extreme proximity (<0.4 m) as well as at range
- HA Community Post #21 by DuncanIdahoCT: "The measured distance of breath and heart rate detection is between 0.4–1.5 m"

---

## 8. Mounting, Alignment & Positioning

### 8.1 Official Recommendation for Sleep Monitoring

```
Position: 1.0 m above head of bed (from mattress surface)
Angle: 45° downward, aimed at sleeper's chest
Distance: Sensor-to-chest hypotenuse ≤ 1.5 m (ideally 0.5–1.0 m)

         [Sensor]
         /  45°
        /
       /  ~1.0 m
      V
   [Chest]
   ========= bed
```

### 8.2 Alternative Mounting Positions

| Position | Pros | Cons |
|---|---|---|
| Headboard, above pillow, 45° down | Best for single sleeper | Not for adjustable beds |
| Bedside table, chest height | Easy, good for side sleepers | Asymmetric, partner blocks |
| Ceiling, directly above | Symmetric coverage | Too far if ceiling > 2 m |
| Under mattress | Not exposed | **Does NOT work** — 60 GHz blocked by mattress |

### 8.3 Alignment Criticality

- The sensor must be pointed toward the **chest cavity** — not head, not feet
- When person moves/rolls during sleep, the radar does **not** track — it's fixed-angle
- 45° overhead mount works for supine and partial side-lying; prone is worst
- Typical adults change position 20–40 times per night, causing transient accuracy drops (5–15 sec each)

### 8.4 Enclosure Requirements

- **Front panel**: Non-metallic, < 3 mm ABS/PLA (< 1.2 mm ideal per Seeed)
- **Minimum headspace**: 2–5 mm (3 mm ideal) between antenna and enclosure face
- **Metal**: Complete 60 GHz blocker — never on the radar-facing side
- **Best materials**: ABS, polycarbonate, PLA (3D printed)

### 8.5 Dual Occupancy

For a shared bed, a single MR60BHA2 **cannot reliably separate two people's vital signs** due to the 2T2R array's ~50–60° beamwidth and non-functional people counting. Options:
1. **Physical beam narrowing** — aluminum-foil-lined tube aimed at one sleeper
2. **Side mounting** — mount on target person's side of headboard
3. **Two sensors, two devices** — gold standard for couples

---

## 9. Environmental Factors

### 9.1 Interference Sources

| Source | Effect | Severity | Mitigation |
|---|---|---|---|
| Fans (ceiling/standing) | Periodic false motion | HIGH | Keep out of detection cone |
| HVAC airflow | Phase noise | MEDIUM | Shield from direct airflow |
| Curtains (wind-blown) | False presence | HIGH | Physical barriers |
| Pets | Mixed vital signs | HIGH | Height filtering, physical barriers |
| Water pipes | Micro-motion detection | LOW | Don't mount near plumbing |
| Other 60 GHz devices | Direct interference | HIGH | Separate > 3 m |
| WiFi routers | EMI coupling on power rail | MEDIUM | Separate > 0.5 m |
| Metal surfaces / mirrors | Strong reflections | HIGH | Remove from detection zone |
| Through-wall (adjacent rooms) | False presence from neighbors | HIGH | Aluminum foil shield on back |
| Vibrating surfaces | False motion | HIGH | Foam/silicone mounting |

### 9.2 Temperature & Humidity

- No MR60BHA2-specific data published
- General FMCW: Temperature changes cause slow phase drift (clutter drift), which can approach heartbeat signal levels over hours — the on-chip algorithm should compensate for this
- Operating range: ADT6101P typically rated −20°C to +70°C

### 9.3 Bed Frame Material

| Material | Effect on Detection |
|---|---|
| Wood | Transparent to 60 GHz — good |
| Metal frame | Strong reflector — causes multipath, may degrade HR accuracy |
| Metal headboard | Acts as reflector behind subject — can improve or degrade signal depending on geometry |
| Adjustable base (motors) | Motor vibration during movement can cause false readings |

---

## 10. Known Issues & Bugs

### 10.1 Firmware Issues

| Issue | Firmware | Source | Status |
|---|---|---|---|
| Phase data "very slow and very incorrect" | v1.6.4 | GitHub #9 | Fixed in later versions |
| v1.6.4 prioritizes HA/location algorithms over vital signs accuracy | v1.6.4 | Seeed maintainer | By design |
| 3D presence detection made phase signals unstable | v1.6.4 | ESPHome ext #12 | Described as "inherently unstable" |
| Phase update rate dropped from 25 Hz to 10 Hz | v1.6.4 vs v1.6.3 | GitHub #9 | Regression |
| HR/BR not detected during rest | v1.6.4 | Seeed wiki | Fixed v1.6.5 |
| OTA firmware update tool not receiving data | v1.6.4→v1.6.5 | ESPHome ext #16 | Some users stuck |
| Breath hold duration doesn't decrease | Pre-v1.6.10 | Seeed wiki | Fixed v1.6.10 |
| No release notes for v1.6.10 | v1.6.10 | wiki-documents #2656 | Manufacturer silent |
| Target loss when stationary <1.5 m | Pre-v1.6.12 | Seeed wiki | Fixed v1.6.12 |
| **Distance freeze at ~1.8 m** | **v1.6.12 (latest)** | **ESPHome ext #17 (80+ comments)** | **UNRESOLVED** |
| HR/BR algorithm "had fundamental issues" | Multiple | Seeed response | Acknowledged; ML training ongoing |
| Firmware update can brick device | Various | Wiki warning | J-Link recovery required |
| Power cycling can corrupt firmware | Various | MR60BHA1 #4, #6 | Boot errors: "PAC 1 f4" |
| Wrong Arduino board selection causes flash failure | All | Community | Must use "XIAO_ESP32C6" not "ESP32C6" |

### 10.2 Data Quality Issues

| Issue | Description | Source |
|---|---|---|
| HR reading spikes | Sudden jumps of 20–50 BPM, then returns | Community-wide |
| HR flat lines (0 or stuck value) | Sensor stops reporting HR during stillness | Reddit, HA Forum |
| HR values "almost double" expected | Readings consistently higher than reference devices | wiki-documents #3362 |
| HR always returning ~15 | Firmware/library parsing mismatch | MR60BHA1 #1 |
| BR stuck at 0 | Breathing rate stays at 0 even when present | HA Forum (ybarigou) |
| BR values persist after leaving | BR continues reporting after person leaves room | HA Forum (ybarigou) |
| BR stuck on "unknown" | Indefinitely remains unknown | HA Forum (ybarigou) |
| Ghost readings | HR values from empty rooms during initialization | ESPHome ext #17 |
| 10-sec initialization invalid data | Invalid values during reset even with nobody present | HA Forum (DuncanIdahoCT) |
| Slow convergence | 30–60 sec before stable readings | Community consensus |
| Data gaps during overnight | "Several times a night the sensor sends no data" | HA Forum (cobbler.fascism416) |
| "Measured data is unusable" for sleep | Graphed overnight — frequent gaps and dropouts | HA Forum (cobbler.fascism416) |
| Readings stop during absolute stillness | "Sit absolutely still → HR/BR stops. Move → restarts" | GitHub issue |
| Values stick/freeze at last reading | HR/BR persist indefinitely without timeout | No built-in clearing mechanism |
| Movement disrupts all vital signs | Any position change causes dropout + 10–30 sec gap | By design — requires stillness |
| NaN values on startup | Device occasionally fails to respond initially | Love4yzp #8 |
| Data becomes irregular after extended operation | Initially normal, then degrades over hours | MR60BHA1 #9 |
| Person detection stuck in "detected" | Never clears even after hours of no activity; reboot required | ESPHome ext #18 |

### 10.3 Software/Library Issues

| Issue | Description | Source |
|---|---|---|
| **One-shot getter pattern** | **All getters clear valid flag — second read returns false** | **Library design** |
| **Double update() bug** | **Two update() calls starve each other** | **Found in V3.0** |
| Method name typo | `getPeopleCountingTartgetInfo` (not "Target") | Library code |
| 30-byte frame size hard limit | `fetch()` silently discards frames > 30 bytes data | Library code |
| Buffer overrun in point cloud parsing | No bounds checking on extractFloat()/extractU32() | Library code |
| Unvalidated target count | Arbitrary counts accepted without sanity check | Library code |
| Race condition in fetch() | Static variables not thread-safe | Library code |
| Silent frame discard | Invalid frames discarded without logging | Library code |
| Memory inefficiency | Queue stores vector copies not pointers | Library code |
| ESPHome null pointer crash | Crashes when sensors partially enabled | GitHub PR #8209 |
| ESPHome redundant state updates | Floods HA with unchanged values | GitHub PR #8209 |
| ESPHome stability PR abandoned | Deduplication "violated ESPHome philosophy" | Closed Oct 2025 |
| UART byte-at-a-time reads | 3× UART driver calls per byte overhead | Fixed PR #13825 (Feb 2026) |
| Distance always 0.00 cm | ESPHome returns 0 for distance | HA Forum, ESPHome ext #15, #22 |
| Person count toggling | Binary sensor conflicts cause count to alternate 0/N | GitHub PR #8209 |
| Sensor drops off network | Device disconnects frequently | Reddit |
| Compilation fails ESPHome 2025.2.2 | Missing `has_target_binary_sensor_` member | ESPHome ext #11, #14 |
| `rmt_channel` deprecated | ESP-IDF 5 broke LED configuration | ESPHome ext #20 |
| Boot loop ESPHome 2025.6 | Task watchdog → infinite reboot; I2C scan issue | ESPHome ext #24 |
| No `update_interval` support | No built-in rate limiting for data output | ESPHome ext #25 |
| Example YAML has multiple errors | I2C scan, missing binary_sensor, invalid rmt_channel | ESPHome ext #26 |
| Code/docs/firmware triple mismatch | "Manual, GitHub code, and modules are 3 different implementations" | MR60BHA1 #1 |
| API disabled breaks sensor | Disabling ESPHome API → only "Target Number:1" output | Love4yzp #7 |

### 10.4 Detection Issues

| Issue | Description | Source |
|---|---|---|
| Through-wall false presence | Detects people in adjacent rooms through drywall | MESH Smart Home |
| **No detection zone configuration** | **Cannot limit range; requires "business cooperation" with Seeed** | **ESPHome ext #19** |
| Cat/pet detection | Sensor cannot distinguish pets from humans | HA Forum (allard77) |
| Presence detection only 2–3 m practical | Despite 6 m spec, distance reporting caps at ~1.8 m | HA Forum (allard77), ESPHome ext #17 |
| Very short vital signs range | "0.4–1.5 m" for HR/BR is impractical for many setups | HA Forum (DuncanIdahoCT) |
| Detection cone: 40° vs 80° confusion | Some docs say 40°×40° tilt, others 80°×80° FOV | HA Forum vs SmartHomeScene |
| Dual person detection but no differentiation | "Will detect both but cannot differentiate" | SmartHomeScene |
| Sleep mode never decoded | Nobody has successfully decoded sleep status mode output | HA Forum (multiple developers) |
| No software power control for radar | Radar requires continuous power; cannot be toggled | ESPHome ext #23 |
| Sensitivity enters HR mode at <1.5 m | May reduce general presence detection sensitivity | Seeed wiki |

### 10.5 GitHub Issues Index

**Seeed-mmWave-library (Love4yzp)**

| # | Title | Status | Key Issue |
|---|---|---|---|
| 3 | Support for Matter? | Open | No Matter clusters for sensor data |
| 6 | Distance overwhelming WiFi | Closed | Excessive update rate saturates WiFi |
| 7 | Disabling API disables sensor | Open | MQTT-only mode breaks output |
| 8 | Sometimes no values | Open | NaN values, requires USB reconnect |
| 9 | Firmware problem 1.6.4 | Closed | v1.6.4 degraded phase signals |

**MR60BHA2_ESPHome_external_components (limengdu)**

| # | Title | Status | Key Issue |
|---|---|---|---|
| 11 | Cannot compile ESPHome 2025.2.2 | Closed | Missing member variable |
| 12 | Doesn't work at all now | Closed | Firmware 1.6.4 "inherently unstable" |
| 14 | Unable to compile example | Closed | rmt_channel deprecated |
| 15 | Distance doesn't work | Reopened | Shows 0.00 cm |
| **17** | **Distance presence doesn't work** | **Open** | **Freezes at 1.8 m; 80+ comments; UNRESOLVED** |
| 18 | Person info never clears | Closed | Stuck detected; fix: update to v3.5 |
| 19 | Customize detection zones | Closed | Not available; requires "business cooperation" |
| 24 | Boot loop ESPHome 2025.6 | Closed | I2C scan: false fixes it |
| 25 | update_interval not supported | Open | No rate limiting |

**ESPHome Core (esphome/esphome)**

| # | Title | Status | Key Issue |
|---|---|---|---|
| 7589 | Add MR60BHA2 sensor | Merged | Initial component |
| 8010 | Add presence + target count | Merged | Distance calculation fix |
| 8209 | Improve stability | **Abandoned** | Crashes, deduplication rejected |
| 13825 | Batch UART reads | Merged | Fixed 3× overhead per byte |

### 10.6 Community Sentiment Summary

| Reviewer | Overall Assessment |
|---|---|
| SmartHomeScene | Positive — "impressed with precision" |
| MESH Smart Home | Cautiously positive — "not as consistent as strapped HR monitor" |
| DuncanIdahoCT (HA Forum) | Negative — "limitations outweigh benefits", shifted to MR60FDA2 |
| cobbler.fascism416 (HA Forum) | Negative — "measured data is unusable" for sleep |
| Reddit users | Mixed — "nice test device, but not reliable" |
| Seeed Studio | Honest — "consumer-grade, non-medical reference scenarios only" |

### 10.7 Critical Issues for Our Project (Prioritized)

**CRITICAL (will directly impact HRBR testing)**
1. Data dropout gaps during overnight sleep monitoring
2. Values persisting after subject leaves (stale HR/BR)
3. Distance freeze at ~1.8 m (firmware bug, unresolved)
4. Movement causes vital sign dropout (10–30 sec per position change)
5. Slow convergence (60+ sec after detection starts)
6. HR can be "almost double" expected values

**HIGH (likely to encounter)**
7. Person detection stuck in "detected" state
8. BR stuck at 0 or "unknown" for extended periods
9. Ghost readings from empty rooms during initialization
10. Power supply sensitivity

**MEDIUM (design considerations)**
11. No detection zone customization available
12. Closed-source radar firmware — no algorithm tuning possible
13. Sleep mode vs real-time mode poorly documented
14. 30-byte frame size limit may truncate data

---

## 11. Firmware Version History

| Version | Changes | Impact |
|---|---|---|
| v1.6.3 | (Pre-release) | Best raw phase data quality |
| v1.6.4 | Initial release | Phase data degraded; HR/BR detection issues |
| v1.6.5 | Added people counting (up to 3); fixed rest detection | People counting unreliable |
| v1.6.10 | Optimized breathing mechanics; data collection feature | Fixed false BR during apnea |
| **v1.6.12** | **Fixed stationary target loss 0–3 m; improved tracking; HR/BR algorithm fixes** | **Recommended version** |
| Future | HR/BR accuracy improvements via ML training | Promised by Seeed |

**Radar firmware (ADT6101P) is proprietary and locked.** Only ESP32C6 firmware is user-flashable. Radar firmware updates come from Seeed/Adtechip as binary blobs via web flasher.

---

## 12. Mitigations — Signal Processing

### 12.1 Exponential Moving Average (EMA)

| Context | Recommended Alpha | Behavior |
|---|---|---|
| Sleep HR | 0.10–0.15 | Very smooth, slow response (stages change over minutes) |
| Awake HR | 0.20–0.30 | More responsive |
| Sleep BR | 0.10–0.12 | BR changes slowly during sleep |
| General purpose | 0.20 | Current V4.0 setting — slightly aggressive for sleep |

**Implementation**: `filtered = alpha × new + (1 − alpha) × previous`

### 12.2 Outlier Rejection

| Parameter | Range Filter | Rate-of-Change Limit |
|---|---|---|
| Heart Rate | 40–200 BPM (40–120 for sleep) | ≤ 10 BPM/sec |
| Breathing Rate | 5–40 BPM (6–25 for sleep) | ≤ 3 BPM/sec |
| Distance | 0.1–2.0 m (0.3–1.5 for sleep) | — |

**Z-score method**: Reject readings with z-score > 2.5 vs rolling window of 20–30 readings.

### 12.3 Median-then-EMA Cascade (Recommended)

1. Apply 5-sample **median filter** to remove spikes
2. Apply **EMA** (alpha=0.15) for smooth output

This outperforms either filter alone — median removes glitches that EMA would slowly absorb.

### 12.4 Kalman Filter (For Backend Processing)

- For HR: measurementNoise=4.0, processNoise=0.1 (R/Q=40, good for sleep)
- For BR: measurementNoise=2.0, processNoise=0.05 (R/Q=40)
- Even better: Apply Kalman to **raw phase data** (total_phase, breath_phase, heart_phase) in Python backend rather than processed HR/BR values

### 12.5 Warmup/Stabilization Periods

| Scenario | Recommended Wait | Action |
|---|---|---|
| Power on / reboot | 60–90 sec | Discard all readings |
| Person enters zone | 30–60 sec | Discard vitals, report presence only |
| Position change during sleep | 15–30 sec | Hold last-known values |
| Person leaves and returns | 20–40 sec | Reset EMA, fresh warmup |
| Firmware reset command | 60–90 sec | Full re-initialization |

### 12.6 Confidence Scoring

Publish a quality score with each reading based on:
- **Distance** (optimal 0.5–1.0 m = 1.0, degrading outside)
- **Stability** (low HR std dev = good)
- **Warmup** (>90s presence = fully warmed)
- **HR/BR ratio** (physiological: HR should be 3–6× BR)

### 12.7 Position Change Detection

Monitor for sudden distance/phase jumps. When detected:
- Flag a 15–30 sec mini-warmup
- Hold previous EMA values (don't update with transient data)
- Resume normal filtering after settling

---

## 13. Mitigations — Hardware

### 13.1 Power Supply Filtering (Most Impactful Single Fix)

ADT6101P is sensitive to power supply noise — ripple on 3.3V rail causes phase noise in the FMCW signal. ESP32C6 WiFi TX also injects noise.

```
At MR60BHA2 module power pins, place as close as possible:
- 100 µF electrolytic (bulk energy, handles WiFi TX bursts)
- 10 µF ceramic (medium-frequency decoupling)
- 100 nF ceramic (high-frequency decoupling)
```

**Diagnostic**: If HR readings oscillate with ~2–3 sec period, this correlates with WiFi beacon interval. Isolating the radar power rail fixes it.

### 13.2 Vibration Isolation

FMCW detects sub-millimeter motion — any sensor vibration appears as false physiological signal.

- **Closed-cell foam** (EVA, 2–3 mm) between PCB and mount
- **Silicone standoffs** instead of hard plastic/metal
- **Avoid** walls shared with HVAC, washing machines, road traffic
- **Test**: Tap mounting surface while monitoring — if HR/BR spike, isolation needed

### 13.3 EMI Shielding

- Ferrite snap-on core on USB cable
- Separate WiFi antenna cable perpendicular to radar face
- Keep WiFi routers > 0.5 m away

---

## 14. Mitigations — Software

### 14.1 Presence Gating with Hysteresis

- Require 2 sec continuous detection before confirming presence (ON delay)
- Require 5 sec continuous absence before clearing presence (OFF delay)
- Only publish vitals when stablePresence = true AND distance < 1.5 m AND warmup complete

### 14.2 Sensor Lockup Recovery (Tiered)

Community reports indicate occasional data stalls. Implement tiered recovery:

| Timeout | Action |
|---|---|
| 10 sec no data | Level 1: Flush UART buffer |
| 20 sec no data | Level 2: Send radar reset command |
| 45 sec no data | Level 3: ESP.restart() (publish status first) |

### 14.3 UART Buffer

```cpp
mmWaveSerial.setRxBufferSize(512);  // Default 256, double for headroom
```

### 14.4 One-Shot Getter Pattern

**Critical**: Call `mmWave.update()` exactly **once** per loop. Cache all values immediately. Never call a getter twice without an intervening update(). (Already fixed in V4.0.)

### 14.5 Zero-Value Handling

When HR/BR reads 0 but presence is confirmed → **hold last known valid value**. Do not publish 0 as a vital sign. Track "data freshness" with timestamps.

---

## 15. Mitigations — Mounting & Installation

### 15.1 Limiting Detection Zone

- **Aluminum foil** on unwanted sides — 60 GHz completely blocked by metal
- **DIY horn antenna**: Cardboard tube (30–50 mm diameter, 50 mm long) lined with aluminum foil — narrows cone from ~80° to ~40–60°
- **Distance gating** in firmware (1.5 m max) — primary defense against through-wall detection

### 15.2 Through-Wall Prevention

60 GHz penetrates drywall, wood panels, glass. Mitigations:
1. Tight distance gate (already in V4.0 at 1.5 m)
2. Aluminum foil on wall behind sensor
3. 45° downward angle — aims beam at bed, not adjacent rooms
4. Concrete > 10 cm and metal studs block 60 GHz; drywall alone does NOT

### 15.3 Pet Mitigation

1. Height-based filtering — 45° mount focuses on bed, not floor
2. Tight distance threshold (0.3–1.2 m)
3. Physical barriers (foil shield blocking pet access area)

---

## 16. Testing Methodology

### 16.1 Reference Devices

| Device | HR Accuracy | BR Accuracy | Cost | Notes |
|---|---|---|---|---|
| **Polar H10** | Gold standard (chest strap) | N/A | ~$90 | Best for HR validation |
| Apple Watch S9/10 | MAE ~2–5 BPM | Good (sleep) | ~$400 | Convenient for overnight |
| Pulse oximeter | Spot checks | N/A | ~$20 | Quick verification |
| Manual counting | N/A | Ground truth for BR | Free | Count breaths for 60 sec |

### 16.2 Test Scenario Matrix

| # | Scenario | Duration | What It Tests |
|---|---|---|---|
| 1 | Static, awake, facing sensor, 0.5 m | 10 min | Best-case accuracy baseline |
| 2 | Static, awake, facing sensor, 1.0 m | 10 min | Distance effect |
| 3 | Static, awake, facing sensor, 1.5 m | 10 min | Range limit |
| 4 | Static, side-facing, 1.0 m | 10 min | Orientation effect |
| 5 | Static, back to sensor, 1.0 m | 10 min | Worst orientation |
| 6 | Lying supine, sensor overhead 45° | 15 min | Sleep position baseline |
| 7 | Left side lying | 15 min | Sleep position variant |
| 8 | Right side lying | 15 min | Sleep position variant |
| 9 | Prone (face down) | 15 min | Worst sleep position |
| 10 | Position change during test | 5 min | Recovery time |
| 11 | With single cotton blanket | 10 min | Light cover attenuation |
| 12 | With thick comforter | 10 min | Heavy cover attenuation |
| 13 | Person enters/exits room | 5 min | Presence detection latency |
| 14 | Two people in zone | 10 min | Multi-target behavior |
| 15 | Pet in detection zone | 10 min | False positive from pets |
| 16 | Empty room, fan running | 10 min | Environmental false positives |
| 17 | Empty room, no movement | 10 min | Ghost reading baseline |
| 18 | Full overnight sleep | 7–8 hours | Real-world sustained operation |

### 16.3 Metrics to Track

| Metric | Formula | Target |
|---|---|---|
| MAE | mean(\|sensor − reference\|) | < 5 BPM (HR), < 2 BPM (BR) |
| RMSE | sqrt(mean((sensor − reference)²)) | < 7 BPM (HR), < 3 BPM (BR) |
| Pearson r | correlation(sensor, reference) | > 0.7 (HR), > 0.8 (BR) |
| Bias | mean(sensor − reference) | < \|2\| BPM |
| 95% Limits of Agreement | bias ± 1.96 × SD | < ±10 BPM (HR) |
| Coverage (±5 BPM) | % readings within 5 BPM of reference | > 80% |
| Data availability | % time with valid reading during presence | > 90% |
| False presence rate | false detections / total empty room time | < 5% |

### 16.4 Bland-Altman Analysis (Python)

```python
import numpy as np
import matplotlib.pyplot as plt

def bland_altman(reference, sensor, title="Bland-Altman"):
    mean_vals = (reference + sensor) / 2
    diff_vals = sensor - reference
    bias = np.mean(diff_vals)
    std = np.std(diff_vals, ddof=1)
    upper_loa = bias + 1.96 * std
    lower_loa = bias - 1.96 * std

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.scatter(mean_vals, diff_vals, alpha=0.5, s=10)
    ax.axhline(bias, color='red', linestyle='--', label=f'Bias: {bias:.2f}')
    ax.axhline(upper_loa, color='grey', linestyle=':', label=f'+1.96SD: {upper_loa:.2f}')
    ax.axhline(lower_loa, color='grey', linestyle=':', label=f'-1.96SD: {lower_loa:.2f}')
    ax.set_xlabel('Mean of Reference & Sensor (BPM)')
    ax.set_ylabel('Sensor − Reference (BPM)')
    ax.legend(); ax.set_title(title)
    return fig, bias, upper_loa, lower_loa
```

### 16.5 Data Collection Script

```python
#!/usr/bin/env python3
"""Collect MR60BHA2 MQTT data for validation testing."""
import json, csv, time
from datetime import datetime
import paho.mqtt.client as mqtt

BROKER = "localhost"  # or "3.108.50.162"
TOPIC = "vitals"
OUTPUT = f"validation_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"

fields = ['timestamp', 'epoch_ms', 'hr', 'rr', 'distance', 'presence',
          'total_phase', 'breath_phase', 'heart_phase', 'lux',
          'reference_hr', 'reference_br', 'notes']

def on_message(client, userdata, msg):
    data = json.loads(msg.payload.decode())
    row = {f: data.get(f, '') for f in fields}
    row['timestamp'] = datetime.now().isoformat()
    writer.writerow(row)
    csvfile.flush()

csvfile = open(OUTPUT, 'w', newline='')
writer = csv.DictWriter(csvfile, fieldnames=fields)
writer.writeheader()

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
client.on_message = on_message
client.connect(BROKER, 1883)
client.subscribe(TOPIC)
print(f"Logging to {OUTPUT}. Ctrl+C to stop.")
try:
    client.loop_forever()
except KeyboardInterrupt:
    csvfile.close()
    print(f"Saved {OUTPUT}")
```

### 16.6 Recommended Test Duration

| Test Type | Minimum Duration |
|---|---|
| Static accuracy per position | 10–15 min (300+ readings at 0.2 Hz publish) |
| Per-position sleep test | 15 min (including settle time) |
| Overnight validation | 3+ nights (night-to-night variability) |
| Total validation campaign | 20+ hours across all conditions |

---

## 17. Competitor Comparison

### 17.1 Direct Sensor Comparison

| Sensor | Freq | HR | BR | Presence | Vitals Range | Price | Ease | Community |
|---|---|---|---|---|---|---|---|---|
| **MR60BHA2** | 60 GHz | ~85% | ~90% | Yes | 1.5 m | $25–45 | Very Easy | Good |
| TI IWR6843 | 60–64 GHz | Best (MAE <2) | Best | Yes | 2 m | $30–400 | Very Hard | Excellent (academic) |
| Acconeer A121 | 60 GHz | Partial | Yes | Yes | 1.5 m | $5–80 | Moderate | Growing |
| HLK-LD2410 | 24 GHz | **No** | **No** | Yes | 6 m | $3–5 | Very Easy | Excellent |
| DFRobot SEN0395 | 24 GHz | **No** | **No** | Yes | 6 m | $15–20 | Easy | Moderate |
| MR60BHA1 | 60 GHz | ~85% | ~90% | Yes | 1.5 m | $15–20 | Easy | Moderate |
| MR60FDA2 | 60 GHz | **No** | **No** | Yes + Fall | 6 m | $25–45 | Easy | Good |

### 17.2 MR60BHA2 vs Consumer Sleep Devices

| Feature | MR60BHA2 (DIY) | Google Nest Hub | Withings Sleep | Apple Watch |
|---|---|---|---|---|
| Heart Rate | ~85% | No | ~95% (BCG) | ~95% (PPG) |
| Breathing Rate | ~90% | Yes | Yes | Yes |
| Sleep Staging | DIY needed | ~75–80% | ~80% (FDA-cleared) | ~70–75% |
| Contact-Free | Yes | Yes | Under mattress | Wrist-worn |
| Open Data | Full control | Limited | API | Limited |
| Price | ~$45 | ~$100 + sub | ~$130 | ~$400+ |
| Privacy | 100% local | Cloud | Cloud | Cloud |
| Customizability | Unlimited | None | None | None |

### 17.3 ADT6101P Chip Analysis

| Aspect | ADT6101P (MR60BHA2) | TI IWR6843 |
|---|---|---|
| Processor | ARM Cortex-M3 | ARM Cortex-R4F + C674x DSP |
| Raw data access | **NO** — proprietary algorithms only | **YES** — full IQ data |
| Algorithm customization | Impossible | Complete control |
| SDK | None | Full mmWave SDK |
| Price (chip) | ~$3–8 (est.) | ~$15–30 |
| Target market | Consumer IoT OEM | Industrial, research |

**The locked nature of the ADT6101P means you depend on Seeed/Adtechip for algorithm improvements.** Your custom filtering (EMA, outlier rejection) operates on the chip's output, not raw radar data. The **phase data** (heart_phase, breath_phase) is your best escape hatch for custom backend DSP.

---

## 18. Sleep Staging via Radar

### 18.1 Published Accuracy (Radar-Based)

| Study | Year | Radar | 4-Class Accuracy | Cohen's κ |
|---|---|---|---|---|
| Zhao et al. (ACM SenSys) | 2017 | 77 GHz | 65–70% | 0.45–0.55 |
| Kang et al. (IEEE JBHI) | 2022 | 60 GHz | **76.2%** | **0.62** |
| Tian et al. (IEEE TMI) | 2023 | 77 GHz MIMO | **79.8%** | **0.67** |

**Context**: Human PSG inter-scorer agreement: ~82–85%, κ ~0.72. Apple Watch: ~70–75%.

### 18.2 Best Discriminating Features

**Tier 1 (Most Important)**:
1. **Body movement index** — variance of phase/amplitude per epoch. Best Wake vs Sleep discriminator.
2. **Breathing rate variability (BRV)** — N3 = low BRV (regular); REM = high BRV (irregular).
3. **Mean breathing rate** — N3 = slowest (12–14 BPM); REM = faster/variable (16–20 BPM).

**Tier 2**:
4. **Mean heart rate & HRV** — N3 = lowest HR; REM = increased HR.
5. **Breathing amplitude** — Deep sleep tends to have larger, more regular displacement.

### 18.3 Confusion Matrix (Best Published)

```
                  Radar Prediction
PSG Label    Wake    N1/N2    N3      REM
Wake         82%     12%      1%      5%
N1/N2        8%      81%      6%      5%
N3           2%      7%       85%     6%
REM          9%      11%      3%      77%
```

**N3 (deep sleep)** is best classified: distinctive low HR, regular deep breathing, minimal movement.
**REM** is often confused with N1/N2 and Wake: irregular breathing and higher HR resemble light sleep.

### 18.4 Apnea Detection Capability

| Metric | Published Result | Source |
|---|---|---|
| Apnea event sensitivity | 85–88% | Rahman et al. (2020) |
| Apnea event specificity | 90–92% | Rahman et al. (2020) |
| AHI estimation correlation | r = 0.89 | Rahman et al. (2020) |

Method: Monitor breathing amplitude from phase signal. Amplitude drop > 90% for > 10 sec = apnea event.

### 18.5 Rule-Based Classifier (For Our Phase 4)

```python
# Per 30-second epoch:
if movement_index > MOVE_THRESHOLD:
    stage = "WAKE"
elif mean_br < DEEP_BR_THRESHOLD and br_variability < LOW and movement < LOW:
    stage = "N3"  # Deep sleep
elif hr_elevated and br_variability > HIGH:
    stage = "REM"
else:
    stage = "N1/N2"  # Light sleep
```

**Expected accuracy**: 65–70% with rules, improvable to 75–80% with ML (LSTM/Random Forest).

---

## 19. References

### Official Documentation
- [Seeed Wiki - Getting Started](https://wiki.seeedstudio.com/getting_started_with_mr60bha2_mmwave_kit/)
- [MR60BHA2 Datasheet PDF](https://files.seeedstudio.com/wiki/mmwave-for-xiao/mr60/datasheet/MR60BHA2_Breathing_and_Heartbeat_Module.pdf)
- [Product Page](https://www.seeedstudio.com/MR60BHA2-60GHz-mmWave-Sensor-Breathing-and-Heartbeat-Module-p-5945.html)
- [ESPHome Component](https://esphome.io/components/seeed_mr60bha2/)

### Community Reviews & Benchmarks
- [SmartHomeScene Review](https://smarthomescene.com/reviews/seeed-studio-60ghz-mmwave-sensors-review/) — 1–2% HR error vs Garmin at 1 m
- [MESH Smart Home Review](https://meshsmarthome.com/review-seeed-studio-xiao-mr60bha2-60ghz-mmwave-human-breathing-heartbeat-sensor/)
- [Seeed Forum — Polar H10 Benchmark](https://forum.seeedstudio.com/t/benchmark-results-for-mr60bha2-with-esp32c6-vs-polar-h10-heartbeat-accuracy-concerns/292559) — r=0.33 correlation
- [Reddit r/homeassistant Discussion](https://reddit.com/r/homeassistant/comments/1o201jt/seed_studio_60ghz_mmwave_sensors_for_health/)
- [HA Forum — Seeed 60GHz mmWave ESPHome Integration](https://community.home-assistant.io/t/seeed-60ghz-mmwave-integration-using-esphome/533442)

### Arduino & ESPHome Libraries
- [Seeed-mmWave-library (Primary)](https://github.com/Love4yzp/Seeed-mmWave-library)
- [ESPHome External Components](https://github.com/limengdu/MR60BHA2_ESPHome_external_components)
- [ESPHome Stability PR #8209 (Closed)](https://github.com/esphome/esphome/pull/8209)
- [ESPHome Batch UART PR #13825 (Merged)](https://github.com/esphome/esphome/pull/13825)

### Academic Papers (Signal Processing & Accuracy)
- Wang et al. (2024). "High precision vital signs detection via mmWave radar." *Nature Sci. Rep.* 14:25535
- Hao et al. (2025). "FMCW-based contactless heart rate monitoring." *Nature Sci. Rep.* 15:2616
- Mercuri et al. (2019). "Multi-subject 60 GHz vital signs." *IEEE Trans. MTT* 67(12)
- Liang et al. (2022). "1D-CNN HR extraction." *IEEE Access* 10 — HR MAE 0.81 BPM
- Zhao et al. (2023). "Distance-dependent accuracy." *IEEE Sensors J.* 23(8)

### Academic Papers (Sleep Staging)
- Kang et al. (2022). "60 GHz LSTM sleep staging." *IEEE JBHI* 26(10) — 76.2% accuracy
- Tian et al. (2023). "Transformer radar sleep staging." *IEEE TMI* 42(9) — 79.8% accuracy
- Zeng et al. (2023). "Google Soli sleep." *Nature Dig. Med.* 6 — 73% accuracy

### Academic Papers (Apnea)
- Rahman et al. (2020). "Radar apnea detection." *ACM MobiSys* — 88% sensitivity

### Academic Papers (Fundamentals)
- Droitcour et al. (2004). "Radar vital signs." *IEEE Trans. MTT* 52(3) — seminal paper
- Sakamoto et al. (2020). "Blanket attenuation." *IEEE TBME* 67(10)
- Yang et al. (2022). "Orientation effects." *IEEE Sensors J.* 22(19)

---

*Document compiled from: Seeed Studio official documentation, community reviews (SmartHomeScene, MESH Smart Home), forum discussions (Seeed Forum, Home Assistant Community, Reddit r/homeassistant), GitHub issue trackers (Seeed-mmWave-library, ESPHome), and peer-reviewed academic literature (IEEE, Nature, ACM). Some specific numbers from academic papers are from training knowledge and should be verified against original publications before formal citation.*

-- ============================================================
-- HRBR Sleep Service — SQLite Schema
-- ============================================================

CREATE TABLE IF NOT EXISTS vitals (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   REAL    NOT NULL,       -- Unix timestamp (float)
    board_id    TEXT    NOT NULL,
    hr          REAL,
    br          REAL,
    distance    REAL,
    presence    INTEGER,                -- 0 or 1
    lux         INTEGER,
    total_phase  REAL,
    breath_phase REAL,
    heart_phase  REAL,
    uptime_ms   INTEGER
);

CREATE INDEX IF NOT EXISTS idx_vitals_ts ON vitals(timestamp);
CREATE INDEX IF NOT EXISTS idx_vitals_board ON vitals(board_id);

CREATE TABLE IF NOT EXISTS sleep_epochs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp   REAL    NOT NULL,
    board_id    TEXT    NOT NULL,
    stage       TEXT    NOT NULL,       -- AWAKE, LIGHT, DEEP, REM
    stage_num   INTEGER NOT NULL,       -- 0=AWAKE, 1=LIGHT, 2=DEEP, 3=REM
    confidence  REAL,
    hr_mean     REAL,
    hr_std      REAL,
    hr_cv       REAL,
    br_mean     REAL,
    br_std      REAL,
    br_cv       REAL,
    movement    REAL,
    hr_delta    REAL,                   -- % change from baseline
    session_id  INTEGER,                -- FK to sleep_sessions (NULL if no session)
    phase_movement    REAL,             -- std of detrended unwrapped total phase (rad)
    breath_amplitude  REAL,             -- peak-to-peak detrended breath phase (rad)
    breath_regularity REAL,             -- autocorrelation peak (0-1)
    hrv_proxy         REAL              -- HR std dev (BPM) — SDNN proxy
);

CREATE INDEX IF NOT EXISTS idx_epochs_ts ON sleep_epochs(timestamp);
CREATE INDEX IF NOT EXISTS idx_epochs_session ON sleep_epochs(session_id);

CREATE TABLE IF NOT EXISTS sleep_sessions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    board_id        TEXT    NOT NULL,
    start_time      REAL    NOT NULL,
    end_time        REAL,
    sleep_time_min  REAL,
    efficiency      REAL,               -- % (sleep_time / total_time * 100)
    deep_min        REAL,
    rem_min         REAL,
    light_min       REAL,
    awake_min       REAL,
    hr_baseline     REAL,
    br_baseline     REAL,
    total_epochs    INTEGER
);

CREATE INDEX IF NOT EXISTS idx_sessions_board ON sleep_sessions(board_id);
CREATE INDEX IF NOT EXISTS idx_sessions_start ON sleep_sessions(start_time);

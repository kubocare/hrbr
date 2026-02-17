# ============================================================
# HRBR Sleep Service — Sleep Session Manager
# ============================================================

import logging
import time

from config import (
    DEVICE_BOARD_ID,
    SLEEP_ONSET_EPOCHS, WAKE_DETECT_EPOCHS,
    NO_PRESENCE_TIMEOUT_SEC, CLASSIFY_INTERVAL_SEC
)
from sleep_classifier import STAGE_AWAKE

log = logging.getLogger(__name__)


class SessionManager:
    """Detects sleep onset/wake transitions and manages session lifecycle."""

    def __init__(self, storage, on_session_end=None):
        self.storage = storage
        self.on_session_end = on_session_end  # callback(summary_dict)

        # Session state
        self.active_session_id = None
        self.session_start_time = None

        # Stage tracking for onset/wake detection
        self.recent_stages = []  # List of recent stage strings
        self.in_sleep = False

        # Epoch counts per stage (for current session)
        self.epoch_counts = {STAGE_AWAKE: 0, "LIGHT": 0, "DEEP": 0, "REM": 0}

        # Presence tracking
        self.last_presence_time = None

    def reset(self):
        self.active_session_id = None
        self.session_start_time = None
        self.recent_stages.clear()
        self.in_sleep = False
        self.epoch_counts = {STAGE_AWAKE: 0, "LIGHT": 0, "DEEP": 0, "REM": 0}
        self.last_presence_time = None

    def update_presence(self, has_presence):
        if has_presence:
            self.last_presence_time = time.time()

    def on_epoch(self, stage, stage_num, confidence, features, hr_baseline=None, br_baseline=None):
        """Called after each classification epoch (every 30s).

        Returns summary dict if a session just ended, else None.
        """
        self.recent_stages.append(stage)

        # Keep only enough history for detection
        max_history = max(SLEEP_ONSET_EPOCHS, WAKE_DETECT_EPOCHS) + 2
        if len(self.recent_stages) > max_history:
            self.recent_stages = self.recent_stages[-max_history:]

        # Count epochs in active session
        if self.active_session_id is not None:
            if stage in self.epoch_counts:
                self.epoch_counts[stage] += 1

        # Store epoch in DB
        self.storage.insert_epoch(
            board_id=DEVICE_BOARD_ID,
            stage=stage,
            stage_num=stage_num,
            confidence=confidence,
            hr_mean=features.get('hr_mean'),
            hr_std=features.get('hr_std'),
            hr_cv=features.get('hr_cv'),
            br_mean=features.get('br_mean'),
            br_std=features.get('br_std'),
            br_cv=features.get('br_cv'),
            movement=features.get('movement'),
            hr_delta=features.get('hr_delta'),
            session_id=self.active_session_id,
            phase_movement=features.get('phase_movement'),
            breath_amplitude=features.get('breath_amplitude'),
            breath_regularity=features.get('breath_regularity'),
            hrv_proxy=features.get('hr_std')
        )

        # ---- Sleep onset detection ----
        if not self.in_sleep:
            recent = self.recent_stages[-SLEEP_ONSET_EPOCHS:]
            if len(recent) >= SLEEP_ONSET_EPOCHS and all(s != STAGE_AWAKE for s in recent):
                self._start_session(hr_baseline, br_baseline)
            return None

        # ---- Wake detection (only when in sleep) ----
        recent = self.recent_stages[-WAKE_DETECT_EPOCHS:]
        if len(recent) >= WAKE_DETECT_EPOCHS and all(s == STAGE_AWAKE for s in recent):
            return self._end_session()

        return None

    def check_presence_timeout(self):
        """Check if presence has timed out. Call periodically.

        Returns summary dict if session ended due to timeout, else None.
        """
        if not self.in_sleep or self.last_presence_time is None:
            return None

        elapsed = time.time() - self.last_presence_time
        if elapsed > NO_PRESENCE_TIMEOUT_SEC:
            log.info("No presence for %.0fs — ending session", elapsed)
            return self._end_session()
        return None

    def _start_session(self, hr_baseline=None, br_baseline=None):
        """Start a new sleep session."""
        now = time.time()
        # Session actually started SLEEP_ONSET_EPOCHS * CLASSIFY_INTERVAL_SEC ago
        self.session_start_time = now - (SLEEP_ONSET_EPOCHS * CLASSIFY_INTERVAL_SEC)

        self.active_session_id = self.storage.create_session(
            board_id=DEVICE_BOARD_ID,
            start_time=self.session_start_time,
            hr_baseline=hr_baseline,
            br_baseline=br_baseline
        )
        self.in_sleep = True
        self.epoch_counts = {STAGE_AWAKE: 0, "LIGHT": 0, "DEEP": 0, "REM": 0}

        # Count the onset epochs retroactively
        for stage in self.recent_stages[-SLEEP_ONSET_EPOCHS:]:
            if stage in self.epoch_counts:
                self.epoch_counts[stage] += 1

        log.info("Sleep session started (id=%d, start=%.0f)", self.active_session_id, self.session_start_time)

    def _end_session(self):
        """End the current sleep session and generate summary."""
        if self.active_session_id is None:
            return None

        now = time.time()
        epoch_sec = CLASSIFY_INTERVAL_SEC

        total_epochs = sum(self.epoch_counts.values())
        deep_min = (self.epoch_counts["DEEP"] * epoch_sec) / 60.0
        rem_min = (self.epoch_counts["REM"] * epoch_sec) / 60.0
        light_min = (self.epoch_counts["LIGHT"] * epoch_sec) / 60.0
        awake_min = (self.epoch_counts[STAGE_AWAKE] * epoch_sec) / 60.0
        sleep_time_min = deep_min + rem_min + light_min
        total_time_min = (total_epochs * epoch_sec) / 60.0
        efficiency = (sleep_time_min / total_time_min * 100) if total_time_min > 0 else 0.0

        # Update DB
        self.storage.end_session(
            session_id=self.active_session_id,
            end_time=now,
            sleep_time_min=round(sleep_time_min, 1),
            efficiency=round(efficiency, 1),
            deep_min=round(deep_min, 1),
            rem_min=round(rem_min, 1),
            light_min=round(light_min, 1),
            awake_min=round(awake_min, 1),
            total_epochs=total_epochs
        )

        # Tag epochs with session ID
        self.storage.update_epochs_session(
            self.active_session_id,
            self.session_start_time,
            now,
            DEVICE_BOARD_ID
        )

        summary = {
            "session_id": self.active_session_id,
            "board": DEVICE_BOARD_ID,
            "start_time": self.session_start_time,
            "end_time": now,
            "sleep_time_min": round(sleep_time_min, 1),
            "efficiency": round(efficiency, 1),
            "deep_min": round(deep_min, 1),
            "rem_min": round(rem_min, 1),
            "light_min": round(light_min, 1),
            "awake_min": round(awake_min, 1),
            "total_epochs": total_epochs,
        }

        log.info("Sleep session ended (id=%d): %.1f min sleep, %.1f%% efficiency",
                 self.active_session_id, sleep_time_min, efficiency)

        # Reset state
        session_id = self.active_session_id
        self.active_session_id = None
        self.session_start_time = None
        self.in_sleep = False
        self.recent_stages.clear()
        self.epoch_counts = {STAGE_AWAKE: 0, "LIGHT": 0, "DEEP": 0, "REM": 0}

        # Callback
        if self.on_session_end:
            self.on_session_end(summary)

        return summary

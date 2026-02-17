# ============================================================
# HRBR Sleep Service — SQLite Storage
# ============================================================

import os
import sqlite3
import time

from config import DB_PATH


class Storage:
    """SQLite persistence for vitals, sleep epochs, and sessions."""

    def __init__(self, db_path=DB_PATH):
        self.db_path = db_path
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self):
        schema_path = os.path.join(os.path.dirname(__file__), 'schema.sql')
        with open(schema_path) as f:
            self.conn.executescript(f.read())
        self.conn.commit()
        self._migrate()

    def _migrate(self):
        """Idempotent schema migration for new columns."""
        new_columns = [
            ("sleep_epochs", "phase_movement", "REAL"),
            ("sleep_epochs", "breath_amplitude", "REAL"),
            ("sleep_epochs", "breath_regularity", "REAL"),
            ("sleep_epochs", "hrv_proxy", "REAL"),
        ]
        for table, col, col_type in new_columns:
            try:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {col_type}")
            except sqlite3.OperationalError:
                pass  # Column already exists
        self.conn.commit()

    def close(self):
        if self.conn:
            self.conn.close()
            self.conn = None

    # ---- Vitals ----

    def insert_vitals(self, board_id, hr, br, distance, presence, lux=None,
                      total_phase=None, breath_phase=None, heart_phase=None,
                      uptime_ms=None, timestamp=None):
        ts = timestamp or time.time()
        self.conn.execute(
            """INSERT INTO vitals
               (timestamp, board_id, hr, br, distance, presence, lux,
                total_phase, breath_phase, heart_phase, uptime_ms)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, board_id, hr, br, distance,
             1 if presence else 0, lux,
             total_phase, breath_phase, heart_phase, uptime_ms)
        )
        self.conn.commit()

    def get_vitals(self, board_id=None, start_time=None, end_time=None, limit=1000):
        query = "SELECT * FROM vitals WHERE 1=1"
        params = []
        if board_id:
            query += " AND board_id = ?"
            params.append(board_id)
        if start_time:
            query += " AND timestamp >= ?"
            params.append(start_time)
        if end_time:
            query += " AND timestamp <= ?"
            params.append(end_time)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.conn.execute(query, params).fetchall()]

    # ---- Sleep Epochs ----

    def insert_epoch(self, board_id, stage, stage_num, confidence,
                     hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
                     movement, hr_delta, session_id=None, timestamp=None,
                     phase_movement=None, breath_amplitude=None,
                     breath_regularity=None, hrv_proxy=None):
        ts = timestamp or time.time()
        self.conn.execute(
            """INSERT INTO sleep_epochs
               (timestamp, board_id, stage, stage_num, confidence,
                hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
                movement, hr_delta, session_id,
                phase_movement, breath_amplitude, breath_regularity, hrv_proxy)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (ts, board_id, stage, stage_num, confidence,
             hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
             movement, hr_delta, session_id,
             phase_movement, breath_amplitude, breath_regularity, hrv_proxy)
        )
        self.conn.commit()

    def get_epochs(self, board_id=None, session_id=None, start_time=None,
                   end_time=None, limit=1000):
        query = "SELECT * FROM sleep_epochs WHERE 1=1"
        params = []
        if board_id:
            query += " AND board_id = ?"
            params.append(board_id)
        if session_id:
            query += " AND session_id = ?"
            params.append(session_id)
        if start_time:
            query += " AND timestamp >= ?"
            params.append(start_time)
        if end_time:
            query += " AND timestamp <= ?"
            params.append(end_time)
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.conn.execute(query, params).fetchall()]

    def update_epochs_session(self, session_id, start_time, end_time, board_id):
        """Retroactively tag epochs within a time range with a session ID."""
        self.conn.execute(
            """UPDATE sleep_epochs SET session_id = ?
               WHERE board_id = ? AND timestamp >= ? AND timestamp <= ?""",
            (session_id, board_id, start_time, end_time)
        )
        self.conn.commit()

    # ---- Sleep Sessions ----

    def create_session(self, board_id, start_time, hr_baseline=None, br_baseline=None):
        cursor = self.conn.execute(
            """INSERT INTO sleep_sessions
               (board_id, start_time, hr_baseline, br_baseline)
               VALUES (?, ?, ?, ?)""",
            (board_id, start_time, hr_baseline, br_baseline)
        )
        self.conn.commit()
        return cursor.lastrowid

    def end_session(self, session_id, end_time, sleep_time_min, efficiency,
                    deep_min, rem_min, light_min, awake_min, total_epochs):
        self.conn.execute(
            """UPDATE sleep_sessions
               SET end_time = ?, sleep_time_min = ?, efficiency = ?,
                   deep_min = ?, rem_min = ?, light_min = ?, awake_min = ?,
                   total_epochs = ?
               WHERE id = ?""",
            (end_time, sleep_time_min, efficiency,
             deep_min, rem_min, light_min, awake_min,
             total_epochs, session_id)
        )
        self.conn.commit()

    def get_sessions(self, board_id=None, limit=30):
        query = "SELECT * FROM sleep_sessions WHERE 1=1"
        params = []
        if board_id:
            query += " AND board_id = ?"
            params.append(board_id)
        query += " ORDER BY start_time DESC LIMIT ?"
        params.append(limit)
        return [dict(r) for r in self.conn.execute(query, params).fetchall()]

    def get_session(self, session_id):
        row = self.conn.execute(
            "SELECT * FROM sleep_sessions WHERE id = ?", (session_id,)
        ).fetchone()
        return dict(row) if row else None

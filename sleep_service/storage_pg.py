# ============================================================
# HRBR Sleep Service — PostgreSQL Storage
# ============================================================

import logging
import time

import psycopg2
import psycopg2.extras

log = logging.getLogger(__name__)


class StoragePG:
    """PostgreSQL persistence for vitals, sleep epochs, and sessions."""

    def __init__(self, database_url):
        self.conn = psycopg2.connect(database_url)
        self.conn.autocommit = False
        self._init_schema()
        log.info("PostgreSQL storage initialised")

    def _init_schema(self):
        with self.conn.cursor() as cur:
            cur.execute("""
                CREATE TABLE IF NOT EXISTS vitals (
                    id          SERIAL PRIMARY KEY,
                    timestamp   DOUBLE PRECISION NOT NULL,
                    board_id    TEXT NOT NULL,
                    hr          DOUBLE PRECISION,
                    br          DOUBLE PRECISION,
                    distance    DOUBLE PRECISION,
                    presence    INTEGER,
                    lux         INTEGER,
                    total_phase  DOUBLE PRECISION,
                    breath_phase DOUBLE PRECISION,
                    heart_phase  DOUBLE PRECISION,
                    uptime_ms   INTEGER
                );

                CREATE TABLE IF NOT EXISTS sleep_epochs (
                    id          SERIAL PRIMARY KEY,
                    timestamp   DOUBLE PRECISION NOT NULL,
                    board_id    TEXT NOT NULL,
                    stage       TEXT NOT NULL,
                    stage_num   INTEGER NOT NULL,
                    confidence  DOUBLE PRECISION,
                    hr_mean     DOUBLE PRECISION,
                    hr_std      DOUBLE PRECISION,
                    hr_cv       DOUBLE PRECISION,
                    br_mean     DOUBLE PRECISION,
                    br_std      DOUBLE PRECISION,
                    br_cv       DOUBLE PRECISION,
                    movement    DOUBLE PRECISION,
                    hr_delta    DOUBLE PRECISION,
                    session_id  INTEGER,
                    phase_movement    DOUBLE PRECISION,
                    breath_amplitude  DOUBLE PRECISION,
                    breath_regularity DOUBLE PRECISION,
                    hrv_proxy         DOUBLE PRECISION
                );

                CREATE TABLE IF NOT EXISTS sleep_sessions (
                    id              SERIAL PRIMARY KEY,
                    board_id        TEXT NOT NULL,
                    start_time      DOUBLE PRECISION NOT NULL,
                    end_time        DOUBLE PRECISION,
                    sleep_time_min  DOUBLE PRECISION,
                    efficiency      DOUBLE PRECISION,
                    deep_min        DOUBLE PRECISION,
                    rem_min         DOUBLE PRECISION,
                    light_min       DOUBLE PRECISION,
                    awake_min       DOUBLE PRECISION,
                    hr_baseline     DOUBLE PRECISION,
                    br_baseline     DOUBLE PRECISION,
                    total_epochs    INTEGER
                );
            """)

            # Indexes (CREATE INDEX IF NOT EXISTS is supported in PostgreSQL 9.5+)
            for stmt in [
                "CREATE INDEX IF NOT EXISTS idx_vitals_ts ON vitals(timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_vitals_board ON vitals(board_id)",
                "CREATE INDEX IF NOT EXISTS idx_epochs_ts ON sleep_epochs(timestamp)",
                "CREATE INDEX IF NOT EXISTS idx_epochs_session ON sleep_epochs(session_id)",
                "CREATE INDEX IF NOT EXISTS idx_sessions_board ON sleep_sessions(board_id)",
                "CREATE INDEX IF NOT EXISTS idx_sessions_start ON sleep_sessions(start_time)",
            ]:
                cur.execute(stmt)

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
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO vitals
                   (timestamp, board_id, hr, br, distance, presence, lux,
                    total_phase, breath_phase, heart_phase, uptime_ms)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (ts, board_id, hr, br, distance,
                 1 if presence else 0, lux,
                 total_phase, breath_phase, heart_phase, uptime_ms)
            )
        self.conn.commit()

    def get_vitals(self, board_id=None, start_time=None, end_time=None, limit=1000):
        query = "SELECT * FROM vitals WHERE 1=1"
        params = []
        if board_id:
            query += " AND board_id = %s"
            params.append(board_id)
        if start_time:
            query += " AND timestamp >= %s"
            params.append(start_time)
        if end_time:
            query += " AND timestamp <= %s"
            params.append(end_time)
        query += " ORDER BY timestamp DESC LIMIT %s"
        params.append(limit)
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]

    # ---- Sleep Epochs ----

    def insert_epoch(self, board_id, stage, stage_num, confidence,
                     hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
                     movement, hr_delta, session_id=None, timestamp=None,
                     phase_movement=None, breath_amplitude=None,
                     breath_regularity=None, hrv_proxy=None):
        ts = timestamp or time.time()
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO sleep_epochs
                   (timestamp, board_id, stage, stage_num, confidence,
                    hr_mean, hr_std, hr_cv, br_mean, br_std, br_cv,
                    movement, hr_delta, session_id,
                    phase_movement, breath_amplitude, breath_regularity, hrv_proxy)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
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
            query += " AND board_id = %s"
            params.append(board_id)
        if session_id:
            query += " AND session_id = %s"
            params.append(session_id)
        if start_time:
            query += " AND timestamp >= %s"
            params.append(start_time)
        if end_time:
            query += " AND timestamp <= %s"
            params.append(end_time)
        query += " ORDER BY timestamp DESC LIMIT %s"
        params.append(limit)
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]

    def update_epochs_session(self, session_id, start_time, end_time, board_id):
        """Retroactively tag epochs within a time range with a session ID."""
        with self.conn.cursor() as cur:
            cur.execute(
                """UPDATE sleep_epochs SET session_id = %s
                   WHERE board_id = %s AND timestamp >= %s AND timestamp <= %s""",
                (session_id, board_id, start_time, end_time)
            )
        self.conn.commit()

    # ---- Sleep Sessions ----

    def create_session(self, board_id, start_time, hr_baseline=None, br_baseline=None):
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO sleep_sessions
                   (board_id, start_time, hr_baseline, br_baseline)
                   VALUES (%s, %s, %s, %s) RETURNING id""",
                (board_id, start_time, hr_baseline, br_baseline)
            )
            session_id = cur.fetchone()[0]
        self.conn.commit()
        return session_id

    def end_session(self, session_id, end_time, sleep_time_min, efficiency,
                    deep_min, rem_min, light_min, awake_min, total_epochs):
        with self.conn.cursor() as cur:
            cur.execute(
                """UPDATE sleep_sessions
                   SET end_time = %s, sleep_time_min = %s, efficiency = %s,
                       deep_min = %s, rem_min = %s, light_min = %s, awake_min = %s,
                       total_epochs = %s
                   WHERE id = %s""",
                (end_time, sleep_time_min, efficiency,
                 deep_min, rem_min, light_min, awake_min,
                 total_epochs, session_id)
            )
        self.conn.commit()

    def get_sessions(self, board_id=None, limit=30):
        query = "SELECT * FROM sleep_sessions WHERE 1=1"
        params = []
        if board_id:
            query += " AND board_id = %s"
            params.append(board_id)
        query += " ORDER BY start_time DESC LIMIT %s"
        params.append(limit)
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(query, params)
            return [dict(r) for r in cur.fetchall()]

    def get_session(self, session_id):
        with self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM sleep_sessions WHERE id = %s", (session_id,))
            row = cur.fetchone()
            return dict(row) if row else None

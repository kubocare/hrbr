# ============================================================
# HRBR Sleep Service — FastAPI REST API for Historical Data
# ============================================================

import time

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from config import DEVICE_BOARD_ID
from storage_factory import create_storage

app = FastAPI(title="HRBR Sleep API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

# Lazy DB connection (created on first request)
_storage = None

def get_storage():
    global _storage
    if _storage is None:
        _storage = create_storage()
    return _storage


@app.get("/api/sessions")
def list_sessions(
    board_id: str = Query(default=DEVICE_BOARD_ID),
    limit: int = Query(default=30, le=100)
):
    """List recent sleep sessions."""
    return get_storage().get_sessions(board_id=board_id, limit=limit)


@app.get("/api/sessions/{session_id}")
def get_session(session_id: int):
    """Get a single sleep session with its epochs."""
    db = get_storage()
    session = db.get_session(session_id)
    if not session:
        return {"error": "Session not found"}

    epochs = db.get_epochs(session_id=session_id, limit=5000)
    epochs.reverse()  # Chronological order
    session["epochs"] = epochs
    return session


@app.get("/api/epochs")
def list_epochs(
    board_id: str = Query(default=DEVICE_BOARD_ID),
    start: float = Query(default=None, description="Unix timestamp start"),
    end: float = Query(default=None, description="Unix timestamp end"),
    limit: int = Query(default=500, le=5000)
):
    """List sleep epochs within a time range."""
    result = get_storage().get_epochs(
        board_id=board_id, start_time=start, end_time=end, limit=limit
    )
    result.reverse()
    return result


@app.get("/api/vitals")
def list_vitals(
    board_id: str = Query(default=DEVICE_BOARD_ID),
    start: float = Query(default=None, description="Unix timestamp start"),
    end: float = Query(default=None, description="Unix timestamp end"),
    limit: int = Query(default=1000, le=10000)
):
    """List raw vitals within a time range."""
    result = get_storage().get_vitals(
        board_id=board_id, start_time=start, end_time=end, limit=limit
    )
    result.reverse()
    return result


@app.get("/api/health")
def health():
    """Health check endpoint."""
    return {"status": "ok", "timestamp": time.time(), "device": DEVICE_BOARD_ID}

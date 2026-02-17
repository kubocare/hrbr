# ============================================================
# HRBR Sleep Service — Storage Factory
# ============================================================

from config import DATABASE_URL, DB_PATH


def create_storage():
    """Return StoragePG (PostgreSQL) or Storage (SQLite) based on config."""
    if DATABASE_URL:
        from storage_pg import StoragePG
        return StoragePG(DATABASE_URL)
    else:
        from storage import Storage
        return Storage(DB_PATH)

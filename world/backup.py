"""Consistent copies of the live SQLite database."""
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone


def snapshot(db_path: str, backup_dir: str) -> str:
    """
    Copy the database with SQLite's online backup API and return the new file's path.
    Safe while the server is writing. The copy holds API keys, so only the owner can read it.
    """
    os.makedirs(backup_dir, mode=0o700, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    path = os.path.join(backup_dir, f"db-{stamp}.sqlite3")
    partial = f"{path}.partial"
    os.close(os.open(partial, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    try:
        with closing(sqlite3.connect(db_path)) as source, closing(sqlite3.connect(partial)) as target:
            source.backup(target)
        os.replace(partial, path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)
    return path

"""Consistent snapshots of the platform database, independent of the SQLAlchemy pool."""
import asyncio
from contextlib import closing
from datetime import datetime, timezone
import logging
import os
from pathlib import Path
import sqlite3
import tempfile

LOG = logging.getLogger(__name__)


def snapshot(database, *, now=None, retain=7):
    source = Path(database).resolve()
    directory = source.parent / "snapshots"
    directory.mkdir(mode=0o700, exist_ok=True)
    name = (now or datetime.now(timezone.utc)).strftime("daily-%Y-%m-%d.db")
    target = directory / name
    if target.exists():
        return target
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        staged = Path(tmp) / "snapshot.db"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(staged)) as dest:
            src.backup(dest, pages=256)
            if dest.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise RuntimeError("SQLite snapshot failed integrity check")
        staged.chmod(0o600)
        os.replace(staged, target)
    for old in sorted(directory.glob("daily-????-??-??.db"))[:-retain]:
        old.unlink()
    return target


async def backup_loop(stop, database):
    while not stop.is_set():
        try:
            await asyncio.to_thread(snapshot, database)
        except Exception:
            LOG.exception("Automatic SQLite backup failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=3600)
        except asyncio.TimeoutError:
            pass

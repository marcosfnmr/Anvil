from contextlib import closing
from datetime import datetime
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from services.database_backup import snapshot


class BackupTests(unittest.TestCase):
    def test_daily_retention_and_wal(self):
        with tempfile.TemporaryDirectory() as root:
            db = Path(root) / "anvil.db"
            with closing(sqlite3.connect(db)) as conn:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute("CREATE TABLE sample AS SELECT 42 AS n")
                conn.commit()
                for day in range(1, 10):
                    saved = snapshot(db, now=datetime(2026, 1, day))
                self.assertEqual(len(list(saved.parent.glob("*.db"))), 7)
                self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
                with closing(sqlite3.connect(saved)) as restored:
                    self.assertEqual(restored.execute("SELECT n FROM sample").fetchone(), (42,))

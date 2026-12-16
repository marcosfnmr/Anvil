from __future__ import annotations

import tempfile
import sys
import unittest
import json
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scada_history import DurableHistory
from scada_server import annotate_field_quality, field_quality_snapshot


class DurableHistoryTests(unittest.TestCase):
    def test_field_quality_is_attached_to_a_sample_and_survives_durable_buffer(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "links.json"
            path.write_text(json.dumps({"DB1.DBD0": {
                "last_success": 100.0, "stale_timeout_ms": 2000,
                "process_quality": "fault",
            }}))
            target = {"field_quality_path": str(path), "field_quality_addresses": ["DB1.DBD0"]}
            point = {"node_id": "plc", "address": "DB1.DBD0", "value": 50.0, "quality": "good"}
            links = field_quality_snapshot(target)
            sampled = annotate_field_quality(point, target, links, 100.25)
            self.assertEqual(sampled["value"], 50.0)
            self.assertEqual(sampled["communication_quality"], "good")
            self.assertEqual(sampled["process_quality"], "fault")
            self.assertEqual(sampled["quality"], "fault")

            history = DurableHistory(str(Path(directory) / "history.sqlite3"), 10)
            history.append({"timestamp": "sample-time", "values": [sampled]})
            persisted = history.pending(10)["samples"][0]["values"][0]
            self.assertEqual(persisted["quality"], "fault")
            self.assertEqual(persisted["value"], 50.0)
            history.close()

    def test_field_quality_is_unknown_when_link_file_is_not_ready_and_stale_when_timed_out(self) -> None:
        target = {"field_quality_path": "/not/created/quality.json",
                  "field_quality_addresses": ["DB1.DBD0"]}
        point = {"address": "DB1.DBD0", "value": 3.0, "quality": "good"}
        self.assertEqual(annotate_field_quality(point, target, {}, 100)["quality"], "waiting")
        result = annotate_field_quality(point, target, {"DB1.DBD0": {
            "last_success": 100.0, "stale_timeout_ms": 2000, "process_quality": "good",
        }}, 103.0)
        self.assertEqual(result["quality"], "stale")
        self.assertEqual(result["communication_quality"], "stale")

    def test_unacknowledged_samples_survive_reopen_and_ack_is_idempotent(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / "history.sqlite3")
            store = DurableHistory(path, 10)
            store.append({"timestamp": "t1", "values": [{"value": 1}]})
            batch = store.pending(10)
            self.assertEqual(batch["samples"][0]["timestamp"], "t1")
            store.close()

            restored = DurableHistory(path, 10)
            self.assertEqual(restored.pending(10)["samples"], batch["samples"])
            restored.acknowledge(batch["cursor"])
            self.assertEqual(restored.pending(10)["samples"], [])
            restored.acknowledge(batch["cursor"])
            restored.close()

    def test_acknowledged_rows_are_removed_and_queue_overflow_is_counted(self) -> None:
        store = DurableHistory(None, 2)
        first = store.append({"timestamp": "t1", "values": []})
        batch = store.pending(1)
        store.acknowledge(batch["cursor"])
        store.append({"timestamp": "t2", "values": []})
        store.append({"timestamp": "t3", "values": []})
        overflow = store.append({"timestamp": "t4", "values": []})
        pending = store.pending(10)
        self.assertEqual(overflow["pending_count"], 2)
        self.assertEqual(overflow["dropped_samples"], 1)
        self.assertEqual([item["timestamp"] for item in pending["samples"]], ["t3", "t4"])
        self.assertEqual(first["pending_count"], 1)
        with self.assertRaisesRegex(ValueError, "outside"):
            store.acknowledge(pending["cursor"] + 1)
        store.close()

    def test_oversized_sample_is_counted_and_not_written(self) -> None:
        store = DurableHistory(None, 10, max_bytes=32)
        stats = store.append({"timestamp": "t1", "values": [{"text": "x" * 100}]})
        self.assertEqual(stats, {"pending_count": 0, "dropped_samples": 1})
        store.close()


if __name__ == "__main__":
    unittest.main()

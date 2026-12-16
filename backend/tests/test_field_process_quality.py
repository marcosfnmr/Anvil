from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from services.field_process_quality import read_field_process_quality  # noqa: E402


class FieldProcessQualityTests(unittest.TestCase):
    def test_reads_link_diagnostic_for_input_bindings_without_reading_protocol_values(self):
        container = Mock()
        container.labels = {"anvil.node_id": "plc"}
        container.exec_run.return_value = SimpleNamespace(
            exit_code=0,
            output=json.dumps({"DB1.DBD0": "fault", "DB1.DBX2.0": "stale"}).encode(),
        )
        manager = SimpleNamespace(client=SimpleNamespace(containers=SimpleNamespace(
            list=Mock(return_value=[container]),
        )))
        device = {"node_id": "plc", "config": {"field_bridge": {"bindings": [
            {"address": "DB1.DBD0", "direction": "input"},
            {"address": "DB1.DBX2.0", "direction": "input"},
            {"address": "DB1.DBX3.0", "direction": "output"},
        ]}}}

        result = read_field_process_quality(manager, "scenario", device)

        self.assertEqual(result, {"DB1.DBD0": "fault", "DB1.DBX2.0": "stale"})
        command = container.exec_run.call_args.args[0]
        self.assertIn("quality_for(address)", command[2])
        self.assertNotIn("snap7", command[2])
        self.assertEqual(json.loads(command[3]), ["DB1.DBD0", "DB1.DBX2.0"])

    def test_no_field_inputs_require_no_container_access(self):
        self.assertEqual(read_field_process_quality(None, "scenario", {
            "node_id": "plc", "config": {"field_bridge": {"bindings": []}},
        }), {})


if __name__ == "__main__":
    unittest.main()

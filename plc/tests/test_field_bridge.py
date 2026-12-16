from __future__ import annotations

import sys
import unittest
import json
import tempfile
from io import StringIO
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from field_bridge import FieldBridge, quality_for


class StopAfterWaits:
    def __init__(self, clock, count):
        self.clock = clock
        self.count = count
        self.waits = []
        self.stopped = False

    def is_set(self):
        return self.stopped

    def wait(self, timeout):
        self.waits.append(timeout)
        self.clock[0] += timeout
        self.stopped = len(self.waits) >= self.count


class Response:
    def __init__(self, body=b'{"inputs": {}}'):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def read(self):
        return self.body


class FieldBridgeCycleTests(unittest.TestCase):
    def test_bridge_uses_configured_scan_interval(self):
        self.assertEqual(FieldBridge({"scan_cycle_ms": 250}, None).interval, .25)

    def test_legacy_bridge_defaults_to_100_ms(self):
        self.assertEqual(FieldBridge({}, None).interval, .1)

    def test_bridge_polls_on_fixed_deadlines_without_accumulating_request_time(self):
        clock = [0.0]
        stop = StopAfterWaits(clock, 2)
        bridge = FieldBridge({"node_id": "plc", "url": "http://field/exchange",
                              "bindings": [], "scan_cycle_ms": 100},
                             stop, monotonic=lambda: clock[0])
        bridge.publish_quality = lambda: None

        def request(_request, timeout):
            self.assertEqual(timeout, .5)
            clock[0] += .06
            return Response()

        with patch("field_bridge.urllib.request.urlopen", side_effect=request) as urlopen:
            bridge.run()

        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(clock[0], .2)
        for wait in stop.waits:
            self.assertAlmostEqual(wait, .04)

    def test_bridge_correlates_input_generation_to_the_published_plc_scan(self):
        stop = StopAfterWaits([0.0], 1)
        bridge = FieldBridge({"node_id": "plc", "url": "http://field/exchange",
                              "bindings": [], "scan_cycle_ms": 100}, stop)
        requests = []
        bridge.exchange({"command": True}, scan_sequence=12)
        bridge.publish_quality = lambda: None

        def respond(request, timeout):
            payload = json.loads(request.data)
            requests.append((payload, timeout))
            return Response(json.dumps({
                "inputs": {"sensor": 37.5}, "generation": 25,
                "output_scan_sequence": 12, "bridge_request_sequence": 1,
                "bridge_session_id": payload["bridge_session_id"],
                "acknowledged_output_scan_sequence": 12, "acknowledged_generation": 24,
            }).encode())

        with patch("field_bridge.urllib.request.urlopen", side_effect=respond):
            bridge.run()

        self.assertEqual(requests, [({
            "node_id": "plc", "outputs": {"command": True},
            "output_scan_sequence": 12, "bridge_request_sequence": 1,
            "bridge_session_id": bridge.bridge_session_id,
        }, .5)])
        self.assertEqual(bridge.exchange({}, scan_sequence=13), {"sensor": 37.5})
        self.assertEqual(bridge.last_consumed_generation, 25)
        self.assertEqual(bridge.acknowledged_output_scan_sequence, 12)
        self.assertEqual(bridge.acknowledged_generation, 24)

    def test_bridge_keeps_quality_for_the_latest_field_input_frame(self):
        stop = StopAfterWaits([0.0], 1)
        bridge = FieldBridge({"node_id": "plc", "url": "http://field/exchange",
                              "bindings": [{"connection_id": "sensor-link", "address": "DB1.DBD0",
                                            "field_id": "level", "field_port": "value"}]}, stop)
        bridge.publish_quality = lambda: None
        with patch("field_bridge.urllib.request.urlopen", return_value=Response(json.dumps({
                "inputs": {"sensor-link": 11.0}, "input_quality": {"sensor-link": "fault"},
                "bridge_request_sequence": 1,
        }).encode())):
            bridge.run()
        self.assertEqual(bridge.input_quality, {"sensor-link": "fault"})

    def test_bridge_rejects_a_response_for_another_scan_without_replacing_inputs(self):
        stop = StopAfterWaits([0.0], 1)
        bridge = FieldBridge({"node_id": "plc", "url": "http://field/exchange",
                              "bindings": [], "scan_cycle_ms": 100}, stop)
        bridge.inputs = {"sensor": 4}
        bridge.exchange({"command": True}, scan_sequence=12)
        bridge.publish_quality = lambda: None
        response = Response(json.dumps({
            "inputs": {"sensor": 99}, "generation": 25,
            "output_scan_sequence": 11, "bridge_request_sequence": 1,
        }).encode())
        with patch("field_bridge.urllib.request.urlopen", return_value=response):
            bridge.run()
        self.assertEqual(bridge.inputs, {"sensor": 4})
        self.assertIsNone(bridge.input_generation)
        self.assertIsNone(bridge.last_success)

    def test_quality_snapshot_exposes_received_and_consumed_generations(self):
        metadata = {
            "last_success": 100.0, "source_node_id": "field", "source_address": "level",
            "input_generation": 25, "consumed_generation": 25,
            "output_scan_sequence": 13, "acknowledged_output_scan_sequence": 12,
            "acknowledged_generation": 24,
            "bridge_request_sequence": 19, "bridge_session_id": "a" * 32,
            "stale_timeout_ms": 300, "process_quality": "fault",
        }
        with patch("builtins.open", return_value=StringIO(json.dumps({"DB1.DBD0": metadata}))), \
                patch("field_bridge.time.time", return_value=100.25):
            result = quality_for("DB1.DBD0")
        self.assertEqual(result["quality"], "good")
        self.assertEqual(result["age_ms"], 250)
        self.assertEqual(result["input_generation"], 25)
        self.assertEqual(result["consumed_generation"], 25)
        self.assertEqual(result["output_scan_sequence"], 13)
        self.assertEqual(result["acknowledged_output_scan_sequence"], 12)
        self.assertEqual(result["acknowledged_generation"], 24)
        self.assertEqual(result["stale_timeout_ms"], 300)
        self.assertEqual(result["process_quality"], "fault")

    def test_publish_quality_maps_input_quality_to_protocol_address(self):
        with tempfile.TemporaryDirectory() as directory:
            local_path = str(Path(directory) / "local.json")
            shared_path = str(Path(directory) / "shared" / "links.json")
            bridge = FieldBridge({"node_id": "plc", "local_quality_path": local_path,
                                  "quality_path": shared_path, "bindings": [{
                "connection_id": "sensor-link", "direction": "input", "address": "DB1.DBD0",
                "field_id": "level", "field_port": "value",
            }]}, None)
            bridge.input_quality = {"sensor-link": "fault"}
            bridge.publish_quality()
            local = json.loads(Path(local_path).read_text())
            shared = json.loads(Path(shared_path).read_text())
        self.assertEqual(local, shared)
        self.assertEqual(shared["DB1.DBD0"]["process_quality"], "fault")

    def test_publish_quality_marks_uninitialized_field_quality_unknown(self):
        bridge = FieldBridge({"node_id": "plc", "bindings": [{
            "connection_id": "sensor-link", "direction": "input", "address": "DB1.DBD0",
            "field_id": "level", "field_port": "value",
        }]}, None)
        opened = unittest.mock.mock_open()
        with patch("builtins.open", opened), patch("field_bridge.os.replace"):
            bridge.publish_quality()
        encoded = "".join(call.args[0] for call in opened().write.call_args_list)
        self.assertEqual(json.loads(encoded)["DB1.DBD0"]["process_quality"], "unknown")

    def test_quality_uses_scenario_stale_timeout(self):
        metadata = {"last_success": 100.0, "stale_timeout_ms": 300}
        with patch("builtins.open", return_value=StringIO(json.dumps({"DB1.DBD0": metadata}))), \
                patch("field_bridge.time.time", return_value=100.301):
            self.assertEqual(quality_for("DB1.DBD0")["quality"], "stale")


if __name__ == "__main__":
    unittest.main()

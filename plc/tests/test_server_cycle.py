from __future__ import annotations

import sys
import struct
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from server import run_simulation
from control_logic import ControlLogic
from field_server import FieldEngine


class StopAfterCycle:
    def __init__(self):
        self.stopped = False
        self.waits = []

    def is_set(self):
        return self.stopped

    def wait(self, timeout):
        self.waits.append(timeout)
        self.stopped = True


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


class ServerCycleTests(unittest.TestCase):
    def test_darcy_pipe_pressure_sensor_drives_closed_loop_plc_control(self):
        now = [0.0]
        config = {
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": False,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100},
                {"object_id": "pipe", "type": "pipe", "max_flow_lpm": 100,
                 "loss_model": "darcy_weisbach", "diameter_mm": 30,
                 "length_m": 50, "roughness_mm": 0.045,
                 "minor_loss_coefficient": 20},
                {"object_id": "tank", "type": "tank", "capacity_liters": 100000,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "pressure", "type": "analog_sensor", "unit": "kPa",
                 "min_value": 0, "max_value": 100,
                 "simulation": {"mode": "process"}},
            ],
            "connections": [
                {"connection_id": "pump-command",
                 "source": {"kind": "device", "node_id": "plc", "address": "DB1.DBX8.0"},
                 "target": {"kind": "field", "object_id": "pump", "port": "command"}},
                {"connection_id": "pressure-feedback",
                 "source": {"kind": "field", "object_id": "pressure", "port": "value"},
                 "target": {"kind": "device", "node_id": "plc", "address": "DB1.DBD0"}},
            ],
            "process_connections": [
                {"connection_id": "pump-pipe",
                 "source": {"object_id": "pump", "port": "flow"},
                 "target": {"object_id": "pipe", "port": "process_in"}},
                {"connection_id": "pipe-tank",
                 "source": {"object_id": "pipe", "port": "process_out"},
                 "target": {"object_id": "tank", "port": "inlet"}},
                {"connection_id": "pipe-pressure",
                 "source": {"object_id": "pipe", "port": "pressure"},
                 "target": {"object_id": "pressure", "port": "measurement"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: now[0])
        bridge_config = {"node_id": "plc", "bindings": [
            {"connection_id": "pressure-feedback", "direction": "input", "data_type": "REAL",
             "db": 1, "byte_offset": 0, "bit_offset": 0, "address": "DB1.DBD0"},
            {"connection_id": "pump-command", "direction": "output", "data_type": "BOOL",
             "db": 1, "byte_offset": 8, "bit_offset": 0, "address": "DB1.DBX8.0"},
        ]}

        class LoopBridge:
            config = bridge_config

            def __init__(self):
                self.commands = []
                self.pressure_inputs = []

            def exchange(self, outputs, scan_sequence=None):
                self.commands.append(outputs["pump-command"])
                engine.exchange({"node_id": "plc", "outputs": outputs})
                engine.step()
                values = {link["connection_id"]: engine.signal_value(link)
                          for link in engine.connections
                          if link["source"]["kind"] == "field"
                          and link["target"].get("node_id") == "plc"}
                self.pressure_inputs.append(values["pressure-feedback"])
                return values

        class StopAfterCycles:
            stopped = False

            def __init__(self, cycles): self.cycles = cycles
            def is_set(self): return self.stopped
            def wait(self, timeout):
                now[0] += timeout
                self.cycles -= 1
                self.stopped = self.cycles <= 0

        db = bytearray(16)
        bridge = LoopBridge()
        logic = ControlLogic([{
            "name": "Low pressure pump control", "input_db": 1,
            "input_byte_offset": 0, "output_db": 1,
            "output_byte_offset": 8, "output_bit_offset": 0,
            "mode": "below", "setpoint": 0.1, "hysteresis": 0.1,
        }], {1: db}, clock=lambda: now[0])
        run_simulation([], {1: db}, StopAfterCycles(11), field=bridge,
                       scan_cycle_seconds=0.1, logic=logic, monotonic=lambda: now[0])

        final = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertIn(True, bridge.commands)
        self.assertIn(False, bridge.commands[bridge.commands.index(True):])
        self.assertGreater(max(bridge.pressure_inputs), 0.2)
        self.assertAlmostEqual(final["pressure"]["value"], final["pipe"]["pressure_kpa"], places=5)
        self.assertAlmostEqual(final["pump"]["flow"], 0.0, places=5,
                               msg=f"commands={bridge.commands}, inputs={bridge.pressure_inputs}, pump={final['pump']}")
        self.assertGreater(final["tank"]["volume_liters"], 0.0)

    def test_closed_loop_plc_logic_controls_field_heater_from_temperature_feedback(self):
        now = [0.0]
        config = {
            "objects": [
                {"object_id": "heater", "type": "heater", "max_power_kw": 25,
                 "response_seconds": 0},
                {"object_id": "tank", "type": "tank", "capacity_liters": 10,
                 "initial_level_liters": 10, "initial_temperature_c": 20,
                 "feed_temperature_c": 20, "ambient_temperature_c": 20,
                 "heat_loss_rate_per_min": 0.05, "outlet_flow_lpm": 0},
                {"object_id": "temperature", "type": "analog_sensor", "unit": "°C",
                 "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
            ],
            "connections": [
                {"connection_id": "heater-command",
                 "source": {"kind": "device", "node_id": "plc", "address": "DB1.DBX8.0"},
                 "target": {"kind": "field", "object_id": "heater", "port": "command"}},
                {"connection_id": "temperature-feedback",
                 "source": {"kind": "field", "object_id": "temperature", "port": "value"},
                 "target": {"kind": "device", "node_id": "plc", "address": "DB1.DBD0"}},
            ],
            "process_connections": [
                {"connection_id": "heater-tank",
                 "source": {"object_id": "heater", "port": "heat"},
                 "target": {"object_id": "tank", "port": "heat_input"}},
                {"connection_id": "tank-temperature",
                 "source": {"object_id": "tank", "port": "temperature"},
                 "target": {"object_id": "temperature", "port": "measurement"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: now[0])
        bridge_config = {"node_id": "plc", "bindings": [
            {"connection_id": "temperature-feedback", "direction": "input", "data_type": "REAL",
             "db": 1, "byte_offset": 0, "bit_offset": 0, "address": "DB1.DBD0"},
            {"connection_id": "heater-command", "direction": "output", "data_type": "BOOL",
             "db": 1, "byte_offset": 8, "bit_offset": 0, "address": "DB1.DBX8.0"},
        ]}

        class LoopBridge:
            config = bridge_config

            def __init__(self):
                self.commands = []

            def exchange(self, outputs, scan_sequence=None):
                self.commands.append(outputs["heater-command"])
                engine.exchange({"node_id": "plc", "outputs": outputs})
                engine.step()
                return {link["connection_id"]: engine.signal_value(link)
                        for link in engine.connections
                        if link["source"]["kind"] == "field"
                        and link["target"].get("node_id") == "plc"}

        class StopAfterCycles:
            stopped = False

            def __init__(self, cycles): self.cycles = cycles
            def is_set(self): return self.stopped
            def wait(self, timeout):
                now[0] += timeout
                self.cycles -= 1
                self.stopped = self.cycles <= 0

        db = bytearray(16)
        bridge = LoopBridge()
        logic = ControlLogic([{
            "name": "Tank temperature control", "input_db": 1, "input_byte_offset": 0,
            "output_db": 1, "output_byte_offset": 8, "output_bit_offset": 0,
            "mode": "below", "setpoint": 20.3, "hysteresis": 0.2,
        }], {1: db}, clock=lambda: now[0])
        run_simulation([], {1: db}, StopAfterCycles(30), field=bridge,
                       scan_cycle_seconds=0.1, logic=logic, monotonic=lambda: now[0])

        final = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertIn(True, bridge.commands)
        self.assertIn(False, bridge.commands[bridge.commands.index(True):])
        self.assertFalse(final["heater"]["state"])
        self.assertEqual(final["heater"]["heat_kw"], 0)
        self.assertGreaterEqual(final["tank"]["temperature_c"], 20.5)
        self.assertLess(final["tank"]["temperature_c"], 20.57)
        self.assertAlmostEqual(final["temperature"]["value"], final["tank"]["temperature_c"], places=6)

    def test_scan_cycle_controls_component_dt_and_loop_interval(self):
        observed = []
        component = SimpleNamespace(
            config=SimpleNamespace(db=1),
            simulate=lambda _buffer, dt: observed.append(dt),
        )
        stop = StopAfterCycle()

        run_simulation([component], {1: bytearray(4)}, stop, scan_cycle_seconds=.25)

        self.assertEqual(observed, [.25])
        self.assertEqual(len(stop.waits), 1)
        self.assertAlmostEqual(stop.waits[0], .25, places=3)

    def test_scan_cycles_use_fixed_monotonic_deadlines(self):
        clock = [0.0]
        scan_times = []

        def simulate(_buffer, _dt):
            scan_times.append(clock[0])
            clock[0] += .06

        component = SimpleNamespace(config=SimpleNamespace(db=1), simulate=simulate)
        stop = StopAfterWaits(clock, 3)
        run_simulation([component], {1: bytearray(4)}, stop,
                       scan_cycle_seconds=.1, monotonic=lambda: clock[0])

        self.assertEqual(scan_times, [0.0, .1, .2])
        for wait in stop.waits:
            self.assertAlmostEqual(wait, .04)

    def test_scan_jitter_uses_elapsed_time_for_component_physics(self):
        def execute():
            clock = [0.0]
            observed = []

            def simulate(_buffer, dt):
                observed.append(dt)
                clock[0] += .02

            component = SimpleNamespace(config=SimpleNamespace(db=1), simulate=simulate)
            stop = StopAfterWaits(clock, 2)
            run_simulation([component], {1: bytearray(4)}, stop,
                           scan_cycle_seconds=.1, monotonic=lambda: clock[0],
                           scan_jitter_ms=20, scan_jitter_seed=17,
                           scan_jitter_distribution="uniform")
            return observed, stop.waits

        observed, waits = execute()
        self.assertEqual((observed, waits), execute())
        self.assertEqual(len(observed), 2)
        self.assertEqual(observed[0], .1)
        self.assertTrue(.1 <= observed[1] <= .12)
        self.assertTrue(all(.08 <= wait <= .1 for wait in waits))

    def test_component_simulates_against_configured_non_db_buffer(self):
        observed=[]
        component=SimpleNamespace(config=SimpleNamespace(db=1,area="M",byte_offset=0,bit_offset=0),
                                  simulate=lambda buffer, _dt: observed.append(buffer))
        marker=bytearray(4); stop=StopAfterCycle()
        run_simulation([component],{1:bytearray(4)},stop,io_buffers={"M":marker})
        self.assertEqual(observed,[marker])

    def test_control_logic_runs_once_after_component_inputs_each_scan(self):
        observed = []
        component = SimpleNamespace(config=SimpleNamespace(db=1), simulate=lambda _buffer, _dt: observed.append("input"))
        logic = SimpleNamespace(apply=lambda: observed.append("logic"))
        stop = StopAfterCycle()

        run_simulation([component], {1: bytearray(4)}, stop, scan_cycle_seconds=.1, logic=logic)

        self.assertEqual(observed, ["input", "logic"])

    def test_field_bridge_publishes_real_output_channel_value(self):
        observed = []
        observed_scans = []
        buffer = bytearray(4)
        struct.pack_into(">f", buffer, 0, 37.5)

        def exchange(outputs, scan_sequence=None):
            observed.append(outputs)
            observed_scans.append(scan_sequence)
            return {}

        field = SimpleNamespace(
            config={"bindings": [{"direction": "output", "data_type": "REAL", "db": 1,
                                  "byte_offset": 0, "connection_id": "setpoint"}]},
            exchange=exchange,
        )
        stop = StopAfterCycle()

        run_simulation([], {1: buffer}, stop, field=field, scan_cycle_seconds=.1)

        self.assertEqual(observed, [{"setpoint": 37.5}])
        self.assertEqual(observed_scans, [1])

    def test_field_bridge_updates_and_reads_non_db_memory_area(self):
        observed = []
        observed_scans = []
        marker = bytearray(4)

        def exchange(outputs, scan_sequence=None):
            observed.append(outputs)
            observed_scans.append(scan_sequence)
            return {"limit": True}

        field = SimpleNamespace(
            config={"bindings": [{"direction": "input", "data_type": "BOOL", "area": "M", "db": 1,
                                  "byte_offset": 0, "bit_offset": 2, "connection_id": "limit"},
                                 {"direction": "output", "data_type": "BOOL", "area": "M", "db": 1,
                                  "byte_offset": 0, "bit_offset": 2, "connection_id": "echo"}]},
            exchange=exchange,
        )
        stop = StopAfterCycle()
        run_simulation([], {1: bytearray(4)}, stop, field=field, scan_cycle_seconds=.1, io_buffers={"M": marker})
        self.assertEqual(observed, [{"echo": False}])
        self.assertEqual(observed_scans, [1])
        self.assertTrue(marker[0] & (1 << 2))


if __name__ == "__main__":
    unittest.main()

import sys
import unittest
import json
import math
import threading
import time
from urllib.error import HTTPError
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from field_server import (FIELD_RUNTIME_CONTRACT_VERSION, FieldEngine, create_handler,
                          field_runtime_capabilities, run_process_cycle)


def reference_darcy_drop(length_m, diameter_mm, roughness_mm, flow_lpm):
    """Independent Darcy-Weisbach/Haaland reference for water at 20 C."""
    if flow_lpm <= 0:
        return 0.0
    diameter = diameter_mm / 1000.0
    area = math.pi * diameter**2 / 4.0
    velocity = flow_lpm / 60000.0 / area
    reynolds = 998.2 * velocity * diameter / 1.002e-3
    laminar = 64.0 / reynolds
    inverse_sqrt = -1.8 * math.log10(
        ((roughness_mm / diameter_mm) / 3.7) ** 1.11 + 6.9 / reynolds
    )
    turbulent = 1.0 / inverse_sqrt**2
    if reynolds <= 2300:
        friction = laminar
    elif reynolds >= 4000:
        friction = turbulent
    else:
        blend = (reynolds - 2300) / 1700
        friction = laminar * (1 - blend) + turbulent * blend
    return friction * length_m / diameter * 998.2 * velocity**2 / 2 / 1000


def solve_reference_flow(head_kpa, max_flow_lpm, pressure_drop):
    low, high = 0.0, max_flow_lpm
    for _ in range(64):
        flow = (low + high) / 2
        if pressure_drop(flow) <= head_kpa:
            low = flow
        else:
            high = flow
    return (low + high) / 2


class FieldEngineTests(unittest.TestCase):
    def test_legacy_runtime_configuration_without_version_defaults_to_current_contract(self):
        engine = FieldEngine({"objects": []})
        self.assertEqual(engine.snapshot()["objects"], [])
        self.assertEqual(engine.cycle_ms, 100)

    def test_runtime_contract_is_explicit_and_rejects_unknown_versions(self):
        self.assertEqual(field_runtime_capabilities(), {
            "contract": "anvil-field-runtime",
            "contract_version": FIELD_RUNTIME_CONTRACT_VERSION,
            "endpoints": ["/snapshot", "/exchange", "/control"],
        })
        for version in (1, FIELD_RUNTIME_CONTRACT_VERSION + 1):
            with self.subTest(version=version), self.assertRaisesRegex(ValueError, "unsupported field runtime contract version"):
                FieldEngine({"contract_version": version, "objects": []})

    def test_field_cycle_period_is_validated(self):
        for cycle_ms in (True, 9, 5001, 100.0):
            with self.subTest(cycle_ms=cycle_ms), self.assertRaisesRegex(ValueError, "cycle_ms"):
                FieldEngine({"objects": [], "cycle_ms": cycle_ms})

    def test_bridge_timeout_is_validated_and_controls_snapshot_quality(self):
        for timeout_ms in (True, 99, 60001, 500.0):
            with self.subTest(timeout_ms=timeout_ms), self.assertRaisesRegex(ValueError, "bridge_timeout_ms"):
                FieldEngine({"objects": [], "bridge_timeout_ms": timeout_ms})
        engine = FieldEngine(self.config | {"bridge_timeout_ms": 500}, clock=lambda: self.now)
        engine.exchange({"node_id": "plc", "outputs": {}})
        self.now = .501
        self.assertEqual(engine.snapshot()["connections"][0]["quality"], "stale")

    def test_synchronization_timeout_is_validated(self):
        for timeout_ms in (True, 0, 5001, 50.0):
            with self.subTest(timeout_ms=timeout_ms), self.assertRaisesRegex(ValueError, "synchronization_timeout_ms"):
                FieldEngine({"objects": [], "synchronization_timeout_ms": timeout_ms})

    def test_bounded_barrier_holds_partial_generation_and_then_applies_all_plcs(self):
        config = {
            "synchronization_timeout_ms": 20,
            "objects": [
                {"object_id": "valve-a", "type": "valve", "response_seconds": 0},
                {"object_id": "valve-b", "type": "valve", "response_seconds": 0},
            ],
            "connections": [
                {"connection_id": "command-a", "source": {"kind": "device", "node_id": "plc-a", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-a", "port": "command"}},
                {"connection_id": "command-b", "source": {"kind": "device", "node_id": "plc-b", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-b", "port": "command"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        initial_generation = engine.generation
        engine.exchange({"node_id": "plc-a", "outputs": {"command-a": True},
                         "output_scan_sequence": 1, "bridge_request_sequence": 1,
                         "bridge_session_id": "a" * 32})
        engine.step(synchronize=True)
        self.assertEqual(engine.generation, initial_generation + 1)
        self.assertFalse(engine.states["valve-a"]["command"])
        self.assertFalse(engine.states["valve-b"]["command"])
        self.assertFalse(engine.snapshot()["plc_synchronization"]["synchronized"])
        self.assertEqual(engine.snapshot()["plc_synchronization"]["received_nodes"], 1)

        engine.exchange({"node_id": "plc-b", "outputs": {"command-b": True},
                         "output_scan_sequence": 1, "bridge_request_sequence": 1,
                         "bridge_session_id": "b" * 32})
        engine.step(synchronize=True)
        self.assertTrue(engine.states["valve-a"]["command"])
        self.assertTrue(engine.states["valve-b"]["command"])
        ack_a = engine.acknowledged_frames["plc-a"]["generation"]
        ack_b = engine.acknowledged_frames["plc-b"]["generation"]
        self.assertEqual(ack_a, ack_b)
        self.assertTrue(engine.snapshot()["plc_synchronization"]["synchronized"])

    def test_http_exchange_can_complete_a_barrier_without_waiting_for_process_lock(self):
        config = {
            "synchronization_timeout_ms": 500,
            "objects": [{"object_id": "valve", "type": "valve", "response_seconds": 0}],
            "connections": [{"connection_id": "command", "source": {"kind": "device", "node_id": "plc", "address": "Q0.0"},
                             "target": {"kind": "field", "object_id": "valve", "port": "command"}}],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(engine))
        http_worker = threading.Thread(target=server.serve_forever, daemon=True)
        http_worker.start()
        started = threading.Event()

        def synchronize_tick():
            started.set()
            engine.step(synchronize=True)

        worker = threading.Thread(target=synchronize_tick)
        worker.start()
        try:
            self.assertTrue(started.wait(.2))
            time.sleep(.01)
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/exchange",
                data=json.dumps({"node_id": "plc", "outputs": {"command": True},
                                 "output_scan_sequence": 1, "bridge_request_sequence": 1,
                                 "bridge_session_id": "c" * 32}).encode(),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with urllib.request.urlopen(request, timeout=.3) as response:
                frame = json.load(response)
            worker.join(.5)
            self.assertFalse(worker.is_alive(), "HTTP /exchange must wake the bounded process barrier")
            self.assertIsNone(frame["acknowledged_output_scan_sequence"])
            self.assertTrue(engine.states["valve"]["command"])
            self.assertEqual(engine.acknowledged_frames["plc"]["output_scan_sequence"], 1)
        finally:
            worker.join(.6)
            server.shutdown()
            server.server_close()
            http_worker.join(timeout=1)

    def test_barrier_drops_buffered_scans_that_exceed_the_link_timeout(self):
        config = {
            "bridge_timeout_ms": 100,
            "synchronization_timeout_ms": 10,
            "objects": [
                {"object_id": "valve-a", "type": "valve", "response_seconds": 0},
                {"object_id": "valve-b", "type": "valve", "response_seconds": 0},
            ],
            "connections": [
                {"connection_id": "command-a", "source": {"kind": "device", "node_id": "plc-a", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-a", "port": "command"}},
                {"connection_id": "command-b", "source": {"kind": "device", "node_id": "plc-b", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-b", "port": "command"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        engine.exchange({"node_id": "plc-a", "outputs": {"command-a": True},
                         "output_scan_sequence": 1, "bridge_request_sequence": 1,
                         "bridge_session_id": "a" * 32})
        self.now = .101
        engine.exchange({"node_id": "plc-b", "outputs": {"command-b": True},
                         "output_scan_sequence": 1, "bridge_request_sequence": 1,
                         "bridge_session_id": "b" * 32})
        engine.step(synchronize=True)
        self.assertFalse(engine.states["valve-a"]["command"])
        self.assertFalse(engine.states["valve-b"]["command"])
        self.assertNotIn("plc-a", engine.pending_frames)
        self.assertEqual(engine.snapshot()["plc_synchronization"]["received_nodes"], 1)
        engine.exchange({"node_id": "plc-a", "outputs": {"command-a": True},
                         "output_scan_sequence": 2, "bridge_request_sequence": 2,
                         "bridge_session_id": "a" * 32})
        engine.step(synchronize=True)
        self.assertTrue(engine.states["valve-a"]["command"])
        self.assertTrue(engine.states["valve-b"]["command"])

    def test_capabilities_endpoint_reports_runtime_contract_over_http(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), create_handler(self.engine))
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{server.server_port}/capabilities", timeout=2
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertEqual(json.load(response), field_runtime_capabilities())
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/exchange",
                data=json.dumps({"node_id": "plc", "outputs": {},
                                 "output_scan_sequence": 4,
                                 "bridge_request_sequence": 2}).encode(),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with urllib.request.urlopen(request, timeout=2) as response:
                frame = json.load(response)
            self.assertEqual(frame["output_scan_sequence"], 4)
            self.assertEqual(frame["bridge_request_sequence"], 2)
            self.assertEqual(frame["generation"], self.engine.generation)
            self.assertEqual(frame["generation"], 1, "HTTP exchange must not advance physical state")
            stale = urllib.request.Request(
                f"http://127.0.0.1:{server.server_port}/exchange",
                data=json.dumps({"node_id": "plc", "outputs": {},
                                 "output_scan_sequence": 4,
                                 "bridge_request_sequence": 2}).encode(),
                headers={"Content-Type": "application/json"}, method="POST",
            )
            with self.assertRaises(HTTPError) as rejected:
                urllib.request.urlopen(stale, timeout=2)
            self.assertEqual(rejected.exception.code, 409)
        finally:
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)

    def setUp(self):
        self.now=0
        self.config={"objects":[{"object_id":"v","type":"valve","response_seconds":2}, {"object_id":"s","type":"analog_sensor","min_value":0,"max_value":100}],"connections":[
            {"connection_id":"cmd","source":{"kind":"device","node_id":"plc","address":"DB1.DBX0.0"},"target":{"kind":"field","object_id":"v","port":"command"}},
            {"connection_id":"feedback","source":{"kind":"field","object_id":"v","port":"state"},"target":{"kind":"device","node_id":"plc","address":"DB1.DBX1.0"}},
            {"connection_id":"sensor","source":{"kind":"field","object_id":"s","port":"value"},"target":{"kind":"device","node_id":"plc","address":"DB1.DBD2"}},
        ]}
        self.engine=FieldEngine(self.config,clock=lambda:self.now)

    def test_order_is_not_feedback_and_response_is_delayed(self):
        values=self.engine.exchange({'node_id':'plc','outputs':{'cmd':True}})
        self.assertFalse(values['inputs']['feedback'])
        self.assertFalse(self.engine.states['v']['command'])
        self.engine.step()
        self.assertTrue(self.engine.states['v']['command'])
        self.now=2
        self.engine.step()
        self.assertTrue(self.engine.exchange({'node_id':'plc','outputs':{'cmd':True}})['inputs']['feedback'])

    def test_cstr_reactor_conserves_flow_and_applies_exact_concentration_step(self):
        config = {
            "objects": [
                {"object_id": "feed", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 50, "flow_max": 50},
                {"object_id": "reactor", "type": "reactor", "volume_liters": 100,
                 "initial_concentration_mg_l": 100, "feed_concentration_mg_l": 0,
                 "reaction_rate_per_min": 0.2},
                {"object_id": "receiver", "type": "tank", "capacity_liters": 1000,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "sensor", "type": "analog_sensor", "unit": "mg/L",
                 "min_value": 0, "max_value": 100, "simulation": {"mode": "process"}},
            ],
            "process_connections": [
                {"connection_id": "feed-reactor", "source": {"object_id": "feed", "port": "flow"},
                 "target": {"object_id": "reactor", "port": "process_in"}},
                {"connection_id": "reactor-receiver", "source": {"object_id": "reactor", "port": "process_out"},
                 "target": {"object_id": "receiver", "port": "inlet"}},
                {"connection_id": "reactor-concentration", "source": {"object_id": "reactor", "port": "concentration"},
                 "target": {"object_id": "sensor", "port": "measurement"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        engine.step()  # establish the previous-cycle timestamp
        self.now = 60
        engine.step()
        states = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertEqual(states["feed"]["flow"], 50)
        self.assertEqual(states["reactor"]["process_out"], 50)
        self.assertEqual(states["receiver"]["inflow_lpm"], 50)
        self.assertAlmostEqual(states["reactor"]["concentration_mg_l"], 100 * math.exp(-0.7), places=6)
        self.assertAlmostEqual(states["sensor"]["value"], states["reactor"]["concentration_mg_l"], places=6)

    def test_tank_temperature_follows_exact_heat_loss_and_sensor_reads_it(self):
        config = {
            "objects": [
                {"object_id": "tank", "type": "tank", "capacity_liters": 500,
                 "initial_level_liters": 100, "initial_temperature_c": 80,
                 "ambient_temperature_c": 20, "heat_loss_rate_per_min": 0.1,
                 "outlet_flow_lpm": 0, "leak_flow_lpm": 0, "demand_flow_lpm": 0},
                {"object_id": "temperature", "type": "analog_sensor", "unit": "°C",
                 "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
                {"object_id": "feed", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 49, "flow_max": 51},
                {"object_id": "empty-tank", "type": "tank", "capacity_liters": 500,
                 "initial_level_liters": 0, "initial_temperature_c": 10,
                 "feed_temperature_c": 35, "ambient_temperature_c": 20,
                 "heat_loss_rate_per_min": 0.1, "outlet_flow_lpm": 0,
                 "leak_flow_lpm": 0, "demand_flow_lpm": 0},
                {"object_id": "empty-temperature", "type": "analog_sensor", "unit": "°C",
                 "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
            ],
            "process_connections": [
                {"connection_id": "tank-temperature",
                 "source": {"object_id": "tank", "port": "temperature"},
                 "target": {"object_id": "temperature", "port": "measurement"}},
                {"connection_id": "feed-empty-tank",
                 "source": {"object_id": "feed", "port": "flow"},
                 "target": {"object_id": "empty-tank", "port": "inlet"}},
                {"connection_id": "empty-tank-temperature",
                 "source": {"object_id": "empty-tank", "port": "temperature"},
                 "target": {"object_id": "empty-temperature", "port": "measurement"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        engine.step()
        self.now = 60
        engine.step()
        states = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        expected = 20 + 60 * math.exp(-0.1)
        self.assertAlmostEqual(states["tank"]["temperature_c"], expected, places=6)
        self.assertAlmostEqual(states["temperature"]["value"], expected, places=6)
        self.assertAlmostEqual(states["empty-tank"]["temperature_c"], 35, places=6)
        self.assertAlmostEqual(states["empty-temperature"]["value"], 35, places=6)

    def test_plc_commanded_heater_adds_configured_power_to_tank_temperature(self):
        config = {
            "objects": [
                {"object_id": "heater", "type": "heater", "max_power_kw": 6.9766666667,
                 "response_seconds": 0},
                {"object_id": "empty-heater", "type": "heater", "max_power_kw": 10,
                 "response_seconds": 0},
                {"object_id": "tank", "type": "tank", "capacity_liters": 100,
                 "initial_level_liters": 100, "initial_temperature_c": 20,
                 "ambient_temperature_c": 20, "heat_loss_rate_per_min": 0,
                 "feed_temperature_c": 20, "outlet_flow_lpm": 0},
                {"object_id": "temperature", "type": "analog_sensor", "unit": "°C",
                 "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
                {"object_id": "empty-tank", "type": "tank", "capacity_liters": 100,
                 "initial_level_liters": 0, "initial_temperature_c": 20,
                 "ambient_temperature_c": 20, "heat_loss_rate_per_min": 0,
                 "outlet_flow_lpm": 0},
            ],
            "connections": [{"connection_id": "heater-command",
                "source": {"kind": "device", "node_id": "plc", "address": "Q0.0"},
                "target": {"kind": "field", "object_id": "heater", "port": "command"}},
                {"connection_id": "empty-heater-command",
                 "source": {"kind": "device", "node_id": "plc", "address": "Q0.1"},
                 "target": {"kind": "field", "object_id": "empty-heater", "port": "command"}}],
            "process_connections": [
                {"connection_id": "heater-tank", "source": {"object_id": "heater", "port": "heat"},
                 "target": {"object_id": "tank", "port": "heat_input"}},
                {"connection_id": "tank-temperature", "source": {"object_id": "tank", "port": "temperature"},
                 "target": {"object_id": "temperature", "port": "measurement"}},
                {"connection_id": "heater-empty-tank", "source": {"object_id": "empty-heater", "port": "heat"},
                 "target": {"object_id": "empty-tank", "port": "heat_input"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        engine.exchange({"node_id": "plc", "outputs": {"heater-command": True, "empty-heater-command": True}})
        self.now = 60
        engine.step()
        states = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertTrue(states["heater"]["state"])
        self.assertEqual(states["empty-heater"]["heat_kw"], 10)
        self.assertEqual(states["empty-heater"]["heat"], 10)
        self.assertAlmostEqual(states["heater"]["heat_kw"], 6.9766666667)
        self.assertAlmostEqual(states["tank"]["temperature_c"], 21.0, places=5)
        self.assertAlmostEqual(states["temperature"]["value"], 21.0, places=5)
        self.assertEqual(states["empty-tank"]["temperature_c"], 20)

        engine.control({"object_id": "heater", "fault": True})
        self.now = 120
        engine.step()
        states = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertEqual(states["heater"]["heat_kw"], 0)
        self.assertAlmostEqual(states["tank"]["temperature_c"], 21.0, places=5)

    def test_http_operations_do_not_advance_independent_process_generation(self):
        initial = self.engine.generation
        self.engine.exchange({'node_id': 'plc', 'outputs': {'cmd': True}})
        self.engine.control({'object_id': 's', 'override': 72})
        self.engine.snapshot()
        self.assertEqual(self.engine.generation, initial)
        self.engine.step()
        self.assertEqual(self.engine.generation, initial + 1)
        self.assertEqual(self.engine.exchange({'node_id': 'plc', 'outputs': {}})['inputs']['sensor'], 72)

    def test_independent_cycle_advances_without_any_http_or_plc_requests(self):
        engine = FieldEngine({"objects": [], "cycle_ms": 10})
        initial_generation = engine.generation
        stop_event = threading.Event()
        worker = threading.Thread(target=run_process_cycle, args=(engine, stop_event), daemon=True)
        worker.start()
        try:
            deadline = time.monotonic() + 1
            while engine.generation == initial_generation and time.monotonic() < deadline:
                time.sleep(.005)
            self.assertGreater(engine.generation, initial_generation)
        finally:
            stop_event.set()
            worker.join(timeout=1)

    def test_process_cycle_snapshot_counts_overruns_and_work_duration(self):
        clock = [0.0]
        engine = FieldEngine({"objects": [], "cycle_ms": 100}, clock=lambda: clock[0])

        class StopAfterThreeWaits:
            def __init__(self):
                self.waits = 0

            def is_set(self):
                return False

            def wait(self, timeout):
                clock[0] += timeout
                self.waits += 1
                return self.waits == 3

        work_durations = iter((.26, .02))

        def simulated_step(synchronize=False, fixed_dt_seconds=None):
            self.assertTrue(synchronize)
            self.assertEqual(fixed_dt_seconds, .1)
            clock[0] += next(work_durations)

        engine.step = simulated_step
        run_process_cycle(engine, StopAfterThreeWaits(), monotonic=lambda: clock[0])

        cycle = engine.snapshot()["process_cycle"]
        self.assertEqual(cycle["period_ms"], 100)
        self.assertEqual(cycle["cycles"], 2)
        self.assertEqual(cycle["overruns"], 1)
        self.assertEqual(cycle["skipped_slots"], 2)
        self.assertEqual(cycle["last_duration_ms"], 20.0)
        self.assertEqual(cycle["max_duration_ms"], 260.0)

    def test_process_physics_uses_fixed_logical_time_despite_wall_clock_jitter(self):
        config = {
            "cycle_ms": 100,
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": True,
                 "flow_min": 0, "flow_max": 60},
                {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "wave", "type": "analog_sensor", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "sine_wave", "period_seconds": 1}},
            ],
            "process_connections": [{"connection_id": "pump-tank",
                "source": {"object_id": "pump", "port": "flow"},
                "target": {"object_id": "tank", "port": "inlet"}}],
        }
        clocks = ([0.0], [0.0])
        engines = [FieldEngine(config, clock=lambda clock=clock: clock[0]) for clock in clocks]
        for index, wall_delta in enumerate((.1, .6, .02, .4)):
            for clock in clocks:
                clock[0] += wall_delta if clock is clocks[0] else wall_delta * 2
            for engine in engines:
                engine.step(fixed_dt_seconds=.1)
            snapshots = [engine.snapshot() for engine in engines]
            states = [{item["object_id"]: item for item in snapshot["objects"]}
                      for snapshot in snapshots]
            self.assertEqual(states[0]["tank"]["volume_liters"], states[1]["tank"]["volume_liters"])
            self.assertEqual(states[0]["wave"]["value"], states[1]["wave"]["value"])
            self.assertAlmostEqual(states[0]["tank"]["volume_liters"], (index + 1) * .05)
            self.assertAlmostEqual(snapshots[0]["process_cycle"]["simulated_time_seconds"], (index + 1) * .1)
            self.assertAlmostEqual(snapshots[1]["process_cycle"]["simulated_time_seconds"], (index + 1) * .1)

    def test_actuator_response_delay_uses_logical_time_not_wall_clock(self):
        config = {
            "cycle_ms": 100,
            "objects": [{"object_id": "valve", "type": "valve", "response_seconds": .3}],
            "connections": [{"connection_id": "valve-command",
                "source": {"kind": "device", "node_id": "plc", "address": "Q0.0"},
                "target": {"kind": "field", "object_id": "valve", "port": "command"}}],
        }
        clocks = ([0.0], [0.0])
        engines = [FieldEngine(config, clock=lambda clock=clock: clock[0]) for clock in clocks]
        for engine in engines:
            engine.exchange({"node_id": "plc", "outputs": {"valve-command": True},
                             "output_scan_sequence": 1, "bridge_request_sequence": 1})
        for wall_delta in (.1, .7, .05, .9):
            clocks[0][0] += wall_delta
            clocks[1][0] += wall_delta * 2
            for engine in engines:
                engine.step(fixed_dt_seconds=.1)
            states = [engine.snapshot()["objects"][0]["state"] for engine in engines]
            self.assertEqual(states[0], states[1])
        self.assertTrue(engines[0].snapshot()["objects"][0]["state"])

    def test_exchange_echoes_scan_correlation_and_field_generation(self):
        result = self.engine.exchange({
            "node_id": "plc", "outputs": {},
            "output_scan_sequence": 8, "bridge_request_sequence": 3,
        })
        self.assertEqual(result["output_scan_sequence"], 8)
        self.assertEqual(result["bridge_request_sequence"], 3)
        self.assertEqual(result["generation"], self.engine.generation)
        self.assertIsInstance(result["generation"], int)

    def test_exchange_rejects_invalid_scan_correlation_metadata(self):
        for key, value in (("output_scan_sequence", True), ("output_scan_sequence", -1),
                           ("bridge_request_sequence", 1.5)):
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.engine.exchange({"node_id": "plc", "outputs": {}, key: value})
        with self.assertRaisesRegex(ValueError, "bridge_session_id"):
            self.engine.exchange({"node_id": "plc", "outputs": {}, "bridge_session_id": "bad"})

    def test_restarted_bridge_session_resets_counters_and_rejects_delayed_old_frames(self):
        engine = FieldEngine(self.config, clock=lambda: self.now)
        old_session, new_session = "a" * 32, "b" * 32
        engine.exchange({"node_id": "plc", "outputs": {"cmd": True},
                         "bridge_session_id": old_session, "output_scan_sequence": 42,
                         "bridge_request_sequence": 100})
        engine.step()
        self.now = 2
        engine.step()
        self.assertTrue(engine.states["v"]["state"])

        restarted = engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                     "bridge_session_id": new_session,
                                     "output_scan_sequence": 1, "bridge_request_sequence": 1})
        self.assertIsNone(restarted["acknowledged_output_scan_sequence"])
        engine.step()
        self.now = 4
        engine.step()
        recovered = engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                     "bridge_session_id": new_session,
                                     "output_scan_sequence": 1, "bridge_request_sequence": 2})
        self.assertFalse(engine.states["v"]["state"])
        self.assertEqual(recovered["acknowledged_output_scan_sequence"], 1)
        with self.assertRaisesRegex(ValueError, "retired bridge_session_id"):
            engine.exchange({"node_id": "plc", "outputs": {"cmd": True},
                             "bridge_session_id": old_session, "output_scan_sequence": 43,
                             "bridge_request_sequence": 101})

        legacy_engine = FieldEngine(self.config, clock=lambda: self.now)
        legacy_engine.exchange({"node_id": "plc", "outputs": {"cmd": True},
                                "output_scan_sequence": 99, "bridge_request_sequence": 100})
        legacy_engine.step()
        first_session_frame = legacy_engine.exchange({
            "node_id": "plc", "outputs": {"cmd": False},
            "bridge_session_id": "c" * 32, "output_scan_sequence": 1,
            "bridge_request_sequence": 1,
        })
        self.assertIsNone(first_session_frame["acknowledged_output_scan_sequence"])
        legacy_engine.step()
        session_ack = legacy_engine.exchange({
            "node_id": "plc", "outputs": {"cmd": False},
            "bridge_session_id": "c" * 32, "output_scan_sequence": 1,
            "bridge_request_sequence": 2,
        })
        self.assertEqual(session_ack["acknowledged_output_scan_sequence"], 1)

    def test_multiple_plc_frames_are_applied_at_one_shared_process_generation(self):
        config = {
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": False,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 60},
                {"object_id": "valve", "type": "proportional_valve", "initial_opening_pct": 0,
                 "response_seconds": 0, "flow_rate_lpm": 60},
                {"object_id": "tank", "type": "tank", "capacity_liters": 100,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
            ],
            "connections": [
                {"connection_id": "pump-start", "source": {"kind": "device", "node_id": "plc-pump", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "pump", "port": "command"}},
                {"connection_id": "valve-setpoint", "source": {"kind": "device", "node_id": "plc-valve", "address": "QD0"},
                 "target": {"kind": "field", "object_id": "valve", "port": "command"}},
            ],
            "process_connections": [
                {"connection_id": "pump-valve", "source": {"object_id": "pump", "port": "flow"},
                 "target": {"object_id": "valve", "port": "process_in"}},
                {"connection_id": "valve-tank", "source": {"object_id": "valve", "port": "process_out"},
                 "target": {"object_id": "tank", "port": "inlet"}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)

        pump_frame = engine.exchange({"node_id": "plc-pump", "outputs": {"pump-start": True},
                                      "output_scan_sequence": 7, "bridge_request_sequence": 1})
        valve_frame = engine.exchange({"node_id": "plc-valve", "outputs": {"valve-setpoint": 50.0},
                                       "output_scan_sequence": 12, "bridge_request_sequence": 1})
        self.assertIsNone(pump_frame["acknowledged_output_scan_sequence"])
        self.assertIsNone(valve_frame["acknowledged_output_scan_sequence"])

        self.now = 60
        engine.step()
        generation = engine.generation
        states = {item["object_id"]: item for item in engine.snapshot()["objects"]}
        self.assertEqual(states["pump"]["state"], True)
        self.assertEqual(states["valve"]["opening_pct"], 50.0)
        self.assertAlmostEqual(states["tank"]["volume_liters"], 30.0)

        pump_ack = engine.exchange({"node_id": "plc-pump", "outputs": {"pump-start": True},
                                   "output_scan_sequence": 7, "bridge_request_sequence": 2})
        valve_ack = engine.exchange({"node_id": "plc-valve", "outputs": {"valve-setpoint": 50.0},
                                     "output_scan_sequence": 12, "bridge_request_sequence": 2})
        self.assertEqual(pump_ack["acknowledged_output_scan_sequence"], 7)
        self.assertEqual(valve_ack["acknowledged_output_scan_sequence"], 12)
        self.assertEqual(pump_ack["acknowledged_generation"], generation)
        self.assertEqual(valve_ack["acknowledged_generation"], generation)
        self.now = 120
        engine.step()
        pump_repeat = engine.exchange({"node_id": "plc-pump", "outputs": {"pump-start": True},
                                       "output_scan_sequence": 7, "bridge_request_sequence": 3})
        self.assertEqual(pump_repeat["acknowledged_generation"], generation,
                         "repeated polls for one scan must not reapply it")

    def test_delayed_frame_is_rejected_and_lost_plc_keeps_last_applied_command(self):
        accepted = {"node_id": "plc", "outputs": {"cmd": True},
                    "output_scan_sequence": 4, "bridge_request_sequence": 8}
        self.engine.exchange(accepted)
        self.now = 6
        self.engine.step()
        self.assertFalse(self.engine.states["v"]["state"])

        with self.assertRaisesRegex(ValueError, "duplicate output_scan_sequence"):
            self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                  "output_scan_sequence": 4, "bridge_request_sequence": 9})

        with self.assertRaisesRegex(ValueError, "stale output_scan_sequence"):
            self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                  "output_scan_sequence": 3, "bridge_request_sequence": 9})
        with self.assertRaisesRegex(ValueError, "stale bridge_request_sequence"):
            self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                  "output_scan_sequence": 4, "bridge_request_sequence": 8})
        self.now = 8
        self.engine.step()
        snapshot = self.engine.snapshot()
        self.assertTrue(self.engine.states["v"]["state"])
        self.assertEqual(snapshot["connections"][0]["quality"], "stale")

        recovery = self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                         "output_scan_sequence": 5, "bridge_request_sequence": 10})
        self.assertEqual(recovery["acknowledged_output_scan_sequence"], 4)
        self.now = 10
        self.engine.step()
        self.now = 11
        self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                              "output_scan_sequence": 5, "bridge_request_sequence": 11})
        self.now = 12
        self.engine.step()
        recovered = self.engine.exchange({"node_id": "plc", "outputs": {"cmd": False},
                                           "output_scan_sequence": 5, "bridge_request_sequence": 12})
        self.assertFalse(self.engine.states["v"]["state"])
        self.assertEqual(recovered["acknowledged_output_scan_sequence"], 5)
        self.assertEqual(self.engine.snapshot()["connections"][0]["quality"], "good")

    def test_available_frames_are_order_independent_within_one_generation(self):
        config = {
            "objects": [
                {"object_id": "valve-a", "type": "valve", "response_seconds": 0},
                {"object_id": "valve-b", "type": "valve", "response_seconds": 0},
            ],
            "connections": [
                {"connection_id": "command-a", "source": {"kind": "device", "node_id": "plc-a", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-a", "port": "command"}},
                {"connection_id": "command-b", "source": {"kind": "device", "node_id": "plc-b", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "valve-b", "port": "command"}},
            ],
        }

        def run(order):
            engine = FieldEngine(config, clock=lambda: self.now)
            for node_id in order:
                engine.exchange({"node_id": node_id, "outputs": {"command-" + node_id[-1]: True},
                                 "output_scan_sequence": 1, "bridge_request_sequence": 1})
            engine.step()
            return {oid: state["state"] for oid, state in engine.states.items()}

        self.assertEqual(run(("plc-a", "plc-b")), run(("plc-b", "plc-a")))

    def test_multiplc_closed_loop_is_reproducible_across_arrival_order_and_wall_jitter(self):
        config = {
            "cycle_ms": 100,
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": False,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 60},
                {"object_id": "valve", "type": "proportional_valve", "initial_opening_pct": 0,
                 "response_seconds": 0, "flow_rate_lpm": 60},
                {"object_id": "tank", "type": "tank", "capacity_liters": 100,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "sensor-a", "type": "analog_sensor", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "constant", "noise": 0.2, "seed": 73}},
                {"object_id": "sensor-b", "type": "analog_sensor", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "constant", "noise": 0.2, "seed": 73}},
            ],
            "connections": [
                {"connection_id": "pump-start", "source": {"kind": "device", "node_id": "plc-pump", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "pump", "port": "command"}},
                {"connection_id": "valve-setpoint", "source": {"kind": "device", "node_id": "plc-valve", "address": "QD0"},
                 "target": {"kind": "field", "object_id": "valve", "port": "command"}},
            ],
            "process_connections": [{"connection_id": "pump-valve",
                "source": {"object_id": "pump", "port": "flow"},
                "target": {"object_id": "valve", "port": "process_in"}},
                {"connection_id": "valve-tank",
                 "source": {"object_id": "valve", "port": "process_out"},
                 "target": {"object_id": "tank", "port": "inlet"}}],
        }

        def run(arrival_orders, wall_deltas):
            wall_clock = [0.0]
            engine = FieldEngine(config, clock=lambda: wall_clock[0])
            history = []
            for sequence, (order, wall_delta) in enumerate(zip(arrival_orders, wall_deltas), start=1):
                wall_clock[0] += wall_delta
                outputs = {
                    "plc-pump": {"pump-start": True},
                    "plc-valve": {"valve-setpoint": 50.0},
                }
                for node_id in order:
                    engine.exchange({"node_id": node_id, "outputs": outputs[node_id],
                                     "output_scan_sequence": sequence,
                                     "bridge_request_sequence": sequence,
                                     "bridge_session_id": ("a" if node_id == "plc-pump" else "b") * 32})
                engine.step(synchronize=True, fixed_dt_seconds=0.1)
                snapshot = engine.snapshot()
                objects = {item["object_id"]: item for item in snapshot["objects"]}
                generation_by_plc = {
                    node_id: engine.acknowledged_frames[node_id]["generation"]
                    for node_id in ("plc-pump", "plc-valve")
                }
                self.assertEqual(generation_by_plc["plc-pump"], generation_by_plc["plc-valve"])
                self.assertTrue(snapshot["plc_synchronization"]["synchronized"])
                history.append((objects["pump"]["state"], objects["valve"]["opening_pct"],
                                objects["tank"]["volume_liters"], objects["sensor-a"]["value"],
                                objects["sensor-b"]["value"],
                                snapshot["process_cycle"]["simulated_time_seconds"],
                                generation_by_plc["plc-pump"]))
            return history

        first_orders = [("plc-pump", "plc-valve"), ("plc-valve", "plc-pump")] * 3
        second_orders = list(reversed(first_orders))
        first = run(first_orders, (.1, .8, .03, .4, .02, .7))
        second = run(second_orders, (.9, .02, .6, .1, .5, .03))
        self.assertEqual(first, second)
        for row, expected_volume in zip(first, (0.05, 0.1, 0.15, 0.2, 0.25, 0.3)):
            self.assertAlmostEqual(row[2], expected_volume)
        self.assertTrue(all(row[4] != row[3] for row in first))

    def test_fault_prevents_motion_and_restore_recovers(self):
        self.engine.control({'object_id':'v','fault':True})
        self.engine.exchange({'node_id':'plc','outputs':{'cmd':True}})
        self.now=3
        self.engine.step()
        self.assertFalse(self.engine.snapshot()['objects'][0]['state'])
        self.engine.control({'object_id':'v','fault':False})
        self.now=5
        self.engine.step()
        self.assertTrue(self.engine.states['v']['state'])

    def test_faulted_valve_holds_open_or_closed_position_and_blocks_or_keeps_flow(self):
        engine = FieldEngine({
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 40},
                {"object_id": "valve", "type": "valve", "initial_state": False,
                 "response_seconds": 0, "flow_rate_lpm": 40},
                {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
                 "initial_level_liters": 0, "outlet_flow_lpm": 0},
            ],
            "connections": [{"connection_id": "open", "source": {"kind": "device", "node_id": "plc", "address": "Q0.0"},
                             "target": {"kind": "field", "object_id": "valve", "port": "command"}}],
            "process_connections": [
                {"connection_id": "pump-valve", "source": {"object_id": "pump", "port": "flow"},
                 "target": {"object_id": "valve", "port": "process_in"}},
                {"connection_id": "valve-tank", "source": {"object_id": "valve", "port": "process_out"},
                 "target": {"object_id": "tank", "port": "inlet"}},
            ],
        }, clock=lambda: self.now)

        engine.exchange({"node_id": "plc", "outputs": {"open": True}})
        engine.step()
        self.assertTrue(engine.states["valve"]["state"])
        self.assertEqual(engine.states["valve"]["flow"], 20)

        # A jam while open remains open after a close command and flow continues.
        engine.control({"object_id": "valve", "fault": True})
        engine.exchange({"node_id": "plc", "outputs": {"open": False}})
        self.now = 60
        engine.step()
        self.assertTrue(engine.states["valve"]["state"])
        self.assertEqual(engine.states["valve"]["flow"], 20)
        self.assertAlmostEqual(engine.states["tank"]["volume_liters"], 20)

        # Restore, close it, then jam closed; an open command cannot pass flow.
        engine.control({"object_id": "valve", "fault": False})
        engine.step()
        self.assertFalse(engine.states["valve"]["state"])
        engine.control({"object_id": "valve", "fault": True})
        engine.exchange({"node_id": "plc", "outputs": {"open": True}})
        self.now = 120
        engine.step()
        self.assertFalse(engine.states["valve"]["state"])
        self.assertEqual(engine.states["valve"]["flow"], 0)
        self.assertEqual(engine.states["tank"]["inflow_lpm"], 0)
        self.assertAlmostEqual(engine.states["tank"]["volume_liters"], 20)

        engine.control({"object_id": "valve", "fault": False})
        self.now = 180
        engine.step()
        self.assertTrue(engine.states["valve"]["state"])
        self.assertEqual(engine.states["valve"]["flow"], 20)
        self.assertAlmostEqual(engine.states["tank"]["volume_liters"], 40)

    def test_sensor_override_and_release(self):
        self.assertEqual(self.engine.states['s']['value'],50)

    def test_seeded_sensor_noise_repeats_and_uses_independent_sensor_streams(self):
        def build(seed):
            now = [0.0]
            config = {"objects": [
                {"object_id": "pressure-a", "type": "analog_sensor", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "constant", "noise": 0.2, "seed": seed}},
                {"object_id": "pressure-b", "type": "analog_sensor", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "constant", "noise": 0.2, "seed": seed}},
            ], "connections": []}
            return FieldEngine(config, clock=lambda: now[0]), now

        first, first_clock = build(1234)
        second, second_clock = build(1234)
        first_values, second_values = [], []
        for _ in range(4):
            first_values.append(tuple(first.states[oid]["value"] for oid in ("pressure-a", "pressure-b")))
            second_values.append(tuple(second.states[oid]["value"] for oid in ("pressure-a", "pressure-b")))
            first_clock[0] += 1
            second_clock[0] += 1
            first.step()
            second.step()

        self.assertEqual(first_values, second_values)
        self.assertTrue(all(values[0] != values[1] for values in first_values))
        other_seed, _ = build(4321)
        self.assertNotEqual(first_values[0][0], other_seed.states["pressure-a"]["value"])

    def test_sensor_fault_freezes_last_process_reading_and_marks_link(self):
        config = {"objects": [
            {"object_id": "tank", "type": "tank", "capacity_liters": 100,
             "initial_level_liters": 50, "height_m": 2, "outlet_flow_lpm": 0},
            {"object_id": "sensor", "type": "analog_sensor", "unit": "%",
             "min_value": 0, "max_value": 100, "simulation": {"mode": "process"}},
        ], "connections": [{"connection_id": "level", "source": {"kind": "field",
            "object_id": "sensor", "port": "value"}, "target": {"kind": "device",
            "node_id": "plc", "address": "DB1.DBD0"}}], "process_connections": [{
            "connection_id": "measure", "source": {"object_id": "tank", "port": "level"},
            "target": {"object_id": "sensor", "port": "measurement"}}]}
        engine = FieldEngine(config, clock=lambda: self.now)
        original = engine.states["sensor"]["value"]
        engine.control({"object_id": "tank", "demand_flow_lpm": 60})
        self.now = 10
        engine.step()
        changed = engine.states["sensor"]["value"]
        self.assertNotEqual(changed, original)
        engine.control({"object_id": "sensor", "fault": True})
        self.now = 20
        engine.step()
        self.assertEqual(engine.states["sensor"]["value"], changed)
        self.assertTrue(engine.states["sensor"]["fault"])
        self.assertEqual(engine.snapshot()["connections"][0]["quality"], "fault")
        engine.control({"object_id": "sensor", "fault": False})
        self.now = 21
        engine.step()
        self.assertNotEqual(engine.states["sensor"]["value"], changed)
        self.engine.control({'object_id':'s','override':72})
        self.engine.step()
        self.assertEqual(self.engine.exchange({'node_id':'plc','outputs':{}})['inputs']['sensor'],72)
        self.engine.control({'object_id':'s','override':None})
        self.engine.step()
        self.assertEqual(self.engine.states['s']['value'],50)

    def test_invalid_controls_do_not_change_values(self):
        for value in (101, -1, True, float('inf')):
            with self.assertRaises(ValueError): self.engine.control({'object_id':'s','override':value})
        with self.assertRaises(ValueError): self.engine.control({'object_id':'v','override':True})
        with self.assertRaisesRegex(ValueError, 'leak_flow_lpm requires a tank'):
            self.engine.control({'object_id':'s','override':72,'leak_flow_lpm':1})
        self.assertIsNone(self.engine.states['s']['override'])
        with self.assertRaises(ValueError): self.engine.exchange({'node_id':'plc','outputs':{'cmd':1}})
        self.assertFalse(self.engine.states['v']['command'])

    def test_explicit_modbus_conversion_clips_and_encodes_uint16(self):
        self.config['connections'][2]['conversion']={'input_min':0,'input_max':100,'output_min':0,'output_max':65535}
        values=self.engine.exchange({'node_id':'plc','outputs':{}})['inputs']
        self.assertEqual(values['sensor'],32768)
        self.assertIs(type(values['sensor']),int)

    def test_disconnection_marks_link_stale_and_recovery_marks_good(self):
        self.assertEqual(self.engine.snapshot()['connections'][0]['quality'],'waiting')
        self.engine.exchange({'node_id':'plc','outputs':{}})
        self.now=3
        self.assertEqual(self.engine.snapshot()['connections'][0]['quality'],'stale')
        self.engine.exchange({'node_id':'plc','outputs':{}})
        self.assertEqual(self.engine.snapshot()['connections'][0]['quality'],'good')

    def test_faulted_alarm_holds_its_last_state_and_reports_fault_quality(self):
        engine = FieldEngine({
            "objects": [{"object_id": "alarm", "type": "alarm", "initial_state": True}],
            "connections": [{
                "connection_id": "alarm-input",
                "source": {"kind": "field", "object_id": "alarm", "port": "state"},
                "target": {"kind": "device", "node_id": "plc", "address": "DB1.DBX0.0"},
            }],
        }, clock=lambda: self.now)
        engine.exchange({"node_id": "plc", "outputs": {}})
        engine.control({"object_id": "alarm", "fault": True})
        engine.step()
        self.assertTrue(engine.states["alarm"]["state"])
        self.assertEqual(engine.snapshot()["connections"][0]["quality"], "fault")
        self.assertEqual(engine.exchange({"node_id": "plc", "outputs": {}})["input_quality"],
                         {"alarm-input": "fault"})
        engine.control({"object_id": "alarm", "fault": False})
        engine.step()
        self.assertEqual(engine.snapshot()["connections"][0]["quality"], "good")
        self.assertEqual(engine.exchange({"node_id": "plc", "outputs": {}})["input_quality"],
                         {"alarm-input": "good"})

    def test_other_node_cannot_drive_commands(self):
        self.engine.exchange({'node_id':'other','outputs':{'cmd':True}})
        self.assertFalse(self.engine.states['v']['command'])

    def test_pump_valve_tank_and_process_sensor_form_a_deterministic_loop(self):
        config={
            'objects':[
                {'object_id':'pump','type':'pump','initial_state':False,'response_seconds':0,'flow_min':0,'flow_max':60,'unit':'L/min'},
                {'object_id':'tank','type':'tank','capacity_liters':60,'initial_level_liters':30,'outlet_flow_lpm':30},
                {'object_id':'valve','type':'valve','initial_state':False,'response_seconds':0,'flow_rate_lpm':60},
                {'object_id':'level','type':'analog_sensor','min_value':0,'max_value':10,'unit':'%','simulation':{'mode':'process'}},
            ],
            'connections':[
                {'connection_id':'pump-command','source':{'kind':'device','node_id':'plc','address':'DB1.DBX0.0'},'target':{'kind':'field','object_id':'pump','port':'command'}},
                {'connection_id':'valve-command','source':{'kind':'device','node_id':'plc','address':'DB1.DBX1.0'},'target':{'kind':'field','object_id':'valve','port':'command'}},
            ],
            'process_connections':[
                {'connection_id':'pump-to-tank','source':{'object_id':'pump','port':'flow'},'target':{'object_id':'tank','port':'inlet'}},
                {'connection_id':'tank-to-valve','source':{'object_id':'tank','port':'outlet'},'target':{'object_id':'valve','port':'process_in'}},
                {'connection_id':'tank-level','source':{'object_id':'tank','port':'level'},'target':{'object_id':'level','port':'measurement'}},
            ],
        }
        engine=FieldEngine(config,clock=lambda:self.now)
        self.assertEqual(engine.states['level']['value'],5)
        engine.exchange({'node_id':'plc','outputs':{'pump-command':True,'valve-command':True}})
        self.now=60
        engine.step()
        engine.snapshot()
        self.assertEqual(engine.states['tank']['volume_liters'],30)
        engine.exchange({'node_id':'plc','outputs':{'pump-command':True,'valve-command':False}})
        self.now=120
        engine.step()
        snapshot=engine.snapshot()
        self.assertEqual(snapshot['objects'][1]['volume_liters'],60)
        self.assertEqual(snapshot['objects'][3]['value'],10)
        self.assertEqual(snapshot['process_connections'][0]['quality'],'good')

    def test_pipe_limits_flow_between_pump_and_tank(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80, 'unit': 'L/min'},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 25},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-pipe', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank', 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.now = 60
        engine.step()
        snapshot = engine.snapshot()
        objects = {item['object_id']: item for item in snapshot['objects']}
        self.assertEqual(objects['pump']['flow'], 25)
        self.assertEqual(objects['pipe']['process_in'], 25)
        self.assertEqual(objects['pipe']['flow'], 25)
        self.assertEqual(objects['tank']['inflow_lpm'], 25)
        self.assertEqual(objects['tank']['volume_liters'], 25)

    def test_closed_valve_limits_upstream_pump_flow_to_zero(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80},
                {'object_id': 'valve', 'type': 'valve', 'initial_state': False,
                 'response_seconds': 0, 'flow_rate_lpm': 30},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-valve', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'valve', 'port': 'process_in'}},
                {'connection_id': 'valve-tank', 'source': {'object_id': 'valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(objects['pump']['flow'], 0)
        self.assertEqual(objects['valve']['process_in'], 0)
        self.assertEqual(objects['valve']['flow'], 0)
        self.assertEqual(objects['tank']['inflow_lpm'], 0)

    def test_proportional_valve_capacity_scales_upstream_flow_and_is_conserved(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 60},
                {'object_id': 'valve', 'type': 'proportional_valve',
                 'initial_opening_pct': 40, 'response_seconds': 0, 'flow_rate_lpm': 60},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-valve', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'valve', 'port': 'process_in'}},
                {'connection_id': 'valve-tank', 'source': {'object_id': 'valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump']['flow'], 24)
        self.assertAlmostEqual(objects['valve']['process_in'], 24)
        self.assertAlmostEqual(objects['valve']['flow'], 24)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], 24)

    def test_parallel_closed_valve_branch_does_not_consume_pump_flow(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100},
                {'object_id': 'open-valve', 'type': 'valve', 'initial_state': True,
                 'response_seconds': 0, 'flow_rate_lpm': 50},
                {'object_id': 'closed-valve', 'type': 'valve', 'initial_state': False,
                 'response_seconds': 0, 'flow_rate_lpm': 50},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-open', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'open-valve', 'port': 'process_in'}},
                {'connection_id': 'pump-closed', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'closed-valve', 'port': 'process_in'}},
                {'connection_id': 'open-tank', 'source': {'object_id': 'open-valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'closed-tank', 'source': {'object_id': 'closed-valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump']['flow'], 50)
        self.assertAlmostEqual(objects['open-valve']['flow'], 50)
        self.assertEqual(objects['closed-valve']['process_in'], 0)
        self.assertEqual(objects['tank-a']['inflow_lpm'], 50)
        self.assertEqual(objects['tank-b']['inflow_lpm'], 0)

    def test_pipe_pressure_drop_tracks_square_of_flow_and_reaches_pressure_sensor(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
                 'max_head_kpa': 100, 'unit': 'L/min'},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 40,
                 'pressure_drop_kpa': 16},
                {'object_id': 'pressure', 'type': 'analog_sensor', 'min_value': 0,
                 'max_value': 100, 'unit': 'kPa', 'simulation': {'mode': 'process'}},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-pipe', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-sensor', 'source': {'object_id': 'pipe', 'port': 'pressure'},
                 'target': {'object_id': 'pressure', 'port': 'measurement'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(objects['pipe']['flow'], 40)
        self.assertEqual(objects['pipe']['pressure_in_kpa'], 100)
        self.assertEqual(objects['pipe']['pressure_drop_kpa'], 16)
        self.assertEqual(objects['pipe']['pressure_kpa'], 84)
        self.assertEqual(objects['pressure']['value'], 84)

    def test_restrictive_pipe_pressure_loss_reduces_source_and_tank_flow(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
                 'max_head_kpa': 100, 'unit': 'L/min'},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 40,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-pipe', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank', 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump']['flow'], 20)
        self.assertAlmostEqual(objects['pipe']['flow'], 20)
        self.assertAlmostEqual(objects['pipe']['pressure_drop_kpa'], 100)
        self.assertEqual(objects['pipe']['pressure_kpa'], 0)
        self.assertEqual(objects['tank']['inflow_lpm'], 20)

    def test_valve_pressure_loss_reduces_source_flow_and_reaches_downstream_pressure(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 50},
                {'object_id': 'valve', 'type': 'valve', 'initial_state': True,
                 'flow_rate_lpm': 50, 'pressure_drop_kpa': 100},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'pressure', 'type': 'analog_sensor', 'min_value': 0,
                 'max_value': 100, 'unit': 'kPa', 'simulation': {'mode': 'process'}},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-valve', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'valve', 'port': 'process_in'}},
                {'connection_id': 'valve-tank', 'source': {'object_id': 'valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
                {'connection_id': 'valve-pressure', 'source': {'object_id': 'valve', 'port': 'pressure'},
                 'target': {'object_id': 'pressure', 'port': 'measurement'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        expected_flow = math.sqrt(50 / (100 / 50**2))
        self.assertAlmostEqual(objects['pump']['flow'], expected_flow)
        self.assertAlmostEqual(objects['valve']['flow'], expected_flow)
        self.assertAlmostEqual(objects['valve']['pressure_drop_kpa'], 50)
        self.assertAlmostEqual(objects['valve']['pressure_kpa'], 0)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_flow)
        self.assertAlmostEqual(objects['pressure']['value'], 0)

    def test_proportional_valve_pressure_loss_respects_opening_capacity(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 50},
                {'object_id': 'valve', 'type': 'proportional_valve',
                 'initial_opening_pct': 50, 'response_seconds': 0,
                 'flow_rate_lpm': 50, 'pressure_drop_kpa': 100},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-valve', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'valve', 'port': 'process_in'}},
                {'connection_id': 'valve-tank', 'source': {'object_id': 'valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(objects['pump']['flow'], 25)
        self.assertEqual(objects['valve']['flow'], 25)
        self.assertAlmostEqual(objects['valve']['pressure_drop_kpa'], 25)
        self.assertEqual(objects['tank']['inflow_lpm'], 25)

    def test_quadratic_pump_curve_intersects_series_pipe_resistance(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 100, 'flow_max': 200,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 200},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-pipe', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank', 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        expected_flow = math.sqrt(100 / (200 / 200**2 + 100 / 200**2))
        self.assertAlmostEqual(objects['pump']['flow'], expected_flow)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'], 100 * (1 - (expected_flow / 200) ** 2))
        self.assertAlmostEqual(objects['pipe']['flow'], expected_flow)
        self.assertAlmostEqual(objects['pipe']['pressure_drop_kpa'], objects['pump']['pressure_kpa'])
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_flow)

    def test_quadratic_pump_series_flow_accounts_for_receiver_static_pressure(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 20},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 2, 'initial_level_liters': 5000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-pipe', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank', 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        static_pressure = 9.80665
        expected_flow = math.sqrt(
            (100 - static_pressure) / (100 / 100**2 + 20 / 100**2)
        )
        self.assertAlmostEqual(objects['pump']['flow'], expected_flow)
        self.assertAlmostEqual(objects['pipe']['flow'], expected_flow)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_flow)
        self.assertAlmostEqual(objects['pipe']['pressure_kpa'], static_pressure)

    def test_constant_head_pump_and_vfd_respect_receiver_static_pressure(self):
        for source_type in ('pump', 'variable_speed_drive'):
            with self.subTest(source_type=source_type):
                source = ({'object_id': 'source', 'type': 'pump', 'initial_state': True,
                           'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                           'max_head_kpa': 100} if source_type == 'pump' else
                          {'object_id': 'source', 'type': 'variable_speed_drive',
                           'initial_speed_pct': 100, 'max_flow_lpm': 100,
                           'max_head_kpa': 100})
                engine = FieldEngine({
                    'objects': [
                        source,
                        {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                         'pressure_drop_kpa': 400},
                        {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                         'height_m': 2, 'initial_level_liters': 5000, 'outlet_flow_lpm': 0},
                    ],
                    'connections': [],
                    'process_connections': [
                        {'connection_id': 'source-pipe', 'source': {'object_id': 'source', 'port': 'flow'},
                         'target': {'object_id': 'pipe', 'port': 'process_in'}},
                        {'connection_id': 'pipe-tank', 'source': {'object_id': 'pipe', 'port': 'process_out'},
                         'target': {'object_id': 'tank', 'port': 'inlet'}},
                    ],
                }, clock=lambda: self.now)
                objects = {item['object_id']: item for item in engine.snapshot()['objects']}
                expected_flow = math.sqrt((100 - 9.80665) / (400 / 100**2))
                self.assertAlmostEqual(objects['source']['flow'], expected_flow)
                self.assertAlmostEqual(objects['pipe']['flow'], expected_flow)
                self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_flow)
                self.assertAlmostEqual(objects['pipe']['pressure_kpa'], 9.80665)

    def test_parallel_tank_sources_share_header_pressure_and_conserve_flow(self):
        head_a, head_b = 9.80665 * 2.0, 9.80665
        resistance_a, resistance_b = 5.0 / 30.0**2, 20.0 / 30.0**2
        outlet_resistance = 25.0 / 100.0**2
        engine = FieldEngine({
            'objects': [
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 4, 'initial_level_liters': 500, 'outlet_flow_lpm': 30},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 2, 'initial_level_liters': 500, 'outlet_flow_lpm': 30},
                {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 30,
                 'pressure_drop_kpa': 5},
                {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 30,
                 'pressure_drop_kpa': 20},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 25},
                {'object_id': 'receiver', 'type': 'tank', 'capacity_liters': 10000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'tank-a-branch', 'source': {'object_id': 'tank-a', 'port': 'outlet'},
                 'target': {'object_id': 'branch-a', 'port': 'process_in'}},
                {'connection_id': 'tank-b-branch', 'source': {'object_id': 'tank-b', 'port': 'outlet'},
                 'target': {'object_id': 'branch-b', 'port': 'process_in'}},
                {'connection_id': 'branch-a-mixer', 'source': {'object_id': 'branch-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'branch-b-mixer', 'source': {'object_id': 'branch-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mixer-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-receiver', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'receiver', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)

        def flows_at_header(pressure):
            return (
                min(30.0, math.sqrt(max(0.0, head_a - pressure) / resistance_a)),
                min(30.0, math.sqrt(max(0.0, head_b - pressure) / resistance_b)),
            )

        low, high = 0.0, head_a
        for _ in range(70):
            pressure = (low + high) / 2.0
            flow_a, flow_b = flows_at_header(pressure)
            if pressure < outlet_resistance * (flow_a + flow_b) ** 2:
                low = pressure
            else:
                high = pressure
        expected_pressure = (low + high) / 2.0
        expected_a, expected_b = flows_at_header(expected_pressure)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(expected_b, 0.0)
        self.assertAlmostEqual(objects['tank-a']['pressure_kpa'], head_a, places=5)
        self.assertAlmostEqual(objects['tank-b']['pressure_kpa'], head_b, places=5)
        self.assertAlmostEqual(objects['tank-a']['outflow_lpm'], expected_a, places=5,
                               msg=str(objects))
        self.assertAlmostEqual(objects['tank-b']['outflow_lpm'], expected_b, places=5)
        self.assertAlmostEqual(objects['branch-a']['flow'], expected_a, places=5)
        self.assertAlmostEqual(objects['branch-b']['flow'], expected_b, places=5)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'], expected_pressure, places=5)
        self.assertAlmostEqual(objects['mixer']['flow'], expected_a + expected_b, places=5)
        self.assertAlmostEqual(objects['outlet']['flow'], expected_a + expected_b, places=5)
        self.assertAlmostEqual(objects['receiver']['inflow_lpm'], expected_a + expected_b, places=5)
        self.now = 60.0
        engine.step()
        after_one_minute = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(after_one_minute['tank-a']['volume_liters'],
                               500.0 - expected_a, places=5)
        self.assertAlmostEqual(after_one_minute['tank-b']['volume_liters'],
                               500.0 - expected_b, places=5)
        self.assertAlmostEqual(after_one_minute['receiver']['volume_liters'],
                               expected_a + expected_b, places=5)

    def test_tank_source_joins_pressure_coupled_mixer_chain_and_conserves_volume(self):
        head_a, head_b, tank_head = 100.0, 80.0, 9.80665 * 8.0
        branch_resistance, interstage_resistance, tail_resistance = 0.01, 0.001, 0.005
        links = [
            ('pump-a-branch', 'pump-a', 'flow', 'branch-a', 'process_in'),
            ('pump-b-branch', 'pump-b', 'flow', 'branch-b', 'process_in'),
            ('branch-a-mixer', 'branch-a', 'process_out', 'mixer-a', 'process_in_a'),
            ('branch-b-mixer', 'branch-b', 'process_out', 'mixer-a', 'process_in_b'),
            ('mixer-a-interstage', 'mixer-a', 'process_out', 'interstage', 'process_in'),
            ('interstage-mixer-b', 'interstage', 'process_out', 'mixer-b', 'process_in_a'),
            ('tank-branch', 'tank-source', 'outlet', 'tank-branch', 'process_in'),
            ('tank-mixer', 'tank-branch', 'process_out', 'mixer-b', 'process_in_b'),
            ('mixer-outlet', 'mixer-b', 'process_out', 'outlet', 'process_in'),
            ('outlet-receiver', 'outlet', 'process_out', 'receiver', 'inlet'),
        ]
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'max_head_kpa': head_a},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'max_head_kpa': head_b},
                {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'mixer-a', 'type': 'flow_mixer'},
                {'object_id': 'interstage', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 40},
                {'object_id': 'mixer-b', 'type': 'flow_mixer'},
                {'object_id': 'tank-source', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 8.0, 'initial_level_liters': 1000, 'outlet_flow_lpm': 100},
                {'object_id': 'tank-branch', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 200},
                {'object_id': 'receiver', 'type': 'tank', 'capacity_liters': 10000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': cid, 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for cid, source, source_port, target, target_port in links
            ],
        }, clock=lambda: self.now)

        def evaluate(pressure_a):
            flow_a = min(100.0, math.sqrt(max(0.0, head_a - pressure_a)
                                          / branch_resistance))
            flow_b = min(100.0, math.sqrt(max(0.0, head_b - pressure_a)
                                          / branch_resistance))
            flow_before_tank = flow_a + flow_b
            pressure_b = pressure_a - interstage_resistance * flow_before_tank**2
            tank_flow = min(100.0, math.sqrt(max(0.0, tank_head - pressure_b)
                                             / branch_resistance))
            total = flow_before_tank + tank_flow
            return pressure_b - tail_resistance * total**2, (flow_a, flow_b, tank_flow,
                                                              flow_before_tank, pressure_b, total)

        low, high = 0.0, head_a
        for _ in range(70):
            pressure = (low + high) / 2.0
            if evaluate(pressure)[0] < 0.0:
                low = pressure
            else:
                high = pressure
        flow_a, flow_b, tank_flow, first_total, pressure_b, total = evaluate(
            (low + high) / 2.0
        )[1]
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(tank_flow, 0.0)
        self.assertAlmostEqual(objects['pump-a']['flow'], flow_a, places=5, msg=str(objects))
        self.assertAlmostEqual(objects['pump-b']['flow'], flow_b, places=5)
        self.assertAlmostEqual(objects['mixer-a']['flow'], first_total, places=5)
        self.assertAlmostEqual(objects['mixer-b']['pressure_kpa'], pressure_b, places=5)
        self.assertAlmostEqual(objects['tank-source']['outflow_lpm'], tank_flow, places=5)
        self.assertAlmostEqual(objects['tank-branch']['flow'], tank_flow, places=5)
        self.assertAlmostEqual(objects['mixer-b']['flow'], total, places=5)
        self.assertAlmostEqual(objects['receiver']['inflow_lpm'], total, places=5)
        self.now = 60.0
        engine.step()
        after_one_minute = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(after_one_minute['tank-source']['volume_liters'],
                               1000.0 - tank_flow, places=5)
        self.assertAlmostEqual(after_one_minute['receiver']['volume_liters'], total, places=5)

        # Once the tank is empty, it stops supplying the second collector and
        # the pump-only chain settles at a new pressure/flow point.
        self.now = 3600.0
        engine.step()
        self.now += 0.01
        engine.step()
        empty = {item['object_id']: item for item in engine.snapshot()['objects']}
        receiver_static = empty['receiver']['pressure_kpa']

        def pumps_only(pressure_a):
            flow_a = min(100.0, math.sqrt(max(0.0, head_a - pressure_a)
                                          / branch_resistance))
            flow_b = min(100.0, math.sqrt(max(0.0, head_b - pressure_a)
                                          / branch_resistance))
            upstream = flow_a + flow_b
            pressure_b = pressure_a - interstage_resistance * upstream**2
            return (pressure_b - receiver_static - tail_resistance * upstream**2,
                    flow_a, flow_b, upstream, pressure_b)

        low, high = 0.0, head_a
        for _ in range(70):
            pressure = (low + high) / 2.0
            if pumps_only(pressure)[0] < 0.0:
                low = pressure
            else:
                high = pressure
        _, flow_a, flow_b, upstream, pressure_b = pumps_only((low + high) / 2.0)
        self.assertEqual(empty['tank-source']['volume_liters'], 0.0)
        self.assertAlmostEqual(empty['tank-source']['outflow_lpm'], 0.0, places=7)
        self.assertAlmostEqual(empty['tank-branch']['flow'], 0.0, places=7)
        self.assertAlmostEqual(empty['pump-a']['flow'], flow_a, places=4)
        self.assertAlmostEqual(empty['pump-b']['flow'], flow_b, places=4)
        self.assertAlmostEqual(empty['mixer-b']['flow'], upstream, places=4)
        self.assertAlmostEqual(empty['mixer-b']['pressure_kpa'], pressure_b, places=4)

    def test_quadratic_pumps_share_a_restrictive_common_mixer_outlet(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 40,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'a-feed', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'b-feed', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump-a']['flow'], objects['pump-b']['flow'])
        total_flow = objects['pump-a']['flow'] + objects['pump-b']['flow']
        self.assertAlmostEqual(objects['mixer']['flow'], total_flow)
        self.assertAlmostEqual(objects['outlet']['flow'], total_flow)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], total_flow)
        self.assertAlmostEqual(objects['pump-a']['pressure_kpa'], objects['outlet']['pressure_drop_kpa'])
        self.assertAlmostEqual(objects['pump-b']['pressure_kpa'], objects['outlet']['pressure_drop_kpa'])

    def test_different_quadratic_pumps_equalize_pressure_at_a_shared_mixer(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
                 'max_head_kpa': 60, 'curve_model': 'quadratic'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 20},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 80,
                 'pressure_drop_kpa': 16},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 1000,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'a-feed', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'b-feed', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}

        def branch_flow(shutoff_head, rated_flow, resistance, header_pressure):
            return min(rated_flow, math.sqrt(max(0.0, shutoff_head - header_pressure)
                                             / (shutoff_head / rated_flow**2 + resistance)))

        branch_resistance_a = 20 / 100**2
        branch_resistance_b = 16 / 80**2
        tail_resistance = 400 / 1000**2
        low, high = 0.0, 100.0
        for _ in range(60):
            pressure = (low + high) / 2
            total = (branch_flow(100, 100, branch_resistance_a, pressure)
                     + branch_flow(60, 80, branch_resistance_b, pressure))
            if tail_resistance * total**2 > pressure:
                low = pressure
            else:
                high = pressure
        expected_pressure = (low + high) / 2
        expected_a = branch_flow(100, 100, branch_resistance_a, expected_pressure)
        expected_b = branch_flow(60, 80, branch_resistance_b, expected_pressure)
        expected_total = expected_a + expected_b

        self.assertAlmostEqual(objects['pump-a']['flow'], expected_a)
        self.assertAlmostEqual(objects['pump-b']['flow'], expected_b)
        self.assertAlmostEqual(objects['pipe-a']['flow'], expected_a)
        self.assertAlmostEqual(objects['pipe-b']['flow'], expected_b)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['pipe-a']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['pipe-b']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['outlet']['pressure_in_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['outlet']['pressure_drop_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_total)

    def test_quadratic_and_constant_head_pumps_share_a_parallel_header(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-curve', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pump-fixed', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': 60, 'curve_model': 'constant_head'},
                {'object_id': 'curve-branch', 'type': 'pipe', 'max_flow_lpm': 25,
                 'pressure_drop_kpa': 20},
                {'object_id': 'fixed-branch', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 1000},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 50,
                 'pressure_drop_kpa': 10},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'curve-feed', 'source': {'object_id': 'pump-curve', 'port': 'flow'},
                 'target': {'object_id': 'curve-branch', 'port': 'process_in'}},
                {'connection_id': 'fixed-feed', 'source': {'object_id': 'pump-fixed', 'port': 'flow'},
                 'target': {'object_id': 'fixed-branch', 'port': 'process_in'}},
                {'connection_id': 'curve-mix', 'source': {'object_id': 'curve-branch', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'fixed-mix', 'source': {'object_id': 'fixed-branch', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        resistance_curve = 20 / 25**2
        resistance_fixed = 1000 / 200**2
        resistance_tail = 10 / 50**2

        def flows_at_pressure(pressure):
            curve = math.sqrt(max(0.0, 100 - pressure) / (100 / 100**2 + resistance_curve))
            fixed = math.sqrt(max(0.0, 60 - pressure) / resistance_fixed)
            return min(25.0, curve), min(200.0, fixed)

        low, high = 0.0, 100.0
        for _ in range(60):
            pressure = (low + high) / 2
            curve, fixed = flows_at_pressure(pressure)
            if curve + fixed > 50:
                low = pressure
            else:
                high = pressure
        expected_pressure = (low + high) / 2
        expected_curve, expected_fixed = flows_at_pressure(expected_pressure)
        self.assertAlmostEqual(expected_curve + expected_fixed, 50.0, places=5)
        self.assertAlmostEqual(objects['pump-curve']['flow'], expected_curve)
        self.assertAlmostEqual(objects['pump-fixed']['flow'], expected_fixed)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['curve-branch']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['fixed-branch']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['curve-branch']['flow'], 25.0)
        self.assertAlmostEqual(objects['curve-branch']['pressure_drop_kpa'],
                               objects['pump-curve']['pressure_kpa'] - expected_pressure)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], expected_curve + expected_fixed)
        self.assertAlmostEqual(objects['outlet']['flow'], 50.0)
        self.assertAlmostEqual(objects['outlet']['pressure_drop_kpa'], expected_pressure)

    def test_quadratic_pump_and_variable_speed_drive_share_a_common_header(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'drive', 'type': 'variable_speed_drive',
                 'initial_speed_pct': 70, 'response_seconds': 0,
                 'max_flow_lpm': 100, 'max_head_kpa': 100},
                {'object_id': 'pump-branch', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 20},
                {'object_id': 'drive-branch', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 1000,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 2, 'initial_level_liters': 5000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-feed', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pump-branch', 'port': 'process_in'}},
                {'connection_id': 'drive-feed', 'source': {'object_id': 'drive', 'port': 'flow'},
                 'target': {'object_id': 'drive-branch', 'port': 'process_in'}},
                {'connection_id': 'pump-mix', 'source': {'object_id': 'pump-branch', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'drive-mix', 'source': {'object_id': 'drive-branch', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}

        pump_resistance = 20 / 100**2
        drive_resistance = 100 / 100**2
        outlet_resistance = 400 / 1000**2
        tank_static_pressure = 9.80665
        drive_head = 100 * .7**2

        def flows_at_pressure(pressure):
            pump = math.sqrt(max(0.0, 100 - pressure) / (100 / 100**2 + pump_resistance))
            drive = math.sqrt(max(0.0, drive_head - pressure) / drive_resistance)
            return min(100.0, pump), min(70.0, drive)

        low, high = 0.0, 100.0
        for _ in range(60):
            pressure = (low + high) / 2
            pump_flow, drive_flow = flows_at_pressure(pressure)
            system_pressure = tank_static_pressure + outlet_resistance * (pump_flow + drive_flow)**2
            if system_pressure > pressure:
                low = pressure
            else:
                high = pressure
        expected_pressure = (low + high) / 2
        expected_pump, expected_drive = flows_at_pressure(expected_pressure)
        total = expected_pump + expected_drive

        self.assertAlmostEqual(objects['pump']['flow'], expected_pump)
        self.assertAlmostEqual(objects['drive']['flow'], expected_drive)
        self.assertAlmostEqual(objects['pump-branch']['flow'], expected_pump)
        self.assertAlmostEqual(objects['drive-branch']['flow'], expected_drive)
        self.assertAlmostEqual(objects['mixer']['flow'], total)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['pump-branch']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['drive-branch']['pressure_kpa'], expected_pressure)
        self.assertAlmostEqual(objects['outlet']['pressure_drop_kpa'],
                               outlet_resistance * total**2)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], total)

    def test_constant_head_pumps_share_a_pressure_coupled_header(self):
        # Both pumps feed a 50 L/min outlet. The first branch saturates at
        # 25 L/min; the second constant-head source is sized to supply 25 more
        # at the 10 kPa header pressure imposed by the outlet.
        expected_header_pressure = 10.0
        expected_branch_flow = 25.0
        fixed_head = expected_header_pressure + 1000.0 / 200.0**2 * expected_branch_flow**2
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'constant_head'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': fixed_head, 'curve_model': 'constant_head'},
                {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 25,
                 'pressure_drop_kpa': 20},
                {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 1000},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 50,
                 'pressure_drop_kpa': 10},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a-feed', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'branch-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b-feed', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'branch-b', 'port': 'process_in'}},
                {'connection_id': 'branch-a-mixer', 'source': {'object_id': 'branch-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'branch-b-mixer', 'source': {'object_id': 'branch-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mixer-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump-a']['flow'], 25.0, places=5)
        self.assertAlmostEqual(objects['pump-b']['flow'], 25.0, places=5)
        self.assertAlmostEqual(objects['branch-a']['flow'], 25.0, places=5)
        self.assertAlmostEqual(objects['branch-b']['flow'], 25.0, places=5)
        self.assertAlmostEqual(objects['mixer']['flow'], 50.0, places=5)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'], expected_header_pressure, places=5)
        self.assertAlmostEqual(objects['branch-a']['pressure_kpa'], expected_header_pressure, places=5)
        self.assertAlmostEqual(objects['branch-b']['pressure_kpa'], expected_header_pressure, places=5)
        self.assertAlmostEqual(objects['branch-a']['pressure_drop_kpa'],
                               objects['pump-a']['pressure_kpa'] - expected_header_pressure, places=5)
        self.assertAlmostEqual(objects['outlet']['pressure_drop_kpa'], expected_header_pressure, places=5)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], 50.0, places=5)

        # A failed parallel source is removed from the shared-head solve; the
        # surviving pump finds a new pressure/flow point and recovers on clear.
        engine.control({'object_id': 'pump-a', 'fault': True})
        engine.step()
        faulted = {item['object_id']: item for item in engine.snapshot()['objects']}
        remaining_resistance = 1000.0 / 200.0**2
        outlet_resistance = 10.0 / 50.0**2
        expected_remaining_flow = math.sqrt(
            fixed_head / (remaining_resistance + outlet_resistance)
        )
        self.assertAlmostEqual(faulted['pump-a']['flow'], 0.0, places=5)
        self.assertAlmostEqual(faulted['pump-b']['flow'], expected_remaining_flow, places=5)
        self.assertAlmostEqual(faulted['mixer']['flow'], expected_remaining_flow, places=5)
        self.assertAlmostEqual(faulted['outlet']['flow'], expected_remaining_flow, places=5)
        self.assertAlmostEqual(faulted['tank']['inflow_lpm'], expected_remaining_flow, places=5)
        engine.control({'object_id': 'pump-a', 'fault': False})
        engine.step()
        recovered = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(recovered['pump-a']['flow'], 25.0, places=5)
        self.assertAlmostEqual(recovered['pump-b']['flow'], 25.0, places=5)
        self.assertAlmostEqual(recovered['tank']['inflow_lpm'], 50.0, places=5)


    def test_mixer_pressure_loss_reduces_shared_source_flow_and_is_observable(self):
        objects = [
            {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'max_head_kpa': 100},
            {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'max_head_kpa': 100},
            {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 100},
            {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 100},
            {'object_id': 'mixer', 'type': 'flow_mixer', 'pressure_drop_kpa': 20,
             'reference_flow_lpm': 50},
            {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 10},
            {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
             'initial_level_liters': 0, 'outlet_flow_lpm': 0},
        ]
        edges = [
            ('pump-a', 'flow', 'branch-a', 'process_in'),
            ('pump-b', 'flow', 'branch-b', 'process_in'),
            ('branch-a', 'process_out', 'mixer', 'process_in_a'),
            ('branch-b', 'process_out', 'mixer', 'process_in_b'),
            ('mixer', 'process_out', 'outlet', 'process_in'),
            ('outlet', 'process_out', 'tank', 'inlet'),
        ]
        engine = FieldEngine({
            'objects': objects, 'connections': [],
            'process_connections': [
                {'connection_id': f'e-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        mixer = state['mixer']
        self.assertGreater(mixer['pressure_drop_kpa'], 0)
        self.assertAlmostEqual(
            mixer['pressure_drop_kpa'], 20 * (mixer['flow'] / 50) ** 2, places=5
        )
        self.assertAlmostEqual(state['pump-a']['flow'], state['pump-b']['flow'], places=5)
        self.assertAlmostEqual(state['tank']['inflow_lpm'], mixer['flow'], places=5)
        self.assertAlmostEqual(state['outlet']['pressure_in_kpa'], mixer['pressure_kpa'], places=5)
        self.assertLess(mixer['flow'], 100)

    def test_single_pump_pressure_balance_includes_mixer_loss(self):
        objects = [
            {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
             'max_head_kpa': 100},
            {'object_id': 'branch', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 100},
            {'object_id': 'mixer', 'type': 'flow_mixer', 'pressure_drop_kpa': 20,
             'reference_flow_lpm': 50},
            {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 10},
            {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
             'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
        ]
        edges = [
            ('pump', 'flow', 'branch', 'process_in'),
            ('branch', 'process_out', 'mixer', 'process_in_a'),
            ('mixer', 'process_out', 'outlet', 'process_in'),
            ('outlet', 'process_out', 'tank', 'inlet'),
        ]
        engine = FieldEngine({
            'objects': objects, 'connections': [],
            'process_connections': [
                {'connection_id': f'e-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        flow = state['pump']['flow']
        expected = math.sqrt(100 / (100 / 100**2 + 20 / 50**2 + 10 / 100**2))
        self.assertAlmostEqual(flow, expected, places=5)
        self.assertAlmostEqual(state['mixer']['flow'], flow, places=5)
        self.assertAlmostEqual(state['mixer']['pressure_drop_kpa'],
                               20 * (flow / 50) ** 2, places=5)
        self.assertAlmostEqual(state['outlet']['pressure_drop_kpa'],
                               10 * (flow / 100) ** 2, places=5)
        self.assertAlmostEqual(state['tank']['inflow_lpm'], flow, places=5)

    def test_mixer_compatibility_capacity_includes_collector_and_tail_losses(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'mixer', 'type': 'flow_mixer',
                 'pressure_drop_kpa': 20, 'reference_flow_lpm': 50},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 10},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ], 'connections': [], 'process_connections': [],
        }, clock=lambda: self.now)
        outgoing = {
            ('mixer', 'process_out'): [(None, ('outlet', 'process_in'))],
            ('outlet', 'process_out'): [(None, ('tank', 'inlet'))],
        }
        capacity = engine._mixer_tail_capacity('mixer', outgoing, 100, 200, set())
        expected = math.sqrt(100 / (20 / 50**2 + 10 / 200**2))
        self.assertAlmostEqual(capacity, expected, places=5)

    def test_quadratic_sources_share_pressure_across_serial_collectors(self):
        self.now = 0.0
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 60,
                 'max_head_kpa': 80, 'curve_model': 'quadratic'},
                {'object_id': 'pump-c', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 70,
                 'max_head_kpa': 70, 'curve_model': 'quadratic'},
                {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 24,
                 'pressure_drop_kpa': 20},
                {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 60,
                 'pressure_drop_kpa': 50},
                {'object_id': 'branch-c', 'type': 'pipe', 'max_flow_lpm': 70,
                 'pressure_drop_kpa': 30},
                {'object_id': 'mixer-a', 'type': 'flow_mixer'},
                {'object_id': 'interstage', 'type': 'pipe', 'max_flow_lpm': 300,
                 'pressure_drop_kpa': 100},
                {'object_id': 'mixer-b', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 50,
                 'pressure_drop_kpa': 10},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000000000,
                 'height_m': 2, 'initial_level_liters': 500000000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'a-feed', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'branch-a', 'port': 'process_in'}},
                {'connection_id': 'b-feed', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'branch-b', 'port': 'process_in'}},
                {'connection_id': 'c-feed', 'source': {'object_id': 'pump-c', 'port': 'flow'},
                 'target': {'object_id': 'branch-c', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'branch-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer-a', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'branch-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer-a', 'port': 'process_in_b'}},
                {'connection_id': 'mix-a-interstage', 'source': {'object_id': 'mixer-a', 'port': 'process_out'},
                 'target': {'object_id': 'interstage', 'port': 'process_in'}},
                {'connection_id': 'interstage-mix-b', 'source': {'object_id': 'interstage', 'port': 'process_out'},
                 'target': {'object_id': 'mixer-b', 'port': 'process_in_a'}},
                {'connection_id': 'c-mix', 'source': {'object_id': 'branch-c', 'port': 'process_out'},
                 'target': {'object_id': 'mixer-b', 'port': 'process_in_b'}},
                {'connection_id': 'mix-b-outlet', 'source': {'object_id': 'mixer-b', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}

        ra = 20 / 24**2
        rb = 50 / 60**2
        rc = 30 / 70**2
        rm = 100 / 300**2
        rt = 10 / 50**2
        static = 9.80665

        def branch_flow(head, rated, resistance, pressure, capacity=None):
            capacity = rated if capacity is None else capacity
            return min(capacity, math.sqrt(max(0.0, head - pressure)
                                            / (head / rated**2 + resistance)))

        def operation(pressure_a):
            flow_a = branch_flow(100, 80, ra, pressure_a, capacity=24)
            flow_b = branch_flow(80, 60, rb, pressure_a)
            flow_before_interstage = flow_a + flow_b
            pressure_b = pressure_a - rm * flow_before_interstage**2
            flow_c = branch_flow(70, 70, rc, pressure_b)
            total = flow_before_interstage + flow_c
            residual = pressure_b - static - rt * total**2
            return residual, pressure_b, flow_a, flow_b, flow_c, total

        low, high = 0.0, 100.0
        for _ in range(70):
            candidate = (low + high) / 2
            if operation(candidate)[5] > 50.0:
                low = candidate
            else:
                high = candidate
        _, pressure_b, flow_a, flow_b, flow_c, total = operation((low + high) / 2)
        pressure_a = pressure_b + rm * (flow_a + flow_b)**2

        for object_id, expected in (('pump-a', flow_a), ('pump-b', flow_b),
                                    ('pump-c', flow_c), ('tank', total)):
            actual = (objects[object_id]['inflow_lpm'] if object_id == 'tank'
                      else objects[object_id]['flow'])
            self.assertAlmostEqual(actual, expected, places=5, msg=object_id)
        self.assertAlmostEqual(objects['mixer-a']['pressure_kpa'], pressure_a, places=5)
        self.assertAlmostEqual(objects['mixer-b']['pressure_kpa'], pressure_b, places=5)
        self.assertAlmostEqual(objects['interstage']['pressure_drop_kpa'],
                               rm * (flow_a + flow_b)**2, places=5)
        self.assertAlmostEqual(objects['branch-a']['flow'], 24.0, places=6)
        self.assertAlmostEqual(total, 50.0, places=5)
        self.assertAlmostEqual(objects['branch-a']['pressure_kpa'], pressure_a, places=5)
        self.assertAlmostEqual(objects['branch-a']['pressure_drop_kpa'],
                               objects['pump-a']['pressure_kpa'] - pressure_a, places=5)
        self.assertAlmostEqual(objects['outlet']['flow'], 50.0, places=5)
        self.assertAlmostEqual(objects['outlet']['pressure_drop_kpa'],
                               pressure_b - static, places=5)
        self.assertGreater(pressure_b - static - rt * total**2, 0.0)

        lossy_objects = [
            {**item, **({'pressure_drop_kpa': 12.0, 'reference_flow_lpm': 50.0}
                        if item['object_id'] in {'mixer-a', 'mixer-b'} else {})}
            for item in engine.objects.values()
        ]
        lossy_engine = FieldEngine({
            'objects': lossy_objects, 'connections': [],
            'process_connections': engine.process_connections,
        }, clock=lambda: self.now)
        lossy = {item['object_id']: item for item in lossy_engine.snapshot()['objects']}
        self.assertLess(lossy['tank']['inflow_lpm'], objects['tank']['inflow_lpm'])
        for mixer_id in ('mixer-a', 'mixer-b'):
            mixer = lossy[mixer_id]
            self.assertGreater(mixer['pressure_drop_kpa'], 0.0)
            self.assertAlmostEqual(
                mixer['pressure_drop_kpa'], 12.0 * (mixer['flow'] / 50.0) ** 2,
                places=5,
            )
        self.assertAlmostEqual(
            lossy['interstage']['pressure_kpa'],
            lossy['mixer-b']['pressure_kpa'] + lossy['mixer-b']['pressure_drop_kpa'],
            places=5,
        )
        self.assertAlmostEqual(
            lossy['branch-c']['pressure_kpa'],
            lossy['mixer-b']['pressure_kpa'] + lossy['mixer-b']['pressure_drop_kpa'],
            places=5,
        )

    def test_saturated_interstage_pipe_decouples_collector_pressures(self):
        self.now = 0.0
        pump_b_head = (71.0 + 50.0 * (16.0 / 60.0) ** 2) / (1.0 - (16.0 / 60.0) ** 2)
        pump_c_head = 2480.0 / 48.0
        edges = [
            ('pump-a', 'flow', 'branch-a', 'process_in'),
            ('pump-b', 'flow', 'branch-b', 'process_in'),
            ('pump-c', 'flow', 'branch-c', 'process_in'),
            ('branch-a', 'process_out', 'mixer-a', 'process_in_a'),
            ('branch-b', 'process_out', 'mixer-a', 'process_in_b'),
            ('mixer-a', 'process_out', 'interstage', 'process_in'),
            ('interstage', 'process_out', 'mixer-b', 'process_in_a'),
            ('branch-c', 'process_out', 'mixer-b', 'process_in_b'),
            ('mixer-b', 'process_out', 'outlet', 'process_in'),
            ('outlet', 'process_out', 'tank', 'inlet'),
        ]
        objects = [
            {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
             'max_head_kpa': 100, 'curve_model': 'quadratic'},
            {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 60,
             'max_head_kpa': pump_b_head, 'curve_model': 'quadratic'},
            {'object_id': 'pump-c', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_min': 0, 'flow_max': 70,
             'max_head_kpa': pump_c_head, 'curve_model': 'quadratic'},
            {'object_id': 'branch-a', 'type': 'pipe', 'max_flow_lpm': 24,
             'pressure_drop_kpa': 20},
            {'object_id': 'branch-b', 'type': 'pipe', 'max_flow_lpm': 60,
             'pressure_drop_kpa': 50},
            {'object_id': 'branch-c', 'type': 'pipe', 'max_flow_lpm': 70,
             'pressure_drop_kpa': 30},
            {'object_id': 'mixer-a', 'type': 'flow_mixer'},
            {'object_id': 'interstage', 'type': 'pipe', 'max_flow_lpm': 40,
             'pressure_drop_kpa': 10},
            {'object_id': 'mixer-b', 'type': 'flow_mixer'},
            {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 45,
             'pressure_drop_kpa': 20},
            {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000000,
             'height_m': 2, 'initial_level_liters': 500000, 'outlet_flow_lpm': 0},
        ]
        engine = FieldEngine({
            'objects': objects,
            'connections': [],
            'process_connections': [
                {'connection_id': f'edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        state = {item['object_id']: item for item in engine.snapshot()['objects']}

        # Independent operating-point reference: Q_A=24, Q_B=16, so the
        # interstage pipe is exactly at 40 L/min. Its downstream pressure is
        # found from pump C intersecting the shared outlet's quadratic loss.
        flow_a, flow_b, interstage_capacity = 24.0, 16.0, 40.0
        flow_c, total = 5.0, 45.0
        tail_resistance = 20.0 / 45.0**2
        pressure_b = pump_c_head - (pump_c_head / 70.0**2 + 30.0 / 70.0**2) * flow_c**2
        pressure_a = 71.0

        for object_id, expected in (('pump-a', flow_a), ('pump-b', flow_b),
                                    ('pump-c', flow_c), ('tank', total)):
            actual = state[object_id]['inflow_lpm'] if object_id == 'tank' else state[object_id]['flow']
            self.assertAlmostEqual(actual, expected, places=5, msg=object_id)
        self.assertAlmostEqual(state['mixer-a']['pressure_kpa'], pressure_a, places=5)
        self.assertAlmostEqual(state['mixer-b']['pressure_kpa'], pressure_b, places=5)
        self.assertAlmostEqual(state['interstage']['flow'], interstage_capacity, places=5)
        nominal_drop = 10.0
        observed_drop = pressure_a - pressure_b
        self.assertGreater(observed_drop, nominal_drop)
        self.assertAlmostEqual(state['interstage']['pressure_drop_kpa'], observed_drop, places=5)
        receiver_static = state['tank']['pressure_kpa']
        self.assertAlmostEqual(receiver_static, 9.80665, places=5)
        self.assertAlmostEqual(state['outlet']['pressure_drop_kpa'],
                               pressure_b - receiver_static, places=5)
        self.assertGreater(pressure_b - receiver_static - tail_resistance * total**2, 0.0)

    def test_two_saturated_interstage_pipes_conserve_flow_across_three_collectors(self):
        self.now = 0.0
        pump_b_head = (71.0 + 50.0 * (16.0 / 60.0) ** 2) / (1.0 - (16.0 / 60.0) ** 2)
        pump_mid_head = (50.0 + 10.0 * (20.0 / 60.0) ** 2) / (1.0 - (20.0 / 60.0) ** 2)
        pump_c_head = (30.0 + 30.0 * (10.0 / 70.0) ** 2) / (1.0 - (10.0 / 70.0) ** 2)
        edges = [
            ('pump-a', 'flow', 'branch-a', 'process_in'),
            ('pump-b', 'flow', 'branch-b', 'process_in'),
            ('branch-a', 'process_out', 'mixer-a', 'process_in_a'),
            ('branch-b', 'process_out', 'mixer-a', 'process_in_b'),
            ('mixer-a', 'process_out', 'interstage-a', 'process_in'),
            ('interstage-a', 'process_out', 'mixer-b', 'process_in_a'),
            ('pump-mid', 'flow', 'branch-mid', 'process_in'),
            ('branch-mid', 'process_out', 'mixer-b', 'process_in_b'),
            ('mixer-b', 'process_out', 'interstage-b', 'process_in'),
            ('interstage-b', 'process_out', 'mixer-c', 'process_in_a'),
            ('pump-c', 'flow', 'branch-c', 'process_in'),
            ('branch-c', 'process_out', 'mixer-c', 'process_in_b'),
            ('mixer-c', 'process_out', 'outlet', 'process_in'),
            ('outlet', 'process_out', 'tank', 'inlet'),
            ('interstage-a', 'pressure', 'pressure-sensor-a', 'measurement'),
            ('interstage-b', 'pressure', 'pressure-sensor-b', 'measurement'),
        ]
        specs = [
            ('pump-a', 'pump', {'initial_state': True, 'response_seconds': 0,
             'flow_min': 0, 'flow_max': 80, 'max_head_kpa': 100, 'curve_model': 'quadratic'}),
            ('pump-b', 'pump', {'initial_state': True, 'response_seconds': 0,
             'flow_min': 0, 'flow_max': 60, 'max_head_kpa': pump_b_head, 'curve_model': 'quadratic'}),
            ('pump-mid', 'pump', {'initial_state': True, 'response_seconds': 0,
             'flow_min': 0, 'flow_max': 60, 'max_head_kpa': pump_mid_head, 'curve_model': 'quadratic'}),
            ('pump-c', 'pump', {'initial_state': True, 'response_seconds': 0,
             'flow_min': 0, 'flow_max': 70, 'max_head_kpa': pump_c_head, 'curve_model': 'quadratic'}),
            ('branch-a', 'pipe', {'max_flow_lpm': 24, 'pressure_drop_kpa': 20}),
            ('branch-b', 'pipe', {'max_flow_lpm': 60, 'pressure_drop_kpa': 50}),
            ('branch-mid', 'pipe', {'max_flow_lpm': 60, 'pressure_drop_kpa': 10}),
            ('branch-c', 'pipe', {'max_flow_lpm': 70, 'pressure_drop_kpa': 30}),
            ('interstage-a', 'pipe', {'max_flow_lpm': 40, 'pressure_drop_kpa': 10}),
            ('interstage-b', 'pipe', {'max_flow_lpm': 60, 'pressure_drop_kpa': 10}),
            ('outlet', 'pipe', {'max_flow_lpm': 100, 'pressure_drop_kpa': 30 / (70 / 100) ** 2}),
            ('mixer-a', 'flow_mixer', {}),
            ('mixer-b', 'flow_mixer', {}),
            ('mixer-c', 'flow_mixer', {}),
            ('tank', 'tank', {'capacity_liters': 1000000, 'height_m': 0,
             'initial_level_liters': 0, 'outlet_flow_lpm': 0}),
            ('pressure-sensor-a', 'analog_sensor', {'unit': 'kPa', 'min_value': 0,
             'max_value': 150, 'simulation': {'mode': 'process'}}),
            ('pressure-sensor-b', 'analog_sensor', {'unit': 'kPa', 'min_value': 0,
             'max_value': 150, 'simulation': {'mode': 'process'}}),
        ]
        engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        state = {item['object_id']: item for item in engine.snapshot()['objects']}

        expected_flows = {'pump-a': 24.0, 'pump-b': 16.0,
                          'pump-mid': 20.0, 'pump-c': 10.0, 'tank': 70.0}
        for object_id, expected in expected_flows.items():
            actual = state[object_id]['inflow_lpm'] if object_id == 'tank' else state[object_id]['flow']
            self.assertAlmostEqual(actual, expected, places=5, msg=object_id)
        self.assertAlmostEqual(state['mixer-a']['pressure_kpa'], 71.0, places=5)
        self.assertAlmostEqual(state['mixer-b']['pressure_kpa'], 50.0, places=5)
        self.assertAlmostEqual(state['mixer-c']['pressure_kpa'], 30.0, places=5)
        self.assertAlmostEqual(state['interstage-a']['flow'], 40.0, places=5)
        self.assertAlmostEqual(state['interstage-b']['flow'], 60.0, places=5)
        self.assertAlmostEqual(state['interstage-a']['pressure_in_kpa'], 71.0, places=5)
        self.assertAlmostEqual(state['interstage-a']['pressure_kpa'], 50.0, places=5)
        self.assertAlmostEqual(state['interstage-b']['pressure_in_kpa'], 50.0, places=5)
        self.assertAlmostEqual(state['interstage-b']['pressure_kpa'], 30.0, places=5)
        self.assertAlmostEqual(state['interstage-a']['pressure_drop_kpa'], 21.0, places=5)
        self.assertAlmostEqual(state['interstage-b']['pressure_drop_kpa'], 20.0, places=5)
        self.assertAlmostEqual(state['pressure-sensor-a']['value'], 50.0, places=5)
        self.assertAlmostEqual(state['pressure-sensor-b']['value'], 30.0, places=5)
        self.assertAlmostEqual(state['outlet']['pressure_in_kpa'], 30.0, places=5)
        self.assertAlmostEqual(state['outlet']['pressure_kpa'], 0.0, places=5)
        self.assertAlmostEqual(state['outlet']['flow'], 70.0, places=5)

        reversed_engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'reversed-edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(reversed(edges))
            ],
        }, clock=lambda: self.now)
        reversed_state = {item['object_id']: item
                          for item in reversed_engine.snapshot()['objects']}
        for object_id in state:
            for key in ('flow', 'inflow_lpm', 'pressure_kpa', 'pressure_in_kpa',
                        'pressure_drop_kpa', 'value'):
                self.assertAlmostEqual(
                    reversed_state[object_id][key], state[object_id][key], places=8,
                    msg=f'connection-order drift at {object_id}.{key}',
                )

        descending_specs = []
        for object_id, kind, config in specs:
            adjusted = dict(config)
            if object_id == 'interstage-a':
                adjusted['max_flow_lpm'] = 60.0
            elif object_id == 'interstage-b':
                adjusted['max_flow_lpm'] = 40.0
            elif object_id == 'pump-mid':
                adjusted['max_head_kpa'] = 0.0
            elif object_id == 'outlet':
                adjusted['pressure_drop_kpa'] = 120.0
            descending_specs.append((object_id, kind, adjusted))
        descending_engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in descending_specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'descending-edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        descending = {item['object_id']: item
                      for item in descending_engine.snapshot()['objects']}
        # Flow may not decrease in a serial path. The 40 L/min downstream
        # segment therefore constrains upstream sources; the 60 L/min segment
        # must remain below its own limit and must not be forced to 60.
        self.assertAlmostEqual(descending['interstage-b']['flow'], 40.0, places=5)
        self.assertAlmostEqual(descending['interstage-a']['flow'], 40.0, places=5)
        self.assertAlmostEqual(
            descending['interstage-a']['flow'],
            descending['pump-a']['flow'] + descending['pump-b']['flow'], places=5,
        )
        self.assertAlmostEqual(
            descending['interstage-b']['flow'],
            descending['interstage-a']['flow'] + descending['pump-mid']['flow'], places=5,
        )
        pressure_a = 71.0
        pressure_b = pressure_a - 10.0 * (40.0 / 60.0) ** 2
        pressure_c = 30.0
        self.assertAlmostEqual(descending['mixer-a']['pressure_kpa'], pressure_a, places=5)
        self.assertAlmostEqual(descending['mixer-b']['pressure_kpa'], pressure_b, places=5)
        self.assertAlmostEqual(descending['mixer-c']['pressure_kpa'], pressure_c, places=5)
        self.assertAlmostEqual(descending['interstage-a']['pressure_drop_kpa'],
                               pressure_a - pressure_b, places=5)
        self.assertAlmostEqual(descending['interstage-b']['pressure_drop_kpa'],
                               pressure_b - pressure_c, places=5)
        self.assertAlmostEqual(descending['tank']['inflow_lpm'], 50.0, places=5)

        mixed_specs = []
        for object_id, kind, config in specs:
            adjusted = dict(config)
            if object_id == 'pump-mid':
                # A constant-head source at the intermediate header has the
                # same 20 L/min operating point at 50 kPa as the quadratic one.
                adjusted['curve_model'] = 'constant_head'
                adjusted['max_head_kpa'] = 50.0 + 10.0 * (20.0 / 60.0) ** 2
            mixed_specs.append((object_id, kind, adjusted))
        mixed_engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in mixed_specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'mixed-edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        mixed = {item['object_id']: item for item in mixed_engine.snapshot()['objects']}
        for object_id, expected in expected_flows.items():
            actual = mixed[object_id]['inflow_lpm'] if object_id == 'tank' else mixed[object_id]['flow']
            self.assertAlmostEqual(actual, expected, places=5, msg=f'mixed {object_id}')
        self.assertAlmostEqual(mixed['mixer-a']['pressure_kpa'], 71.0, places=5)
        self.assertAlmostEqual(mixed['mixer-b']['pressure_kpa'], 50.0, places=5)
        self.assertAlmostEqual(mixed['mixer-c']['pressure_kpa'], 30.0, places=5)
        self.assertAlmostEqual(mixed['interstage-a']['flow'], 40.0, places=5)
        self.assertAlmostEqual(mixed['interstage-b']['flow'], 60.0, places=5)

        constant_heads = {
            'pump-a': 100.0,
            'pump-b': 71.0 + 50.0 * (16.0 / 60.0) ** 2,
            'pump-mid': 50.0 + 10.0 * (20.0 / 60.0) ** 2,
            'pump-c': 30.0 + 30.0 * (10.0 / 70.0) ** 2,
        }
        fixed_specs = []
        for object_id, kind, config in specs:
            adjusted = dict(config)
            if object_id in constant_heads:
                adjusted['curve_model'] = 'constant_head'
                adjusted['max_head_kpa'] = constant_heads[object_id]
            fixed_specs.append((object_id, kind, adjusted))
        fixed_engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in fixed_specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'fixed-edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        fixed = {item['object_id']: item for item in fixed_engine.snapshot()['objects']}
        for object_id, expected in expected_flows.items():
            actual = fixed[object_id]['inflow_lpm'] if object_id == 'tank' else fixed[object_id]['flow']
            self.assertAlmostEqual(actual, expected, places=5, msg=f'constant-head {object_id}')
        self.assertAlmostEqual(fixed['mixer-a']['pressure_kpa'], 71.0, places=5)
        self.assertAlmostEqual(fixed['mixer-b']['pressure_kpa'], 50.0, places=5)
        self.assertAlmostEqual(fixed['mixer-c']['pressure_kpa'], 30.0, places=5)
        self.assertAlmostEqual(fixed['interstage-a']['flow'], 40.0, places=5)
        self.assertAlmostEqual(fixed['interstage-b']['flow'], 60.0, places=5)

        vfd_specs = []
        for object_id, kind, config in specs:
            adjusted = dict(config)
            if object_id == 'pump-mid':
                kind = 'variable_speed_drive'
                adjusted = {
                    'initial_speed_pct': 100.0,
                    'response_seconds': 0.0,
                    'max_flow_lpm': 60.0,
                    'max_head_kpa': 50.0 + 10.0 * (20.0 / 60.0) ** 2,
                }
            vfd_specs.append((object_id, kind, adjusted))
        vfd_engine = FieldEngine({
            'objects': [{'object_id': oid, 'type': kind, **config}
                        for oid, kind, config in vfd_specs],
            'connections': [],
            'process_connections': [
                {'connection_id': f'vfd-edge-{index}',
                 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for index, (source, source_port, target, target_port) in enumerate(edges)
            ],
        }, clock=lambda: self.now)
        vfd = {item['object_id']: item for item in vfd_engine.snapshot()['objects']}
        self.assertAlmostEqual(vfd['pump-mid']['flow'], 20.0, places=5)
        self.assertAlmostEqual(vfd['mixer-a']['pressure_kpa'], 71.0, places=5)
        self.assertAlmostEqual(vfd['mixer-b']['pressure_kpa'], 50.0, places=5)
        self.assertAlmostEqual(vfd['mixer-c']['pressure_kpa'], 30.0, places=5)
        self.assertAlmostEqual(vfd['interstage-a']['flow'], 40.0, places=5)
        self.assertAlmostEqual(vfd['interstage-b']['flow'], 60.0, places=5)
        self.assertAlmostEqual(vfd['tank']['inflow_lpm'], 70.0, places=5)

    def test_shared_quadratic_pump_solver_includes_receiver_static_pressure(self):
        config = {
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 80,
                 'max_head_kpa': 60, 'curve_model': 'quadratic'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 20},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 80,
                 'pressure_drop_kpa': 16},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet', 'type': 'pipe', 'max_flow_lpm': 1000,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 2, 'initial_level_liters': 5000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'a-feed', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'b-feed', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        static_pressure = 9.80665
        self.assertAlmostEqual(objects['tank']['pressure_kpa'], static_pressure)
        self.assertGreater(objects['mixer']['pressure_kpa'], static_pressure)
        self.assertAlmostEqual(
            objects['outlet']['pressure_drop_kpa'],
            objects['mixer']['pressure_kpa'] - static_pressure,
        )
        self.assertGreater(objects['tank']['inflow_lpm'], 0)

    def test_pump_splits_flow_conservatively_across_parallel_pipe_branches(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'unit': 'L/min'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 60,
                 'pressure_drop_kpa': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 60,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-tank', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'b-tank', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pipe-a']['flow'] + objects['pipe-b']['flow'], 50)
        self.assertAlmostEqual(objects['pump']['flow'], 50)
        self.assertAlmostEqual(objects['pipe-a']['flow'], 100 / 3)
        self.assertAlmostEqual(objects['pipe-b']['flow'], 50 / 3)
        self.assertAlmostEqual(objects['tank-a']['inflow_lpm'] + objects['tank-b']['inflow_lpm'], 50)
        self.assertAlmostEqual(objects['pipe-a']['pressure_drop_kpa'], objects['pipe-b']['pressure_drop_kpa'])

    def test_darcy_weisbach_parallel_branches_balance_at_shared_pressure(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': 100},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 1000,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 30,
                 'length_m': 50, 'roughness_mm': 0.045,
                 'minor_loss_coefficient': 20},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 1000,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 70,
                 'length_m': 80, 'roughness_mm': 0.045},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-tank', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'b-tank', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(objects['pipe-a']['flow'], 0)
        self.assertGreater(objects['pipe-b']['flow'], 0)
        self.assertLess(objects['pipe-a']['flow'], objects['pipe-b']['flow'])
        self.assertAlmostEqual(objects['pipe-a']['pressure_drop_kpa'],
                               objects['pipe-b']['pressure_drop_kpa'], places=5)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'],
                               objects['pipe-a']['pressure_drop_kpa'], places=5)
        for pipe_id, diameter_mm, length_m, coefficient in (
                ('pipe-a', 30, 50, 20), ('pipe-b', 70, 80, 0)):
            pipe = objects[pipe_id]
            area = math.pi * (diameter_mm / 1000) ** 2 / 4
            velocity = pipe['flow'] / 60000 / area
            local_drop = coefficient * 998.2 * velocity**2 / 2 / 1000
            expected_drop = reference_darcy_drop(
                length_m, diameter_mm, 0.045, pipe['flow']
            ) + local_drop
            self.assertAlmostEqual(pipe['pressure_drop_kpa'], expected_drop, places=5)

    def test_nodal_network_couples_pump_suction_to_parallel_discharge_branches(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'source', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 2, 'initial_level_liters': 10000, 'outlet_flow_lpm': 100},
                {'object_id': 'suction', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 1},
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': 20},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'source-suction',
                 'source': {'object_id': 'source', 'port': 'outlet'},
                 'target': {'object_id': 'suction', 'port': 'process_in'}},
                {'connection_id': 'suction-pump',
                 'source': {'object_id': 'suction', 'port': 'process_out'},
                 'target': {'object_id': 'pump', 'port': 'suction'}},
                {'connection_id': 'pump-a',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-tank',
                 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'b-tank',
                 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)

        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        pump_flow = objects['pump']['flow']
        self.assertGreater(pump_flow, 0)
        self.assertAlmostEqual(objects['suction']['flow'], pump_flow, places=5)
        self.assertAlmostEqual(objects['pump']['suction_flow_lpm'], pump_flow, places=5)
        self.assertAlmostEqual(objects['source']['outflow_lpm'], pump_flow, places=5)
        self.assertAlmostEqual(objects['tank-a']['inflow_lpm']
                               + objects['tank-b']['inflow_lpm'], pump_flow, places=5)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'], 20, places=5)
        self.assertAlmostEqual(objects['pump']['suction_pressure_kpa'],
                               objects['source']['pressure_kpa']
                               - objects['suction']['pressure_drop_kpa'], places=5)
        self.assertAlmostEqual(objects['pipe-a']['pressure_drop_kpa'],
                               objects['pipe-b']['pressure_drop_kpa'], places=5)

    def test_shared_tank_outlet_limit_couples_multiple_pump_suctions(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'source', 'type': 'tank', 'capacity_liters': 100000,
                 'height_m': 2, 'initial_level_liters': 50,
                 'outlet_flow_lpm': 90},
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 150},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 500},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 500},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'source-pump-a',
                 'source': {'object_id': 'source', 'port': 'outlet'},
                 'target': {'object_id': 'pump-a', 'port': 'suction'}},
                {'connection_id': 'source-pump-b',
                 'source': {'object_id': 'source', 'port': 'outlet'},
                 'target': {'object_id': 'pump-b', 'port': 'suction'}},
                {'connection_id': 'pump-a-pipe-a',
                 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b-pipe-b',
                 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'pipe-a-tank-a',
                 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'pipe-b-tank-b',
                 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)

        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['source']['outflow_lpm'], 90, places=5)
        self.assertAlmostEqual(objects['pump-a']['flow'], 39.444444, places=4)
        self.assertAlmostEqual(objects['pump-b']['flow'], 50.555556, places=4)
        for pump_id in ('pump-a', 'pump-b'):
            self.assertAlmostEqual(objects[pump_id]['suction_flow_lpm'],
                                   objects[pump_id]['flow'], places=6)
        self.assertAlmostEqual(objects['tank-a']['inflow_lpm']
                               + objects['tank-b']['inflow_lpm'], 90, places=5)

        engine.step(fixed_dt_seconds=60)
        depleted = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(depleted['source']['volume_liters'], 0, places=6)
        self.assertAlmostEqual(depleted['source']['outflow_lpm'], 50, places=5)
        self.assertAlmostEqual(depleted['tank-a']['inflow_lpm']
                               + depleted['tank-b']['inflow_lpm'], 50, places=5)

        engine.step(fixed_dt_seconds=60)
        empty = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(empty['source']['outflow_lpm'], 0, places=6)
        self.assertAlmostEqual(empty['pump-a']['flow'] + empty['pump-b']['flow'], 0, places=6)
        self.assertAlmostEqual(empty['tank-a']['inflow_lpm']
                               + empty['tank-b']['inflow_lpm'], 0, places=6)

    def test_parallel_pump_branch_with_unreachable_tank_head_gets_no_flow(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'pipe-c', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 2, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 50, 'initial_level_liters': 1000000, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-c', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 75, 'initial_level_liters': 1000000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-tank', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'b-tank', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
                {'connection_id': 'pump-c', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-c', 'port': 'process_in'}},
                {'connection_id': 'c-tank', 'source': {'object_id': 'pipe-c', 'port': 'process_out'},
                 'target': {'object_id': 'tank-c', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(objects['tank-b']['pressure_kpa'], 100)
        self.assertAlmostEqual(objects['pipe-b']['flow'], 0)
        self.assertAlmostEqual(objects['tank-b']['inflow_lpm'], 0)
        self.assertAlmostEqual(objects['pipe-c']['flow'], 0)
        self.assertAlmostEqual(objects['tank-c']['inflow_lpm'], 0)
        self.assertGreater(objects['pipe-a']['flow'], 0)
        self.assertAlmostEqual(objects['tank-a']['inflow_lpm'], objects['pipe-a']['flow'])

    def test_quadratic_pump_splitter_reroutes_away_from_unreachable_receiver(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'splitter', 'type': 'flow_splitter', 'split_ratio_pct': 50},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 2, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 50, 'initial_level_liters': 1000000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-splitter', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'splitter', 'port': 'process_in'}},
                {'connection_id': 'split-a', 'source': {'object_id': 'splitter', 'port': 'process_out_a'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'split-b', 'source': {'object_id': 'splitter', 'port': 'process_out_b'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-tank', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'tank-a', 'port': 'inlet'}},
                {'connection_id': 'b-tank', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'tank-b', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(objects['tank-b']['pressure_kpa'], 100)
        self.assertGreater(objects['pump']['flow'], 0)
        self.assertAlmostEqual(objects['splitter']['process_out_a'], objects['pump']['flow'])
        self.assertAlmostEqual(objects['splitter']['process_out_b'], 0)
        self.assertAlmostEqual(objects['tank-a']['inflow_lpm'], objects['pump']['flow'])
        self.assertAlmostEqual(objects['tank-b']['inflow_lpm'], 0)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'], objects['pipe-a']['pressure_drop_kpa'])

    def test_parallel_recombined_branches_balance_pressure_at_the_collector(self):
        config = {
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 30,
                 'length_m': 50, 'roughness_mm': 0.045},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 70,
                 'length_m': 80, 'roughness_mm': 0.045},
                {'object_id': 'mixer', 'type': 'flow_mixer',
                 'pressure_drop_kpa': 5, 'reference_flow_lpm': 50},
                {'object_id': 'tail-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mixer', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mixer', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mixer-tail', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'tail-pipe', 'port': 'process_in'}},
                {'connection_id': 'tail-tank', 'source': {'object_id': 'tail-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}

        self.assertLess(objects['pipe-a']['flow'], objects['pipe-b']['flow'])
        self.assertAlmostEqual(objects['pipe-a']['pressure_drop_kpa'],
                               objects['pipe-b']['pressure_drop_kpa'], places=5)
        self.assertGreater(objects['pump']['flow'], 0)
        self.assertLess(objects['pump']['flow'], 50)
        self.assertAlmostEqual(objects['mixer']['flow'], objects['pump']['flow'], places=5)
        self.assertAlmostEqual(objects['tail-pipe']['flow'], objects['pump']['flow'], places=5)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], objects['pump']['flow'], places=5)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'], 100, places=5)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'],
                               objects['tail-pipe']['pressure_in_kpa'], places=5)
        self.assertAlmostEqual(objects['mixer']['pressure_kpa'],
                               min(objects['pipe-a']['pressure_kpa'], objects['pipe-b']['pressure_kpa'])
                               - 5 * (objects['pump']['flow'] / 50) ** 2, places=4)

        limited_config = json.loads(json.dumps(config))
        next(item for item in limited_config['objects'] if item['object_id'] == 'pipe-a')[
            'max_flow_lpm'] = 5
        limited = FieldEngine(limited_config, clock=lambda: self.now)
        limited_objects = {item['object_id']: item for item in limited.snapshot()['objects']}
        self.assertAlmostEqual(limited_objects['pipe-a']['flow'], 5, places=5)
        self.assertGreater(limited_objects['pipe-b']['flow'], limited_objects['pipe-a']['flow'])
        self.assertAlmostEqual(limited_objects['pipe-a']['pressure_kpa'],
                               limited_objects['pipe-b']['pressure_kpa'], places=5)
        self.assertAlmostEqual(limited_objects['pump']['flow'], limited_objects['tank']['inflow_lpm'], places=5)

    def test_quadratic_pump_parallel_recombined_branches_share_pressure(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'curve_model': 'quadratic'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 30,
                 'length_m': 50, 'roughness_mm': 0.045},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'loss_model': 'darcy_weisbach', 'diameter_mm': 70,
                 'length_m': 80, 'roughness_mm': 0.045},
                {'object_id': 'mixer', 'type': 'flow_mixer',
                 'pressure_drop_kpa': 5, 'reference_flow_lpm': 50},
                {'object_id': 'tail-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mixer', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mixer', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mixer-tail', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'tail-pipe', 'port': 'process_in'}},
                {'connection_id': 'tail-tank', 'source': {'object_id': 'tail-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)

        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        flow = objects['pump']['flow']
        self.assertLess(objects['pipe-a']['flow'], objects['pipe-b']['flow'])
        self.assertAlmostEqual(objects['pipe-a']['pressure_drop_kpa'],
                               objects['pipe-b']['pressure_drop_kpa'], places=5)
        self.assertGreater(flow, 0)
        self.assertLess(flow, 50)
        self.assertAlmostEqual(objects['pump']['pressure_kpa'],
                               100 * (1 - (flow / 100) ** 2), places=5)
        self.assertAlmostEqual(objects['mixer']['flow'], flow, places=5)
        self.assertAlmostEqual(objects['tail-pipe']['flow'], flow, places=5)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], flow, places=5)

    def test_pressure_balanced_splitter_fills_receivers_with_different_static_heads(self):
        links = [
            ('pump-a', 'pump', 'flow', 'pipe-a', 'process_in'),
            ('pump-b', 'pump', 'flow', 'pipe-b', 'process_in'),
            ('a-mixer', 'pipe-a', 'process_out', 'mixer', 'process_in_a'),
            ('b-mixer', 'pipe-b', 'process_out', 'mixer', 'process_in_b'),
            ('mixer-splitter', 'mixer', 'process_out', 'splitter', 'process_in'),
            ('split-a', 'splitter', 'process_out_a', 'tail-a', 'process_in'),
            ('split-b', 'splitter', 'process_out_b', 'tail-b', 'process_in'),
            ('tail-a-tank', 'tail-a', 'process_out', 'tank-a', 'inlet'),
            ('tail-b-tank', 'tail-b', 'process_out', 'tank-b', 'inlet'),
        ]
        config = {
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 150},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer',
                 'pressure_drop_kpa': 5, 'reference_flow_lpm': 50},
                {'object_id': 'splitter', 'type': 'flow_splitter',
                 'split_mode': 'pressure_balanced'},
                {'object_id': 'tail-a', 'type': 'pipe', 'max_flow_lpm': 30,
                 'pressure_drop_kpa': 100},
                {'object_id': 'tail-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 2000},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 10, 'initial_level_liters': 500000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': cid, 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for cid, source, source_port, target, target_port in links
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)

        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        flow_a, flow_b = objects['tank-a']['inflow_lpm'], objects['tank-b']['inflow_lpm']
        self.assertAlmostEqual(flow_a, 30, places=5)
        self.assertGreater(flow_a, flow_b)
        self.assertGreater(flow_b, 0)
        self.assertAlmostEqual(objects['pump']['flow'], flow_a + flow_b, places=5)
        self.assertAlmostEqual(objects['mixer']['flow'], flow_a + flow_b, places=5)
        self.assertAlmostEqual(objects['splitter']['process_in'], flow_a + flow_b, places=5)
        self.assertAlmostEqual(objects['splitter']['process_out_a'], flow_a, places=5)
        self.assertAlmostEqual(objects['splitter']['process_out_b'], flow_b, places=5)
        for tail_id, tank_id in (('tail-a', 'tank-a'), ('tail-b', 'tank-b')):
            self.assertAlmostEqual(objects[tail_id]['pressure_in_kpa']
                                   - objects[tail_id]['pressure_drop_kpa'],
                                   objects[tank_id]['pressure_kpa'], places=5)
        self.assertAlmostEqual(objects['tail-a']['pressure_in_kpa'],
                               objects['tail-b']['pressure_in_kpa'], places=5)

        quadratic_config = json.loads(json.dumps(config))
        quadratic_pump = next(item for item in quadratic_config['objects']
                              if item['object_id'] == 'pump')
        quadratic_pump['curve_model'] = 'quadratic'
        quadratic_engine = FieldEngine(quadratic_config, clock=lambda: self.now)
        self.assertIsNotNone(quadratic_engine._nodal_runtime_solution)
        quadratic_objects = {item['object_id']: item
                             for item in quadratic_engine.snapshot()['objects']}
        quadratic_flow_a = quadratic_objects['tank-a']['inflow_lpm']
        quadratic_flow_b = quadratic_objects['tank-b']['inflow_lpm']
        quadratic_total = quadratic_objects['pump']['flow']
        self.assertAlmostEqual(quadratic_flow_a, 30, places=5)
        self.assertGreater(quadratic_flow_b, 0)
        self.assertAlmostEqual(quadratic_total, quadratic_flow_a + quadratic_flow_b, places=5)
        self.assertAlmostEqual(quadratic_objects['pump']['pressure_kpa'],
                               150 * (1 - (quadratic_total / 100) ** 2), places=5)
        self.assertAlmostEqual(quadratic_objects['tail-a']['pressure_in_kpa'],
                               quadratic_objects['tail-b']['pressure_in_kpa'], places=5)
        self.assertAlmostEqual(quadratic_objects['splitter']['process_out_a'],
                               quadratic_flow_a, places=5)
        self.assertAlmostEqual(quadratic_objects['splitter']['process_out_b'],
                               quadratic_flow_b, places=5)

    def test_multiple_sources_feed_pressure_balanced_splitter_receivers(self):
        links = [
            ('pump-a-pipe', 'pump-a', 'flow', 'pipe-a', 'process_in'),
            ('pump-b-pipe', 'pump-b', 'flow', 'pipe-b', 'process_in'),
            ('pipe-a-mixer', 'pipe-a', 'process_out', 'mixer', 'process_in_a'),
            ('pipe-b-mixer', 'pipe-b', 'process_out', 'mixer', 'process_in_b'),
            ('mixer-splitter', 'mixer', 'process_out', 'splitter', 'process_in'),
            ('split-a-tail', 'splitter', 'process_out_a', 'tail-a', 'process_in'),
            ('split-b-tail', 'splitter', 'process_out_b', 'tail-b', 'process_in'),
            ('tail-a-tank', 'tail-a', 'process_out', 'tank-a', 'inlet'),
            ('tail-b-tank', 'tail-b', 'process_out', 'tank-b', 'inlet'),
        ]
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 180, 'curve_model': 'quadratic'},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 150},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 25},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 25},
                {'object_id': 'mixer', 'type': 'flow_mixer',
                 'pressure_drop_kpa': 2, 'reference_flow_lpm': 100},
                {'object_id': 'splitter', 'type': 'flow_splitter',
                 'split_mode': 'pressure_balanced'},
                {'object_id': 'tail-a', 'type': 'pipe', 'max_flow_lpm': 30,
                 'pressure_drop_kpa': 100},
                {'object_id': 'tail-b', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 2000},
                {'object_id': 'tank-a', 'type': 'tank', 'capacity_liters': 1000000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
                {'object_id': 'tank-b', 'type': 'tank', 'capacity_liters': 1000000,
                 'height_m': 10, 'initial_level_liters': 500000, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': cid, 'source': {'object_id': source, 'port': source_port},
                 'target': {'object_id': target, 'port': target_port}}
                for cid, source, source_port, target, target_port in links
            ],
        }, clock=lambda: self.now)
        self.assertIsNotNone(engine._nodal_runtime_solution)

        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        flow_a = objects['tank-a']['inflow_lpm']
        flow_b = objects['tank-b']['inflow_lpm']
        total = objects['pump-a']['flow'] + objects['pump-b']['flow']
        self.assertAlmostEqual(flow_a, 30, places=5)
        self.assertGreater(flow_b, 0)
        self.assertAlmostEqual(total, flow_a + flow_b, places=5)
        self.assertAlmostEqual(objects['mixer']['flow'], total, places=5)
        self.assertAlmostEqual(objects['splitter']['process_in'], total, places=5)
        self.assertAlmostEqual(objects['splitter']['process_out_a'], flow_a, places=5)
        self.assertAlmostEqual(objects['splitter']['process_out_b'], flow_b, places=5)
        self.assertAlmostEqual(objects['pump-a']['pressure_kpa'],
                               180 * (1 - (objects['pump-a']['flow'] / 100) ** 2), places=5)
        self.assertAlmostEqual(objects['tail-a']['pressure_in_kpa'],
                               objects['tail-b']['pressure_in_kpa'], places=5)
        for tail_id, tank_id in (('tail-a', 'tank-a'), ('tail-b', 'tank-b')):
            self.assertAlmostEqual(objects[tail_id]['pressure_in_kpa']
                                   - objects[tail_id]['pressure_drop_kpa'],
                                   objects[tank_id]['pressure_kpa'], places=5)

    def test_process_splitter_reroutes_capacity_limited_flow_and_mixer_conserves_it(self):
        config = {
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'unit': 'L/min'},
                {'object_id': 'splitter', 'type': 'flow_splitter', 'split_ratio_pct': 30},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 10},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-splitter', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'splitter', 'port': 'process_in'}},
                {'connection_id': 'split-a', 'source': {'object_id': 'splitter', 'port': 'process_out_a'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'split-b', 'source': {'object_id': 'splitter', 'port': 'process_out_b'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-tank', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }
        engine = FieldEngine(config, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['pump']['flow'], 50)
        self.assertAlmostEqual(objects['splitter']['process_out_a'], 10)
        self.assertAlmostEqual(objects['splitter']['process_out_b'], 40)
        self.assertAlmostEqual(objects['pipe-a']['flow'], 10)
        self.assertAlmostEqual(objects['mixer']['flow'], 50)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], 50)

        restricted = {**config, 'objects': [dict(item) for item in config['objects']]}
        restricted['objects'][3]['max_flow_lpm'] = 20
        limited_engine = FieldEngine(restricted, clock=lambda: self.now)
        limited = {item['object_id']: item for item in limited_engine.snapshot()['objects']}
        self.assertAlmostEqual(limited['pump']['flow'], 30)
        self.assertAlmostEqual(limited['splitter']['process_out_a'], 10)
        self.assertAlmostEqual(limited['splitter']['process_out_b'], 20)
        self.assertAlmostEqual(limited['mixer']['flow'], 30)
        self.assertAlmostEqual(limited['tank']['inflow_lpm'], 30)

        # A restriction after recombination constrains the source and both
        # branches, rather than silently discarding flow at the final pipe.
        merged_limit = {**config, 'objects': [dict(item) for item in config['objects']],
                        'process_connections': [dict(link) for link in config['process_connections']]}
        merged_limit['objects'].append({
            'object_id': 'outlet-pipe', 'type': 'pipe', 'max_flow_lpm': 40,
            'pressure_drop_kpa': 400,
        })
        merged_limit['process_connections'] = [
            link for link in merged_limit['process_connections'] if link['connection_id'] != 'mix-tank'
        ] + [
            {'connection_id': 'mix-outlet',
             'source': {'object_id': 'mixer', 'port': 'process_out'},
             'target': {'object_id': 'outlet-pipe', 'port': 'process_in'}},
            {'connection_id': 'outlet-tank',
             'source': {'object_id': 'outlet-pipe', 'port': 'process_out'},
             'target': {'object_id': 'tank', 'port': 'inlet'}},
        ]
        merged_engine = FieldEngine(merged_limit, clock=lambda: self.now)
        merged = {item['object_id']: item for item in merged_engine.snapshot()['objects']}
        self.assertAlmostEqual(merged['pump']['flow'], 20)
        self.assertAlmostEqual(merged['splitter']['process_out_a'], 6)
        self.assertAlmostEqual(merged['splitter']['process_out_b'], 14)
        self.assertAlmostEqual(merged['mixer']['flow'], 20)
        self.assertAlmostEqual(merged['outlet-pipe']['flow'], 20)
        self.assertAlmostEqual(merged['outlet-pipe']['pressure_drop_kpa'], 100)
        self.assertAlmostEqual(merged['tank']['inflow_lpm'], 20)

        lossy_merge = {**merged_limit, 'objects': [dict(item) for item in merged_limit['objects']]}
        mixer_config = next(item for item in lossy_merge['objects'] if item['object_id'] == 'mixer')
        mixer_config.update(pressure_drop_kpa=20, reference_flow_lpm=20)
        lossy_engine = FieldEngine(lossy_merge, clock=lambda: self.now)
        lossy = {item['object_id']: item for item in lossy_engine.snapshot()['objects']}
        expected_lossy_flow = math.sqrt(100 / (400 / 40**2 + 20 / 20**2))
        self.assertAlmostEqual(lossy['pump']['flow'], expected_lossy_flow, places=5)
        self.assertAlmostEqual(lossy['mixer']['flow'], expected_lossy_flow, places=5)
        self.assertAlmostEqual(lossy['mixer']['pressure_drop_kpa'],
                               20 * (expected_lossy_flow / 20) ** 2, places=5)
        self.assertAlmostEqual(lossy['outlet-pipe']['pressure_drop_kpa'],
                               400 * (expected_lossy_flow / 40) ** 2, places=5)
        self.assertAlmostEqual(lossy['tank']['inflow_lpm'], expected_lossy_flow, places=5)

        direct_merge = {
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100, 'unit': 'L/min'},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet-pipe', 'type': 'pipe', 'max_flow_lpm': 40,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'a-mix', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mix-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet-pipe', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }
        direct_engine = FieldEngine(direct_merge, clock=lambda: self.now)
        direct = {item['object_id']: item for item in direct_engine.snapshot()['objects']}
        self.assertAlmostEqual(direct['pump']['flow'], 20, msg=str(direct))
        self.assertAlmostEqual(direct['mixer']['flow'], 20)
        self.assertAlmostEqual(direct['outlet-pipe']['pressure_drop_kpa'], 100)
        self.assertAlmostEqual(direct['tank']['inflow_lpm'], 20)

        independent_sources = {
            'objects': [
                {'object_id': 'pump-a', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100},
                {'object_id': 'pump-b', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
                {'object_id': 'outlet-pipe', 'type': 'pipe', 'max_flow_lpm': 40,
                 'pressure_drop_kpa': 400},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-a-pipe', 'source': {'object_id': 'pump-a', 'port': 'flow'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-b-pipe', 'source': {'object_id': 'pump-b', 'port': 'flow'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'pipe-a-mixer', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'pipe-b-mixer', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
                {'connection_id': 'mixer-outlet', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'outlet-pipe', 'port': 'process_in'}},
                {'connection_id': 'outlet-tank', 'source': {'object_id': 'outlet-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }
        source_engine = FieldEngine(independent_sources, clock=lambda: self.now)
        source_state = {item['object_id']: item for item in source_engine.snapshot()['objects']}
        self.assertAlmostEqual(source_state['pump-a']['flow'], 10)
        self.assertAlmostEqual(source_state['pump-b']['flow'], 10)
        self.assertAlmostEqual(source_state['mixer']['process_in_a'], 10)
        self.assertAlmostEqual(source_state['mixer']['process_in_b'], 10)
        self.assertAlmostEqual(source_state['pump-a']['flow'] + source_state['pump-b']['flow'], 20)
        self.assertAlmostEqual(source_state['mixer']['flow'], 20)
        self.assertAlmostEqual(source_state['outlet-pipe']['flow'], 20)
        self.assertAlmostEqual(source_state['tank']['inflow_lpm'], 20)

        lower_head = {
            **independent_sources,
            'objects': [dict(item) for item in independent_sources['objects']],
            'process_connections': [dict(item) for item in independent_sources['process_connections']],
        }
        next(item for item in lower_head['objects'] if item['object_id'] == 'pump-b')['max_head_kpa'] = 50
        lower_head_engine = FieldEngine(lower_head, clock=lambda: self.now)
        lower_head_state = {item['object_id']: item for item in lower_head_engine.snapshot()['objects']}
        expected_flow = math.sqrt(50 / (400 / (40 ** 2)))
        self.assertAlmostEqual(lower_head_state['pump-a']['flow'], expected_flow / 2)
        self.assertAlmostEqual(lower_head_state['pump-b']['flow'], expected_flow / 2)
        self.assertAlmostEqual(lower_head_state['mixer']['pressure_kpa'], 50)
        self.assertAlmostEqual(lower_head_state['outlet-pipe']['pressure_drop_kpa'], 50)

    def test_nested_splitters_conserve_flow_with_unordered_connections(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100, 'unit': 'L/min'},
                {'object_id': 'root', 'type': 'flow_splitter', 'split_ratio_pct': 40},
                {'object_id': 'branch', 'type': 'flow_splitter', 'split_ratio_pct': 50},
                {'object_id': 'pipe-a', 'type': 'pipe', 'max_flow_lpm': 8},
                {'object_id': 'pipe-b', 'type': 'pipe', 'max_flow_lpm': 10},
                {'object_id': 'pipe-c', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'branch-mixer', 'type': 'flow_mixer'},
                {'object_id': 'main-mixer', 'type': 'flow_mixer'},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            # Sinks and downstream edges deliberately precede their sources.
            'process_connections': [
                {'connection_id': 'main-tank', 'source': {'object_id': 'main-mixer', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
                {'connection_id': 'pipe-c-mix', 'source': {'object_id': 'pipe-c', 'port': 'process_out'},
                 'target': {'object_id': 'branch-mixer', 'port': 'process_in_b'}},
                {'connection_id': 'branch-main', 'source': {'object_id': 'branch-mixer', 'port': 'process_out'},
                 'target': {'object_id': 'main-mixer', 'port': 'process_in_b'}},
                {'connection_id': 'pipe-a-main', 'source': {'object_id': 'pipe-a', 'port': 'process_out'},
                 'target': {'object_id': 'main-mixer', 'port': 'process_in_a'}},
                {'connection_id': 'pipe-b-mix', 'source': {'object_id': 'pipe-b', 'port': 'process_out'},
                 'target': {'object_id': 'branch-mixer', 'port': 'process_in_a'}},
                {'connection_id': 'branch-c', 'source': {'object_id': 'branch', 'port': 'process_out_b'},
                 'target': {'object_id': 'pipe-c', 'port': 'process_in'}},
                {'connection_id': 'branch-b', 'source': {'object_id': 'branch', 'port': 'process_out_a'},
                 'target': {'object_id': 'pipe-b', 'port': 'process_in'}},
                {'connection_id': 'root-branch', 'source': {'object_id': 'root', 'port': 'process_out_b'},
                 'target': {'object_id': 'branch', 'port': 'process_in'}},
                {'connection_id': 'root-a', 'source': {'object_id': 'root', 'port': 'process_out_a'},
                 'target': {'object_id': 'pipe-a', 'port': 'process_in'}},
                {'connection_id': 'pump-root', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'root', 'port': 'process_in'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['root']['process_out_a'], 8)
        self.assertAlmostEqual(objects['root']['process_out_b'], 42)
        self.assertAlmostEqual(objects['branch']['process_out_a'], 10)
        self.assertAlmostEqual(objects['branch']['process_out_b'], 32)
        self.assertAlmostEqual(objects['branch-mixer']['flow'], 42)
        self.assertAlmostEqual(objects['main-mixer']['flow'], 50)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'], 50)
        self.assertAlmostEqual(objects['pump']['flow'], 50)

    def test_runtime_detects_process_cycles_and_uses_compatibility_propagation(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'initial_level_liters': 100, 'outlet_flow_lpm': 10},
                {'object_id': 'valve', 'type': 'valve', 'initial_state': True,
                 'response_seconds': 0, 'flow_rate_lpm': 10},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'tank-valve', 'source': {'object_id': 'tank', 'port': 'outlet'},
                 'target': {'object_id': 'valve', 'port': 'process_in'}},
                {'connection_id': 'valve-tank', 'source': {'object_id': 'valve', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.assertFalse(engine._process_graph_acyclic)
        self.assertEqual(len(engine._ordered_process_connections), 2)
        self.assertAlmostEqual(engine.states['tank']['inflow_lpm'], 0)
        self.assertAlmostEqual(engine.states['tank']['outflow_lpm'], 0)
        self.assertAlmostEqual(engine.states['valve']['flow'], 0)
        self.assertAlmostEqual(engine.states['tank']['volume_liters'], 100)
        self.assertTrue(engine._process_converged)
        self.assertEqual(engine._last_process_iterations, 2)
        solver = engine.snapshot()["process_solver"]
        self.assertEqual(solver, {
            "mode": "iterative", "converged": True,
            "iterations": 2, "iteration_limit": 3,
        })

    def test_single_pump_tank_recirculation_balances_suction_and_discharge_pressure(self):
        objects = [
            {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
             'height_m': 2, 'initial_level_liters': 1000, 'outlet_flow_lpm': 100},
            {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
             'flow_min': 0, 'flow_max': 200, 'max_head_kpa': 40},
            {'object_id': 'suction-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 1},
            {'object_id': 'discharge-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
             'pressure_drop_kpa': 40},
        ]
        links = [
            {'connection_id': 'tank-suction-pipe',
             'source': {'object_id': 'tank', 'port': 'outlet'},
             'target': {'object_id': 'suction-pipe', 'port': 'process_in'}},
            {'connection_id': 'pipe-pump-suction',
             'source': {'object_id': 'suction-pipe', 'port': 'process_out'},
             'target': {'object_id': 'pump', 'port': 'suction'}},
            {'connection_id': 'pump-discharge-pipe',
             'source': {'object_id': 'pump', 'port': 'flow'},
             'target': {'object_id': 'discharge-pipe', 'port': 'process_in'}},
            {'connection_id': 'discharge-pipe-tank',
             'source': {'object_id': 'discharge-pipe', 'port': 'process_out'},
             'target': {'object_id': 'tank', 'port': 'inlet'}},
        ]
        engine = FieldEngine({'objects': objects, 'connections': [],
                              'process_connections': links}, clock=lambda: self.now)
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        expected_flow = math.sqrt(40 / ((1 + 40) / 100**2))
        expected_tank_pressure = 9.80665 * 2
        suction_drop = (expected_flow / 100) ** 2
        discharge_drop = 40 * (expected_flow / 100) ** 2
        self.assertAlmostEqual(state['pump']['flow'], expected_flow, places=5)
        self.assertAlmostEqual(state['pump']['suction_flow_lpm'], expected_flow, places=5)
        self.assertAlmostEqual(state['pump']['suction_pressure_kpa'],
                               expected_tank_pressure - suction_drop, places=5)
        self.assertAlmostEqual(state['pump']['pressure_kpa'],
                               expected_tank_pressure - suction_drop + 40, places=5)
        self.assertAlmostEqual(state['suction-pipe']['pressure_drop_kpa'], suction_drop, places=5)
        self.assertAlmostEqual(state['discharge-pipe']['pressure_drop_kpa'], discharge_drop, places=5)
        self.assertAlmostEqual(state['discharge-pipe']['pressure_kpa'], expected_tank_pressure, places=5)
        self.assertAlmostEqual(state['tank']['inflow_lpm'], expected_flow, places=5)
        self.assertAlmostEqual(state['tank']['outflow_lpm'], expected_flow, places=5)
        self.assertTrue(engine.snapshot()['process_solver']['converged'])

    def test_plc_command_starts_and_stops_closed_pump_recirculation(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 2, 'initial_level_liters': 1000, 'outlet_flow_lpm': 100},
                {'object_id': 'pump', 'type': 'pump', 'initial_state': False,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': 40},
                {'object_id': 'suction-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 1},
                {'object_id': 'discharge-pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 40},
            ],
            'connections': [{
                'connection_id': 'pump-command',
                'source': {'kind': 'device', 'node_id': 'plc', 'address': 'Q0.0'},
                'target': {'kind': 'field', 'object_id': 'pump', 'port': 'command'},
            }],
            'process_connections': [
                {'connection_id': 'tank-suction-pipe',
                 'source': {'object_id': 'tank', 'port': 'outlet'},
                 'target': {'object_id': 'suction-pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-pump-suction',
                 'source': {'object_id': 'suction-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'pump', 'port': 'suction'}},
                {'connection_id': 'pump-discharge-pipe',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'discharge-pipe', 'port': 'process_in'}},
                {'connection_id': 'discharge-pipe-tank',
                 'source': {'object_id': 'discharge-pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)

        engine.exchange({'node_id': 'plc', 'outputs': {'pump-command': True},
                         'output_scan_sequence': 1, 'bridge_request_sequence': 1,
                         'bridge_session_id': 'c' * 32})
        engine.step(fixed_dt_seconds=0)
        running = {item['object_id']: item for item in engine.snapshot()['objects']}
        expected_flow = math.sqrt(40 / ((1 + 40) / 100**2))
        self.assertTrue(running['pump']['state'])
        self.assertAlmostEqual(running['pump']['flow'], expected_flow, places=5)
        self.assertAlmostEqual(running['tank']['inflow_lpm'], expected_flow, places=5)

        engine.exchange({'node_id': 'plc', 'outputs': {'pump-command': False},
                         'output_scan_sequence': 2, 'bridge_request_sequence': 2,
                         'bridge_session_id': 'c' * 32})
        engine.step(fixed_dt_seconds=0)
        stopped = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertFalse(stopped['pump']['state'])
        self.assertAlmostEqual(stopped['pump']['flow'], 0)
        self.assertAlmostEqual(stopped['tank']['inflow_lpm'], 0)
        self.assertAlmostEqual(stopped['tank']['outflow_lpm'], 0)

    def test_gravity_tank_path_requires_head_difference_to_fill_receiver(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'source', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 4, 'initial_level_liters': 500, 'outlet_flow_lpm': 100},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'receiver', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 2, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'source-pipe',
                 'source': {'object_id': 'source', 'port': 'outlet'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-receiver',
                 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'receiver', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        expected_flow = math.sqrt(objects['source']['pressure_kpa'] / (100.0 / 100.0**2))
        self.assertAlmostEqual(objects['source']['outflow_lpm'], expected_flow, places=5)
        self.assertAlmostEqual(objects['pipe']['flow'], expected_flow, places=5)
        self.assertAlmostEqual(objects['receiver']['inflow_lpm'], expected_flow, places=5)
        self.assertAlmostEqual(objects['pipe']['pressure_drop_kpa'],
                               objects['source']['pressure_kpa'], places=5)

    def test_unstable_process_cycle_stops_at_pass_limit_without_claiming_convergence(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True},
                {'object_id': 'mixer', 'type': 'flow_mixer'},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-mixer', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_a'}},
                {'connection_id': 'mixer-feedback', 'source': {'object_id': 'mixer', 'port': 'process_out'},
                 'target': {'object_id': 'mixer', 'port': 'process_in_b'}},
            ],
        }, clock=lambda: self.now)

        self.assertFalse(engine._process_graph_acyclic)
        self.assertFalse(engine._process_converged)
        self.assertEqual(engine._last_process_iterations, len(engine.process_connections) + 1)
        solver = engine.snapshot()["process_solver"]
        self.assertFalse(solver["converged"])
        self.assertEqual(solver["iterations"], solver["iteration_limit"])

    def test_variable_speed_drive_maps_real_setpoint_to_process_flow_and_fault(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'vfd', 'type': 'variable_speed_drive', 'initial_speed_pct': 0,
                 'response_seconds': 1, 'max_flow_lpm': 80},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ],
            'connections': [
                {'connection_id': 'setpoint', 'source': {'kind': 'device', 'node_id': 'plc', 'address': 'DB1.DBD0'},
                 'target': {'kind': 'field', 'object_id': 'vfd', 'port': 'command'}},
            ],
            'process_connections': [
                {'connection_id': 'drive-to-tank', 'source': {'object_id': 'vfd', 'port': 'flow'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        engine.exchange({'node_id': 'plc', 'outputs': {'setpoint': 50.0}})
        self.now = 2
        engine.step()
        self.now = 3
        engine.step()
        self.now = 4
        engine.step()
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(state['vfd']['speed_pct'], 50.0)
        self.assertEqual(state['vfd']['flow'], 40.0)
        self.assertAlmostEqual(state['tank']['volume_liters'], 4 / 3)
        engine.control({'object_id': 'vfd', 'fault': True})
        self.now = 62
        engine.step()
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(state['vfd']['flow'], 0.0)
        self.assertAlmostEqual(state['tank']['volume_liters'], 4 / 3)
        engine.control({'object_id': 'vfd', 'fault': False})
        self.now = 122
        engine.step()
        state = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertEqual(state['vfd']['flow'], 40.0)
        self.assertAlmostEqual(state['tank']['volume_liters'], 4 / 3 + 40)

    def test_modbus_uint16_holding_register_scales_to_vfd_speed(self):
        engine = FieldEngine({
            'objects': [{'object_id': 'vfd', 'type': 'variable_speed_drive', 'max_flow_lpm': 80}],
            'connections': [{
                'connection_id': 'modbus-setpoint',
                'source': {'kind': 'device', 'node_id': 'modbus', 'address': 'holding_register:0'},
                'target': {'kind': 'field', 'object_id': 'vfd', 'port': 'command'},
                'conversion': {'input_min': 0, 'input_max': 65535, 'output_min': 0, 'output_max': 100},
            }],
        }, clock=lambda: self.now)
        engine.exchange({'node_id': 'modbus', 'outputs': {'modbus-setpoint': 32768}})
        self.now = 1
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'vfd')
        self.assertAlmostEqual(state['speed_pct'], 32768 * 100 / 65535)
        self.assertAlmostEqual(state['flow'], 80 * 32768 / 65535)

    def test_tank_leak_is_a_deterministic_process_disturbance(self):
        engine = FieldEngine({
            'objects': [{'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                         'initial_level_liters': 20, 'outlet_flow_lpm': 0, 'leak_flow_lpm': 6}],
            'connections': [], 'process_connections': [],
        }, clock=lambda: self.now)
        self.now = 30
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['leak_lpm'], 6)
        self.assertEqual(state['outflow_lpm'], 6)
        self.assertEqual(state['volume_liters'], 17)
        self.now = 300
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['volume_liters'], 0)
        self.assertEqual(state['value'], 0)
        self.now = 301
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['leak_lpm'], 0)

    def test_tank_demand_can_change_while_running_and_reduces_volume(self):
        engine = FieldEngine({
            'objects': [{'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                         'initial_level_liters': 20, 'outlet_flow_lpm': 0,
                         'leak_flow_lpm': 2, 'demand_flow_lpm': 4}],
            'connections': [], 'process_connections': [],
        }, clock=lambda: self.now)
        self.now = 30
        engine.step()
        engine.snapshot()
        self.assertAlmostEqual(engine.states['tank']['volume_liters'], 17)
        engine.control({'object_id': 'tank', 'demand_flow_lpm': 10})
        self.assertEqual(engine.states['tank']['demand_lpm'], 10)
        engine.step()
        self.assertEqual(engine.states['tank']['effective_demand_lpm'], 10)
        self.now = 60
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['outflow_lpm'], 12)
        self.assertAlmostEqual(state['volume_liters'], 11)
        for value in (-1, True, float('inf')):
            with self.assertRaises(ValueError):
                engine.control({'object_id': 'tank', 'demand_flow_lpm': value})

    def test_tank_leak_can_be_injected_and_restored_while_running(self):
        engine = FieldEngine({
            'objects': [{'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                         'initial_level_liters': 20, 'outlet_flow_lpm': 0},
                        {'object_id': 'valve', 'type': 'valve'}],
            'connections': [], 'process_connections': [],
        }, clock=lambda: self.now)
        engine.control({'object_id': 'tank', 'leak_flow_lpm': 12})
        self.assertEqual(engine.states['tank']['leak_rate_lpm'], 12)
        self.now = 30
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['leak_lpm'], 12)
        self.assertEqual(state['leak_rate_lpm'], 12)
        self.assertAlmostEqual(state['volume_liters'], 14)
        self.now = 1000
        engine.step()
        engine.snapshot()
        self.now = 1001
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['leak_lpm'], 0)
        self.assertEqual(state['leak_rate_lpm'], 12)
        self.assertEqual(state['volume_liters'], 0)
        engine.control({'object_id': 'tank', 'leak_flow_lpm': 0})
        self.assertEqual(engine.states['tank']['leak_rate_lpm'], 0)
        self.now = 1030
        engine.step()
        state = next(item for item in engine.snapshot()['objects'] if item['object_id'] == 'tank')
        self.assertEqual(state['leak_lpm'], 0)
        self.assertEqual(state['leak_rate_lpm'], 0)
        self.assertEqual(state['volume_liters'], 0)
        for value in (-1, True, float('inf')):
            with self.assertRaises(ValueError):
                engine.control({'object_id': 'tank', 'leak_flow_lpm': value})
        with self.assertRaises(ValueError):
            engine.control({'object_id': 'valve', 'leak_flow_lpm': 1})

    def test_hydrostatic_pressure_tracks_tank_level_and_drives_pressure_sensor(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'response_seconds': 0,
                 'flow_min': 0, 'flow_max': 60},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 2, 'initial_level_liters': 500, 'outlet_flow_lpm': 0},
                {'object_id': 'pressure', 'type': 'analog_sensor', 'min_value': 0,
                 'max_value': 30, 'unit': 'kPa', 'simulation': {'mode': 'process'}},
            ],
            'connections': [{
                'connection_id': 'pump-command',
                'source': {'kind': 'device', 'node_id': 'plc', 'address': 'DB1.DBX0.0'},
                'target': {'kind': 'field', 'object_id': 'pump', 'port': 'command'},
            }],
            'process_connections': [
                {'connection_id': 'pump-fill', 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
                {'connection_id': 'pressure-reading', 'source': {'object_id': 'tank', 'port': 'pressure'},
                 'target': {'object_id': 'pressure', 'port': 'measurement'}},
            ],
        }, clock=lambda: self.now)
        self.assertAlmostEqual(engine.states['tank']['pressure_kpa'], 9.80665)
        self.assertAlmostEqual(engine.states['pressure']['value'], 9.80665)
        engine.exchange({'node_id': 'plc', 'outputs': {'pump-command': True}})
        self.now = 60
        engine.step()
        snapshot = engine.snapshot()
        tank = next(item for item in snapshot['objects'] if item['object_id'] == 'tank')
        sensor = next(item for item in snapshot['objects'] if item['object_id'] == 'pressure')
        expected = 9.80665 * 0.53 * 2
        self.assertAlmostEqual(tank['volume_liters'], 530)
        self.assertAlmostEqual(tank['pressure_kpa'], expected)
        self.assertAlmostEqual(sensor['value'], expected)

    def test_flow_sensors_read_their_connected_physical_ports(self):
        engine = FieldEngine({
            "objects": [
                {"object_id": "pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 10, "flow_max": 50},
                {"object_id": "pipe", "type": "pipe", "max_flow_lpm": 20},
                {"object_id": "tank", "type": "tank", "capacity_liters": 100,
                 "initial_level_liters": 50, "outlet_flow_lpm": 10},
                {"object_id": "valve", "type": "valve", "initial_state": True,
                 "response_seconds": 0, "flow_rate_lpm": 30},
                {"object_id": "pipe-meter", "type": "analog_sensor", "unit": "L/min",
                 "min_value": 0, "max_value": 100, "simulation": {"mode": "process"}},
                {"object_id": "tank-meter", "type": "analog_sensor", "unit": "L/min",
                 "min_value": 0, "max_value": 100, "simulation": {"mode": "process"}},
            ],
            "connections": [],
            "process_connections": [
                {"connection_id": "pump-pipe", "source": {"object_id": "pump", "port": "flow"},
                 "target": {"object_id": "pipe", "port": "process_in"}},
                {"connection_id": "pipe-tank", "source": {"object_id": "pipe", "port": "process_out"},
                 "target": {"object_id": "tank", "port": "inlet"}},
                {"connection_id": "pipe-meter", "source": {"object_id": "pipe", "port": "process_out"},
                 "target": {"object_id": "pipe-meter", "port": "measurement"}},
                {"connection_id": "tank-valve", "source": {"object_id": "tank", "port": "outlet"},
                 "target": {"object_id": "valve", "port": "process_in"}},
                {"connection_id": "tank-meter", "source": {"object_id": "tank", "port": "outlet"},
                 "target": {"object_id": "tank-meter", "port": "measurement"}},
            ],
        }, clock=lambda: self.now)

        self.assertEqual(engine.states["pipe"]["flow"], 20)
        self.assertEqual(engine.states["pipe-meter"]["value"], 20)
        self.assertEqual(engine.states["tank"]["flow"], 10)
        self.assertEqual(engine.states["tank-meter"]["value"], 10)
        self.assertTrue(engine._process_graph_acyclic)
        self.assertEqual(engine._last_process_iterations, 1)

    def test_s7_real_command_drives_proportional_valve_and_changes_tank_level(self):
        config={
            'objects':[
                {'object_id':'pump','type':'pump','initial_state':False,'response_seconds':0,'flow_min':0,'flow_max':60,'unit':'L/min'},
                {'object_id':'valve','type':'proportional_valve','initial_opening_pct':0,'response_seconds':0,'flow_rate_lpm':60},
                {'object_id':'tank','type':'tank','capacity_liters':100,'initial_level_liters':0,'outlet_flow_lpm':0},
            ],
            'connections':[
                {'connection_id':'start','source':{'kind':'device','node_id':'plc','address':'DB1.DBX0.0'},'target':{'kind':'field','object_id':'pump','port':'command'}},
                {'connection_id':'setpoint','source':{'kind':'device','node_id':'plc','address':'DB1.DBD2'},'target':{'kind':'field','object_id':'valve','port':'command'}},
            ],
            'process_connections':[
                {'connection_id':'pump-to-valve','source':{'object_id':'pump','port':'flow'},'target':{'object_id':'valve','port':'process_in'}},
                {'connection_id':'valve-to-tank','source':{'object_id':'valve','port':'process_out'},'target':{'object_id':'tank','port':'inlet'}},
            ],
        }
        engine=FieldEngine(config,clock=lambda:self.now)
        engine.exchange({'node_id':'plc','outputs':{'start':True,'setpoint':40.0}})
        engine.step()
        self.assertEqual(engine.states['valve']['opening_pct'],40.0)
        self.assertEqual(engine.states['valve']['flow'],24.0)
        self.now=60
        engine.step()
        snapshot=engine.snapshot()
        self.assertAlmostEqual(snapshot['objects'][2]['volume_liters'],24.0)
        self.assertEqual(snapshot['objects'][2]['value'],24.0)
        with self.assertRaisesRegex(ValueError,'finite percentage'):
            engine.exchange({'node_id':'plc','outputs':{'setpoint':100.1}})
        self.assertEqual(engine.states['valve']['command'],40.0)

    def test_proportional_valve_response_delay_and_fault(self):
        engine=FieldEngine({'objects':[{'object_id':'v','type':'proportional_valve','initial_opening_pct':10,'response_seconds':2,'flow_rate_lpm':50}],'connections':[]},clock=lambda:self.now)
        engine.exchange({'node_id':'plc','outputs':{}})
        # Apply a test-only controller binding so the valve receives its REAL setpoint.
        engine.connections=[{'connection_id':'cmd','source':{'kind':'device','node_id':'plc','address':'DB1.DBD0'},'target':{'kind':'field','object_id':'v','port':'command'}}]
        engine.exchange({'node_id':'plc','outputs':{'cmd':75.0}})
        self.assertEqual(engine.states['v']['opening_pct'],10)
        self.now=2
        engine.step()
        self.assertEqual(engine.snapshot()['objects'][0]['opening_pct'],10)
        self.now=4
        engine.step()
        self.assertEqual(engine.snapshot()['objects'][0]['opening_pct'],75.0)
        engine.control({'object_id':'v','fault':True})
        engine.exchange({'node_id':'plc','outputs':{'cmd':25.0}})
        self.now=8
        engine.step()
        self.assertEqual(engine.snapshot()['objects'][0]['opening_pct'],75.0)

    def test_modbus_uint16_setpoint_scales_to_real_valve_command(self):
        config={
            'objects':[{'object_id':'v','type':'proportional_valve','flow_rate_lpm':40}],
            'connections':[{'connection_id':'cmd','source':{'kind':'device','node_id':'modbus','address':'holding_register:0'},'target':{'kind':'field','object_id':'v','port':'command'},'conversion':{'input_min':0,'input_max':1000,'output_min':0,'output_max':100}}],
        }
        engine=FieldEngine(config,clock=lambda:self.now)
        engine.exchange({'node_id':'modbus','outputs':{'cmd':625}})
        self.assertEqual(engine.states['v']['command'],0)
        engine.step()
        self.assertEqual(engine.states['v']['command'],62.5)
        self.assertEqual(engine.states['v']['opening_pct'],62.5)
        with self.assertRaisesRegex(ValueError,'UINT16 value'):
            engine.exchange({'node_id':'modbus','outputs':{'cmd':True}})
        with self.assertRaisesRegex(ValueError,'UINT16 value'):
            engine.exchange({'node_id':'modbus','outputs':{'cmd':65536}})
        self.assertEqual(engine.states['v']['command'],62.5)

    def test_darcy_weisbach_pipe_geometry_limits_flow_and_reports_pressure_loss(self):
        objects = [
            {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
             'response_seconds': 0, 'flow_rate_lpm': 100,
             'flow_min': 0, 'flow_max': 200,
             'max_head_kpa': 20},
            {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100,
             'loss_model': 'darcy_weisbach', 'diameter_mm': 50,
             'length_m': 200, 'roughness_mm': 0.045},
            {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
             'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
        ]
        connections = [
            {'connection_id': 'pump-pipe',
             'source': {'object_id': 'pump', 'port': 'flow'},
             'target': {'object_id': 'pipe', 'port': 'process_in'}},
            {'connection_id': 'pipe-tank',
             'source': {'object_id': 'pipe', 'port': 'process_out'},
             'target': {'object_id': 'tank', 'port': 'inlet'}},
        ]
        engine = FieldEngine({
            'objects': objects, 'connections': [], 'process_connections': connections,
        }, clock=lambda: self.now)

        expected_flow = solve_reference_flow(
            20, 100,
            lambda flow: reference_darcy_drop(200, 50, 0.045, flow),
        )
        snapshot = {item['object_id']: item for item in engine.snapshot()['objects']}

        self.assertLess(expected_flow, 100)
        self.assertAlmostEqual(snapshot['pump']['flow'], expected_flow, places=5)
        self.assertAlmostEqual(snapshot['pipe']['flow'], expected_flow, places=5)
        self.assertAlmostEqual(snapshot['tank']['inflow_lpm'], expected_flow, places=5)
        self.assertAlmostEqual(snapshot['pipe']['pressure_drop_kpa'], 20, places=5)
        self.assertAlmostEqual(snapshot['pipe']['pressure_kpa'], 0, places=5)

    def test_pipe_elevation_adds_or_recovers_static_head_in_pump_balance(self):
        def run(elevation_change_m, loss_model="nominal"):
            objects = [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_rate_lpm': 100,
                 'flow_min': 0, 'flow_max': 200, 'max_head_kpa': 100},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 80, 'elevation_change_m': elevation_change_m,
                 'loss_model': loss_model, 'diameter_mm': 50,
                 'length_m': 400, 'roughness_mm': 0.045},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ]
            links = [
                {'connection_id': 'pump-pipe',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank',
                 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ]
            engine = FieldEngine({'objects': objects, 'connections': [],
                                  'process_connections': links}, clock=lambda: self.now)
            return {item['object_id']: item for item in engine.snapshot()['objects']}

        specific_weight = 998.2 * 9.80665 / 1000
        rising = run(5)
        expected_rising_flow = math.sqrt((100 - 5 * specific_weight) / (80 / 100**2))
        self.assertAlmostEqual(rising['pump']['flow'], expected_rising_flow, places=5)
        self.assertAlmostEqual(rising['pipe']['pressure_drop_kpa'], 100, places=5)
        self.assertAlmostEqual(rising['pipe']['pressure_kpa'], 0, places=5)

        descending = run(-5)
        self.assertAlmostEqual(descending['pump']['flow'], 100, places=5)
        self.assertAlmostEqual(descending['pipe']['pressure_drop_kpa'],
                               80 - 5 * specific_weight, places=5)
        self.assertAlmostEqual(descending['pipe']['pressure_kpa'],
                               20 + 5 * specific_weight, places=5)

        darcy_rising = run(5, loss_model="darcy_weisbach")
        available_friction_head = 100 - 5 * specific_weight
        expected_darcy_flow = solve_reference_flow(
            available_friction_head, 100,
            lambda flow: reference_darcy_drop(400, 50, 0.045, flow),
        )
        self.assertAlmostEqual(darcy_rising['pump']['flow'], expected_darcy_flow, places=5)
        expected_net_delta = (5 * specific_weight
                              + reference_darcy_drop(400, 50, 0.045, expected_darcy_flow))
        self.assertAlmostEqual(darcy_rising['pipe']['pressure_drop_kpa'], expected_net_delta, places=5)
        self.assertAlmostEqual(darcy_rising['pipe']['pressure_kpa'], 0, places=5)

    def test_pipe_minor_loss_coefficient_limits_flow_and_reports_pressure_drop(self):
        diameter_mm = 50
        coefficient = 1000
        flow_velocity_per_lpm = 1 / (60000 * math.pi * (diameter_mm / 1000) ** 2 / 4)
        k_resistance = coefficient * 998.2 * flow_velocity_per_lpm**2 / 2 / 1000

        def run(loss_model):
            objects = [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_rate_lpm': 200,
                 'flow_min': 0, 'flow_max': 200, 'max_head_kpa': 100},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 200,
                 'pressure_drop_kpa': 0, 'loss_model': loss_model,
                 'minor_loss_coefficient': coefficient, 'diameter_mm': diameter_mm,
                 'length_m': 20, 'roughness_mm': 0.045},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ]
            links = [
                {'connection_id': 'pump-pipe',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-tank',
                 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ]
            engine = FieldEngine({'objects': objects, 'connections': [],
                                  'process_connections': links}, clock=lambda: self.now)
            return {item['object_id']: item for item in engine.snapshot()['objects']}

        nominal = run('nominal')
        expected_nominal_flow = math.sqrt(100 / k_resistance)
        self.assertAlmostEqual(nominal['pump']['flow'], expected_nominal_flow, places=5)
        self.assertAlmostEqual(nominal['pipe']['pressure_drop_kpa'], 100, places=5)
        self.assertAlmostEqual(nominal['tank']['inflow_lpm'], expected_nominal_flow, places=5)

        darcy = run('darcy_weisbach')
        expected_darcy_flow = solve_reference_flow(
            100, 200,
            lambda flow: k_resistance * flow**2
            + reference_darcy_drop(20, diameter_mm, 0.045, flow),
        )
        self.assertAlmostEqual(darcy['pump']['flow'], expected_darcy_flow, places=5)
        self.assertAlmostEqual(darcy['pipe']['pressure_drop_kpa'], 100, places=5)
        self.assertAlmostEqual(darcy['tank']['inflow_lpm'], expected_darcy_flow, places=5)

    def test_darcy_weisbach_series_resistance_and_capacity_limit(self):
        def run(pipe_specs, head_kpa):
            objects = [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 200,
                 'max_head_kpa': head_kpa},
                *[{'object_id': f'pipe-{index}', 'type': 'pipe',
                   'loss_model': 'darcy_weisbach', 'diameter_mm': 50,
                   'roughness_mm': 0.045, **spec}
                  for index, spec in enumerate(pipe_specs)],
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 10000,
                 'height_m': 0, 'initial_level_liters': 0, 'outlet_flow_lpm': 0},
            ]
            links = []
            source_id, source_port = 'pump', 'flow'
            for index in range(len(pipe_specs)):
                target = f'pipe-{index}'
                links.append({'connection_id': f'edge-{index}',
                              'source': {'object_id': source_id, 'port': source_port},
                              'target': {'object_id': target, 'port': 'process_in'}})
                source_id, source_port = target, 'process_out'
            links.append({'connection_id': 'to-tank',
                          'source': {'object_id': source_id, 'port': source_port},
                          'target': {'object_id': 'tank', 'port': 'inlet'}})
            engine = FieldEngine({'objects': objects, 'connections': [],
                                  'process_connections': links}, clock=lambda: self.now)
            return {item['object_id']: item for item in engine.snapshot()['objects']}

        series = run([
            {'max_flow_lpm': 100, 'length_m': 100},
            {'max_flow_lpm': 100, 'length_m': 100},
        ], head_kpa=30)
        expected_series_flow = solve_reference_flow(
            30, 100,
            lambda flow: 2 * reference_darcy_drop(100, 50, 0.045, flow),
        )
        self.assertAlmostEqual(series['pump']['flow'], expected_series_flow, places=5)
        self.assertAlmostEqual(series['pipe-0']['flow'], expected_series_flow, places=5)
        self.assertAlmostEqual(series['pipe-1']['flow'], expected_series_flow, places=5)
        self.assertAlmostEqual(series['pipe-0']['pressure_drop_kpa'], 15, places=5)
        self.assertAlmostEqual(series['pipe-1']['pressure_drop_kpa'], 15, places=5)

        limited = run([{'max_flow_lpm': 50, 'length_m': 200}], head_kpa=20)
        self.assertAlmostEqual(limited['pump']['flow'], 50, places=5)
        self.assertAlmostEqual(limited['pipe-0']['flow'], 50, places=5)
        self.assertAlmostEqual(limited['pipe-0']['pressure_drop_kpa'], 20, places=5)

    def test_darcy_friction_factor_tracks_flow_through_laminar_and_turbulent_ranges(self):
        pipe = {'loss_model': 'darcy_weisbach', 'max_flow_lpm': 100,
                'diameter_mm': 50, 'length_m': 100, 'roughness_mm': 0.045}
        low_flow = 5.0
        high_flow = 100.0
        runtime_low = FieldEngine._darcy_weisbach_pressure_drop(pipe, low_flow)
        runtime_high = FieldEngine._darcy_weisbach_pressure_drop(pipe, high_flow)
        self.assertAlmostEqual(runtime_low, reference_darcy_drop(100, 50, 0.045, low_flow), places=10)
        self.assertAlmostEqual(runtime_high, reference_darcy_drop(100, 50, 0.045, high_flow), places=10)
        self.assertNotAlmostEqual(runtime_low / low_flow**2, runtime_high / high_flow**2, places=8)
        area = math.pi * 0.05**2 / 4
        flow_at_reynolds = lambda reynolds: reynolds * 1.002e-3 * 60000 * area / (998.2 * 0.05)
        for boundary in (2300, 4000):
            flow = flow_at_reynolds(boundary)
            left = FieldEngine._darcy_weisbach_pressure_drop(pipe, flow * (1 - 1e-8))
            at = FieldEngine._darcy_weisbach_pressure_drop(pipe, flow)
            right = FieldEngine._darcy_weisbach_pressure_drop(pipe, flow * (1 + 1e-8))
            self.assertLess(abs(left - right), max(at, 1e-12) * 1e-6)

    def test_tank_overflow_is_accounted_and_conserves_volume(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 20,
                 'max_head_kpa': 20},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 100,
                 'height_m': 2, 'initial_level_liters': 95,
                 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'fill-tank',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)

        for tick in (60, 120):
            self.now = tick
            engine.step()
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        tank = objects['tank']
        self.assertAlmostEqual(tank['volume_liters'], 100)
        self.assertAlmostEqual(tank['overflow_liters'], 15)
        self.assertAlmostEqual(tank['overflow_lpm'], 10)
        self.assertAlmostEqual(tank['volume_liters'] + tank['overflow_liters'], 95 + 20)

    def test_tank_outflow_and_configured_sinks_cannot_exceed_available_volume(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'source', 'type': 'tank', 'capacity_liters': 100,
                 'height_m': 2, 'initial_level_liters': 10,
                 'outlet_flow_lpm': 20, 'leak_flow_lpm': 7,
                 'demand_flow_lpm': 8},
                {'object_id': 'pipe', 'type': 'pipe', 'max_flow_lpm': 100},
                {'object_id': 'receiver', 'type': 'tank', 'capacity_liters': 100,
                 'height_m': 1, 'initial_level_liters': 0,
                 'outlet_flow_lpm': 0},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'source-pipe',
                 'source': {'object_id': 'source', 'port': 'outlet'},
                 'target': {'object_id': 'pipe', 'port': 'process_in'}},
                {'connection_id': 'pipe-receiver',
                 'source': {'object_id': 'pipe', 'port': 'process_out'},
                 'target': {'object_id': 'receiver', 'port': 'inlet'}},
            ],
        }, clock=lambda: self.now)
        self.now = 60
        engine.step()
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertAlmostEqual(objects['source']['volume_liters'], 0)
        self.assertAlmostEqual(objects['source']['outflow_lpm'], 10)
        self.assertAlmostEqual(objects['source']['leak_lpm'] + objects['source']['effective_demand_lpm'], 10)
        self.assertAlmostEqual(objects['pipe']['flow'], 0)
        self.assertAlmostEqual(objects['receiver']['inflow_lpm'], 0)

    def test_nodal_solver_resolves_recirculating_process_without_pump_suction_port(self):
        engine = FieldEngine({
            'objects': [
                {'object_id': 'pump', 'type': 'pump', 'initial_state': True,
                 'response_seconds': 0, 'flow_min': 0, 'flow_max': 100,
                 'max_head_kpa': 100},
                {'object_id': 'feed', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'return', 'type': 'pipe', 'max_flow_lpm': 100,
                 'pressure_drop_kpa': 100},
                {'object_id': 'tank', 'type': 'tank', 'capacity_liters': 1000,
                 'height_m': 2, 'initial_level_liters': 500,
                 'outlet_flow_lpm': 100},
            ],
            'connections': [],
            'process_connections': [
                {'connection_id': 'pump-feed',
                 'source': {'object_id': 'pump', 'port': 'flow'},
                 'target': {'object_id': 'feed', 'port': 'process_in'}},
                {'connection_id': 'feed-tank',
                 'source': {'object_id': 'feed', 'port': 'process_out'},
                 'target': {'object_id': 'tank', 'port': 'inlet'}},
                {'connection_id': 'tank-return',
                 'source': {'object_id': 'tank', 'port': 'outlet'},
                 'target': {'object_id': 'return', 'port': 'process_in'}},
                {'connection_id': 'return-feed',
                 'source': {'object_id': 'return', 'port': 'process_out'},
                 'target': {'object_id': 'feed', 'port': 'process_in'}},
            ],
        }, clock=lambda: self.now)

        self.assertIsNotNone(engine._nodal_runtime_solution)
        objects = {item['object_id']: item for item in engine.snapshot()['objects']}
        self.assertGreater(objects['pump']['flow'], 0)
        self.assertAlmostEqual(objects['feed']['process_in'],
                               objects['feed']['process_out'], places=6)
        self.assertAlmostEqual(objects['tank']['inflow_lpm'],
                               objects['feed']['flow'] + abs(objects['return']['flow']), places=6)
        self.assertAlmostEqual(objects['tank']['outflow_lpm'],
                               max(0.0, objects['return']['flow']), places=6)

        darcy_config = {
            'objects': json.loads(json.dumps(list(engine.objects.values()))),
            'connections': [],
            'process_connections': json.loads(json.dumps(engine.process_connections)),
        }
        next(item for item in darcy_config['objects']
             if item['object_id'] == 'pump')['flow_max'] = 200
        next(item for item in darcy_config['objects']
             if item['object_id'] == 'tank')['outlet_flow_lpm'] = 1000
        next(link for link in darcy_config['process_connections']
             if link['connection_id'] == 'return-feed')['target'] = {
                 'object_id': 'pump', 'port': 'suction'
             }
        for pipe_id, diameter_mm, length_m in (
                ('feed', 40, 60), ('return', 65, 90)):
            pipe = next(item for item in darcy_config['objects']
                        if item['object_id'] == pipe_id)
            pipe.update(max_flow_lpm=1000, loss_model='darcy_weisbach', diameter_mm=diameter_mm,
                        length_m=length_m, roughness_mm=0.045)
        darcy_engine = FieldEngine(darcy_config, clock=lambda: self.now)
        self.assertIsNotNone(darcy_engine._nodal_runtime_solution)
        darcy_objects = {item['object_id']: item
                         for item in darcy_engine.snapshot()['objects']}
        self.assertGreater(darcy_objects['pump']['flow'], 0)
        self.assertAlmostEqual(darcy_objects['feed']['process_in'],
                               darcy_objects['feed']['process_out'], places=5)
        self.assertAlmostEqual(
            darcy_objects['tank']['inflow_lpm'],
            darcy_objects['feed']['flow'],
            places=5,
        )
        self.assertAlmostEqual(
            darcy_objects['tank']['outflow_lpm'],
            darcy_objects['return']['flow'], places=5,
        )
        for pipe_id, diameter_mm, length_m in (
                ('feed', 40, 60), ('return', 65, 90)):
            pipe = darcy_objects[pipe_id]
            expected_drop = reference_darcy_drop(
                length_m, diameter_mm, 0.045, abs(pipe['flow'])
            )
            self.assertAlmostEqual(abs(pipe['pressure_drop_kpa']),
                                   expected_drop, places=5)


if __name__=='__main__':unittest.main()

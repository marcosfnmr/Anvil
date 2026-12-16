import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from field_server import FieldEngine
from process_dynamics import Instrument, approach


class ProcessClockTests(unittest.TestCase):
    def setUp(self):
        self.engine = FieldEngine({"cycle_ms": 100, "objects": [
            {"type": "tank", "object_id": "t", "capacity_liters": 100,
             "initial_level_liters": 60, "demand_flow_lpm": 60, "outlet_flow_lpm": 0},
            {"type": "analog_sensor", "object_id": "s",
             "simulation": {"seed": 3, "noise": 0.1, "gain": 1.1}},
        ]})

    def test_virtual_time_and_reset_repeat_seeded_sample(self):
        e = self.engine
        before = e.snapshot()["objects"]
        with self.assertRaises(ValueError):
            e.control_clock({"action": "step"})
        e.control_clock({"action": "pause"})
        self.assertFalse(e.scheduled_cycle(.1))
        self.assertEqual(e.control_clock({"action": "step"})["seconds"], .1)
        self.assertAlmostEqual(e.states["t"]["volume_liters"], 59.9)
        e.control_clock({"action": "reset"})
        self.assertEqual(before, e.snapshot()["objects"])
        self.assertTrue(e.paused)
        self.assertEqual(e.clock_epoch, 1)
        e.control_clock({"action": "resume"})
        self.assertTrue(e.scheduled_cycle(.1))

    def test_all_rates_preserve_step_size(self):
        for speed in (.1, .5, 1, 2, 5, 10):
            e = self.engine
            start = e.simulated_time
            e.control_clock({"action": "speed", "speed": speed})
            for _ in range(10):
                e.scheduled_cycle(.1)
            self.assertAlmostEqual(e.simulated_time - start, speed)
            self.assertAlmostEqual(e.states["t"]["volume_liters"], 60 - e.simulated_time)
        for bad in (True, 0, -1, 1.5, 500):
            with self.assertRaises(ValueError):
                e.control_clock({"action": "speed", "speed": bad})

    def test_calibration_delay_deadband_and_inertia(self):
        settings = {"gain": 2, "offset": 1, "deadband": 2, "delay_seconds": 1}
        meter = Instrument()
        self.assertEqual([meter.read(raw, settings, t, 0, 100)
                          for t, raw in enumerate((1, 1.1, 2, 3))], [3, 3, 3, 5])
        self.assertAlmostEqual(approach(0, 100, 1, 1), 100 * (1 - math.exp(-1)))

    def test_balance_and_ambient(self):
        e = self.engine
        e.objects["t"].update(ambient_amplitude_c=4, ambient_period_seconds=4)
        e.step(fixed_dt_seconds=1)
        self.assertAlmostEqual(e.states["t"]["ambient_temperature_c"], 24)
        self.assertAlmostEqual(e.snapshot()["balance"]["max_tank_error_liters"], 0)

    def test_s7_timer_tracks_speed_and_consumes_single_steps_once(self):
        import threading
        from field_bridge import FieldBridge
        bridge = FieldBridge({}, threading.Event())
        e = self.engine
        bridge.process_clock = e.control_clock({"action": "speed", "speed": 5})
        self.assertAlmostEqual(bridge.scan_duration(.1), .5)
        bridge.process_clock = e.control_clock({"action": "pause"})
        self.assertIsNone(bridge.scan_duration(.1))
        bridge.process_clock = e.control_clock({"action": "step"})
        self.assertAlmostEqual(bridge.scan_duration(.1), .1)
        self.assertIsNone(bridge.scan_duration(.1))
        self.assertAlmostEqual(bridge.logic_time, .6)

    def test_supply_line_displaces_only_the_volume_moved(self):
        from process_dynamics import ThermalLine
        line = ThermalLine(10, 20)
        self.assertEqual(line.transfer(5, 80), 20)
        self.assertEqual(line.transfer(0, 90), 20)
        self.assertEqual(line.transfer(10, 50), 50)
        self.assertEqual(line.transfer(15, 20), 40)
        self.assertAlmostEqual(sum(v for v, _ in line.parcels), 10)

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from timing import FixedRateCycle, ResponseJitter  # noqa: E402


class AdvancingStopEvent:
    def __init__(self, clock):
        self.clock = clock
        self.waits = []

    def wait(self, timeout):
        self.waits.append(timeout)
        self.clock[0] += timeout


class ResponseJitterTests(unittest.TestCase):
    def test_legacy_deterministic_profile_keeps_its_sequence(self):
        jitter = ResponseJitter(50)
        self.assertEqual([jitter.next_ms() for _ in range(4)], [3, 43, 50, 4])

    def test_uniform_profile_is_bounded_and_seed_reproducible(self):
        first = ResponseJitter(60, seed=17, distribution="uniform")
        second = ResponseJitter(60, seed=17, distribution="uniform")
        values = [first.next_ms() for _ in range(1000)]
        self.assertEqual(values, [second.next_ms() for _ in range(1000)])
        self.assertTrue(all(0 <= value <= 60 for value in values))
        self.assertTrue(any(value == 0 for value in values))
        self.assertTrue(any(value == 60 for value in values))

    def test_normal_profile_is_bounded_reproducible_and_centered(self):
        first = ResponseJitter(60, seed=29, distribution="normal")
        second = ResponseJitter(60, seed=29, distribution="normal")
        values = [first.next_ms() for _ in range(10000)]
        self.assertEqual(values, [second.next_ms() for _ in range(10000)])
        self.assertTrue(all(0 <= value <= 60 for value in values))
        self.assertAlmostEqual(sum(values) / len(values), 30, delta=1)
        self.assertGreater(len(set(values)), 20)

    def test_invalid_distribution_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "unsupported response jitter distribution"):
            ResponseJitter(10, distribution="exponential")

    def test_fixed_rate_cycle_does_not_accumulate_work_duration_as_drift(self):
        clock = [0.0]
        stop = AdvancingStopEvent(clock)
        scheduler = FixedRateCycle(.1, clock=lambda: clock[0])

        for _ in range(3):
            clock[0] += .06
            self.assertEqual(scheduler.wait_next(stop), 0)

        self.assertAlmostEqual(clock[0], .3)
        for wait in stop.waits:
            self.assertAlmostEqual(wait, .04)

    def test_fixed_rate_cycle_skips_expired_slots_instead_of_catching_up(self):
        clock = [0.0]
        stop = AdvancingStopEvent(clock)
        scheduler = FixedRateCycle(.1, clock=lambda: clock[0])
        clock[0] = .25

        self.assertEqual(scheduler.wait_next(stop), 2)
        self.assertEqual(scheduler.missed_cycles, 2)
        self.assertAlmostEqual(stop.waits[0], .05)
        self.assertAlmostEqual(clock[0], .3)
        self.assertEqual(scheduler.wait_next(stop), 0)
        self.assertAlmostEqual(stop.waits[1], .1)

    def test_scan_jitter_is_bounded_seeded_and_added_without_catch_up(self):
        def schedule():
            clock = [0.0]
            stop = AdvancingStopEvent(clock)
            scheduler = FixedRateCycle(.1, clock=lambda: clock[0], jitter_ms=20,
                                       jitter_seed=17, jitter_distribution="uniform")
            for _ in range(5):
                scheduler.wait_next(stop)
            return stop.waits

        first = schedule()
        self.assertEqual(first, schedule())
        self.assertEqual(len(first), 5)
        self.assertTrue(all(.1 <= wait <= .12 for wait in first))

    def test_jittered_cycle_skips_overdue_slot_and_waits_for_next_deadline(self):
        jitter = ResponseJitter(20, seed=17, distribution="uniform")
        first_delay, next_delay = jitter.next_ms(), jitter.next_ms()
        clock = [0.0]
        stop = AdvancingStopEvent(clock)
        scheduler = FixedRateCycle(.1, clock=lambda: clock[0], jitter_ms=20,
                                   jitter_seed=17, jitter_distribution="uniform")
        clock[0] = .1 + first_delay / 1000 + .01

        self.assertEqual(scheduler.wait_next(stop), 1)
        self.assertEqual(scheduler.missed_cycles, 1)
        self.assertAlmostEqual(stop.waits[0], .09 + next_delay / 1000)

    def test_fixed_rate_cycle_rejects_invalid_jitter_bounds(self):
        for jitter in (-1, 10001, True, 1.5):
            with self.subTest(jitter=jitter), self.assertRaisesRegex(ValueError, "cycle jitter"):
                FixedRateCycle(.1, jitter_ms=jitter)

    def test_fixed_rate_cycle_requires_a_finite_positive_period(self):
        for period in (0, -1, float("inf"), float("nan"), True):
            with self.subTest(period=period), self.assertRaisesRegex(ValueError, "finite positive"):
                FixedRateCycle(period)


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import math
import unittest

from hydraulic_solver import HydraulicEdge, HydraulicSolveError, solve_hydraulic_network


class HydraulicNetworkSolverTests(unittest.TestCase):
    def test_constant_head_source_splits_flow_by_parallel_resistance(self) -> None:
        result = solve_hydraulic_network(
            [
                HydraulicEdge("pump", "supply", "header", "pump",
                              max_flow_lpm=100, head_kpa=100),
                HydraulicEdge("wide", "header", "tank", "resistance",
                              max_flow_lpm=100, resistance_kpa_per_lpm2=1),
                HydraulicEdge("narrow", "header", "tank", "resistance",
                              max_flow_lpm=100, resistance_kpa_per_lpm2=4),
            ],
            {"supply": 0, "tank": 0},
        )

        self.assertAlmostEqual(result.flows_lpm["wide"], 10, places=6)
        self.assertAlmostEqual(result.flows_lpm["narrow"], 5, places=6)
        self.assertAlmostEqual(result.flows_lpm["pump"], 15, places=6)
        self.assertAlmostEqual(result.pressures_kpa["header"], 100, places=6)

    def test_quadratic_pump_curve_and_pipe_loss_resolve_one_operating_point(self) -> None:
        result = solve_hydraulic_network(
            [
                HydraulicEdge("pump", "supply", "discharge", "pump",
                              max_flow_lpm=100, head_kpa=100,
                              curve_model="quadratic", rated_flow_lpm=100),
                HydraulicEdge("pipe", "discharge", "tank", "resistance",
                              max_flow_lpm=100, resistance_kpa_per_lpm2=0.01),
            ],
            {"supply": 0, "tank": 0},
        )

        expected = 100 / math.sqrt(2)
        self.assertAlmostEqual(result.flows_lpm["pump"], expected, places=5)
        self.assertAlmostEqual(result.flows_lpm["pipe"], expected, places=5)
        self.assertAlmostEqual(result.pressures_kpa["discharge"], 50, places=5)

    def test_passive_edge_supports_reverse_flow_and_static_head(self) -> None:
        result = solve_hydraulic_network(
            [HydraulicEdge("gravity", "low", "high", "resistance",
                           resistance_kpa_per_lpm2=1)],
            {"low": 0, "high": 10},
        )
        self.assertAlmostEqual(result.flows_lpm["gravity"], -math.sqrt(10), places=6)

        elevated = solve_hydraulic_network(
            [HydraulicEdge("riser", "source", "tank", "resistance",
                           resistance_kpa_per_lpm2=1, static_head_kpa=4)],
            {"source": 10, "tank": 0},
        )
        self.assertAlmostEqual(elevated.flows_lpm["riser"], math.sqrt(6), places=6)

    def test_darcy_edge_uses_flow_dependent_friction_and_local_loss(self) -> None:
        edge = HydraulicEdge(
            "darcy", "source", "tank", "darcy", max_flow_lpm=1000,
            diameter_mm=50, length_m=50, roughness_mm=0.045,
            minor_loss_coefficient=3,
        )
        result = solve_hydraulic_network([edge], {"source": 100, "tank": 0})
        flow = result.flows_lpm["darcy"]
        self.assertGreater(flow, 0)

        area = math.pi * 0.05**2 / 4

        def reference_drop(candidate):
            velocity = candidate / 60000 / area
            reynolds = 998.2 * velocity * 0.05 / 1.002e-3
            relative_roughness = 0.000045 / 0.05
            inverse_sqrt = -1.8 * math.log10(
                (relative_roughness / 3.7) ** 1.11 + 6.9 / reynolds
            )
            turbulent = 1 / inverse_sqrt**2
            laminar = 64 / reynolds
            if reynolds <= 2300:
                factor = laminar
            elif reynolds >= 4000:
                factor = turbulent
            else:
                blend = (reynolds - 2300) / 1700
                factor = laminar * (1 - blend) + turbulent * blend
            return ((factor * 50 / 0.05 + 3) * 998.2 * velocity**2 / 2) / 1000

        low, high = 0.0, 1000.0
        for _ in range(70):
            candidate = (low + high) / 2
            if reference_drop(candidate) < 100:
                low = candidate
            else:
                high = candidate
        self.assertAlmostEqual(flow, (low + high) / 2, places=5)

    def test_hard_flow_capacity_closes_the_network_balance(self) -> None:
        result = solve_hydraulic_network(
            [
                HydraulicEdge("pump", "supply", "header", "pump",
                              max_flow_lpm=100, head_kpa=100),
                HydraulicEdge("limited", "header", "tank", "resistance",
                              max_flow_lpm=5, resistance_kpa_per_lpm2=1),
            ],
            {"supply": 0, "tank": 0},
        )
        self.assertAlmostEqual(result.flows_lpm["limited"], 5, places=7)
        self.assertAlmostEqual(result.flows_lpm["pump"], 5, places=7)
        self.assertAlmostEqual(result.pressures_kpa["header"], 100, places=6)

        closed = solve_hydraulic_network(
            [HydraulicEdge("closed", "source", "tank", "closed",
                           max_flow_lpm=0, min_flow_lpm=0)],
            {"source": 100, "tank": 0},
        )
        self.assertEqual(closed.flows_lpm["closed"], 0)

    def test_active_flow_bounds_follow_the_pressure_residual_direction(self) -> None:
        pump_limited = solve_hydraulic_network(
            [
                HydraulicEdge("pump", "source", "header", "pump",
                              max_flow_lpm=5, head_kpa=100),
                HydraulicEdge("pipe", "header", "tank", "resistance",
                              resistance_kpa_per_lpm2=1),
            ],
            {"source": 0, "tank": 0},
        )
        self.assertAlmostEqual(pump_limited.flows_lpm["pump"], 5, places=6)
        self.assertAlmostEqual(pump_limited.flows_lpm["pipe"], 5, places=6)
        self.assertAlmostEqual(pump_limited.pressures_kpa["header"], 25, places=5)
        self.assertLess(pump_limited.pressures_kpa["header"] - 0, 100)

        below_capacity = solve_hydraulic_network(
            [HydraulicEdge("pipe", "source", "tank", "resistance",
                           max_flow_lpm=5, resistance_kpa_per_lpm2=1)],
            {"source": 10, "tank": 0},
        )
        self.assertAlmostEqual(below_capacity.flows_lpm["pipe"], math.sqrt(10), places=6)

        one_way_at_minimum = solve_hydraulic_network(
            [HydraulicEdge("one-way", "low", "high", "resistance",
                           min_flow_lpm=0, resistance_kpa_per_lpm2=1)],
            {"low": 0, "high": 10},
        )
        self.assertEqual(one_way_at_minimum.flows_lpm["one-way"], 0)

    def test_multiple_parallel_flow_limits_activate_together(self) -> None:
        result = solve_hydraulic_network(
            [
                HydraulicEdge("pump", "source", "header", "pump",
                              max_flow_lpm=23, head_kpa=200),
                HydraulicEdge("branch-a", "header", "tank-a", "darcy",
                              max_flow_lpm=5, diameter_mm=100, length_m=1),
                HydraulicEdge("branch-b", "header", "tank-b", "darcy",
                              max_flow_lpm=7, diameter_mm=100, length_m=1),
                HydraulicEdge("branch-c", "header", "tank-c", "darcy",
                              max_flow_lpm=11, diameter_mm=100, length_m=1),
            ],
            {"source": 0, "tank-a": 0, "tank-b": 0, "tank-c": 0},
        )

        self.assertAlmostEqual(result.flows_lpm["branch-a"], 5, places=6)
        self.assertAlmostEqual(result.flows_lpm["branch-b"], 7, places=6)
        self.assertAlmostEqual(result.flows_lpm["branch-c"], 11, places=6)
        self.assertAlmostEqual(result.flows_lpm["pump"], 23, places=6)
        self.assertAlmostEqual(result.pressures_kpa["header"], 200, places=5)

    def test_invalid_or_underdetermined_networks_fail_explicitly(self) -> None:
        with self.assertRaisesRegex(HydraulicSolveError, "fixed-pressure boundary"):
            solve_hydraulic_network(
                [HydraulicEdge("pipe", "a", "b", "resistance",
                               resistance_kpa_per_lpm2=1)], {},
            )
        with self.assertRaisesRegex(HydraulicSolveError, "positive resistance"):
            solve_hydraulic_network(
                [HydraulicEdge("pipe", "a", "b", "resistance")], {"a": 0, "b": 0},
            )


if __name__ == "__main__":
    unittest.main()

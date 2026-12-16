"""Verify valve flow limits and conservation in an isolated Docker field runtime."""
from __future__ import annotations

import argparse
import json
import time
import uuid

import docker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="anvil/field:rf20-tank-thermal-local")
    args = parser.parse_args()
    client = docker.from_env()
    container = None
    try:
        config = {
            "objects": [
                {"object_id": "closed-pump", "type": "pump", "name": "Closed path pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 80},
                {"object_id": "closed-valve", "type": "valve", "name": "Closed valve",
                 "initial_state": False, "response_seconds": 0, "flow_rate_lpm": 50},
                {"object_id": "closed-tank", "type": "tank", "name": "Closed path tank",
                 "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "loss-pump", "type": "pump", "name": "Valve loss source",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 50},
                {"object_id": "loss-valve", "type": "valve", "name": "Restrictive valve",
                 "initial_state": True, "response_seconds": 0, "flow_rate_lpm": 50,
                 "pressure_drop_kpa": 100},
                {"object_id": "loss-tank", "type": "tank", "name": "Valve loss receiver",
                 "capacity_liters": 1000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "loss-pressure", "type": "analog_sensor", "name": "Valve outlet pressure",
                 "unit": "kPa", "min_value": 0, "max_value": 100,
                 "simulation": {"mode": "process"}},
                {"object_id": "proportional-loss-pump", "type": "pump", "name": "Proportional loss source",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 50},
                {"object_id": "proportional-loss-valve", "type": "proportional_valve",
                 "name": "Restrictive proportional valve", "initial_opening_pct": 50,
                 "response_seconds": 0, "flow_rate_lpm": 50, "pressure_drop_kpa": 100},
                {"object_id": "proportional-loss-tank", "type": "tank", "name": "Proportional loss receiver",
                 "capacity_liters": 1000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "proportional-loss-pressure", "type": "analog_sensor",
                 "name": "Proportional outlet pressure", "unit": "kPa", "min_value": 0,
                 "max_value": 100, "simulation": {"mode": "process"}},
                {"object_id": "proportional-pump", "type": "pump", "name": "Proportional path pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 60},
                {"object_id": "proportional-valve", "type": "proportional_valve",
                 "name": "Proportional valve", "initial_opening_pct": 0,
                 "response_seconds": 0, "flow_rate_lpm": 60},
                {"object_id": "proportional-meter", "type": "analog_sensor", "name": "Proportional flow",
                 "unit": "L/min", "min_value": 0, "max_value": 100,
                 "simulation": {"mode": "process"}},
                {"object_id": "proportional-tank", "type": "tank", "name": "Proportional path tank",
                 "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "branch-pump", "type": "pump", "name": "Parallel branch pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100},
                {"object_id": "open-valve", "type": "valve", "name": "Open branch valve",
                 "initial_state": True, "response_seconds": 0, "flow_rate_lpm": 50},
                {"object_id": "branch-closed-valve", "type": "valve", "name": "Closed branch valve",
                 "initial_state": False, "response_seconds": 0, "flow_rate_lpm": 50},
                {"object_id": "branch-tank-a", "type": "tank", "name": "Open branch tank",
                 "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "branch-tank-b", "type": "tank", "name": "Closed branch tank",
                 "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "disturbance-tank", "type": "tank", "name": "Disturbance tank",
                 "capacity_liters": 100, "initial_level_liters": 20, "outlet_flow_lpm": 0},
                {"object_id": "recirculation-tank", "type": "tank", "name": "Recirculation tank",
                 "capacity_liters": 100, "initial_level_liters": 100, "outlet_flow_lpm": 10},
                {"object_id": "recirculation-valve", "type": "valve", "name": "Recirculation valve",
                 "initial_state": True, "response_seconds": 0, "flow_rate_lpm": 10},
                {"object_id": "merge-pump", "type": "pump", "name": "Merged branch pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100},
                {"object_id": "merge-splitter", "type": "flow_splitter", "name": "Merged branch splitter",
                 "split_ratio_pct": 50},
                {"object_id": "merge-pipe-a", "type": "pipe", "name": "Merged branch A", "max_flow_lpm": 100},
                {"object_id": "merge-pipe-b", "type": "pipe", "name": "Merged branch B", "max_flow_lpm": 100},
                {"object_id": "merge-mixer", "type": "flow_mixer", "name": "Merged branch collector"},
                {"object_id": "merge-outlet", "type": "pipe", "name": "Shared outlet restriction",
                 "max_flow_lpm": 40, "pressure_drop_kpa": 400},
                {"object_id": "merge-tank", "type": "tank", "name": "Merged receiver",
                 "capacity_liters": 1000000000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "source-pump-a", "type": "pump", "name": "Independent source A",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100},
                {"object_id": "source-pump-b", "type": "pump", "name": "Independent source B",
                 "initial_state": True, "response_seconds": 0, "flow_min": 0, "flow_max": 100},
                {"object_id": "source-pipe-a", "type": "pipe", "name": "Independent line A", "max_flow_lpm": 100},
                {"object_id": "source-pipe-b", "type": "pipe", "name": "Independent line B", "max_flow_lpm": 100},
                {"object_id": "source-mixer", "type": "flow_mixer", "name": "Independent sources collector"},
                {"object_id": "source-outlet", "type": "pipe", "name": "Independent sources outlet",
                 "max_flow_lpm": 40, "pressure_drop_kpa": 400},
                {"object_id": "source-tank", "type": "tank", "name": "Independent sources receiver",
                 "capacity_liters": 1000000000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "curve-source-a", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "curve-source-b", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 80,
                 "max_head_kpa": 60, "curve_model": "quadratic"},
                {"object_id": "curve-branch-a", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 20},
                {"object_id": "curve-branch-b", "type": "pipe", "max_flow_lpm": 80,
                 "pressure_drop_kpa": 16},
                {"object_id": "curve-mixer", "type": "flow_mixer"},
                {"object_id": "curve-outlet", "type": "pipe", "max_flow_lpm": 1000,
                 "pressure_drop_kpa": 400},
                {"object_id": "curve-mixer-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
                {"object_id": "mixed-curve-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "mixed-fixed-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 200,
                 "max_head_kpa": 60, "curve_model": "constant_head"},
                {"object_id": "mixed-curve-branch", "type": "pipe", "max_flow_lpm": 25,
                 "pressure_drop_kpa": 20},
                {"object_id": "mixed-fixed-branch", "type": "pipe", "max_flow_lpm": 200,
                 "pressure_drop_kpa": 1000},
                {"object_id": "mixed-mixer", "type": "flow_mixer"},
                {"object_id": "mixed-outlet", "type": "pipe", "max_flow_lpm": 50,
                 "pressure_drop_kpa": 10},
                {"object_id": "mixed-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "static-curve-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "static-curve-pipe", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 20},
                {"object_id": "static-curve-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
                {"object_id": "static-head-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 100},
                {"object_id": "static-head-vfd", "type": "variable_speed_drive",
                 "initial_speed_pct": 100, "max_flow_lpm": 100, "max_head_kpa": 100},
                {"object_id": "static-head-pump-pipe", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 400},
                {"object_id": "static-head-vfd-pipe", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 400},
                {"object_id": "static-head-pump-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
                {"object_id": "static-head-vfd-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
                {"object_id": "parallel-head-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 100},
                {"object_id": "parallel-head-pipe-a", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 400},
                {"object_id": "parallel-head-pipe-b", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 400},
                {"object_id": "parallel-head-tank-a", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "parallel-head-tank-b", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 50, "initial_level_liters": 1000000000, "outlet_flow_lpm": 0},
                {"object_id": "mixed-vfd-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "mixed-vfd-drive", "type": "variable_speed_drive",
                 "initial_speed_pct": 70, "response_seconds": 0,
                 "max_flow_lpm": 100, "max_head_kpa": 100},
                {"object_id": "mixed-vfd-pump-branch", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 20},
                {"object_id": "mixed-vfd-drive-branch", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 100},
                {"object_id": "mixed-vfd-mixer", "type": "flow_mixer"},
                {"object_id": "mixed-vfd-outlet", "type": "pipe", "max_flow_lpm": 1000,
                 "pressure_drop_kpa": 400},
                {"object_id": "mixed-vfd-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
                {"object_id": "chain-pump-a", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 80,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "chain-pump-b", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 60,
                 "max_head_kpa": (71 + 50 * (16 / 60) ** 2) / (1 - (16 / 60) ** 2),
                 "curve_model": "quadratic"},
                {"object_id": "chain-pump-mid", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 60,
                 "max_head_kpa": (50 + 10 * (20 / 60) ** 2) / (1 - (20 / 60) ** 2),
                 "curve_model": "quadratic"},
                {"object_id": "chain-pump-c", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 70,
                 "max_head_kpa": (30 + 30 * (10 / 70) ** 2) / (1 - (10 / 70) ** 2),
                 "curve_model": "quadratic"},
                {"object_id": "chain-branch-a", "type": "pipe", "max_flow_lpm": 24,
                 "pressure_drop_kpa": 20},
                {"object_id": "chain-branch-b", "type": "pipe", "max_flow_lpm": 60,
                 "pressure_drop_kpa": 50},
                {"object_id": "chain-branch-mid", "type": "pipe", "max_flow_lpm": 60,
                 "pressure_drop_kpa": 10},
                {"object_id": "chain-branch-c", "type": "pipe", "max_flow_lpm": 70,
                 "pressure_drop_kpa": 30},
                {"object_id": "chain-mixer-a", "type": "flow_mixer"},
                {"object_id": "chain-interstage", "type": "pipe", "max_flow_lpm": 40,
                 "pressure_drop_kpa": 10},
                {"object_id": "chain-mixer-b", "type": "flow_mixer"},
                {"object_id": "chain-interstage-b", "type": "pipe", "max_flow_lpm": 60,
                 "pressure_drop_kpa": 10},
                {"object_id": "chain-mixer-c", "type": "flow_mixer"},
                {"object_id": "chain-outlet", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 30 / (70 / 100) ** 2},
                {"object_id": "chain-tank", "type": "tank", "capacity_liters": 1000000000,
                 "height_m": 0, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "chain-pressure-sensor-b", "type": "analog_sensor", "unit": "kPa",
                 "min_value": 0, "max_value": 150, "simulation": {"mode": "process"}},
                {"object_id": "chain-pressure-sensor-c", "type": "analog_sensor", "unit": "kPa",
                 "min_value": 0, "max_value": 150, "simulation": {"mode": "process"}},
                {"object_id": "quadratic-split-pump", "type": "pump", "initial_state": True,
                 "response_seconds": 0, "flow_min": 0, "flow_max": 100,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "quadratic-splitter", "type": "flow_splitter", "split_ratio_pct": 50},
                {"object_id": "quadratic-split-pipe-a", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 100},
                {"object_id": "quadratic-split-pipe-b", "type": "pipe", "max_flow_lpm": 100,
                 "pressure_drop_kpa": 100},
                {"object_id": "quadratic-split-tank-a", "type": "tank", "capacity_liters": 1000000,
                 "height_m": 2, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "quadratic-split-tank-b", "type": "tank", "capacity_liters": 1000000,
                 "height_m": 50, "initial_level_liters": 1000000, "outlet_flow_lpm": 0},
                {"object_id": "curve-pump", "type": "pump", "name": "Quadratic curve pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 100, "flow_max": 200,
                 "max_head_kpa": 100, "curve_model": "quadratic"},
                {"object_id": "curve-pipe", "type": "pipe", "name": "Curve test pipe",
                 "max_flow_lpm": 200, "pressure_drop_kpa": 200},
                {"object_id": "curve-tank", "type": "tank", "name": "Curve test receiver",
                 "capacity_liters": 1000000000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "cstr-pump", "type": "pump", "name": "CSTR feed pump",
                 "initial_state": True, "response_seconds": 0, "flow_min": 49, "flow_max": 51},
                {"object_id": "cstr", "type": "reactor", "name": "Ideal CSTR", "volume_liters": 100,
                 "initial_concentration_mg_l": 100, "feed_concentration_mg_l": 0,
                 "reaction_rate_per_min": 0.2},
                {"object_id": "cstr-tank", "type": "tank", "name": "CSTR receiver",
                 "capacity_liters": 1000, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                {"object_id": "cstr-meter", "type": "analog_sensor", "name": "CSTR concentration",
                 "unit": "mg/L", "min_value": 0, "max_value": 100,
                 "simulation": {"mode": "process"}},
                {"object_id": "thermal-tank", "type": "tank", "name": "Thermal vessel",
                 "capacity_liters": 500, "initial_level_liters": 100,
                 "outlet_flow_lpm": 0, "leak_flow_lpm": 0, "demand_flow_lpm": 0,
                 "initial_temperature_c": 80, "ambient_temperature_c": 20,
                 "feed_temperature_c": 30, "heat_loss_rate_per_min": 0.1},
                {"object_id": "temperature-meter", "type": "analog_sensor", "name": "Tank temperature",
                 "unit": "°C", "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
                {"object_id": "heater", "type": "heater", "name": "Tank heater",
                 "max_power_kw": 10, "response_seconds": 0},
                {"object_id": "heater-tank", "type": "tank", "name": "Heated vessel",
                 "capacity_liters": 100, "initial_level_liters": 100,
                 "initial_temperature_c": 20, "feed_temperature_c": 20,
                 "ambient_temperature_c": 20, "heat_loss_rate_per_min": 0,
                 "outlet_flow_lpm": 0},
                {"object_id": "heater-temperature", "type": "analog_sensor", "name": "Heated vessel temperature",
                 "unit": "°C", "min_value": -273.15, "max_value": 1000,
                 "simulation": {"mode": "process"}},
            ],
            "connections": [
                {"connection_id": "open-command", "source": {"kind": "device", "node_id": "smoke", "address": "Q0.0"},
                 "target": {"kind": "field", "object_id": "closed-valve", "port": "command"}},
                {"connection_id": "proportional-command", "source": {"kind": "device", "node_id": "smoke", "address": "QD2"},
                 "target": {"kind": "field", "object_id": "proportional-valve", "port": "command"}},
                {"connection_id": "blocked-branch-command", "source": {"kind": "device", "node_id": "smoke", "address": "Q0.1"},
                 "target": {"kind": "field", "object_id": "branch-closed-valve", "port": "command"}},
                {"connection_id": "heater-command", "source": {"kind": "device", "node_id": "smoke", "address": "Q0.2"},
                 "target": {"kind": "field", "object_id": "heater", "port": "command"}},
                {"connection_id": "heater-power", "source": {"kind": "field", "object_id": "heater", "port": "heat"},
                 "target": {"kind": "device", "node_id": "smoke", "address": "ID2"}},
            ],
            "process_connections": [
                {"connection_id": "loss-pump-valve", "source": {"object_id": "loss-pump", "port": "flow"},
                 "target": {"object_id": "loss-valve", "port": "process_in"}},
                {"connection_id": "loss-valve-tank", "source": {"object_id": "loss-valve", "port": "process_out"},
                 "target": {"object_id": "loss-tank", "port": "inlet"}},
                {"connection_id": "loss-valve-pressure", "source": {"object_id": "loss-valve", "port": "pressure"},
                 "target": {"object_id": "loss-pressure", "port": "measurement"}},
                {"connection_id": "proportional-loss-pump-valve",
                 "source": {"object_id": "proportional-loss-pump", "port": "flow"},
                 "target": {"object_id": "proportional-loss-valve", "port": "process_in"}},
                {"connection_id": "proportional-loss-valve-tank",
                 "source": {"object_id": "proportional-loss-valve", "port": "process_out"},
                 "target": {"object_id": "proportional-loss-tank", "port": "inlet"}},
                {"connection_id": "proportional-loss-valve-pressure",
                 "source": {"object_id": "proportional-loss-valve", "port": "pressure"},
                 "target": {"object_id": "proportional-loss-pressure", "port": "measurement"}},
                {"connection_id": "closed-pump-valve", "source": {"object_id": "closed-pump", "port": "flow"},
                 "target": {"object_id": "closed-valve", "port": "process_in"}},
                {"connection_id": "closed-valve-tank", "source": {"object_id": "closed-valve", "port": "process_out"},
                 "target": {"object_id": "closed-tank", "port": "inlet"}},
                {"connection_id": "proportional-pump-valve", "source": {"object_id": "proportional-pump", "port": "flow"},
                 "target": {"object_id": "proportional-valve", "port": "process_in"}},
                {"connection_id": "proportional-valve-tank", "source": {"object_id": "proportional-valve", "port": "process_out"},
                 "target": {"object_id": "proportional-tank", "port": "inlet"}},
                {"connection_id": "proportional-flow-reading", "source": {"object_id": "proportional-pump", "port": "flow"},
                 "target": {"object_id": "proportional-meter", "port": "measurement"}},
                {"connection_id": "branch-pump-open", "source": {"object_id": "branch-pump", "port": "flow"},
                 "target": {"object_id": "open-valve", "port": "process_in"}},
                {"connection_id": "branch-pump-closed", "source": {"object_id": "branch-pump", "port": "flow"},
                 "target": {"object_id": "branch-closed-valve", "port": "process_in"}},
                {"connection_id": "open-valve-tank", "source": {"object_id": "open-valve", "port": "process_out"},
                 "target": {"object_id": "branch-tank-a", "port": "inlet"}},
                {"connection_id": "closed-valve-tank", "source": {"object_id": "branch-closed-valve", "port": "process_out"},
                 "target": {"object_id": "branch-tank-b", "port": "inlet"}},
                {"connection_id": "recirculation-tank-valve", "source": {"object_id": "recirculation-tank", "port": "outlet"},
                 "target": {"object_id": "recirculation-valve", "port": "process_in"}},
                {"connection_id": "recirculation-valve-tank", "source": {"object_id": "recirculation-valve", "port": "process_out"},
                 "target": {"object_id": "recirculation-tank", "port": "inlet"}},
                {"connection_id": "merge-pump-splitter", "source": {"object_id": "merge-pump", "port": "flow"},
                 "target": {"object_id": "merge-splitter", "port": "process_in"}},
                {"connection_id": "merge-split-a", "source": {"object_id": "merge-splitter", "port": "process_out_a"},
                 "target": {"object_id": "merge-pipe-a", "port": "process_in"}},
                {"connection_id": "merge-split-b", "source": {"object_id": "merge-splitter", "port": "process_out_b"},
                 "target": {"object_id": "merge-pipe-b", "port": "process_in"}},
                {"connection_id": "merge-a-mixer", "source": {"object_id": "merge-pipe-a", "port": "process_out"},
                 "target": {"object_id": "merge-mixer", "port": "process_in_a"}},
                {"connection_id": "merge-b-mixer", "source": {"object_id": "merge-pipe-b", "port": "process_out"},
                 "target": {"object_id": "merge-mixer", "port": "process_in_b"}},
                {"connection_id": "merge-mixer-outlet", "source": {"object_id": "merge-mixer", "port": "process_out"},
                 "target": {"object_id": "merge-outlet", "port": "process_in"}},
                {"connection_id": "merge-outlet-tank", "source": {"object_id": "merge-outlet", "port": "process_out"},
                 "target": {"object_id": "merge-tank", "port": "inlet"}},
                {"connection_id": "source-a-feed", "source": {"object_id": "source-pump-a", "port": "flow"},
                 "target": {"object_id": "source-pipe-a", "port": "process_in"}},
                {"connection_id": "source-b-feed", "source": {"object_id": "source-pump-b", "port": "flow"},
                 "target": {"object_id": "source-pipe-b", "port": "process_in"}},
                {"connection_id": "source-a-mix", "source": {"object_id": "source-pipe-a", "port": "process_out"},
                 "target": {"object_id": "source-mixer", "port": "process_in_a"}},
                {"connection_id": "source-b-mix", "source": {"object_id": "source-pipe-b", "port": "process_out"},
                 "target": {"object_id": "source-mixer", "port": "process_in_b"}},
                {"connection_id": "source-mix-outlet", "source": {"object_id": "source-mixer", "port": "process_out"},
                 "target": {"object_id": "source-outlet", "port": "process_in"}},
                {"connection_id": "source-outlet-tank", "source": {"object_id": "source-outlet", "port": "process_out"},
                 "target": {"object_id": "source-tank", "port": "inlet"}},
                {"connection_id": "curve-source-a-branch", "source": {"object_id": "curve-source-a", "port": "flow"},
                 "target": {"object_id": "curve-branch-a", "port": "process_in"}},
                {"connection_id": "curve-source-b-branch", "source": {"object_id": "curve-source-b", "port": "flow"},
                 "target": {"object_id": "curve-branch-b", "port": "process_in"}},
                {"connection_id": "curve-branch-a-mixer", "source": {"object_id": "curve-branch-a", "port": "process_out"},
                 "target": {"object_id": "curve-mixer", "port": "process_in_a"}},
                {"connection_id": "curve-branch-b-mixer", "source": {"object_id": "curve-branch-b", "port": "process_out"},
                 "target": {"object_id": "curve-mixer", "port": "process_in_b"}},
                {"connection_id": "curve-mixer-outlet", "source": {"object_id": "curve-mixer", "port": "process_out"},
                 "target": {"object_id": "curve-outlet", "port": "process_in"}},
                {"connection_id": "curve-outlet-tank", "source": {"object_id": "curve-outlet", "port": "process_out"},
                 "target": {"object_id": "curve-mixer-tank", "port": "inlet"}},
                {"connection_id": "mixed-curve-feed", "source": {"object_id": "mixed-curve-pump", "port": "flow"},
                 "target": {"object_id": "mixed-curve-branch", "port": "process_in"}},
                {"connection_id": "mixed-fixed-feed", "source": {"object_id": "mixed-fixed-pump", "port": "flow"},
                 "target": {"object_id": "mixed-fixed-branch", "port": "process_in"}},
                {"connection_id": "mixed-curve-merge", "source": {"object_id": "mixed-curve-branch", "port": "process_out"},
                 "target": {"object_id": "mixed-mixer", "port": "process_in_a"}},
                {"connection_id": "mixed-fixed-merge", "source": {"object_id": "mixed-fixed-branch", "port": "process_out"},
                 "target": {"object_id": "mixed-mixer", "port": "process_in_b"}},
                {"connection_id": "mixed-mixer-outlet", "source": {"object_id": "mixed-mixer", "port": "process_out"},
                 "target": {"object_id": "mixed-outlet", "port": "process_in"}},
                {"connection_id": "mixed-outlet-tank", "source": {"object_id": "mixed-outlet", "port": "process_out"},
                 "target": {"object_id": "mixed-tank", "port": "inlet"}},
                {"connection_id": "static-curve-feed", "source": {"object_id": "static-curve-pump", "port": "flow"},
                 "target": {"object_id": "static-curve-pipe", "port": "process_in"}},
                {"connection_id": "static-curve-tank-link", "source": {"object_id": "static-curve-pipe", "port": "process_out"},
                 "target": {"object_id": "static-curve-tank", "port": "inlet"}},
                {"connection_id": "static-head-pump-feed", "source": {"object_id": "static-head-pump", "port": "flow"},
                 "target": {"object_id": "static-head-pump-pipe", "port": "process_in"}},
                {"connection_id": "static-head-pump-tank-link", "source": {"object_id": "static-head-pump-pipe", "port": "process_out"},
                 "target": {"object_id": "static-head-pump-tank", "port": "inlet"}},
                {"connection_id": "static-head-vfd-feed", "source": {"object_id": "static-head-vfd", "port": "flow"},
                 "target": {"object_id": "static-head-vfd-pipe", "port": "process_in"}},
                {"connection_id": "static-head-vfd-tank-link", "source": {"object_id": "static-head-vfd-pipe", "port": "process_out"},
                 "target": {"object_id": "static-head-vfd-tank", "port": "inlet"}},
                {"connection_id": "parallel-head-pump-a", "source": {"object_id": "parallel-head-pump", "port": "flow"},
                 "target": {"object_id": "parallel-head-pipe-a", "port": "process_in"}},
                {"connection_id": "parallel-head-pump-b", "source": {"object_id": "parallel-head-pump", "port": "flow"},
                 "target": {"object_id": "parallel-head-pipe-b", "port": "process_in"}},
                {"connection_id": "parallel-head-tank-a", "source": {"object_id": "parallel-head-pipe-a", "port": "process_out"},
                 "target": {"object_id": "parallel-head-tank-a", "port": "inlet"}},
                {"connection_id": "parallel-head-tank-b", "source": {"object_id": "parallel-head-pipe-b", "port": "process_out"},
                 "target": {"object_id": "parallel-head-tank-b", "port": "inlet"}},
                {"connection_id": "mixed-vfd-pump-feed", "source": {"object_id": "mixed-vfd-pump", "port": "flow"},
                 "target": {"object_id": "mixed-vfd-pump-branch", "port": "process_in"}},
                {"connection_id": "mixed-vfd-drive-feed", "source": {"object_id": "mixed-vfd-drive", "port": "flow"},
                 "target": {"object_id": "mixed-vfd-drive-branch", "port": "process_in"}},
                {"connection_id": "mixed-vfd-pump-mix", "source": {"object_id": "mixed-vfd-pump-branch", "port": "process_out"},
                 "target": {"object_id": "mixed-vfd-mixer", "port": "process_in_a"}},
                {"connection_id": "mixed-vfd-drive-mix", "source": {"object_id": "mixed-vfd-drive-branch", "port": "process_out"},
                 "target": {"object_id": "mixed-vfd-mixer", "port": "process_in_b"}},
                {"connection_id": "mixed-vfd-mix-outlet", "source": {"object_id": "mixed-vfd-mixer", "port": "process_out"},
                 "target": {"object_id": "mixed-vfd-outlet", "port": "process_in"}},
                {"connection_id": "mixed-vfd-outlet-tank", "source": {"object_id": "mixed-vfd-outlet", "port": "process_out"},
                 "target": {"object_id": "mixed-vfd-tank", "port": "inlet"}},
                {"connection_id": "chain-a-feed", "source": {"object_id": "chain-pump-a", "port": "flow"},
                 "target": {"object_id": "chain-branch-a", "port": "process_in"}},
                {"connection_id": "chain-b-feed", "source": {"object_id": "chain-pump-b", "port": "flow"},
                 "target": {"object_id": "chain-branch-b", "port": "process_in"}},
                {"connection_id": "chain-c-feed", "source": {"object_id": "chain-pump-c", "port": "flow"},
                 "target": {"object_id": "chain-branch-c", "port": "process_in"}},
                {"connection_id": "chain-mid-feed", "source": {"object_id": "chain-pump-mid", "port": "flow"},
                 "target": {"object_id": "chain-branch-mid", "port": "process_in"}},
                {"connection_id": "chain-a-mix", "source": {"object_id": "chain-branch-a", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-a", "port": "process_in_a"}},
                {"connection_id": "chain-b-mix", "source": {"object_id": "chain-branch-b", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-a", "port": "process_in_b"}},
                {"connection_id": "chain-mix-a-interstage", "source": {"object_id": "chain-mixer-a", "port": "process_out"},
                 "target": {"object_id": "chain-interstage", "port": "process_in"}},
                {"connection_id": "chain-interstage-mix-b", "source": {"object_id": "chain-interstage", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-b", "port": "process_in_a"}},
                {"connection_id": "chain-mid-mix", "source": {"object_id": "chain-branch-mid", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-b", "port": "process_in_b"}},
                {"connection_id": "chain-mix-b-interstage", "source": {"object_id": "chain-mixer-b", "port": "process_out"},
                 "target": {"object_id": "chain-interstage-b", "port": "process_in"}},
                {"connection_id": "chain-interstage-b-mix-c", "source": {"object_id": "chain-interstage-b", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-c", "port": "process_in_a"}},
                {"connection_id": "chain-c-mix", "source": {"object_id": "chain-branch-c", "port": "process_out"},
                 "target": {"object_id": "chain-mixer-c", "port": "process_in_b"}},
                {"connection_id": "chain-mix-c-outlet", "source": {"object_id": "chain-mixer-c", "port": "process_out"},
                 "target": {"object_id": "chain-outlet", "port": "process_in"}},
                {"connection_id": "chain-outlet-tank", "source": {"object_id": "chain-outlet", "port": "process_out"},
                 "target": {"object_id": "chain-tank", "port": "inlet"}},
                {"connection_id": "chain-pressure-tap-b", "source": {"object_id": "chain-interstage", "port": "pressure"},
                 "target": {"object_id": "chain-pressure-sensor-b", "port": "measurement"}},
                {"connection_id": "chain-pressure-tap-c", "source": {"object_id": "chain-interstage-b", "port": "pressure"},
                 "target": {"object_id": "chain-pressure-sensor-c", "port": "measurement"}},
                {"connection_id": "quadratic-split-feed", "source": {"object_id": "quadratic-split-pump", "port": "flow"},
                 "target": {"object_id": "quadratic-splitter", "port": "process_in"}},
                {"connection_id": "quadratic-split-a", "source": {"object_id": "quadratic-splitter", "port": "process_out_a"},
                 "target": {"object_id": "quadratic-split-pipe-a", "port": "process_in"}},
                {"connection_id": "quadratic-split-b", "source": {"object_id": "quadratic-splitter", "port": "process_out_b"},
                 "target": {"object_id": "quadratic-split-pipe-b", "port": "process_in"}},
                {"connection_id": "quadratic-split-a-tank", "source": {"object_id": "quadratic-split-pipe-a", "port": "process_out"},
                 "target": {"object_id": "quadratic-split-tank-a", "port": "inlet"}},
                {"connection_id": "quadratic-split-b-tank", "source": {"object_id": "quadratic-split-pipe-b", "port": "process_out"},
                 "target": {"object_id": "quadratic-split-tank-b", "port": "inlet"}},
                {"connection_id": "curve-pump-pipe", "source": {"object_id": "curve-pump", "port": "flow"},
                 "target": {"object_id": "curve-pipe", "port": "process_in"}},
                {"connection_id": "curve-pipe-tank", "source": {"object_id": "curve-pipe", "port": "process_out"},
                 "target": {"object_id": "curve-tank", "port": "inlet"}},
                {"connection_id": "cstr-feed", "source": {"object_id": "cstr-pump", "port": "flow"},
                 "target": {"object_id": "cstr", "port": "process_in"}},
                {"connection_id": "cstr-product", "source": {"object_id": "cstr", "port": "process_out"},
                 "target": {"object_id": "cstr-tank", "port": "inlet"}},
                {"connection_id": "cstr-analysis", "source": {"object_id": "cstr", "port": "concentration"},
                 "target": {"object_id": "cstr-meter", "port": "measurement"}},
                {"connection_id": "thermal-measurement", "source": {"object_id": "thermal-tank", "port": "temperature"},
                 "target": {"object_id": "temperature-meter", "port": "measurement"}},
                {"connection_id": "heater-thermal-link", "source": {"object_id": "heater", "port": "heat"},
                 "target": {"object_id": "heater-tank", "port": "heat_input"}},
                {"connection_id": "heater-temperature-measurement", "source": {"object_id": "heater-tank", "port": "temperature"},
                 "target": {"object_id": "heater-temperature", "port": "measurement"}},
            ],
        }
        container = client.containers.run(
            args.image, detach=True, network_mode="none",
            name=f"anvil-field-valve-smoke-{uuid.uuid4().hex[:10]}",
            environment={"FIELD_CONFIG": json.dumps(config)},
        )
        script = r'''import json, math, time, urllib.request
base = "http://127.0.0.1:8765"
def request(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(base + path, data=data,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2) as response:
        return json.load(response)
deadline = time.monotonic() + 15
while True:
    try:
        request("/snapshot")
        break
    except OSError:
        if time.monotonic() >= deadline:
            raise
        time.sleep(.1)
def snapshot():
    return request("/snapshot")
def objects():
    return {item["object_id"]: item for item in snapshot()["objects"]}
def control(object_id, payload):
    payload = {"object_id": object_id, **payload}
    data = json.dumps(payload).encode()
    req = urllib.request.Request(base + "/control", data=data,
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=2) as response:
        return json.load(response)
initial_snapshot = snapshot()
solver = initial_snapshot["process_solver"]
assert solver["mode"] == "iterative" and solver["converged"] is True, solver
assert 1 <= solver["iterations"] <= solver["iteration_limit"], solver
state = {item["object_id"]: item for item in initial_snapshot["objects"]}
assert state["closed-pump"]["flow"] == 0, state["closed-pump"]
assert state["closed-valve"]["flow"] == 0, state["closed-valve"]
assert state["closed-tank"]["inflow_lpm"] == 0, state["closed-tank"]
assert abs(state["loss-pump"]["flow"] - (50 ** 0.5) * 5) < 1e-6, state["loss-pump"]
assert abs(state["loss-valve"]["pressure_drop_kpa"] - 50) < 1e-6, state["loss-valve"]
assert state["loss-pressure"]["value"] == state["loss-valve"]["pressure_kpa"], state["loss-pressure"]
assert state["proportional-loss-valve"]["flow"] == 25, state["proportional-loss-valve"]
assert state["proportional-loss-valve"]["pressure_drop_kpa"] == 25, state["proportional-loss-valve"]
assert state["proportional-loss-tank"]["inflow_lpm"] == 25, state["proportional-loss-tank"]
assert state["proportional-loss-pressure"]["value"] == 25, state["proportional-loss-pressure"]
control("branch-closed-valve", {"fault": True})
request("/exchange", {"node_id": "smoke", "outputs": {
    "open-command": True, "proportional-command": 40.0,
    "blocked-branch-command": True}})
deadline = time.monotonic() + 5
while True:
    state = objects()
    if state["closed-valve"]["state"] and state["proportional-valve"]["opening_pct"] == 40:
        break
    if time.monotonic() >= deadline:
        raise AssertionError({"reason": "field runtime did not apply PLC command before timeout",
                              "closed-valve": state["closed-valve"],
                              "proportional-valve": state["proportional-valve"]})
    time.sleep(.02)
assert state["closed-pump"]["flow"] == 40, state["closed-pump"]
assert state["closed-valve"]["flow"] == 40, state["closed-valve"]
assert state["closed-tank"]["inflow_lpm"] == 40, state["closed-tank"]
for key in ("proportional-pump", "proportional-valve", "proportional-tank"):
    assert abs(state[key]["flow"] - 24) < 1e-6 if key != "proportional-tank" else abs(state[key]["inflow_lpm"] - 24) < 1e-6, state[key]
assert state["proportional-meter"]["value"] == 24, state["proportional-meter"]
assert state["branch-pump"]["flow"] == 50, state["branch-pump"]
assert state["open-valve"]["flow"] == 50, state["open-valve"]
assert state["branch-closed-valve"]["process_in"] == 0, state["branch-closed-valve"]
assert state["branch-closed-valve"]["fault"] is True, state["branch-closed-valve"]
assert state["branch-closed-valve"]["state"] is False, state["branch-closed-valve"]
assert state["branch-tank-a"]["inflow_lpm"] == 50, state["branch-tank-a"]
assert state["branch-tank-b"]["inflow_lpm"] == 0, state["branch-tank-b"]
assert state["recirculation-tank"]["inflow_lpm"] == 10, state["recirculation-tank"]
assert state["recirculation-tank"]["outflow_lpm"] == 10, state["recirculation-tank"]
assert abs(state["recirculation-tank"]["volume_liters"] - 100) < 1e-6, state["recirculation-tank"]
assert abs(state["merge-pump"]["flow"] - 20) < 1e-6, state["merge-pump"]
assert abs(state["merge-splitter"]["process_out_a"] - 10) < 1e-6, state["merge-splitter"]
assert abs(state["merge-splitter"]["process_out_b"] - 10) < 1e-6, state["merge-splitter"]
assert abs(state["merge-mixer"]["flow"] - 20) < 1e-6, state["merge-mixer"]
assert abs(state["merge-outlet"]["flow"] - 20) < 1e-6, state["merge-outlet"]
assert abs(state["merge-tank"]["inflow_lpm"] - 20) < 1e-6, state["merge-tank"]
assert abs(state["source-pump-a"]["flow"] - 10) < 1e-6, state["source-pump-a"]
assert abs(state["source-pump-b"]["flow"] - 10) < 1e-6, state["source-pump-b"]
assert abs(state["source-mixer"]["process_in_a"] - 10) < 1e-6, state["source-mixer"]
assert abs(state["source-mixer"]["process_in_b"] - 10) < 1e-6, state["source-mixer"]
assert abs(state["source-mixer"]["flow"] - 20) < 1e-6, state["source-mixer"]
assert abs(state["source-outlet"]["flow"] - 20) < 1e-6, state["source-outlet"]
assert abs(state["source-outlet"]["pressure_drop_kpa"] - 100) < 1e-6, state["source-outlet"]
assert abs(state["source-tank"]["inflow_lpm"] - 20) < 1e-6, state["source-tank"]
# Unequal quadratic curves and branch losses meet at one shared header pressure.
branch_ra, branch_rb, tail_r = 20 / 100**2, 16 / 80**2, 400 / 1000**2
def branch_q(head, rated, resistance, pressure):
    return min(rated, math.sqrt(max(0, head - pressure) / (head / rated**2 + resistance)))
lo, hi = 0.0, 100.0
for _ in range(60):
    candidate = (lo + hi) / 2
    total = branch_q(100, 100, branch_ra, candidate) + branch_q(60, 80, branch_rb, candidate)
    if 9.80665 + tail_r * total**2 > candidate:
        lo = candidate
    else:
        hi = candidate
header_pressure = (lo + hi) / 2
expected_curve_a = branch_q(100, 100, branch_ra, header_pressure)
expected_curve_b = branch_q(60, 80, branch_rb, header_pressure)
expected_curve_total = expected_curve_a + expected_curve_b
assert abs(state["curve-source-a"]["flow"] - expected_curve_a) < 1e-5, state["curve-source-a"]
assert abs(state["curve-source-b"]["flow"] - expected_curve_b) < 1e-5, state["curve-source-b"]
assert abs(state["curve-mixer"]["pressure_kpa"] - header_pressure) < 1e-6, state["curve-mixer"]
assert abs(state["curve-branch-a"]["pressure_kpa"] - header_pressure) < 1e-6, state["curve-branch-a"]
assert abs(state["curve-branch-b"]["pressure_kpa"] - header_pressure) < 1e-6, state["curve-branch-b"]
assert abs(state["curve-mixer-tank"]["inflow_lpm"] - expected_curve_total) < 1e-5, state["curve-mixer-tank"]
assert abs(state["curve-mixer-tank"]["pressure_kpa"] - 9.80665) < 1e-6, state["curve-mixer-tank"]
assert abs(state["curve-outlet"]["pressure_drop_kpa"]
           - (header_pressure - 9.80665)) < 1e-6, state["curve-outlet"]
# A constant-head pump and a quadratic-curve pump converge at one shared header.
mixed_ra, mixed_rb, mixed_tail_r = 20 / 25**2, 1000 / 200**2, 10 / 50**2
def mixed_flows(pressure):
    curve = math.sqrt(max(0, 100 - pressure) / (100 / 100**2 + mixed_ra))
    fixed = math.sqrt(max(0, 60 - pressure) / mixed_rb)
    return min(25.0, curve), min(200.0, fixed)
lo, hi = 0.0, 100.0
for _ in range(60):
    candidate = (lo + hi) / 2
    curve, fixed = mixed_flows(candidate)
    if curve + fixed > 50.0:
        lo = candidate
    else:
        hi = candidate
mixed_pressure = (lo + hi) / 2
mixed_curve_flow, mixed_fixed_flow = mixed_flows(mixed_pressure)
assert abs(state["mixed-curve-pump"]["flow"] - mixed_curve_flow) < 1e-5, state["mixed-curve-pump"]
assert abs(state["mixed-fixed-pump"]["flow"] - mixed_fixed_flow) < 1e-5, state["mixed-fixed-pump"]
assert abs(state["mixed-mixer"]["pressure_kpa"] - mixed_pressure) < 1e-6, state["mixed-mixer"]
assert abs(state["mixed-curve-branch"]["pressure_kpa"] - mixed_pressure) < 1e-6, state["mixed-curve-branch"]
assert abs(state["mixed-curve-branch"]["flow"] - 25.0) < 1e-6, state["mixed-curve-branch"]
assert abs(state["mixed-curve-branch"]["pressure_drop_kpa"]
           - (state["mixed-curve-pump"]["pressure_kpa"] - mixed_pressure)) < 1e-5, state["mixed-curve-branch"]
assert abs(state["mixed-fixed-branch"]["pressure_kpa"] - mixed_pressure) < 1e-6, state["mixed-fixed-branch"]
assert abs(mixed_curve_flow + mixed_fixed_flow - 50.0) < 1e-5
assert abs(state["mixed-tank"]["inflow_lpm"] - 50.0) < 1e-5, state["mixed-tank"]
assert abs(state["mixed-outlet"]["flow"] - 50.0) < 1e-5, state["mixed-outlet"]
assert abs(state["mixed-outlet"]["pressure_drop_kpa"]
           - mixed_pressure) < 1e-5, state["mixed-outlet"]
# A quadratic pump and a 70% VFD converge at one shared header with distinct branch losses.
mixed_vfd_ra, mixed_vfd_rb, mixed_vfd_tail_r = 20 / 100**2, 100 / 100**2, 400 / 1000**2
mixed_vfd_head = 100 * .7**2
def mixed_vfd_flows(pressure):
    pump = math.sqrt(max(0, 100 - pressure) / (100 / 100**2 + mixed_vfd_ra))
    drive = math.sqrt(max(0, mixed_vfd_head - pressure) / mixed_vfd_rb)
    return min(100.0, pump), min(70.0, drive)
lo, hi = 0.0, 100.0
for _ in range(60):
    candidate = (lo + hi) / 2
    pump, drive = mixed_vfd_flows(candidate)
    if 9.80665 + mixed_vfd_tail_r * (pump + drive)**2 > candidate:
        lo = candidate
    else:
        hi = candidate
mixed_vfd_pressure = (lo + hi) / 2
mixed_vfd_pump_flow, mixed_vfd_flow = mixed_vfd_flows(mixed_vfd_pressure)
for key, expected in (("mixed-vfd-pump", mixed_vfd_pump_flow),
                      ("mixed-vfd-drive", mixed_vfd_flow),
                      ("mixed-vfd-pump-branch", mixed_vfd_pump_flow),
                      ("mixed-vfd-drive-branch", mixed_vfd_flow)):
    assert abs(state[key]["flow"] - expected) < 1e-5, state[key]
for key in ("mixed-vfd-mixer", "mixed-vfd-pump-branch", "mixed-vfd-drive-branch"):
    assert abs(state[key]["pressure_kpa"] - mixed_vfd_pressure) < 1e-5, state[key]
assert abs(state["mixed-vfd-tank"]["inflow_lpm"] - mixed_vfd_pump_flow - mixed_vfd_flow) < 1e-5, state["mixed-vfd-tank"]
assert abs(state["mixed-vfd-tank"]["pressure_kpa"] - 9.80665) < 1e-5, state["mixed-vfd-tank"]
assert abs(state["mixed-vfd-outlet"]["pressure_drop_kpa"]
           - (mixed_vfd_pressure - 9.80665)) < 1e-5, state["mixed-vfd-outlet"]
# Four pumps share one operating point across three serial collectors whose
# two interstage pipes are both at their capacity limits.
chain_ra, chain_rb = 20 / 24**2, 50 / 60**2
chain_rmid, chain_rc = 10 / 60**2, 30 / 70**2
chain_mid_r, chain_mid_b_r = 10 / 40**2, 10 / 60**2
chain_tail_r = (30 / (70 / 100) ** 2) / 100**2
chain_pump_b_head = (71 + 50 * (16 / 60) ** 2) / (1 - (16 / 60) ** 2)
chain_pump_mid_head = (50 + 10 * (20 / 60) ** 2) / (1 - (20 / 60) ** 2)
chain_pump_c_head = (30 + 30 * (10 / 70) ** 2) / (1 - (10 / 70) ** 2)
chain_flow_a, chain_flow_b, chain_flow_mid, chain_flow_c = 24.0, 16.0, 20.0, 10.0
chain_pressure_a, chain_pressure_b, chain_pressure_c = 71.0, 50.0, 30.0
chain_total = chain_flow_a + chain_flow_b + chain_flow_mid + chain_flow_c
assert abs(chain_pressure_a - chain_pressure_b - chain_mid_r * 40.0**2 - 11.0) < 1e-8
assert abs(chain_pressure_b - chain_pressure_c - chain_mid_b_r * 60.0**2 - 10.0) < 1e-8
assert abs(chain_pump_mid_head
           - (chain_pressure_b + (chain_pump_mid_head / 60**2 + chain_rmid)
              * chain_flow_mid**2)) < 1e-8
lo, hi = 0.0, 100.0
for _ in range(70):
    candidate_pressure_a = (lo + hi) / 2
    upstream_a = min(24.0, math.sqrt(max(0, 100 - candidate_pressure_a)
                                     / (100 / 80**2 + chain_ra)))
    upstream_b = min(60.0, math.sqrt(max(0, chain_pump_b_head - candidate_pressure_a)
                                     / (chain_pump_b_head / 60**2 + chain_rb)))
    if upstream_a + upstream_b > 40.0:
        lo = candidate_pressure_a
    else:
        hi = candidate_pressure_a
# The active constraints define the intended references directly. Confirm the
# configured curves produce the exact source flows at the shared pressures.
chain_pressure_a = (lo + hi) / 2
chain_pressure_b = 50.0
chain_pressure_c = 30.0
for key, expected in (("chain-pump-a", chain_flow_a), ("chain-pump-b", chain_flow_b),
                      ("chain-pump-mid", chain_flow_mid), ("chain-pump-c", chain_flow_c),
                      ("chain-tank", chain_total)):
    actual = state[key]["inflow_lpm"] if key == "chain-tank" else state[key]["flow"]
    assert abs(actual - expected) < 1e-5, state[key]
assert abs(state["chain-mixer-a"]["pressure_kpa"] - chain_pressure_a) < 1e-5, state["chain-mixer-a"]
assert abs(state["chain-mixer-b"]["pressure_kpa"] - chain_pressure_b) < 1e-5, state["chain-mixer-b"]
assert abs(state["chain-mixer-c"]["pressure_kpa"] - chain_pressure_c) < 1e-5, state["chain-mixer-c"]
assert abs(state["chain-interstage"]["pressure_drop_kpa"]
           - (chain_pressure_a - chain_pressure_b)) < 1e-5, state["chain-interstage"]
assert abs(state["chain-interstage"]["flow"] - 40.0) < 1e-5, state["chain-interstage"]
assert state["chain-interstage"]["pressure_drop_kpa"] > chain_mid_r * 40.0**2
assert abs(state["chain-interstage"]["pressure_in_kpa"] - chain_pressure_a) < 1e-5, state["chain-interstage"]
assert abs(state["chain-interstage"]["pressure_kpa"] - chain_pressure_b) < 1e-5, state["chain-interstage"]
assert abs(state["chain-interstage-b"]["pressure_drop_kpa"]
           - (chain_pressure_b - chain_pressure_c)) < 1e-5, state["chain-interstage-b"]
assert abs(state["chain-interstage-b"]["flow"] - 60.0) < 1e-5, state["chain-interstage-b"]
assert state["chain-interstage-b"]["pressure_drop_kpa"] > chain_mid_b_r * 60.0**2
assert abs(state["chain-interstage-b"]["pressure_in_kpa"] - chain_pressure_b) < 1e-5, state["chain-interstage-b"]
assert abs(state["chain-interstage-b"]["pressure_kpa"] - chain_pressure_c) < 1e-5, state["chain-interstage-b"]
assert abs(state["chain-pressure-sensor-b"]["value"] - chain_pressure_b) < 1e-5, state["chain-pressure-sensor-b"]
assert abs(state["chain-pressure-sensor-c"]["value"] - chain_pressure_c) < 1e-5, state["chain-pressure-sensor-c"]
assert abs(state["chain-outlet"]["flow"] - chain_total) < 1e-5, state["chain-outlet"]
assert abs(state["chain-outlet"]["pressure_drop_kpa"]
           - chain_pressure_c) < 1e-5, state["chain-outlet"]
assert abs(state["chain-branch-a"]["flow"] - 24.0) < 1e-6, state["chain-branch-a"]
assert abs(state["chain-branch-a"]["pressure_kpa"] - chain_pressure_a) < 1e-5, state["chain-branch-a"]
assert abs(state["chain-branch-a"]["pressure_drop_kpa"]
           - (state["chain-pump-a"]["pressure_kpa"] - chain_pressure_a)) < 1e-5, state["chain-branch-a"]
static_curve_flow = math.sqrt((100 - 9.80665) / (100 / 100**2 + 20 / 100**2))
assert abs(state["static-curve-pump"]["flow"] - static_curve_flow) < 1e-5, state["static-curve-pump"]
assert abs(state["static-curve-pipe"]["flow"] - static_curve_flow) < 1e-5, state["static-curve-pipe"]
assert abs(state["static-curve-pipe"]["pressure_kpa"] - 9.80665) < 1e-6, state["static-curve-pipe"]
assert abs(state["static-curve-tank"]["inflow_lpm"] - static_curve_flow) < 1e-5, state["static-curve-tank"]
constant_static_flow = math.sqrt((100 - 9.80665) / (400 / 100**2))
for prefix in ("static-head-pump", "static-head-vfd"):
    assert abs(state[prefix]["flow"] - constant_static_flow) < 1e-5, state[prefix]
    assert abs(state[prefix + "-pipe"]["flow"] - constant_static_flow) < 1e-5, state[prefix + "-pipe"]
    assert abs(state[prefix + "-pipe"]["pressure_kpa"] - 9.80665) < 1e-6, state[prefix + "-pipe"]
    assert abs(state[prefix + "-tank"]["inflow_lpm"] - constant_static_flow) < 1e-5, state[prefix + "-tank"]
assert state["parallel-head-tank-b"]["pressure_kpa"] > 100, state["parallel-head-tank-b"]
assert state["parallel-head-pipe-b"]["flow"] == 0, state["parallel-head-pipe-b"]
assert state["parallel-head-tank-b"]["inflow_lpm"] == 0, state["parallel-head-tank-b"]
assert state["parallel-head-pipe-a"]["flow"] > 0, state["parallel-head-pipe-a"]
assert abs(state["parallel-head-pipe-a"]["flow"]
           - state["parallel-head-tank-a"]["inflow_lpm"]) < 1e-6, state["parallel-head-tank-a"]
assert state["quadratic-split-tank-b"]["pressure_kpa"] > 100, state["quadratic-split-tank-b"]
assert state["quadratic-split-pump"]["flow"] > 0, state["quadratic-split-pump"]
assert abs(state["quadratic-splitter"]["process_out_a"]
           - state["quadratic-split-pump"]["flow"]) < 1e-5, state["quadratic-splitter"]
assert state["quadratic-splitter"]["process_out_b"] == 0, state["quadratic-splitter"]
assert abs(state["quadratic-split-tank-a"]["inflow_lpm"]
           - state["quadratic-split-pump"]["flow"]) < 1e-5, state["quadratic-split-tank-a"]
assert state["quadratic-split-tank-b"]["inflow_lpm"] == 0, state["quadratic-split-tank-b"]
assert abs(state["quadratic-split-pump"]["pressure_kpa"]
           - state["quadratic-split-pipe-a"]["pressure_drop_kpa"]) < 1e-5, state["quadratic-split-pump"]
curve_flow = math.sqrt(100 / (200 / 200**2 + 100 / 200**2))
assert abs(state["curve-pump"]["flow"] - curve_flow) < 1e-6, state["curve-pump"]
assert abs(state["curve-pipe"]["flow"] - curve_flow) < 1e-6, state["curve-pipe"]
assert abs(state["curve-pump"]["pressure_kpa"] - 100 * (1 - (curve_flow / 200)**2)) < 1e-6, state["curve-pump"]
assert abs(state["curve-pipe"]["pressure_drop_kpa"] - state["curve-pump"]["pressure_kpa"]) < 1e-6, state["curve-pipe"]
assert abs(state["curve-tank"]["inflow_lpm"] - curve_flow) < 1e-6, state["curve-tank"]
assert state["cstr-pump"]["flow"] == 50, state["cstr-pump"]
assert state["cstr"]["process_in"] == state["cstr"]["process_out"] == 50, state["cstr"]
assert state["cstr-tank"]["inflow_lpm"] == 50, state["cstr-tank"]
assert 0 <= state["cstr"]["concentration_mg_l"] <= 100, state["cstr"]
assert state["cstr-meter"]["value"] == state["cstr"]["concentration_mg_l"], state["cstr-meter"]
assert 20 < state["thermal-tank"]["temperature_c"] < 80, state["thermal-tank"]
assert state["temperature-meter"]["value"] == state["thermal-tank"]["temperature_c"], state["temperature-meter"]
assert state["heater"]["heat_kw"] == 0, state["heater"]
assert state["heater-tank"]["temperature_c"] == 20, state["heater-tank"]
heater_frame = request("/exchange", {"node_id": "smoke", "outputs": {"heater-command": True}})
time.sleep(1.0)
state = objects()
assert state["heater"]["state"] is True and state["heater"]["heat_kw"] == 10, state["heater"]
assert state["heater-tank"]["temperature_c"] > 20.01, state["heater-tank"]
assert state["heater-temperature"]["value"] == state["heater-tank"]["temperature_c"], state["heater-temperature"]
assert heater_frame["inputs"]["heater-power"] == 0
heater_frame = request("/exchange", {"node_id": "smoke", "outputs": {"heater-command": True}})
assert heater_frame["inputs"]["heater-power"] == 10, heater_frame
initial = state["disturbance-tank"]["volume_liters"]
control("disturbance-tank", {"leak_flow_lpm": 60})
time.sleep(1.1)
state = objects()["disturbance-tank"]
assert state["leak_rate_lpm"] == 60 and state["leak_lpm"] == 60, state
assert state["volume_liters"] < initial, state
control("disturbance-tank", {"leak_flow_lpm": 0})
time.sleep(.5)
state = objects()["disturbance-tank"]
assert state["leak_rate_lpm"] == 0 and state["leak_lpm"] == 0, state
assert state["volume_liters"] <= initial and state["volume_liters"] >= initial - 2, state
control("branch-closed-valve", {"fault": False})
time.sleep(.2)
state = objects()
assert state["branch-closed-valve"]["state"] is True, state["branch-closed-valve"]
assert state["branch-tank-b"]["inflow_lpm"] > 0, state["branch-tank-b"]
print("PASS: valve jam/restore and proportional flow, sensor tap, stable recirculation, shared capacity after a collector, common-pressure quadratic, constant-head/quadratic, quadratic/VFD, and serial collector-chain pumps, static tank pressure against quadratic/constant-head pumps and VFDs, unreachable parallel receiver head and quadratic-pump splitter rerouting, ideal CSTR concentration/flow, tank thermal decay, PLC-commanded heater power and measurement, and leak inject/restore pass")
'''
        result = container.exec_run(["python", "-c", script], demux=True)
        output = b"".join(part or b"" for part in result.output).decode(errors="replace")
        if result.exit_code != 0:
            raise AssertionError(output[-4000:])
        print(output.strip())
        return 0
    finally:
        if container is not None:
            container.remove(force=True)
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

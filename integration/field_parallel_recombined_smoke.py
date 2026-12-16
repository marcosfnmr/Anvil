"""Verify pressure-balanced Darcy branches in an isolated field runtime."""
from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

import docker
from docker.errors import ImageNotFound, NotFound

ROOT = Path(__file__).resolve().parents[1]


def scenario(quadratic: bool = False, limited_branch: bool = False) -> dict:
    pump = {"object_id": "pump", "type": "pump", "initial_state": True,
            "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 100}
    if quadratic:
        pump["curve_model"] = "quadratic"
    objects = [
        pump,
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 5 if limited_branch else 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 30,
         "length_m": 50, "roughness_mm": 0.045},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 70,
         "length_m": 80, "roughness_mm": 0.045},
        {"object_id": "mixer", "type": "flow_mixer",
         "pressure_drop_kpa": 5, "reference_flow_lpm": 50},
        {"object_id": "tail-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 400},
        {"object_id": "tank", "type": "tank", "capacity_liters": 100000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ]
    links = [
        ("pump-a", "pump", "flow", "pipe-a", "process_in"),
        ("pump-b", "pump", "flow", "pipe-b", "process_in"),
        ("a-mixer", "pipe-a", "process_out", "mixer", "process_in_a"),
        ("b-mixer", "pipe-b", "process_out", "mixer", "process_in_b"),
        ("mixer-tail", "mixer", "process_out", "tail-pipe", "process_in"),
        ("tail-tank", "tail-pipe", "process_out", "tank", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def pressure_balanced_scenario(quadratic: bool = False) -> dict:
    pump = {"object_id": "pump", "type": "pump", "initial_state": True,
            "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 150}
    if quadratic:
        pump["curve_model"] = "quadratic"
    objects = [
        pump,
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 100},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 100},
        {"object_id": "mixer", "type": "flow_mixer",
         "pressure_drop_kpa": 5, "reference_flow_lpm": 50},
        {"object_id": "splitter", "type": "flow_splitter", "split_mode": "pressure_balanced"},
        {"object_id": "tail-a", "type": "pipe", "max_flow_lpm": 30,
         "pressure_drop_kpa": 100},
        {"object_id": "tail-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 2000},
        {"object_id": "tank-a", "type": "tank", "capacity_liters": 1000000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "tank-b", "type": "tank", "capacity_liters": 1000000,
         "height_m": 10, "initial_level_liters": 500000, "outlet_flow_lpm": 0},
    ]
    links = [
        ("pump-a", "pump", "flow", "pipe-a", "process_in"),
        ("pump-b", "pump", "flow", "pipe-b", "process_in"),
        ("a-mixer", "pipe-a", "process_out", "mixer", "process_in_a"),
        ("b-mixer", "pipe-b", "process_out", "mixer", "process_in_b"),
        ("mixer-splitter", "mixer", "process_out", "splitter", "process_in"),
        ("split-a", "splitter", "process_out_a", "tail-a", "process_in"),
        ("split-b", "splitter", "process_out_b", "tail-b", "process_in"),
        ("tail-a-tank", "tail-a", "process_out", "tank-a", "inlet"),
        ("tail-b-tank", "tail-b", "process_out", "tank-b", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def direct_parallel_scenario() -> dict:
    objects = [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 100},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 60,
         "pressure_drop_kpa": 100},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 60,
         "pressure_drop_kpa": 400},
        {"object_id": "tank-a", "type": "tank", "capacity_liters": 1000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "tank-b", "type": "tank", "capacity_liters": 1000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ]
    links = [
        ("pump-a", "pump", "flow", "pipe-a", "process_in"),
        ("pump-b", "pump", "flow", "pipe-b", "process_in"),
        ("a-tank", "pipe-a", "process_out", "tank-a", "inlet"),
        ("b-tank", "pipe-b", "process_out", "tank-b", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def unreachable_receiver_scenario() -> dict:
    config = direct_parallel_scenario()
    receiver = next(item for item in config["objects"] if item["object_id"] == "tank-b")
    receiver.update({"height_m": 50, "initial_level_liters": receiver["capacity_liters"]})
    config["objects"].extend([
        {"object_id": "pipe-c", "type": "pipe", "max_flow_lpm": 60,
         "pressure_drop_kpa": 400},
        {"object_id": "tank-c", "type": "tank", "capacity_liters": 1000,
         "height_m": 75, "initial_level_liters": 1000, "outlet_flow_lpm": 0},
    ])
    config["process_connections"].extend([
        {"connection_id": "pump-c",
         "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe-c", "port": "process_in"}},
        {"connection_id": "c-tank",
         "source": {"object_id": "pipe-c", "port": "process_out"},
         "target": {"object_id": "tank-c", "port": "inlet"}},
    ])
    return config


def suction_parallel_scenario() -> dict:
    objects = [
        {"object_id": "source", "type": "tank", "capacity_liters": 10000,
         "height_m": 2, "initial_level_liters": 10000, "outlet_flow_lpm": 100},
        {"object_id": "suction", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 1},
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200,
         "max_head_kpa": 20},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 100},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 400},
        {"object_id": "tank-a", "type": "tank", "capacity_liters": 100000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "tank-b", "type": "tank", "capacity_liters": 100000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ]
    links = [
        ("source-suction", "source", "outlet", "suction", "process_in"),
        ("suction-pump", "suction", "process_out", "pump", "suction"),
        ("pump-a", "pump", "flow", "pipe-a", "process_in"),
        ("pump-b", "pump", "flow", "pipe-b", "process_in"),
        ("a-tank", "pipe-a", "process_out", "tank-a", "inlet"),
        ("b-tank", "pipe-b", "process_out", "tank-b", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def darcy_recirculation_scenario() -> dict:
    objects = [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200,
         "max_head_kpa": 100},
        {"object_id": "feed", "type": "pipe", "max_flow_lpm": 1000,
         "loss_model": "darcy_weisbach", "diameter_mm": 40,
         "length_m": 60, "roughness_mm": 0.045},
        {"object_id": "return", "type": "pipe", "max_flow_lpm": 1000,
         "loss_model": "darcy_weisbach", "diameter_mm": 65,
         "length_m": 90, "roughness_mm": 0.045},
        {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
         "height_m": 2, "initial_level_liters": 500, "outlet_flow_lpm": 1000},
    ]
    links = [
        ("pump-feed", "pump", "flow", "feed", "process_in"),
        ("feed-tank", "feed", "process_out", "tank", "inlet"),
        ("tank-return", "tank", "outlet", "return", "process_in"),
        ("return-suction", "return", "process_out", "pump", "suction"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def shared_tank_pump_suction_scenario() -> dict:
    objects = [
        {"object_id": "source", "type": "tank", "capacity_liters": 100000,
         "height_m": 2, "initial_level_liters": 100000, "outlet_flow_lpm": 100},
        {"object_id": "pump-a", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100,
         "max_head_kpa": 100},
        {"object_id": "pump-b", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100,
         "max_head_kpa": 150},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 500},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 500},
        *[{"object_id": f"tank-{letter}", "type": "tank",
           "capacity_liters": 100000, "initial_level_liters": 0,
           "outlet_flow_lpm": 0} for letter in ("a", "b")],
    ]
    links = [
        ("source-pump-a", "source", "outlet", "pump-a", "suction"),
        ("source-pump-b", "source", "outlet", "pump-b", "suction"),
        ("pump-a-pipe-a", "pump-a", "flow", "pipe-a", "process_in"),
        ("pump-b-pipe-b", "pump-b", "flow", "pipe-b", "process_in"),
        ("pipe-a-tank-a", "pipe-a", "process_out", "tank-a", "inlet"),
        ("pipe-b-tank-b", "pipe-b", "process_out", "tank-b", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def multiple_active_bounds_scenario() -> dict:
    objects = [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 46,
         "max_head_kpa": 200, "curve_model": "quadratic"},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 5,
         "loss_model": "darcy_weisbach", "diameter_mm": 100,
         "length_m": 1, "roughness_mm": 0.045},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 7,
         "loss_model": "darcy_weisbach", "diameter_mm": 100,
         "length_m": 1, "roughness_mm": 0.045},
        {"object_id": "pipe-c", "type": "pipe", "max_flow_lpm": 11,
         "loss_model": "darcy_weisbach", "diameter_mm": 100,
         "length_m": 1, "roughness_mm": 0.045},
        *[{"object_id": f"tank-{letter}", "type": "tank",
           "capacity_liters": 100000, "initial_level_liters": 0,
           "outlet_flow_lpm": 0} for letter in ("a", "b", "c")],
    ]
    links = [(f"pump-{letter}", "pump", "flow", f"pipe-{letter}", "process_in")
             for letter in ("a", "b", "c")]
    links += [(f"{letter}-tank", f"pipe-{letter}", "process_out",
               f"tank-{letter}", "inlet") for letter in ("a", "b", "c")]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def darcy_minor_loss_parallel_scenario() -> dict:
    objects = [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200,
         "max_head_kpa": 100},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 1000,
         "loss_model": "darcy_weisbach", "diameter_mm": 30, "length_m": 50,
         "roughness_mm": 0.045, "minor_loss_coefficient": 20},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 1000,
         "loss_model": "darcy_weisbach", "diameter_mm": 70, "length_m": 80,
         "roughness_mm": 0.045},
        *[{"object_id": f"tank-{letter}", "type": "tank",
           "capacity_liters": 100000, "initial_level_liters": 0,
           "outlet_flow_lpm": 0} for letter in ("a", "b")],
        *[{"object_id": f"pressure-sensor-{letter}", "type": "analog_sensor",
           "unit": "kPa", "min_value": 0, "max_value": 150,
           "simulation": {"mode": "process"}} for letter in ("a", "b")],
    ]
    links = [
        ("pump-a", "pump", "flow", "pipe-a", "process_in"),
        ("pump-b", "pump", "flow", "pipe-b", "process_in"),
        ("a-tank", "pipe-a", "process_out", "tank-a", "inlet"),
        ("b-tank", "pipe-b", "process_out", "tank-b", "inlet"),
        ("a-pressure", "pipe-a", "pressure", "pressure-sensor-a", "measurement"),
        ("b-pressure", "pipe-b", "pressure", "pressure-sensor-b", "measurement"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


def multiple_source_pressure_balanced_scenario() -> dict:
    objects = [
        {"object_id": "pump-a", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100,
         "max_head_kpa": 180, "curve_model": "quadratic"},
        {"object_id": "pump-b", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 150},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 25},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 25},
        {"object_id": "mixer", "type": "flow_mixer",
         "pressure_drop_kpa": 2, "reference_flow_lpm": 100},
        {"object_id": "splitter", "type": "flow_splitter", "split_mode": "pressure_balanced"},
        {"object_id": "tail-a", "type": "pipe", "max_flow_lpm": 30,
         "pressure_drop_kpa": 100},
        {"object_id": "tail-b", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 2000},
        {"object_id": "tank-a", "type": "tank", "capacity_liters": 1000000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "tank-b", "type": "tank", "capacity_liters": 1000000,
         "height_m": 10, "initial_level_liters": 500000, "outlet_flow_lpm": 0},
    ]
    links = [
        ("pump-a-pipe", "pump-a", "flow", "pipe-a", "process_in"),
        ("pump-b-pipe", "pump-b", "flow", "pipe-b", "process_in"),
        ("pipe-a-mixer", "pipe-a", "process_out", "mixer", "process_in_a"),
        ("pipe-b-mixer", "pipe-b", "process_out", "mixer", "process_in_b"),
        ("mixer-splitter", "mixer", "process_out", "splitter", "process_in"),
        ("split-a-tail", "splitter", "process_out_a", "tail-a", "process_in"),
        ("split-b-tail", "splitter", "process_out_b", "tail-b", "process_in"),
        ("tail-a-tank", "tail-a", "process_out", "tank-a", "inlet"),
        ("tail-b-tank", "tail-b", "process_out", "tank-b", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


VERIFY = '''import json,math,sys,urllib.request
s=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot"))
o={x["object_id"]:x for x in s["objects"]}
mode=sys.argv[1]
if mode == "direct-parallel":
 a,b=o["pipe-a"]["flow"],o["pipe-b"]["flow"]
 assert math.isclose(a,100/3,abs_tol=1e-2),(a,b)
 assert math.isclose(b,50/3,abs_tol=1e-2),(a,b)
 assert math.isclose(o["pump"]["flow"],a+b,abs_tol=1e-6),o["pump"]
 assert math.isclose(o["tank-a"]["inflow_lpm"],a,abs_tol=1e-6),o["tank-a"]
 assert math.isclose(o["tank-b"]["inflow_lpm"],b,abs_tol=1e-6),o["tank-b"]
 assert math.isclose(o["pipe-a"]["pressure_in_kpa"],o["pipe-b"]["pressure_in_kpa"],abs_tol=1e-5),o
 print(json.dumps({"pipe_a_flow_lpm":a,"pipe_b_flow_lpm":b,"pump_flow_lpm":o["pump"]["flow"],"common_header_pressure_kpa":o["pipe-a"]["pressure_in_kpa"]}))
 raise SystemExit(0)
if mode == "unreachable-receiver":
 a,b,c=o["pipe-a"]["flow"],o["pipe-b"]["flow"],o["pipe-c"]["flow"]
 assert a > 0 and math.isclose(b,0,abs_tol=1e-7) and math.isclose(c,0,abs_tol=1e-7),o
 assert math.isclose(o["pump"]["flow"],a,abs_tol=1e-6),o
 assert math.isclose(o["tank-a"]["inflow_lpm"],a,abs_tol=1e-6),o["tank-a"]
 assert math.isclose(o["tank-b"]["inflow_lpm"],0,abs_tol=1e-7),o["tank-b"]
 assert math.isclose(o["tank-c"]["inflow_lpm"],0,abs_tol=1e-7),o["tank-c"]
 assert o["tank-b"]["pressure_kpa"] > o["pump"]["pressure_kpa"],o
 assert o["tank-c"]["pressure_kpa"] > o["tank-b"]["pressure_kpa"],o
 print(json.dumps({"reachable_branch_flow_lpm":a,"unreachable_branch_flows_lpm":[b,c],"pump_flow_lpm":o["pump"]["flow"],"receiver_backpressures_kpa":[o["tank-b"]["pressure_kpa"],o["tank-c"]["pressure_kpa"]]}))
 raise SystemExit(0)
if mode == "suction-parallel":
 flow=o["pump"]["flow"]
 assert flow > 0,(o["pump"],o["suction"])
 assert math.isclose(o["source"]["outflow_lpm"],flow,abs_tol=1e-6),o["source"]
 assert math.isclose(o["suction"]["flow"],flow,abs_tol=1e-6),o["suction"]
 assert math.isclose(o["pump"]["suction_flow_lpm"],flow,abs_tol=1e-6),o["pump"]
 assert math.isclose(o["tank-a"]["inflow_lpm"]+o["tank-b"]["inflow_lpm"],flow,abs_tol=1e-6),o
 assert math.isclose(o["pump"]["pressure_kpa"],20,abs_tol=1e-5),o["pump"]
 assert math.isclose(o["pump"]["suction_pressure_kpa"],o["source"]["pressure_kpa"]-o["suction"]["pressure_drop_kpa"],abs_tol=1e-2),o
 print(json.dumps({"suction_flow_lpm":flow,"source_outflow_lpm":o["source"]["outflow_lpm"],"pump_head_kpa":o["pump"]["pressure_kpa"],"tank_inflows_lpm":[o["tank-a"]["inflow_lpm"],o["tank-b"]["inflow_lpm"]]}))
 raise SystemExit(0)
if mode == "darcy-recirculation":
 flow=o["pump"]["flow"]
 assert flow > 0,(o["pump"],o["feed"],o["return"])
 assert math.isclose(o["feed"]["flow"],flow,abs_tol=1e-5),o["feed"]
 assert math.isclose(o["return"]["flow"],o["pump"]["suction_flow_lpm"],abs_tol=1e-5),o
 assert math.isclose(o["tank"]["inflow_lpm"],o["tank"]["outflow_lpm"],abs_tol=1e-5),o["tank"]
 assert math.isclose(o["tank"]["inflow_lpm"],flow,abs_tol=1e-5),o["tank"]
 assert o["feed"]["pressure_drop_kpa"] > 0 and o["return"]["pressure_drop_kpa"] > 0,o
 print(json.dumps({"loop_flow_lpm":flow,"suction_flow_lpm":o["pump"]["suction_flow_lpm"],"feed_drop_kpa":o["feed"]["pressure_drop_kpa"],"return_drop_kpa":o["return"]["pressure_drop_kpa"],"tank_balance_lpm":o["tank"]["inflow_lpm"]-o["tank"]["outflow_lpm"]}))
 raise SystemExit(0)
if mode == "multiple-active-bounds":
 flows=[o[f"pipe-{letter}"]["flow"] for letter in ("a","b","c")]
 expected=[5,7,11]
 for actual,want in zip(flows,expected): assert math.isclose(actual,want,abs_tol=1e-5),(flows,expected,o)
 total=sum(flows)
 assert math.isclose(o["pump"]["flow"],total,abs_tol=1e-5),o
 for letter,flow in zip(("a","b","c"),flows): assert math.isclose(o[f"tank-{letter}"]["inflow_lpm"],flow,abs_tol=1e-5),o
 print(json.dumps({"branch_flows_lpm":flows,"pump_flow_lpm":o["pump"]["flow"],"active_maxima":3}))
 raise SystemExit(0)
if mode == "shared-tank-pump-suction":
 assert math.isclose(o["source"]["outflow_lpm"],100,abs_tol=1e-5),o["source"]
 assert math.isclose(o["pump-a"]["flow"],45,abs_tol=1e-5),o["pump-a"]
 assert math.isclose(o["pump-b"]["flow"],55,abs_tol=1e-5),o["pump-b"]
 assert math.isclose(o["pump-a"]["suction_flow_lpm"],o["pump-a"]["flow"],abs_tol=1e-5),o["pump-a"]
 assert math.isclose(o["pump-b"]["suction_flow_lpm"],o["pump-b"]["flow"],abs_tol=1e-5),o["pump-b"]
 total=o["tank-a"]["inflow_lpm"]+o["tank-b"]["inflow_lpm"]
 assert math.isclose(total,100,abs_tol=1e-5),o
 print(json.dumps({"source_outflow_lpm":o["source"]["outflow_lpm"],"pump_flows_lpm":[o["pump-a"]["flow"],o["pump-b"]["flow"]],"receiver_inflow_lpm":total}))
 raise SystemExit(0)
if mode == "darcy-minor-loss-parallel":
 a,b=o["pipe-a"],o["pipe-b"]
 assert a["flow"]>0 and b["flow"]>a["flow"],o
 assert math.isclose(a["pressure_in_kpa"],b["pressure_in_kpa"],abs_tol=1e-7),o
 assert math.isclose(o["pump"]["flow"],a["flow"]+b["flow"],abs_tol=1e-5),o["pump"]
 assert math.isclose(o["tank-a"]["inflow_lpm"],a["flow"],abs_tol=1e-5),o["tank-a"]
 assert math.isclose(o["tank-b"]["inflow_lpm"],b["flow"],abs_tol=1e-5),o["tank-b"]
 assert math.isclose(o["pressure-sensor-a"]["value"],a["pressure_kpa"],abs_tol=1e-6),o
 assert math.isclose(o["pressure-sensor-b"]["value"],b["pressure_kpa"],abs_tol=1e-6),o
 def darcy(length,diameter,roughness,flow):
  d=diameter/1000; area=math.pi*d*d/4; velocity=flow/60000/area
  re=998.2*velocity*d/1.002e-3; lam=64/re
  inv=-1.8*math.log10(((roughness/diameter)/3.7)**1.11+6.9/re); turb=1/inv**2
  friction=lam if re<=2300 else turb if re>=4000 else lam*(1-(re-2300)/1700)+turb*((re-2300)/1700)
  return friction*length/d*998.2*velocity**2/2/1000
 area=math.pi*.03**2/4; velocity=a["flow"]/60000/area
 expected_a=darcy(50,30,.045,a["flow"])+20*998.2*velocity**2/2/1000
 expected_b=darcy(80,70,.045,b["flow"])
 assert math.isclose(a["pressure_in_kpa"]-a["pressure_kpa"],expected_a,abs_tol=1e-5),(a,expected_a)
 assert math.isclose(b["pressure_in_kpa"]-b["pressure_kpa"],expected_b,abs_tol=1e-5),(b,expected_b)
 print(json.dumps({"branch_flows_lpm":[a["flow"],b["flow"]],"common_drop_kpa":a["pressure_drop_kpa"],"pressure_sensor_values_kpa":[o["pressure-sensor-a"]["value"],o["pressure-sensor-b"]["value"]],"local_k":20}))
 raise SystemExit(0)
if mode in ("pressure-balanced-receivers", "quadratic-pressure-balanced-receivers"):
 a,b=o["tank-a"]["inflow_lpm"],o["tank-b"]["inflow_lpm"]
 assert math.isclose(a,30,abs_tol=1e-6),(a,b)
 assert b > 0,(a,b)
 total=o["pump"]["flow"]
 assert math.isclose(total,a+b,rel_tol=1e-6,abs_tol=1e-6),o
 assert math.isclose(o["splitter"]["process_out_a"],a,abs_tol=1e-6),o["splitter"]
 assert math.isclose(o["splitter"]["process_out_b"],b,abs_tol=1e-6),o["splitter"]
 assert math.isclose(o["tail-a"]["pressure_in_kpa"],o["tail-b"]["pressure_in_kpa"],abs_tol=1e-5),o
 for tail,tank in (("tail-a","tank-a"),("tail-b","tank-b")):
  assert math.isclose(o[tail]["pressure_in_kpa"]-o[tail]["pressure_drop_kpa"],o[tank]["pressure_kpa"],abs_tol=1e-5),(tail,o[tail],tank,o[tank])
 if mode == "quadratic-pressure-balanced-receivers":
  assert math.isclose(o["pump"]["pressure_kpa"],150*(1-(total/100)**2),abs_tol=1e-5),o["pump"]
 print(json.dumps({"tank_a_flow_lpm":a,"tank_b_flow_lpm":b,"pump_flow_lpm":total,"splitter_pressure_kpa":o["splitter"]["pressure_kpa"]}))
 raise SystemExit(0)
if mode == "multiple-source-pressure-balanced-receivers":
 a,b=o["tank-a"]["inflow_lpm"],o["tank-b"]["inflow_lpm"]
 total=o["pump-a"]["flow"]+o["pump-b"]["flow"]
 assert math.isclose(a,30,abs_tol=1e-6) and b > 0,(a,b)
 assert math.isclose(total,a+b,rel_tol=1e-6,abs_tol=1e-6),o
 assert math.isclose(o["pump-a"]["pressure_kpa"],180*(1-(o["pump-a"]["flow"]/100)**2),abs_tol=1e-5),o["pump-a"]
 assert math.isclose(o["splitter"]["process_out_a"],a,abs_tol=1e-6),o["splitter"]
 assert math.isclose(o["splitter"]["process_out_b"],b,abs_tol=1e-6),o["splitter"]
 assert math.isclose(o["tail-a"]["pressure_in_kpa"],o["tail-b"]["pressure_in_kpa"],abs_tol=1e-5),o
 for tail,tank in (("tail-a","tank-a"),("tail-b","tank-b")):
  assert math.isclose(o[tail]["pressure_in_kpa"]-o[tail]["pressure_drop_kpa"],o[tank]["pressure_kpa"],abs_tol=1e-5),(tail,o[tail],tank,o[tank])
 print(json.dumps({"tank_a_flow_lpm":a,"tank_b_flow_lpm":b,"pump_a_flow_lpm":o["pump-a"]["flow"],"pump_b_flow_lpm":o["pump-b"]["flow"],"total_flow_lpm":total,"splitter_pressure_kpa":o["splitter"]["pressure_kpa"]}))
 raise SystemExit(0)
assert 0 < o["pipe-a"]["flow"] < o["pipe-b"]["flow"], o
if mode == "quadratic-limited": assert math.isclose(o["pipe-a"]["flow"],5,abs_tol=1e-6),o
assert math.isclose(o["pipe-a"]["pressure_drop_kpa"],o["pipe-b"]["pressure_drop_kpa"],rel_tol=1e-6,abs_tol=1e-6), o
flow=o["pump"]["flow"]
assert 0 < flow < 50, flow
for object_id,key in (("mixer","flow"),("tail-pipe","flow"),("tank","inflow_lpm")):
 assert math.isclose(o[object_id][key],flow,rel_tol=1e-6,abs_tol=1e-6),(object_id,o[object_id][key],flow)
expected_head=100*(1-(flow/100)**2) if mode == "quadratic-limited" else 100
assert math.isclose(o["pump"]["pressure_kpa"],expected_head,abs_tol=1e-5),o["pump"]
assert math.isclose(o["mixer"]["pressure_kpa"],o["tail-pipe"]["pressure_in_kpa"],abs_tol=1e-6),o
assert math.isclose(o["mixer"]["pressure_kpa"],min(o["pipe-a"]["pressure_kpa"],o["pipe-b"]["pressure_kpa"])-5*(flow/50)**2,rel_tol=1e-5,abs_tol=1e-5),o
print(json.dumps({key:{"flow_lpm":o[key]["flow"],"pressure_drop_kpa":o[key]["pressure_drop_kpa"]} for key in ("pipe-a","pipe-b","tail-pipe")} | {"pump_flow_lpm":flow,"mixer_pressure_kpa":o["mixer"]["pressure_kpa"],"tank_inflow_lpm":o["tank"]["inflow_lpm"]}))
'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an existing field image instead of building a temporary one")
    args = parser.parse_args()
    client = docker.from_env()
    built_image = args.image is None
    image = args.image or "anvil/field:rf20-parallel-recombined-" + uuid.uuid4().hex[:12]
    containers = []
    try:
        if built_image:
            client.images.build(path=str(ROOT / "plc"), dockerfile="Dockerfile.field", tag=image, rm=True)
        results = []
        cases = (("constant-head", scenario(),),
                 ("quadratic-limited", scenario(quadratic=True, limited_branch=True),),
                 ("direct-parallel", direct_parallel_scenario(),),
                 ("unreachable-receiver", unreachable_receiver_scenario(),),
                 ("suction-parallel", suction_parallel_scenario(),),
                 ("darcy-recirculation", darcy_recirculation_scenario(),),
                 ("multiple-active-bounds", multiple_active_bounds_scenario(),),
                 ("darcy-minor-loss-parallel", darcy_minor_loss_parallel_scenario(),),
                 ("shared-tank-pump-suction", shared_tank_pump_suction_scenario(),),
                 ("pressure-balanced-receivers", pressure_balanced_scenario(),),
                 ("quadratic-pressure-balanced-receivers",
                  pressure_balanced_scenario(quadratic=True),),
                 ("multiple-source-pressure-balanced-receivers",
                  multiple_source_pressure_balanced_scenario(),))
        for mode, config in cases:
            container = client.containers.run(
                image, detach=True, network_mode="none", read_only=True, cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                tmpfs={"/tmp": "rw,noexec,nosuid,size=1m"},
                environment={"FIELD_CONFIG": json.dumps(config)},
            )
            containers.append(container)
            for _ in range(50):
                result = container.exec_run(["python", "-c", VERIFY, mode], demux=True,
                                            user="1000:1000")
                stdout, stderr = result.output
                if result.exit_code == 0:
                    ports = container.attrs.get("HostConfig", {}).get("PortBindings") or {}
                    if ports:
                        raise RuntimeError(f"isolated smoke unexpectedly published ports: {ports}")
                    results.append({"case": mode, "result": json.loads(stdout.decode())})
                    break
                if b"Connection refused" not in (stderr or b""):
                    raise RuntimeError((stderr or stdout or b"integration assertion failed").decode(errors="replace"))
                time.sleep(0.1)
            else:
                raise RuntimeError(f"field runtime did not become ready for {mode}")
        print(json.dumps({"status": "passed", "network_mode": "none",
                          "published_ports": [], "cases": results}, indent=2))
        return 0
    finally:
        for container in containers:
            try:
                container.remove(force=True)
            except NotFound:
                pass
        if built_image:
            try:
                client.images.remove(image, force=True)
            except (ImageNotFound, NotFound):
                pass


if __name__ == "__main__":
    raise SystemExit(main())

"""Verify that independent PLC output frames land in the same field generation."""
from __future__ import annotations

import argparse
import json
import time
import uuid

import docker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="anvil/field:ci")
    args = parser.parse_args()
    client = docker.from_env()
    config = {
        "contract_version": 2,
        "cycle_ms": 40,
        "bridge_timeout_ms": 250,
        "synchronization_timeout_ms": 20,
        "objects": [
            {"object_id": "pump", "type": "pump", "initial_state": False,
             "response_seconds": 0, "flow_min": 0, "flow_max": 60},
            {"object_id": "valve", "type": "proportional_valve", "initial_opening_pct": 0,
             "response_seconds": 0, "flow_rate_lpm": 60},
            {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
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
    container = client.containers.run(
        args.image, detach=True, network_mode="none",
        name=f"anvil-field-multiplc-smoke-{uuid.uuid4().hex[:10]}",
        environment={"FIELD_CONFIG": json.dumps(config)},
        healthcheck={"test": ["NONE"]},
    )
    try:
        script = r'''import concurrent.futures, json, math, time, urllib.request
import uuid
base = "http://127.0.0.1:8765"
sessions = {"plc-pump": uuid.uuid4().hex, "plc-valve": uuid.uuid4().hex}
def exchange(node, address, value, sequence, request_sequence):
    payload = {"node_id": node, "outputs": {address: value},
        "output_scan_sequence": sequence, "bridge_request_sequence": request_sequence,
        "bridge_session_id": sessions[node]}
    request = urllib.request.Request(base + "/exchange", data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json"})
    with urllib.request.urlopen(request, timeout=2) as response:
        return json.load(response)
def ready():
    with urllib.request.urlopen(base + "/capabilities", timeout=2) as response:
        return json.load(response).get("contract_version") == 2
deadline = time.monotonic() + 15
while True:
    try:
        if ready():
            break
    except OSError:
        pass
    if time.monotonic() >= deadline:
        raise TimeoutError("field runtime did not become ready")
    time.sleep(.1)
exchange("plc-pump", "pump-start", True, 1, 1)
exchange("plc-valve", "valve-setpoint", 50.0, 1, 1)
request_sequence = 2
deadline = time.monotonic() + 5
while time.monotonic() < deadline:
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        pump_future = pool.submit(exchange, "plc-pump", "pump-start", True, 1, request_sequence)
        valve_future = pool.submit(exchange, "plc-valve", "valve-setpoint", 50.0, 1, request_sequence)
        pump, valve = pump_future.result(), valve_future.result()
    pump_ack = (pump.get("acknowledged_output_scan_sequence"), pump.get("acknowledged_generation"))
    valve_ack = (valve.get("acknowledged_output_scan_sequence"), valve.get("acknowledged_generation"))
    if pump_ack[0] == valve_ack[0] == 1 and pump_ack[1] == valve_ack[1] and pump_ack[1] is not None:
        with urllib.request.urlopen(base + "/snapshot", timeout=2) as response:
            snapshot = json.load(response)
        states = {item["object_id"]: item for item in snapshot["objects"]}
        assert states["pump"]["state"] is True, states["pump"]
        assert states["valve"]["opening_pct"] == 50.0, states["valve"]
        assert states["tank"]["volume_liters"] > 0, states["tank"]
        assert snapshot["plc_synchronization"]["synchronized"] is True, snapshot["plc_synchronization"]
        cycle = snapshot["process_cycle"]
        assert cycle["cycles"] > 0 and cycle["overruns"] >= 0, cycle
        assert cycle["skipped_slots"] >= 0 and cycle["max_duration_ms"] >= 0, cycle
        assert math.isclose(cycle["simulated_time_seconds"],
            cycle["cycles"] * cycle["period_ms"] / 1000, abs_tol=1e-8), cycle
        print(json.dumps({"shared_generation": pump_ack[1], "pump_scan": pump_ack[0],
            "valve_scan": valve_ack[0], "tank_liters": states["tank"]["volume_liters"],
            "process_cycle": cycle}))
        break
    request_sequence += 1
    time.sleep(.02)
else:
    raise AssertionError((pump_ack, valve_ack))
time.sleep(.3)
with urllib.request.urlopen(base + "/snapshot", timeout=2) as response:
    stale_snapshot = json.load(response)
assert all(link["quality"] == "stale" for link in stale_snapshot["connections"]), stale_snapshot["connections"]
request_sequence += 1
with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
    pool.submit(exchange, "plc-pump", "pump-start", True, 2, request_sequence).result()
    pool.submit(exchange, "plc-valve", "valve-setpoint", 50.0, 2, request_sequence).result()
deadline = time.monotonic() + 2
while True:
    request_sequence += 1
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        pump_future = pool.submit(exchange, "plc-pump", "pump-start", True, 2, request_sequence)
        valve_future = pool.submit(exchange, "plc-valve", "valve-setpoint", 50.0, 2, request_sequence)
        pump, valve = pump_future.result(), valve_future.result()
    with urllib.request.urlopen(base + "/snapshot", timeout=2) as response:
        recovered_snapshot = json.load(response)
    if (pump.get("acknowledged_output_scan_sequence") == 2
            and valve.get("acknowledged_output_scan_sequence") == 2
            and pump.get("acknowledged_generation") == valve.get("acknowledged_generation")
            and recovered_snapshot["plc_synchronization"]["synchronized"]):
        break
    if time.monotonic() >= deadline:
        raise AssertionError((pump, valve, recovered_snapshot["plc_synchronization"]))
    time.sleep(.01)
assert all(link["quality"] == "good" for link in recovered_snapshot["connections"]), recovered_snapshot["connections"]
print("PASS: bounded PLC barrier applied both devices together; configured process cycle advances independently; links follow the 250 ms timeout and recover on a new synchronized scan")
'''
        result = container.exec_run(["python", "-c", script], demux=True)
        stdout, stderr = result.output
        if result.exit_code:
            raise AssertionError((stderr or stdout or b"").decode(errors="replace")[-3000:])
        print("PASS: two PLC output frames were applied in the same field generation: "
              + stdout.decode().strip().splitlines()[-1])
        return 0
    finally:
        container.remove(force=True)
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

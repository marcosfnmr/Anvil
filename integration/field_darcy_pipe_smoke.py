"""Verify hydraulic losses, elevation, and pump recirculation in isolation."""
from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

import docker
from docker.errors import ImageNotFound, NotFound

ROOT = Path(__file__).resolve().parents[1]

SCENARIO = {
    "objects": [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200,
         "max_head_kpa": 20},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 50,
         "length_m": 100, "roughness_mm": 0.045},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 50,
         "length_m": 100, "roughness_mm": 0.045},
        {"object_id": "tank", "type": "tank", "capacity_liters": 10000,
         "height_m": 0, "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ],
    "connections": [],
    "process_connections": [
        {"connection_id": "pump-pipe",
         "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe-a", "port": "process_in"}},
        {"connection_id": "pipe-a-b",
         "source": {"object_id": "pipe-a", "port": "process_out"},
         "target": {"object_id": "pipe-b", "port": "process_in"}},
        {"connection_id": "pipe-tank",
         "source": {"object_id": "pipe-b", "port": "process_out"},
         "target": {"object_id": "tank", "port": "inlet"}},
    ],
}

VERIFY = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'q=o["pipe-a"]["flow"]; dp=o["pipe-a"]["pressure_drop_kpa"]+o["pipe-b"]["pressure_drop_kpa"]; '
    'assert 74.2<q<74.3,o; assert math.isclose(q,o["pipe-b"]["flow"],abs_tol=.01),o; '
    'assert math.isclose(q,o["pump"]["flow"],abs_tol=.01),o; '
    'assert math.isclose(q,o["tank"]["inflow_lpm"],abs_tol=.01),o; '
    'assert math.isclose(dp,20,abs_tol=.02),o; '
    'assert math.isclose(o["pipe-b"]["pressure_kpa"],0,abs_tol=.02),o; '
    'print(json.dumps({"flow_lpm":q,"pressure_drop_kpa":dp,"outlet_pressure_kpa":o["pipe-b"]["pressure_kpa"]}))'
)

ELEVATION_SCENARIO = {
    "objects": [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_rate_lpm": 100,
         "flow_min": 0, "flow_max": 200, "max_head_kpa": 100},
        {"object_id": "pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 80, "elevation_change_m": 5},
        {"object_id": "tank", "type": "tank", "capacity_liters": 10000,
         "height_m": 0, "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ],
    "connections": [],
    "process_connections": [
        {"connection_id": "pump-pipe",
         "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe", "port": "process_in"}},
        {"connection_id": "pipe-tank",
         "source": {"object_id": "pipe", "port": "process_out"},
         "target": {"object_id": "tank", "port": "inlet"}},
    ],
}

VERIFY_ELEVATION = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'head=5*998.2*9.80665/1000; expected=math.sqrt((100-head)/(80/100**2)); '
    'assert math.isclose(o["pump"]["flow"],expected,abs_tol=1e-5),o; '
    'assert math.isclose(o["pipe"]["pressure_drop_kpa"],100,abs_tol=1e-5),o; '
    'assert math.isclose(o["pipe"]["pressure_kpa"],0,abs_tol=1e-5),o; '
    'assert math.isclose(o["tank"]["inflow_lpm"],expected,abs_tol=1e-5),o; '
    'print(json.dumps({"flow_lpm":expected,"elevation_head_kpa":head,"net_delta_kpa":o["pipe"]["pressure_drop_kpa"]}))'
)

MINOR_LOSS_SCENARIO = {
    "objects": [
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_rate_lpm": 200,
         "flow_min": 0, "flow_max": 200, "max_head_kpa": 100},
        {"object_id": "pipe", "type": "pipe", "max_flow_lpm": 200,
         "pressure_drop_kpa": 0, "minor_loss_coefficient": 1000,
         "diameter_mm": 50},
        {"object_id": "tank", "type": "tank", "capacity_liters": 10000,
         "height_m": 0, "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ],
    "connections": [],
    "process_connections": [
        {"connection_id": "pump-pipe",
         "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe", "port": "process_in"}},
        {"connection_id": "pipe-tank",
         "source": {"object_id": "pipe", "port": "process_out"},
         "target": {"object_id": "tank", "port": "inlet"}},
    ],
}

VERIFY_MINOR_LOSS = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'area=math.pi*(.05**2)/4; k=1000*998.2*(1/(60000*area))**2/2/1000; expected=math.sqrt(100/k); '
    'assert math.isclose(o["pump"]["flow"],expected,abs_tol=1e-5),o; '
    'assert math.isclose(o["pipe"]["pressure_drop_kpa"],100,abs_tol=1e-5),o; '
    'assert math.isclose(o["tank"]["inflow_lpm"],expected,abs_tol=1e-5),o; '
    'print(json.dumps({"flow_lpm":expected,"local_loss_kpa":o["pipe"]["pressure_drop_kpa"]}))'
)

SUCTION_LOOP_SCENARIO = {
    "objects": [
        {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
         "height_m": 2, "initial_level_liters": 1000, "outlet_flow_lpm": 100},
        {"object_id": "pump", "type": "pump", "initial_state": True,
         "flow_min": 0, "flow_max": 200, "max_head_kpa": 40},
        {"object_id": "suction-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 1},
        {"object_id": "discharge-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 40},
    ],
    "connections": [],
    "process_connections": [
        {"connection_id": "tank-suction-pipe",
         "source": {"object_id": "tank", "port": "outlet"},
         "target": {"object_id": "suction-pipe", "port": "process_in"}},
        {"connection_id": "pipe-pump-suction",
         "source": {"object_id": "suction-pipe", "port": "process_out"},
         "target": {"object_id": "pump", "port": "suction"}},
        {"connection_id": "pump-discharge-pipe",
         "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "discharge-pipe", "port": "process_in"}},
        {"connection_id": "discharge-pipe-tank",
         "source": {"object_id": "discharge-pipe", "port": "process_out"},
         "target": {"object_id": "tank", "port": "inlet"}},
    ],
}

VERIFY_SUCTION_LOOP = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'q=math.sqrt(40/((1+40)/100**2)); tank_p=9.80665*2; '
    'assert math.isclose(o["pump"]["flow"],q,abs_tol=1e-5),o; '
    'assert math.isclose(o["pump"]["suction_flow_lpm"],q,abs_tol=1e-5),o; '
    'assert math.isclose(o["tank"]["inflow_lpm"],o["tank"]["outflow_lpm"],abs_tol=1e-5),o; '
    'assert math.isclose(o["discharge-pipe"]["pressure_kpa"],tank_p,abs_tol=1e-5),o; '
    'print(json.dumps({"flow_lpm":q,"tank_pressure_kpa":tank_p,"return_pressure_kpa":o["discharge-pipe"]["pressure_kpa"]}))'
)

PLC_LOOP_SCENARIO = {
    "objects": [
        {"object_id": "tank", "type": "tank", "capacity_liters": 1000,
         "height_m": 2, "initial_level_liters": 1000, "outlet_flow_lpm": 100},
        {"object_id": "pump", "type": "pump", "initial_state": False,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200,
         "max_head_kpa": 40},
        {"object_id": "suction-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 1},
        {"object_id": "discharge-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 40},
    ],
    "connections": [{
        "connection_id": "pump-command",
        "source": {"kind": "device", "node_id": "plc", "address": "Q0.0"},
        "target": {"kind": "field", "object_id": "pump", "port": "command"},
    }],
    "process_connections": SUCTION_LOOP_SCENARIO["process_connections"],
}

VERIFY_PLC_LOOP = r'''import json,math,time,urllib.request
base = "http://127.0.0.1:8765"
def exchange(value):
    payload = {"node_id":"plc","outputs":{"pump-command":value}}
    request = urllib.request.Request(base+"/exchange",data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json"})
    urllib.request.urlopen(request,timeout=2).read()
def snapshot():
    return json.load(urllib.request.urlopen(base+"/snapshot",timeout=2))
q = math.sqrt(40/((1+40)/100**2))
deadline = time.monotonic()+3
exchange(True)
while time.monotonic()<deadline:
    s=snapshot(); o={x["object_id"]:x for x in s["objects"]}
    if o["pump"]["flow"]>0: break
    time.sleep(.02)
assert math.isclose(o["pump"]["flow"],q,abs_tol=1e-5),o
assert math.isclose(o["pump"]["suction_flow_lpm"],q,abs_tol=1e-5),o
assert math.isclose(o["tank"]["inflow_lpm"],q,abs_tol=1e-5),o
exchange(False)
deadline=time.monotonic()+3
while time.monotonic()<deadline:
    s=snapshot(); o={x["object_id"]:x for x in s["objects"]}
    if o["pump"]["flow"]==0: break
    time.sleep(.02)
assert o["pump"]["flow"]==0 and o["tank"]["inflow_lpm"]==0 and o["tank"]["outflow_lpm"]==0,o
print(json.dumps({"started_flow_lpm":q,"stopped_flow_lpm":o["pump"]["flow"]}))'''


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an existing field image instead of building a temporary one")
    args = parser.parse_args()
    client = docker.from_env()
    built_image = args.image is None
    image = args.image or "anvil/field:darcy-pipe-smoke-" + uuid.uuid4().hex[:12]
    containers = []
    try:
        if built_image:
            client.images.build(path=str(ROOT / "plc"), dockerfile="Dockerfile.field", tag=image, rm=True)
        results = []
        for config, verify in ((SCENARIO, VERIFY), (ELEVATION_SCENARIO, VERIFY_ELEVATION),
                               (MINOR_LOSS_SCENARIO, VERIFY_MINOR_LOSS),
                               (SUCTION_LOOP_SCENARIO, VERIFY_SUCTION_LOOP),
                               (PLC_LOOP_SCENARIO, VERIFY_PLC_LOOP)):
            container = client.containers.run(
                image, detach=True, network_mode="none", read_only=True, cap_drop=["ALL"],
                security_opt=["no-new-privileges:true"],
                tmpfs={"/tmp": "rw,noexec,nosuid,size=1m"},
                environment={"FIELD_CONFIG": json.dumps(config)},
            )
            containers.append(container)
            for _ in range(50):
                result = container.exec_run(["python", "-c", verify], demux=True, user="1000:1000")
                stdout, stderr = result.output
                if result.exit_code == 0:
                    results.append(json.loads(stdout.decode()))
                    container.remove(force=True)
                    containers.remove(container)
                    break
                if b"Connection refused" not in (stderr or b""):
                    raise RuntimeError((stderr or stdout or b"integration assertion failed").decode(errors="replace"))
                time.sleep(0.1)
            else:
                raise RuntimeError("field runtime did not become ready inside the isolated container")
        print(json.dumps({"status": "passed", "network_mode": "none",
                          "published_ports": [], "checks": results}, indent=2))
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

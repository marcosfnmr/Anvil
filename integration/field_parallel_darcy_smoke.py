"""Check common pressure across Darcy-Weisbach branches in an isolated container."""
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
         "response_seconds": 0, "flow_min": 0, "flow_max": 100,
         "max_head_kpa": 100},
        {"object_id": "pipe-a", "type": "pipe", "max_flow_lpm": 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 30,
         "length_m": 50, "roughness_mm": 0.045},
        {"object_id": "pipe-b", "type": "pipe", "max_flow_lpm": 100,
         "loss_model": "darcy_weisbach", "diameter_mm": 70,
         "length_m": 80, "roughness_mm": 0.045},
        {"object_id": "tank-a", "type": "tank", "capacity_liters": 100000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "tank-b", "type": "tank", "capacity_liters": 100000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "gravity-source", "type": "tank", "capacity_liters": 1000,
         "height_m": 4, "initial_level_liters": 500, "outlet_flow_lpm": 100},
        {"object_id": "gravity-pipe", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 100},
        {"object_id": "gravity-receiver", "type": "tank", "capacity_liters": 1000,
         "height_m": 2, "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "loop-tank", "type": "tank", "capacity_liters": 1000,
         "height_m": 2, "initial_level_liters": 500, "outlet_flow_lpm": 100},
        {"object_id": "loop-valve", "type": "valve", "initial_state": True,
         "flow_rate_lpm": 100},
    ],
    "connections": [],
    "process_connections": [
        {"connection_id": "pump-a", "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe-a", "port": "process_in"}},
        {"connection_id": "pump-b", "source": {"object_id": "pump", "port": "flow"},
         "target": {"object_id": "pipe-b", "port": "process_in"}},
        {"connection_id": "a-tank", "source": {"object_id": "pipe-a", "port": "process_out"},
         "target": {"object_id": "tank-a", "port": "inlet"}},
        {"connection_id": "b-tank", "source": {"object_id": "pipe-b", "port": "process_out"},
         "target": {"object_id": "tank-b", "port": "inlet"}},
        {"connection_id": "gravity-feed", "source": {"object_id": "gravity-source", "port": "outlet"},
         "target": {"object_id": "gravity-pipe", "port": "process_in"}},
        {"connection_id": "gravity-return", "source": {"object_id": "gravity-pipe", "port": "process_out"},
         "target": {"object_id": "gravity-receiver", "port": "inlet"}},
        {"connection_id": "loop-feed", "source": {"object_id": "loop-tank", "port": "outlet"},
         "target": {"object_id": "loop-valve", "port": "process_in"}},
        {"connection_id": "loop-return", "source": {"object_id": "loop-valve", "port": "process_out"},
         "target": {"object_id": "loop-tank", "port": "inlet"}},
    ],
}

VERIFY = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'a,b=o["pipe-a"],o["pipe-b"]; '
    'assert a["flow"]>0 and b["flow"]>0,o; '
    'assert math.isclose(o["pump"]["flow"],a["flow"]+b["flow"],abs_tol=1e-6),o; '
    'assert math.isclose(o["tank-a"]["inflow_lpm"],a["flow"],abs_tol=1e-6),o; '
    'assert math.isclose(o["tank-b"]["inflow_lpm"],b["flow"],abs_tol=1e-6),o; '
    'assert math.isclose(o["pump"]["pressure_kpa"],a["pressure_drop_kpa"]+o["tank-a"]["pressure_kpa"],rel_tol=1e-4,abs_tol=1e-3),o; '
    'assert math.isclose(o["pump"]["pressure_kpa"],b["pressure_drop_kpa"]+o["tank-b"]["pressure_kpa"],rel_tol=1e-4,abs_tol=1e-3),o; '
    'source,pipe,receiver=(o[k] for k in ("gravity-source","gravity-pipe","gravity-receiver")); '
    'assert source["outflow_lpm"]>0 and receiver["inflow_lpm"]>0,o; '
    'assert math.isclose(source["pressure_kpa"],pipe["pressure_drop_kpa"]+receiver["pressure_kpa"],rel_tol=1e-4,abs_tol=2e-2),o; '
    'loop=o["loop-tank"]; '
    'assert math.isclose(loop["outflow_lpm"],0,abs_tol=1e-9) and math.isclose(loop["inflow_lpm"],0,abs_tol=1e-9),o; '
    'print(json.dumps({"branch_a_lpm":a["flow"],"branch_b_lpm":b["flow"],'
    '"branch_a_total_head_kpa":a["pressure_drop_kpa"]+o["tank-a"]["pressure_kpa"],'
    '"branch_b_total_head_kpa":b["pressure_drop_kpa"]+o["tank-b"]["pressure_kpa"],'
    '"gravity_flow_lpm":source["outflow_lpm"],"gravity_pressure_balance_kpa":'
    'pipe["pressure_drop_kpa"]+receiver["pressure_kpa"],"same_tank_return_lpm":loop["outflow_lpm"]}))'
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an existing field image instead of building a temporary one")
    args = parser.parse_args()
    client = docker.from_env()
    built_image = args.image is None
    image = args.image or "anvil/field:parallel-darcy-smoke-" + uuid.uuid4().hex[:12]
    container = None
    try:
        if built_image:
            client.images.build(path=str(ROOT / "plc"), dockerfile="Dockerfile.field", tag=image, rm=True)
        container = client.containers.run(
            image, detach=True, network_mode="none", read_only=True, cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            tmpfs={"/tmp": "rw,noexec,nosuid,size=1m"},
            environment={"FIELD_CONFIG": json.dumps(SCENARIO)},
        )
        for _ in range(50):
            result = container.exec_run(["python", "-c", VERIFY], demux=True, user="1000:1000")
            stdout, stderr = result.output
            if result.exit_code == 0:
                print(json.dumps({"status": "passed", "network_mode": "none",
                                  "published_ports": [], "result": json.loads(stdout.decode())}, indent=2))
                return 0
            if b"Connection refused" not in (stderr or b""):
                raise RuntimeError((stderr or stdout or b"integration assertion failed").decode(errors="replace"))
            time.sleep(0.1)
        raise RuntimeError("field runtime did not become ready inside the isolated container")
    finally:
        if container is not None:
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

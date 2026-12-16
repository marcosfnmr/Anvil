"""Build and exercise a tank-fed serial collector in an isolated Docker runtime."""
from __future__ import annotations

import argparse
import json
import time
import uuid
from pathlib import Path

import docker
from docker.errors import ImageNotFound, NotFound

ROOT = Path(__file__).resolve().parents[1]


def scenario() -> dict:
    objects = [
        {"object_id": "pump-a", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 100},
        {"object_id": "pump-b", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 100, "max_head_kpa": 80},
        {"object_id": "branch-a", "type": "pipe", "max_flow_lpm": 100, "pressure_drop_kpa": 100},
        {"object_id": "branch-b", "type": "pipe", "max_flow_lpm": 100, "pressure_drop_kpa": 100},
        {"object_id": "mixer-a", "type": "flow_mixer"},
        {"object_id": "interstage", "type": "pipe", "max_flow_lpm": 200, "pressure_drop_kpa": 40},
        {"object_id": "mixer-b", "type": "flow_mixer"},
        {"object_id": "tank-source", "type": "tank", "capacity_liters": 1000,
         "height_m": 8, "initial_level_liters": 1000, "outlet_flow_lpm": 100},
        {"object_id": "tank-branch", "type": "pipe", "max_flow_lpm": 100, "pressure_drop_kpa": 100},
        {"object_id": "outlet", "type": "pipe", "max_flow_lpm": 200, "pressure_drop_kpa": 200},
        {"object_id": "receiver", "type": "tank", "capacity_liters": 10000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
    ]
    links = [
        ("a-branch", "pump-a", "flow", "branch-a", "process_in"),
        ("b-branch", "pump-b", "flow", "branch-b", "process_in"),
        ("a-mixer", "branch-a", "process_out", "mixer-a", "process_in_a"),
        ("b-mixer", "branch-b", "process_out", "mixer-a", "process_in_b"),
        ("interstage", "mixer-a", "process_out", "interstage", "process_in"),
        ("interstage-mixer", "interstage", "process_out", "mixer-b", "process_in_a"),
        ("tank-branch", "tank-source", "outlet", "tank-branch", "process_in"),
        ("tank-mixer", "tank-branch", "process_out", "mixer-b", "process_in_b"),
        ("mixer-outlet", "mixer-b", "process_out", "outlet", "process_in"),
        ("outlet-receiver", "outlet", "process_out", "receiver", "inlet"),
    ]
    connections = [{"connection_id": cid,
                    "source": {"object_id": source, "port": source_port},
                    "target": {"object_id": target, "port": target_port}}
                   for cid, source, source_port, target, target_port in links]
    return {"objects": objects, "connections": [], "process_connections": connections}


VERIFY = (
    'import json,math,urllib.request; '
    'c=json.load(urllib.request.urlopen("http://127.0.0.1:8765/capabilities")); '
    'assert c.get("contract_version")==2,c; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    'assert o["pump-a"]["flow"]>0 and o["pump-b"]["flow"]>0; '
    'assert o["tank-source"]["outflow_lpm"]>0; '
    'assert math.isclose(o["mixer-a"]["flow"],o["pump-a"]["flow"]+o["pump-b"]["flow"],abs_tol=.02); '
    'assert math.isclose(o["mixer-b"]["flow"],o["mixer-a"]["flow"]+o["tank-source"]["outflow_lpm"],abs_tol=.02); '
    'assert math.isclose(o["tank-source"]["outflow_lpm"],o["tank-branch"]["flow"],abs_tol=.02); '
    'assert math.isclose(o["receiver"]["inflow_lpm"],o["mixer-b"]["flow"],abs_tol=.02); '
    'assert 0<o["mixer-b"]["pressure_kpa"]<o["mixer-a"]["pressure_kpa"]<o["tank-source"]["pressure_kpa"]; '
    'print(json.dumps({k:o[k][v] for k,v in (("pump-a","flow"),("pump-b","flow"),("tank-source","outflow_lpm"),("mixer-a","pressure_kpa"),("mixer-b","pressure_kpa"),("receiver","inflow_lpm"))}))'
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an existing field image instead of building a temporary one")
    args = parser.parse_args()
    client = docker.from_env()
    built_image = args.image is None
    image = args.image or "anvil/field:rf20-tank-chain-smoke-" + uuid.uuid4().hex[:12]
    container = None
    try:
        if built_image:
            client.images.build(path=str(ROOT / "plc"), dockerfile="Dockerfile.field", tag=image, rm=True)
        container = client.containers.run(
            image, detach=True, network_mode="none", read_only=True, cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            tmpfs={"/tmp": "rw,noexec,nosuid,size=1m"},
            environment={"FIELD_CONFIG": json.dumps(scenario())},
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

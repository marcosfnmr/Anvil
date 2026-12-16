"""Verify a lossy collector's shared-head balance in an isolated Docker runtime."""
from __future__ import annotations

import argparse
import json
import time
import uuid

import docker
from docker.errors import ImageNotFound, NotFound

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]

SCENARIO = {
    "objects": [
        *[
            {"object_id": f"pump-{branch}", "type": "pump", "initial_state": True,
             "response_seconds": 0, "flow_min": 0, "flow_max": 100,
             "max_head_kpa": 100}
            for branch in ("a", "b")
        ],
        *[
            {"object_id": f"branch-{branch}", "type": "pipe", "max_flow_lpm": 100,
             "pressure_drop_kpa": 100}
            for branch in ("a", "b")
        ],
        {"object_id": "mixer", "type": "flow_mixer", "pressure_drop_kpa": 20,
         "reference_flow_lpm": 50},
        {"object_id": "outlet", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 10},
        {"object_id": "tank", "type": "tank", "capacity_liters": 10000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        {"object_id": "single-pump", "type": "pump", "initial_state": True,
         "response_seconds": 0, "flow_min": 0, "flow_max": 200, "max_head_kpa": 100},
        {"object_id": "single-branch", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 100},
        {"object_id": "single-mixer", "type": "flow_mixer", "pressure_drop_kpa": 20,
         "reference_flow_lpm": 50},
        {"object_id": "single-outlet", "type": "pipe", "max_flow_lpm": 100,
         "pressure_drop_kpa": 10},
        {"object_id": "single-tank", "type": "tank", "capacity_liters": 10000,
         "initial_level_liters": 0, "outlet_flow_lpm": 0},
        *[
            {"object_id": f"chain-pump-{name}", "type": "pump", "initial_state": True,
             "response_seconds": 0, "flow_min": 0, "flow_max": rating,
             "max_head_kpa": head, "curve_model": "quadratic"}
            for name, rating, head in (("a", 80, 100), ("b", 60, 80), ("c", 70, 70))
        ],
        *[
            {"object_id": f"chain-branch-{name}", "type": "pipe", "max_flow_lpm": rating,
             "pressure_drop_kpa": drop}
            for name, rating, drop in (("a", 24, 20), ("b", 60, 50), ("c", 70, 30))
        ],
        {"object_id": "chain-mixer-a", "type": "flow_mixer", "pressure_drop_kpa": 12,
         "reference_flow_lpm": 50},
        {"object_id": "chain-interstage", "type": "pipe", "max_flow_lpm": 300,
         "pressure_drop_kpa": 100},
        {"object_id": "chain-mixer-b", "type": "flow_mixer", "pressure_drop_kpa": 12,
         "reference_flow_lpm": 50},
        {"object_id": "chain-outlet", "type": "pipe", "max_flow_lpm": 50,
         "pressure_drop_kpa": 10},
        {"object_id": "chain-tank", "type": "tank", "capacity_liters": 1000000000,
         "height_m": 2, "initial_level_liters": 500000000, "outlet_flow_lpm": 0},
    ],
    "connections": [],
    "process_connections": [
        *[
            {"connection_id": f"pump-{branch}-branch",
             "source": {"object_id": f"pump-{branch}", "port": "flow"},
             "target": {"object_id": f"branch-{branch}", "port": "process_in"}}
            for branch in ("a", "b")
        ],
        *[
            {"connection_id": f"branch-{branch}-mixer",
             "source": {"object_id": f"branch-{branch}", "port": "process_out"},
             "target": {"object_id": "mixer", "port": f"process_in_{branch}"}}
            for branch in ("a", "b")
        ],
        {"connection_id": "mixer-outlet",
         "source": {"object_id": "mixer", "port": "process_out"},
         "target": {"object_id": "outlet", "port": "process_in"}},
        {"connection_id": "outlet-tank",
         "source": {"object_id": "outlet", "port": "process_out"},
         "target": {"object_id": "tank", "port": "inlet"}},
        {"connection_id": "single-pump-branch",
         "source": {"object_id": "single-pump", "port": "flow"},
         "target": {"object_id": "single-branch", "port": "process_in"}},
        {"connection_id": "single-branch-mixer",
         "source": {"object_id": "single-branch", "port": "process_out"},
         "target": {"object_id": "single-mixer", "port": "process_in_a"}},
        {"connection_id": "single-mixer-outlet",
         "source": {"object_id": "single-mixer", "port": "process_out"},
         "target": {"object_id": "single-outlet", "port": "process_in"}},
        {"connection_id": "single-outlet-tank",
         "source": {"object_id": "single-outlet", "port": "process_out"},
         "target": {"object_id": "single-tank", "port": "inlet"}},
        *[
            {"connection_id": f"chain-{name}-feed",
             "source": {"object_id": f"chain-pump-{name}", "port": "flow"},
             "target": {"object_id": f"chain-branch-{name}", "port": "process_in"}}
            for name in ("a", "b", "c")
        ],
        *[
            {"connection_id": f"chain-{name}-mixer",
             "source": {"object_id": f"chain-branch-{name}", "port": "process_out"},
             "target": {"object_id": "chain-mixer-a" if name != "c" else "chain-mixer-b",
                        "port": "process_in_b" if name in {"b", "c"} else "process_in_a"}}
            for name in ("a", "b", "c")
        ],
        {"connection_id": "chain-a-interstage",
         "source": {"object_id": "chain-mixer-a", "port": "process_out"},
         "target": {"object_id": "chain-interstage", "port": "process_in"}},
        {"connection_id": "chain-interstage-b",
         "source": {"object_id": "chain-interstage", "port": "process_out"},
         "target": {"object_id": "chain-mixer-b", "port": "process_in_a"}},
        {"connection_id": "chain-b-outlet",
         "source": {"object_id": "chain-mixer-b", "port": "process_out"},
         "target": {"object_id": "chain-outlet", "port": "process_in"}},
        {"connection_id": "chain-outlet-tank",
         "source": {"object_id": "chain-outlet", "port": "process_out"},
         "target": {"object_id": "chain-tank", "port": "inlet"}},
    ],
}

# H = (Rbranch/4 + Rmixer + Routlet) * Qtotal² for two equal parallel branches.
EXPECTED_FLOW = (100 / (100 / 100**2 / 4 + 20 / 50**2 + 10 / 100**2)) ** 0.5
EXPECTED_SINGLE_FLOW = (100 / (100 / 100**2 + 20 / 50**2 + 10 / 100**2)) ** 0.5
VERIFY = (
    'import json,math,urllib.request; '
    's=json.load(urllib.request.urlopen("http://127.0.0.1:8765/snapshot")); '
    'o={x["object_id"]:x for x in s["objects"]}; '
    f'q=o["mixer"]["flow"]; expected={EXPECTED_FLOW!r}; '
    'assert math.isclose(q,expected,rel_tol=1e-5), (q,expected,o); '
    'assert math.isclose(o["pump-a"]["flow"],o["pump-b"]["flow"],abs_tol=1e-5),o; '
    'assert math.isclose(o["tank"]["inflow_lpm"],q,abs_tol=1e-5),o; '
    'assert math.isclose(o["mixer"]["pressure_drop_kpa"],20*(q/50)**2,abs_tol=1e-5),o; '
    'assert math.isclose(o["outlet"]["pressure_drop_kpa"],10*(q/100)**2,abs_tol=1e-5),o; '
    'assert math.isclose(o["branch-a"]["pressure_drop_kpa"],100*(q/2/100)**2,abs_tol=1e-5),o; '
    f'q_single=o["single-pump"]["flow"]; expected_single={EXPECTED_SINGLE_FLOW!r}; '
    'assert math.isclose(q_single,expected_single,rel_tol=1e-5),(q_single,expected_single,o); '
    'assert math.isclose(o["single-mixer"]["pressure_drop_kpa"],20*(q_single/50)**2,abs_tol=1e-5),o; '
    'assert math.isclose(o["single-tank"]["inflow_lpm"],q_single,abs_tol=1e-5),o; '
    'qa=o["chain-pump-a"]["flow"]; qb=o["chain-pump-b"]["flow"]; qc=o["chain-pump-c"]["flow"]; '
    'q1=qa+qb; q2=q1+qc; '
    'assert math.isclose(o["chain-mixer-a"]["flow"],q1,abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-mixer-b"]["flow"],q2,abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-tank"]["inflow_lpm"],q2,abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-mixer-a"]["pressure_drop_kpa"],12*(q1/50)**2,abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-mixer-b"]["pressure_drop_kpa"],12*(q2/50)**2,abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-interstage"]["pressure_in_kpa"],o["chain-mixer-a"]["pressure_kpa"],abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-interstage"]["pressure_kpa"],o["chain-mixer-b"]["pressure_kpa"]+o["chain-mixer-b"]["pressure_drop_kpa"],abs_tol=1e-5),o; '
    'assert math.isclose(o["chain-outlet"]["pressure_in_kpa"],o["chain-mixer-b"]["pressure_kpa"],abs_tol=1e-5),o; '
    'print(json.dumps({"flow_lpm":q,"mixer_loss_kpa":o["mixer"]["pressure_drop_kpa"],'
    '"outlet_pressure_kpa":o["mixer"]["pressure_kpa"],'
    '"single_source_flow_lpm":q_single,'
    '"single_source_mixer_loss_kpa":o["single-mixer"]["pressure_drop_kpa"],'
    '"serial_collector_flow_lpm":q2,'
    '"serial_collector_pressure_kpa":[o["chain-mixer-a"]["pressure_kpa"],o["chain-mixer-b"]["pressure_kpa"]]}))'
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", help="Use an existing field image instead of building a temporary one")
    args = parser.parse_args()
    client = docker.from_env()
    built_image = args.image is None
    image = args.image or "anvil/field:mixer-loss-smoke-" + uuid.uuid4().hex[:12]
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

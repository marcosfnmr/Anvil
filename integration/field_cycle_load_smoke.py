"""Measure sustained field-cycle load in an isolated, unexposed Docker container."""
from __future__ import annotations

import argparse
import json
import uuid

import docker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="anvil/field:ci")
    parser.add_argument("--duration-seconds", type=int, default=5)
    parser.add_argument("--sensor-count", type=int, default=3000)
    parser.add_argument("--cycle-ms", type=int, default=10)
    args = parser.parse_args()
    if not 1 <= args.duration_seconds <= 60:
        parser.error("--duration-seconds must be between 1 and 60")
    if not 100 <= args.sensor_count <= 10000:
        parser.error("--sensor-count must be between 100 and 10000")
    if not 10 <= args.cycle_ms <= 5000:
        parser.error("--cycle-ms must be between 10 and 5000")

    client = docker.from_env()
    script = '''import json, os, threading, time
from field_server import FieldEngine, run_process_cycle
sensor_count = int(os.environ["FIELD_BENCH_SENSOR_COUNT"])
duration_seconds = int(os.environ["FIELD_BENCH_DURATION_SECONDS"])
cycle_ms = int(os.environ["FIELD_BENCH_CYCLE_MS"])
config = {"contract_version": 2, "cycle_ms": cycle_ms, "objects": [
    {"object_id": f"sensor-{index:05d}", "type": "analog_sensor", "min_value": 0,
     "max_value": 100, "simulation": {"mode": "constant", "noise": 0}}
    for index in range(sensor_count)
]}
engine = FieldEngine(config)
stop = threading.Event()
worker = threading.Thread(target=run_process_cycle, args=(engine, stop), daemon=True)
worker.start()
time.sleep(duration_seconds)
stop.set()
worker.join(timeout=2)
assert not worker.is_alive(), "process cycle worker did not stop"
print(json.dumps({"sensor_count": sensor_count, "duration_seconds": duration_seconds,
    "cycle": engine.snapshot()["process_cycle"]}))
'''
    container = client.containers.run(
        args.image, command=["python", "-c", script], detach=True, network_mode="none",
        name=f"anvil-field-load-smoke-{uuid.uuid4().hex[:10]}",
        environment={"FIELD_BENCH_SENSOR_COUNT": str(args.sensor_count),
                     "FIELD_BENCH_DURATION_SECONDS": str(args.duration_seconds),
                     "FIELD_BENCH_CYCLE_MS": str(args.cycle_ms)},
        mem_limit="128m", nano_cpus=500_000_000,
        healthcheck={"test": ["NONE"]},
    )
    try:
        state = container.wait(timeout=args.duration_seconds + 10)
        output = container.logs().decode(errors="replace")
        if state.get("StatusCode") != 0:
            raise AssertionError(f"field load benchmark failed ({state}): {output[-3000:]}")
        measurement = json.loads(output.strip().splitlines()[-1])
        cycle = measurement["cycle"]
        assert cycle["cycles"] > 0 and cycle["period_ms"] == args.cycle_ms, measurement
        assert cycle["overruns"] >= 0 and cycle["skipped_slots"] >= 0, measurement
        assert cycle["last_duration_ms"] >= 0 and cycle["max_duration_ms"] >= cycle["last_duration_ms"], measurement
        print(json.dumps({"result": "PASS", **measurement}, sort_keys=True))
        return 0
    finally:
        container.remove(force=True)
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

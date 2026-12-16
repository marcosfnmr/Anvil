"""Verify explicit legacy S7 DB offsets in an isolated Docker PLC via Snap7."""

from __future__ import annotations

import argparse
import json
import math
import socket
import time
import uuid

import docker
from snap7.client import Client

from models.scenario import DeviceInput
from devices.plc_s7 import PlcS7Device


def unused_local_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def wait_ready(container, host_port: int) -> Client:
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        container.reload()
        if container.status == "exited":
            logs = container.logs().decode("utf-8", errors="replace")[-2000:]
            raise AssertionError(f"PLC exited before readiness: {logs}")
        client = Client()
        try:
            client.connect("127.0.0.1", 0, 1, tcp_port=host_port)
            if client.get_connected():
                return client
        except Exception:
            client.disconnect()
        time.sleep(0.2)
    raise AssertionError("PLC did not accept a Snap7 connection within 20 seconds")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", default="anvil/plc-s7:rf10-address-local-20261026")
    args = parser.parse_args()

    scenario_id = uuid.uuid4().hex
    device = DeviceInput.model_validate({
        "node_id": "explicit-s7",
        "device_type": "plc-s7",
        "name": "Explicit S7 address smoke",
        "ip": "172.30.200.10",
        "config": {
            "db_size": 64,
            "components": [
                {"type": "valve", "name": "Offset valve", "byte_offset": 2,
                 "bit_offset": 3, "initial_state": False},
                {"type": "analog_sensor", "name": "Offset level", "byte_offset": 8,
                 "min_value": 10.0, "max_value": 20.0,
                 "simulation": {"mode": "constant"}},
            ],
        },
    })
    adapter = PlcS7Device()
    runtime = adapter.build_runtime_device(device)
    io_map = {point["component_name"]: point for point in adapter.build_io_map(runtime)}
    assert io_map["Offset valve"]["address"] == "DB1.DBX2.3"
    assert io_map["Offset level"]["address"] == "DB1.DBD8"

    client = docker.from_env()
    container = None
    snap7 = None
    try:
        runtime["config"]["plc_id"] = "explicit-address-smoke"
        options = adapter.build_container_config(scenario_id, runtime)
        options["image"] = args.image
        options.update({
            "name": f"anvil-s7-explicit-{scenario_id[:10]}",
            "ports": {"102/tcp": ("127.0.0.1", unused_local_port())},
            "user": "65534:65534",
            "read_only": True,
            "cap_drop": ["ALL"],
            "cap_add": ["NET_BIND_SERVICE"],
            "security_opt": ["no-new-privileges:true"],
            "pids_limit": 64,
            "mem_limit": "128m",
            "environment": {
                **options["environment"],
                "ANVIL_PROTOCOL_AUDIT_PATH": ":memory:",
            },
        })
        host_port = options["ports"]["102/tcp"][1]
        container = client.containers.run(**options)
        snap7 = wait_ready(container, host_port)

        # The chosen valve bit must be writable without changing neighboring bits.
        before = bytearray(snap7.db_read(1, 2, 1))
        assert before[0] & 0x08 == 0, before
        snap7.db_write(1, 2, bytearray([before[0] | 0x08]))
        after = bytearray(snap7.db_read(1, 2, 1))
        assert after[0] & 0x08, after
        assert after[0] & 0xF7 == before[0] & 0xF7, (before, after)

        # The analog component's configured DBB8..11 range contains its REAL value.
        import struct

        value = struct.unpack(">f", snap7.db_read(1, 8, 4))[0]
        assert math.isfinite(value) and 10.0 <= value <= 20.0, value
        print("PASS: Snap7 wrote DB1.DBX2.3 and read the configured REAL at DB1.DBD8")
        return 0
    finally:
        if snap7 is not None:
            snap7.disconnect()
        if container is not None:
            try:
                container.remove(force=True)
            except docker.errors.NotFound:
                pass
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())

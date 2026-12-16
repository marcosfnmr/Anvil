"""Build and run an exported S7/Modbus/SCADA Compose bundle without Anvil services."""
from __future__ import annotations

import argparse
import io
import ipaddress
import json
import os
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def _run(command: list[str], *, cwd: Path, timeout: int = 60, capture: bool = True):
    return subprocess.run(command, cwd=cwd, check=True, timeout=timeout,
                          capture_output=capture, text=True)


def _free_subnet() -> ipaddress.IPv4Network:
    network_ids = subprocess.check_output(["docker", "network", "ls", "-q"], text=True).split()
    used: list[ipaddress.IPv4Network] = []
    for network_id in network_ids:
        details = json.loads(subprocess.check_output(
            ["docker", "network", "inspect", network_id], text=True,
        ))[0]
        for entry in (details.get("IPAM") or {}).get("Config") or []:
            if entry.get("Subnet"):
                used.append(ipaddress.ip_network(entry["Subnet"]))
    for third_octet in range(20, 240):
        candidate = ipaddress.ip_network(f"10.249.{third_octet}.0/24")
        if all(not candidate.overlaps(item) for item in used):
            return candidate
    raise RuntimeError("No free subnet in 10.249.20.0/24–10.249.239.0/24")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plc-image", required=True, help="S7 image already loaded by Docker")
    parser.add_argument("--modbus-image", required=True, help="Modbus image already loaded by Docker")
    parser.add_argument("--scada-image", required=True, help="SCADA image already loaded by Docker")
    args = parser.parse_args()
    os.environ["ANVIL_PLC_IMAGE"] = args.plc_image
    os.environ["ANVIL_MODBUS_IMAGE"] = args.modbus_image
    os.environ["ANVIL_SCADA_IMAGE"] = args.scada_image

    from models.scenario import ScenarioCreate
    from services.compose_export import build_compose_bundle
    from services.scenario_service import ScenarioService

    subnet = _free_subnet()
    scenario = ScenarioCreate.model_validate({
        "name": "Standalone S7 and Modbus bundle smoke",
        "network": {"subnet": str(subnet)},
        "devices": [
            {"node_id": "portable-plc", "name": "Portable PLC", "hostname": "portable-plc",
             "device_type": "plc-s7", "ip": str(subnet.network_address + 10),
             "config": {"retain_logic_state": True,
                        "components": [{"type": "analog_sensor", "name": "Smoke level"},
                                       {"type": "valve", "name": "Writable valve"}]}},
            {"node_id": "portable-modbus", "name": "Portable Modbus", "hostname": "portable-modbus",
             "device_type": "modbus-tcp", "ip": str(subnet.network_address + 11),
             "config": {"points": [
                 {"type": "coil", "name": "Writable coil"},
                 {"type": "discrete_input", "name": "Read-only input"},
                 {"type": "holding_register", "name": "Writable register"},
                 {"type": "input_register", "name": "Read-only register"},
             ]}},
            {"node_id": "portable-scada", "name": "Portable SCADA", "hostname": "portable-scada",
             "device_type": "scada", "ip": str(subnet.network_address + 12),
             "config": {"target_node_ids": "portable-plc", "poll_interval_ms": 250}},
        ],
    })
    runtime_devices = ScenarioService._build_runtime_devices(scenario)
    scenario_id = uuid.uuid4().hex
    project = f"anvil-standalone-smoke-{scenario_id[:10]}"
    with tempfile.TemporaryDirectory(prefix="anvil-standalone-bundle-") as temporary:
        directory = Path(temporary)
        with zipfile.ZipFile(io.BytesIO(build_compose_bundle(
                scenario_id, scenario, runtime_devices))) as archive:
            archive.extractall(directory)
        compose_file = directory / "docker-compose.yml"
        _run(["docker", "compose", "-p", project, "-f", str(compose_file), "config", "--quiet"], cwd=directory)
        try:
            _run(["docker", "compose", "-p", project, "-f", str(compose_file), "up", "-d"],
                 cwd=directory, timeout=120)
            ids = _run(["docker", "compose", "-p", project, "-f", str(compose_file),
                        "ps", "-q"], cwd=directory).stdout.split()
            if len(ids) != 3:
                raise AssertionError(f"Expected three bundle containers, got {len(ids)}")

            found_nodes: set[str] = set()
            container_by_node: dict[str, str] = {}
            audit_volumes: set[str] = set()
            persistent_volumes: dict[str, set[str]] = {"plc-retention": set(), "scada-history": set()}
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                all_healthy = True
                for container_id in ids:
                    details = json.loads(subprocess.check_output(
                        ["docker", "inspect", container_id], text=True,
                    ))[0]
                    state = details["State"]
                    if state["Status"] != "running":
                        logs = subprocess.run(["docker", "logs", container_id], capture_output=True, text=True)
                        raise AssertionError(f"Bundle container exited: {state}; {logs.stderr[-2000:]}{logs.stdout[-2000:]}")
                    if state.get("Health", {}).get("Status") != "healthy":
                        all_healthy = False
                    if details["HostConfig"].get("PortBindings"):
                        raise AssertionError(f"Bundle published host ports: {details['HostConfig']['PortBindings']}")
                    labels = details["Config"].get("Labels") or {}
                    node_id = labels.get("anvil.bundle_node_id")
                    if not node_id:
                        raise AssertionError("Bundle container lacks its node identity label")
                    found_nodes.add(node_id)
                    container_by_node[node_id] = container_id
                    if node_id in {"portable-plc", "portable-modbus"}:
                        mounts = [mount for mount in details.get("Mounts", [])
                                  if mount.get("Destination") == "/var/lib/anvil/protocol-audit"]
                        if len(mounts) != 1 or mounts[0].get("Type") != "volume":
                            raise AssertionError(f"Protocol audit volume missing for {node_id}: {mounts}")
                        volume = json.loads(subprocess.check_output(
                            ["docker", "volume", "inspect", mounts[0]["Name"]], text=True,
                        ))[0]
                        volume_labels = volume.get("Labels") or {}
                        if (volume_labels.get("anvil.bundle") != "true"
                                or volume_labels.get("anvil.bundle_node_id") != node_id
                                or volume_labels.get("anvil.bundle_scenario_id") != scenario_id):
                            raise AssertionError(f"Protocol audit volume labels mismatch: {volume_labels}")
                        audit_volumes.add(mounts[0]["Name"])
                    expected_persistent = {
                        "portable-plc": ("/var/lib/anvil/retention", "plc-retention"),
                        "portable-scada": ("/var/lib/anvil/scada-history", "scada-history"),
                    }.get(node_id)
                    if expected_persistent:
                        target, purpose = expected_persistent
                        data_mounts = [mount for mount in details.get("Mounts", [])
                                       if mount.get("Destination") == target]
                        if len(data_mounts) != 1 or data_mounts[0].get("Type") != "volume":
                            raise AssertionError(f"{purpose} volume missing for {node_id}: {data_mounts}")
                        volume = json.loads(subprocess.check_output(
                            ["docker", "volume", "inspect", data_mounts[0]["Name"]], text=True,
                        ))[0]
                        volume_labels = volume.get("Labels") or {}
                        if (volume_labels.get("anvil.bundle") != "true"
                                or volume_labels.get("anvil.bundle_node_id") != node_id
                                or volume_labels.get("anvil.purpose") != purpose):
                            raise AssertionError(f"{purpose} volume labels mismatch: {volume_labels}")
                        persistent_volumes[purpose].add(data_mounts[0]["Name"])
                    network_names = list(details["NetworkSettings"]["Networks"])
                    if len(network_names) != 1:
                        raise AssertionError(f"Unexpected network attachments: {network_names}")
                    network = json.loads(subprocess.check_output(
                        ["docker", "network", "inspect", network_names[0]], text=True,
                    ))[0]
                    if not network.get("Internal") or network["IPAM"]["Config"][0]["Subnet"] != str(subnet):
                        raise AssertionError(f"Bundle network is not isolated on {subnet}: {network}")
                if all_healthy:
                    break
                time.sleep(.5)
            else:
                raise TimeoutError("Standalone bundle containers did not become healthy")
            if found_nodes != {"portable-plc", "portable-modbus", "portable-scada"}:
                raise AssertionError(f"Unexpected bundle nodes: {found_nodes}")
            if len(set(audit_volumes)) != 2:
                raise AssertionError(f"Protocol audit volumes are not per-node: {audit_volumes}")
            if any(len(names) != 1 for names in persistent_volumes.values()):
                raise AssertionError(f"Persistent bundle data volumes missing: {persistent_volumes}")
            protocol_probe = "\n".join((
                "import json",
                "from snap7.client import Client",
                "from pymodbus.client import ModbusTcpClient",
                "s7 = Client()",
                "s7.connect('portable-plc', 0, 1)",
                "before = s7.db_read(1, 0, 1)",
                "before[0] |= 1",
                "s7.db_write(1, 0, before)",
                "s7_value = bool(s7.db_read(1, 0, 1)[0] & 1)",
                "s7.disconnect()",
                "assert s7_value, 'Snap7 DB write/read did not persist'",
                "modbus = ModbusTcpClient('portable-modbus', port=502, timeout=3)",
                "assert modbus.connect(), 'PyModbus could not connect to the bundle server'",
                "written = modbus.write_coil(0, True, device_id=1)",
                "assert not written.isError(), f'coil write failed: {written}'",
                "coil = modbus.read_coils(0, count=1, device_id=1)",
                "assert not coil.isError() and coil.bits[0], f'coil read/write mismatch: {coil}'",
                "discrete = modbus.read_discrete_inputs(0, count=1, device_id=1)",
                "assert not discrete.isError(), f'discrete input read failed: {discrete}'",
                "written_register = modbus.write_register(0, 1234, device_id=1)",
                "assert not written_register.isError(), f'holding register write failed: {written_register}'",
                "holding = modbus.read_holding_registers(0, count=1, device_id=1)",
                "assert not holding.isError() and holding.registers[0] == 1234, f'holding register mismatch: {holding}'",
                "input_register = modbus.read_input_registers(0, count=1, device_id=1)",
                "assert not input_register.isError(), f'input register read failed: {input_register}'",
                "modbus.close()",
                "print(json.dumps({'snap7_db_write_read': s7_value, 'modbus_coil_write_read': coil.bits[0], 'discrete_input_read': discrete.bits[0], 'modbus_holding_register_write_read': holding.registers[0], 'input_register_read': input_register.registers[0]}, sort_keys=True))",
            ))
            protocol_result = _run([
                "docker", "exec", container_by_node["portable-scada"],
                "python", "-c", protocol_probe,
            ], cwd=directory, timeout=30).stdout.strip()
            print(json.dumps({"result": "PASS", "project": project, "subnet": str(subnet),
                              "nodes": sorted(found_nodes), "healthy_containers": len(ids),
                              "host_ports": {}, "protocol_audit_volumes": sorted(audit_volumes),
                              "protocol_probe": json.loads(protocol_result),
                              "persistent_data_volumes": {key: sorted(value)
                                                          for key, value in persistent_volumes.items()}},
                             sort_keys=True))
            return 0
        finally:
            subprocess.run(["docker", "compose", "-p", project, "-f", str(compose_file),
                            "down", "--remove-orphans", "-v"], cwd=directory,
                           check=False, capture_output=True, text=True, timeout=60)


if __name__ == "__main__":
    raise SystemExit(main())

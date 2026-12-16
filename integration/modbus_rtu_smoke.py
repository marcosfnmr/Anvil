"""Verify Modbus RTU bytes through the scenario's private raw serial tunnel."""
from __future__ import annotations

import json
import os
import time
import uuid
from ipaddress import ip_network

import docker
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from main import create_app
from models.audit import ScenarioAuditEvent
from models.scenario import ScenarioCreate
from models.db import get_session
from routes.scenarios import get_docker_manager
from services.docker_manager import DockerManager
from services.modbus_operations import read_device_values, write_device_point
from services.hmi_operations import hmi_operation
from services.scada_operations import scada_operation
from services.protocol_trace_collector import collect_protocol_traces_once
from devices.modbus_tcp import ModbusTcpDevice
from devices.scada import ScadaDevice
from devices.field_runtime import FieldRuntime
from devices.virtual import HmiDevice
from services.scenario_service import ScenarioService


def free_subnet(client: docker.DockerClient) -> str:
    used = []
    for network in client.networks.list(filters={"label": "anvil.managed=true"}):
        for item in (network.attrs.get("IPAM") or {}).get("Config") or []:
            if item.get("Subnet"):
                used.append(ip_network(item["Subnet"]))
    for third in range(170, 240):
        candidate = ip_network(f"10.248.{third}.0/24")
        if all(not candidate.overlaps(item) for item in used):
            return str(candidate)
    raise RuntimeError("No free integration subnet in 10.248.170.0/24–10.248.239.0/24")


CLIENT_SCRIPT = r'''
import json, sys
from pymodbus.client import ModbusSerialClient
from pymodbus.pdu.mei_message import ReadDeviceInformationRequest
host, port, unit_id, baudrate, parity = sys.argv[1:]
client = ModbusSerialClient(f"socket://{host}:{port}", baudrate=int(baudrate), bytesize=8,
                            parity=parity, stopbits=1, timeout=2, retries=1)
if not client.connect():
    raise SystemExit("Unable to connect to virtual RTU serial tunnel")
try:
    kwargs = {"device_id": int(unit_id)}
    identity = client.execute(False, ReadDeviceInformationRequest(read_code=2, dev_id=int(unit_id)))
    if identity.isError() or identity.information.get(0) != b"Anvil":
        raise SystemExit(f"RTU FC43/14 device identification failed: {identity}")
    # Exercise the same safe diagnostics as the TCP probe. FC08 subfunction
    # 0x00 only echoes its payload and does not change device state.
    exception_status = client.read_exception_status(**kwargs)
    loopback = client.diag_query_data(b"anvil", **kwargs)
    event_counter = client.diag_get_comm_event_counter(**kwargs)
    event_log = client.diag_get_comm_event_log(**kwargs)
    server_id = client.report_device_id(**kwargs)
    assert not exception_status.isError() and 0 <= exception_status.status <= 255, exception_status
    assert not loopback.isError() and loopback.message == b"anvil", loopback
    assert not event_counter.isError() and event_counter.status, event_counter
    assert not event_log.isError() and event_log.status, event_log
    assert not server_id.isError() and b"Anvil" in server_id.identifier, server_id
    coil = client.read_coils(0, count=1, **kwargs)
    holding = client.read_holding_registers(4, count=1, **kwargs)
    input_register = client.read_input_registers(7, count=1, **kwargs)
    discrete_input = client.read_discrete_inputs(2, count=1, **kwargs)
    if coil.isError() or holding.isError() or input_register.isError() or discrete_input.isError():
        raise SystemExit("Initial RTU read returned a Modbus exception")
    assert coil.bits[0] is False
    assert holding.registers[0] == 1234
    assert input_register.registers[0] == 42
    assert discrete_input.bits[0] is True
    assert not client.write_coil(0, True, **kwargs).isError()
    assert not client.write_register(4, 5432, **kwargs).isError()
    assert client.read_coils(0, count=1, **kwargs).bits[0] is True
    assert client.read_holding_registers(4, count=1, **kwargs).registers[0] == 5432
    coils = client.write_coils(0, [False, True], **kwargs)
    if coils.isError() or coils.function_code != 15:
        raise SystemExit(f"RTU FC15 Write Multiple Coils failed: {coils}")
    registers = client.write_registers(4, [4321, 5432], **kwargs)
    if registers.isError() or registers.function_code != 16:
        raise SystemExit(f"RTU FC16 Write Multiple Registers failed: {registers}")
    coil_values = client.read_coils(0, count=2, **kwargs)
    register_values = client.read_holding_registers(4, count=2, **kwargs)
    assert not coil_values.isError() and coil_values.bits[:2] == [False, True], coil_values
    assert not register_values.isError() and register_values.registers == [4321, 5432], register_values
    masked = client.mask_write_register(address=4, and_mask=0xFF00, or_mask=0x0005, **kwargs)
    if masked.isError() or masked.function_code != 22:
        raise SystemExit(f"RTU FC22 Mask Write Register failed: {masked}")
    masked_value = client.read_holding_registers(4, count=1, **kwargs)
    assert not masked_value.isError() and masked_value.registers == [0x1005], masked_value
    combined = client.readwrite_registers(read_address=4, read_count=2, write_address=4,
                                          values=[4321, 5432], **kwargs)
    if combined.isError() or combined.function_code != 23:
        raise SystemExit(f"RTU FC23 Read/Write Multiple Registers failed: {combined}")
    assert combined.registers == [4321, 5432], combined
    print(json.dumps({"read_functions": [1, 2, 3, 4, 7], "diagnostic_functions": [8, 11, 12, 17], "device_identification": [43, 14], "single_write_functions": [5, 6],
                      "multiple_write_functions": [coils.function_code, registers.function_code],
                      "mask_write_function": masked.function_code, "readwrite_function": combined.function_code,
                      "multiple_coils": coil_values.bits[:2], "multiple_registers": register_values.registers}))
finally:
    client.close()
'''


BEHAVIOR_SCRIPT = r'''
import sys, time
from pymodbus.client import ModbusSerialClient
from pymodbus.exceptions import ModbusException
host, port, unit_id, profile = sys.argv[1:]
client = ModbusSerialClient(f"socket://{host}:{port}", baudrate=9600, bytesize=8,
                            parity="N", stopbits=1, timeout=0.6, retries=0)
if not client.connect():
    raise SystemExit("Unable to connect to RTU behavior profile")
try:
    started = time.monotonic()
    try:
        response = client.read_coils(0, count=1, device_id=int(unit_id))
    except ModbusException:
        response = None
    elapsed_ms = (time.monotonic() - started) * 1000
    if profile == "device_failure":
        if not response.isError() or response.exception_code != 4:
            raise SystemExit(f"RTU Device Failure was not returned: {response}")
        if not 30 <= elapsed_ms <= 400:
            raise SystemExit(f"Configured RTU delay/jitter outside bounds: {elapsed_ms} ms")
        print(f"RTU behavior OK: Device Failure exception after {elapsed_ms:.0f} ms configured delay/jitter")
    elif profile == "drop_recover":
        if response is not None and not response.isError():
            raise SystemExit(f"Seeded first request should time out: {response}")
        recovered = client.read_coils(0, count=1, device_id=int(unit_id))
        if recovered.isError() or recovered.bits[0] is not True:
            raise SystemExit(f"RTU response did not recover on the same serial tunnel: {recovered}")
        print("RTU behavior OK: seeded dropped response timed out, then the same serial tunnel recovered")
finally:
    client.close()
'''


def main() -> None:
    image = os.environ.get("ANVIL_MODBUS_IMAGE")
    scada_image = os.environ.get("ANVIL_SCADA_IMAGE")
    field_image = os.environ.get("ANVIL_FIELD_IMAGE")
    if not image or not scada_image or not field_image:
        raise RuntimeError("Set ANVIL_MODBUS_IMAGE, ANVIL_SCADA_IMAGE and ANVIL_FIELD_IMAGE to built runtime images")
    # The API deployment pins the configured adapter images before creating
    # containers. Keep these adapters aligned with the smoke's local images.
    ModbusTcpDevice.image = image
    ScadaDevice.image = scada_image
    FieldRuntime.image = field_image
    HmiDevice._image = os.environ.get("ANVIL_HMI_IMAGE", scada_image)
    client = docker.from_env()
    manager = DockerManager(client=client)
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    app = create_app(initialize_database=False)

    def session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_docker_manager] = lambda: manager
    subnet = ip_network(free_subnet(client))
    payload = ScenarioCreate.model_validate({
        "name": "Modbus RTU closed-loop control smoke",
        "network": {"subnet": str(subnet)},
        "devices": [{
            "node_id": "rtu", "device_type": "modbus-tcp", "name": "RTU slave",
            "ip": str(subnet.network_address + 10),
            "config": {
                "transport": "rtu", "unit_id": 17, "port": 1502,
                "baudrate": 9600, "bytesize": 8, "parity": "N", "stopbits": 1,
                "points": [
                    {"type": "coil", "name": "Pump", "address": 0, "initial_value": False},
                    {"type": "coil", "name": "Pump auxiliary", "address": 1, "initial_value": False},
                    {"type": "discrete_input", "name": "Door", "address": 2, "initial_value": True},
                    {"type": "holding_register", "name": "Speed", "address": 4, "initial_value": 1234},
                    {"type": "holding_register", "name": "Speed auxiliary", "address": 5, "initial_value": 0},
                    {"type": "input_register", "name": "Pressure", "address": 7, "initial_value": 42},
                ],
            },
        }, {
            "node_id": "rtu-failure", "device_type": "modbus-tcp", "name": "RTU failure profile",
            "ip": str(subnet.network_address + 13),
            "config": {
                "transport": "rtu", "unit_id": 18, "port": 1503,
                "baudrate": 9600, "response_delay_ms": 30, "response_jitter_ms": 15,
                "response_jitter_distribution": "uniform", "response_jitter_seed": 2026,
                "fault_mode": "device_failure", "fault_probability": 1.0,
                "points": [{"type": "coil", "name": "Fault test", "address": 0, "initial_value": True}],
            },
        }, {
            "node_id": "rtu-drop", "device_type": "modbus-tcp", "name": "RTU response drop profile",
            "ip": str(subnet.network_address + 14),
            "config": {
                "transport": "rtu", "unit_id": 19, "port": 1504,
                "baudrate": 9600, "fault_mode": "disconnect", "fault_probability": 0.6,
                "fault_seed": 17,
                "points": [{"type": "coil", "name": "Recovery test", "address": 0, "initial_value": True}],
            },
        }, {
            "node_id": "scada", "device_type": "scada", "name": "RTU SCADA",
            "ip": str(subnet.network_address + 11),
            "config": {"target_node_ids": "rtu", "poll_interval_ms": 5000, "history_capacity": 4, "alarms": []},
        }, {
            "node_id": "hmi", "device_type": "hmi", "name": "RTU HMI",
            "ip": str(subnet.network_address + 12),
            "config": {"role": "hmi", "summary": "RTU test panel", "target_node_ids": "rtu"},
        }],
        "field_objects": [
            {"object_id": "pump-field", "type": "pump", "name": "RTU controlled pump",
             "initial_state": False, "response_seconds": 0, "flow_min": 0, "flow_max": 120,
             "unit": "L/min"},
            {"object_id": "valve-field", "type": "proportional_valve", "name": "RTU proportional valve",
             "initial_opening_pct": 0, "response_seconds": 0, "flow_rate_lpm": 40},
            {"object_id": "tank-field", "type": "tank", "name": "RTU receiver tank",
             "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
        ],
        "signal_connections": [
            {"connection_id": "rtu-pump-command",
             "source": {"kind": "device", "node_id": "rtu", "address": "coil:0"},
             "target": {"kind": "field", "object_id": "pump-field", "port": "command"}},
            {"connection_id": "rtu-valve-setpoint",
             "source": {"kind": "device", "node_id": "rtu", "address": "holding_register:5"},
             "target": {"kind": "field", "object_id": "valve-field", "port": "command"},
             "conversion": {"input_min": 0, "input_max": 10000, "output_min": 0, "output_max": 100}},
        ],
        "process_connections": [
            {"connection_id": "rtu-pump-to-valve",
             "source": {"object_id": "pump-field", "port": "flow"},
             "target": {"object_id": "valve-field", "port": "process_in"}},
            {"connection_id": "rtu-valve-to-tank",
             "source": {"object_id": "valve-field", "port": "process_out"},
             "target": {"object_id": "tank-field", "port": "inlet"}},
        ],
    })
    scenario_id = None
    try:
        with TestClient(app) as api:
            created = api.post("/api/scenarios", json=payload.model_dump(mode="json"))
            if created.status_code != 201:
                raise AssertionError(f"RTU scenario creation failed: {created.status_code} {created.text}")
            scenario_id = created.json()["id"]
            deployed = api.post(f"/api/scenarios/{scenario_id}/deploy")
            if deployed.status_code != 200 or deployed.json().get("status") != "running":
                raise AssertionError(f"RTU scenario did not become healthy: {deployed.status_code} {deployed.text}")
            with Session(engine) as session:
                runtime = ScenarioService(session).get_record(scenario_id).runtime_devices()
            device = next(container for container in client.containers.list(
                filters={"label": f"anvil.scenario_id={scenario_id}"})
                          if container.labels.get("anvil.node_id") == "rtu")
        if device.attrs["HostConfig"].get("PortBindings"):
            raise AssertionError("RTU service unexpectedly published a host port")
        networks = device.attrs["NetworkSettings"]["Networks"]
        if len(networks) != 1:
            raise AssertionError(f"Expected one private scenario network, found {list(networks)}")
        network_name = next(iter(networks))
        try:
            result = client.containers.run(
                image,
                command=["python", "-c", CLIENT_SCRIPT, str(subnet.network_address + 10), "1502", "17", "9600", "N"],
                network=network_name,
                detach=False,
                remove=True,
            )
        except docker.errors.ContainerError:
            print(device.logs(tail=100).decode("utf-8", errors="replace"))
            raise
        print("PASS: separate scenario container handled FC01–08, FC11/12, FC15/16, FC17, FC22/23 and FC43/14 over RTU raw tunnel; no host port published")
        if result:
            print(result.decode("utf-8", errors="replace").strip())
        for node_id, node_ip, node_port, unit_id, profile in (
            ("rtu-failure", str(subnet.network_address + 13), 1503, 18, "device_failure"),
            ("rtu-drop", str(subnet.network_address + 14), 1504, 19, "drop_recover"),
        ):
            profile_container = next(container for container in client.containers.list(
                filters={"label": f"anvil.scenario_id={scenario_id}"})
                                     if container.labels.get("anvil.node_id") == node_id)
            if profile_container.attrs["HostConfig"].get("PortBindings"):
                raise AssertionError(f"{node_id} unexpectedly published a host port")
            output = client.containers.run(
                image,
                command=["python", "-c", BEHAVIOR_SCRIPT, node_ip, str(node_port), str(unit_id), profile],
                network=network_name,
                detach=False,
                remove=True,
            )
            if output:
                print(output.decode("utf-8", errors="replace").strip())
        rtu_device = next(item for item in runtime if item["node_id"] == "rtu")
        api_values = read_device_values(manager, scenario_id, rtu_device)["values"]
        if [item["value"] for item in api_values] != [False, True, True, 4321, 5432, 42]:
            raise AssertionError(f"Anvil Modbus operations did not read RTU tunnel values: {api_values}")
        write_device_point(manager, scenario_id, rtu_device, rtu_device["config"]["points"][0], False)
        api_values = read_device_values(manager, scenario_id, rtu_device)["values"]
        if [item["value"] for item in api_values] != [False, True, True, 4321, 5432, 42]:
            raise AssertionError(f"Anvil Modbus operations did not write/read RTU coil: {api_values}")
        print("PASS: Anvil's managed-device read/write operations also use the RTU serial client")

        if "rtu" not in manager.protocol_audit_queue_nodes(scenario_id):
            raise AssertionError("Modbus RTU runtime is missing its durable protocol audit queue")
        collected = collect_protocol_traces_once(engine, manager, scenario_id=scenario_id)
        with Session(engine) as session:
            events = session.exec(select(ScenarioAuditEvent).where(
                ScenarioAuditEvent.scenario_id == scenario_id,
                ScenarioAuditEvent.event_type == "protocol.modbus_operation",
            )).all()
            details = [json.loads(item.details_json) for item in events]
        if collected < 2 or not any(item.get("source") == "rtu-serial"
                                    and item.get("operation") == "write_coil" for item in details):
            raise AssertionError(f"RTU coil write did not reach backend audit: {details}")
        if not any(item.get("source") == "rtu-serial"
                   and item.get("operation") == "write_holding_register" for item in details):
            raise AssertionError(f"RTU register write did not reach backend audit: {details}")
        # trace_id is an opaque digest; scanning its hexadecimal text for a
        # decimal process value creates random false positives. Inspect the
        # structured audit fields instead and never treat the digest as data.
        audit_data = [
            {key: value for key, value in item.items() if key != "trace_id"}
            for item in details
        ]
        if any("value" in item or "values" in item
               or any(value in {4321, 5432} for value in item.values())
               for item in audit_data):
            raise AssertionError("Backend protocol audit must not contain process values")
        if collect_protocol_traces_once(engine, manager, scenario_id=scenario_id) != 0:
            raise AssertionError("Replaying an acknowledged RTU batch must not duplicate audit events")
        pending = manager.read_protocol_audit_queue(scenario_id, "rtu", limit=1000)
        if pending.get("pending_count") != 0:
            raise AssertionError(f"Backend did not acknowledge the committed RTU audit batch: {pending}")
        print("PASS: RTU writes reached backend audit without values; collector acknowledged and deduplicated the queue")

        points = ModbusTcpDevice().build_io_map(rtu_device)
        hmi_values = hmi_operation(manager, scenario_id, "hmi", rtu_device, points)
        if [item["value"] for item in hmi_values] != [False, True, True, 4321, 5432, 42]:
            raise AssertionError(f"HMI did not read RTU values: {hmi_values}")
        hmi_write = hmi_operation(manager, scenario_id, "hmi", rtu_device, points,
                                  address="holding_register:4", value=6789)
        if hmi_write[0]["value"] != 6789:
            raise AssertionError(f"HMI did not write RTU holding register: {hmi_write}")
        scada_write = scada_operation(manager, scenario_id, "scada", "write", {
            "target_node_id": "rtu", "address": "holding_register:5", "value": 7777,
        })
        if scada_write.get("value") != 7777:
            raise AssertionError(f"SCADA did not write the RTU holding register: {scada_write}")
        api_values = read_device_values(manager, scenario_id, rtu_device)["values"]
        if next(item["value"] for item in api_values if item["address"] == "holding_register:5") != 7777:
            raise AssertionError(f"SCADA RTU write was not visible to a separate Modbus client: {api_values}")
        new_audit_events = collect_protocol_traces_once(engine, manager, scenario_id=scenario_id)
        with Session(engine) as session:
            scada_write_audited = session.exec(select(ScenarioAuditEvent).where(
                ScenarioAuditEvent.scenario_id == scenario_id,
                ScenarioAuditEvent.event_type == "protocol.modbus_operation",
            )).all()
            scada_write_details = [json.loads(item.details_json) for item in scada_write_audited]
        if new_audit_events < 1 or not any(
            item.get("source") == "rtu-serial" and item.get("function_code") == 6
            and item.get("address") == 5 for item in scada_write_details
        ):
            raise AssertionError(f"SCADA RTU write did not reach backend protocol audit: {scada_write_details}")

        scada_pump_write = scada_operation(manager, scenario_id, "scada", "write", {
            "target_node_id": "rtu", "address": "coil:0", "value": True,
        })
        if scada_pump_write.get("value") is not True:
            raise AssertionError(f"SCADA did not start the RTU-controlled pump: {scada_pump_write}")
        new_audit_events = collect_protocol_traces_once(engine, manager, scenario_id=scenario_id)
        with Session(engine) as session:
            scada_pump_audit = session.exec(select(ScenarioAuditEvent).where(
                ScenarioAuditEvent.scenario_id == scenario_id,
                ScenarioAuditEvent.event_type == "protocol.modbus_operation",
            )).all()
            scada_pump_details = [json.loads(item.details_json) for item in scada_pump_audit]
        if new_audit_events < 1 or not any(
            item.get("source") == "rtu-serial" and item.get("function_code") == 5
            and item.get("address") == 0 for item in scada_pump_details
        ):
            raise AssertionError(f"SCADA pump command did not reach backend protocol audit: {scada_pump_details}")

        field_deadline = time.monotonic() + 20
        field_states = {}
        while time.monotonic() < field_deadline:
            field_response = api.get(f"/api/scenarios/{scenario_id}/field/values")
            if field_response.status_code == 200:
                field_states = {item["object_id"]: item for item in field_response.json()["objects"]}
                if (field_states["tank-field"]["inflow_lpm"] > 30
                        and field_states["tank-field"]["volume_liters"] > 0
                        and abs(field_states["valve-field"]["opening_pct"] - 77.77) < 0.1):
                    break
            time.sleep(0.2)
        if (not field_states or field_states["tank-field"]["inflow_lpm"] <= 30
                or field_states["tank-field"]["volume_liters"] <= 0
                or abs(field_states["valve-field"]["opening_pct"] - 77.77) >= 0.1):
            raise AssertionError(f"SCADA RTU writes did not drive the field process: {field_states}")

        # A fresh SCADA process can spend several serial timeouts on its first
        # complete poll, especially while the preceding independent clients
        # have just used the same PTY-backed RTU tunnel.
        deadline = time.monotonic() + 30
        snapshot = None
        while time.monotonic() < deadline:
            snapshot = scada_operation(manager, scenario_id, "scada", "snapshot")
            snapshot_values = {item["address"]: item.get("value") for item in snapshot.get("values", [])}
            if (len(snapshot_values) == 6 and all(item.get("quality") == "good" for item in snapshot["values"])
                    and snapshot_values.get("coil:0") is True
                    and snapshot_values.get("holding_register:4") == 6789
                    and snapshot_values.get("holding_register:5") == 7777):
                break
            time.sleep(0.5)
        scada_values = {item["address"]: item["value"] for item in (snapshot or {}).get("values", [])}
        if scada_values != {"coil:0": True, "coil:1": True, "discrete_input:2": True,
                            "holding_register:4": 6789, "holding_register:5": 7777,
                            "input_register:7": 42}:
            for container in client.containers.list(filters={"label": f"anvil.scenario_id={scenario_id}"}):
                print(f"--- {container.labels.get('anvil.node_id')} logs ---")
                print(container.logs(tail=100).decode("utf-8", errors="replace"))
            raise AssertionError(f"SCADA did not acquire RTU points through the serial tunnel: {snapshot}")
        print("PASS: HMI/SCADA controlled RTU points; SCADA RTU coil/register writes drove pump flow, proportional valve and tank volume; six points were reacquired and writes audited")
    finally:
        try:
            if scenario_id:
                manager.stop(scenario_id)
                manager.delete_retention_volumes(scenario_id)
        finally:
            engine.dispose()
            client.close()


if __name__ == "__main__":
    main()

"""Exercise permission-checked SCADA API writes against real S7/Modbus containers."""
from __future__ import annotations

import os
import json
import subprocess
import uuid
from ipaddress import ip_network

import docker
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from main import create_app
from models.db import get_session
from routes.scenarios import get_docker_manager
from services.docker_manager import DockerManager
from services.modbus_operations import read_device_values as read_modbus_values
from services.plc_operations import read_device_values as read_plc_values
from services.scenario_service import ScenarioService


def free_subnet(client):
    used = [entry["Subnet"] for network in client.networks.list(filters={"label": "anvil.managed=true"})
            for entry in (network.attrs.get("IPAM") or {}).get("Config") or [] if entry.get("Subnet")]
    for third in range(170, 240):
        candidate = ip_network(f"10.246.{third}.0/24")
        if all(not candidate.overlaps(ip_network(item)) for item in used):
            return candidate
    raise RuntimeError("No free integration subnet in 10.246.170.0/24–10.246.239.0/24")


def main() -> None:
    names = ("ANVIL_PLC_IMAGE", "ANVIL_MODBUS_IMAGE", "ANVIL_SCADA_IMAGE", "ANVIL_FIELD_IMAGE")
    if not all(os.environ.get(name) for name in names):
        raise RuntimeError("Set ANVIL_PLC_IMAGE, ANVIL_MODBUS_IMAGE and ANVIL_SCADA_IMAGE to local images")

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
    scenario_id = None
    scenario_key = str(uuid.uuid4())

    try:
        subnet = free_subnet(client)
        with TestClient(app) as api:
            created = api.post("/api/scenarios", json={
                "name": "SCADA native control smoke",
                "network": {"subnet": str(subnet)},
                "devices": [
                {"node_id": "scada", "device_type": "scada", "name": "SCADA",
                     "ip": str(subnet.network_address + 10),
                     "config": {"target_node_ids": "plc,modbus", "poll_interval_ms": 250, "history_capacity": 4, "alarms": []}},
                    {"node_id": "plc", "device_type": "plc-s7", "name": "S7 PLC",
                     "ip": str(subnet.network_address + 11),
                     "config": {"components": [
                         {"type": "valve", "name": "Inlet valve"},
                         {"type": "io_channel", "channel_id": "valve-setpoint", "name": "Valve opening setpoint", "direction": "output", "data_type": "REAL", "unit": "%", "min_value": 0, "max_value": 100},
                         {"type": "io_channel", "channel_id": "darcy-pressure", "name": "Darcy outlet pressure", "direction": "input", "data_type": "REAL", "unit": "kPa", "byte_offset": 20},
                         {"type": "io_channel", "channel_id": "darcy-pump-command", "name": "Darcy pump command", "direction": "output", "data_type": "BOOL", "byte_offset": 24, "bit_offset": 0},
                         {"type": "io_channel", "channel_id": "darcy-pump-feedback", "name": "Darcy pump feedback", "direction": "input", "data_type": "BOOL", "byte_offset": 25, "bit_offset": 0},
                     ], "control_rules": [{"name": "Low Darcy pressure starts pump", "input_component": "Darcy outlet pressure", "output_component": "Darcy pump command", "mode": "below", "setpoint": 0.1, "hysteresis": 0.1}]}},
                    {"node_id": "hmi", "device_type": "hmi", "name": "HMI",
                     "ip": str(subnet.network_address + 14),
                     "config": {"role": "hmi", "summary": "Operator panel", "target_node_ids": "plc,modbus"}},
                    {"node_id": "modbus", "device_type": "modbus-tcp", "name": "Modbus device",
                     "ip": str(subnet.network_address + 12),
                     "config": {"unit_id": 1, "port": 1502, "points": [
                         {"type": "coil", "name": "Pump start"},
                         {"type": "holding_register", "name": "Setpoint", "initial_value": 10},
                         {"type": "input_register", "name": "Read only", "initial_value": 42},
                     ]}},
                    {"node_id": "unselected", "device_type": "modbus-tcp", "name": "Unselected device",
                     "ip": str(subnet.network_address + 13),
                     "config": {"unit_id": 1, "port": 1502, "points": [
                         {"type": "coil", "name": "Unselected coil"},
                     ]}},
                ],
                "field_objects": [
                    {"object_id": "pump-field", "type": "pump", "name": "Feed pump", "initial_state": False,
                     "response_seconds": 0, "flow_min": 0, "flow_max": 120, "unit": "L/min"},
                    {"object_id": "valve-field", "type": "proportional_valve", "name": "Proportional valve",
                     "initial_opening_pct": 0, "response_seconds": 0, "flow_rate_lpm": 60},
                    {"object_id": "modbus-valve-field", "type": "proportional_valve", "name": "Modbus proportional valve",
                     "initial_opening_pct": 0, "response_seconds": 0, "flow_rate_lpm": 40},
                    {"object_id": "tank-field", "type": "tank", "name": "Receiver tank",
                     "capacity_liters": 100, "initial_level_liters": 0, "outlet_flow_lpm": 0},
                    {"object_id": "darcy-pump", "type": "pump", "name": "Darcy loop pump",
                     "initial_state": False, "response_seconds": 0, "flow_min": 0,
                     "flow_max": 100, "max_head_kpa": 100},
                    {"object_id": "darcy-pipe", "type": "pipe", "name": "Darcy pressure pipe",
                     "max_flow_lpm": 100, "loss_model": "darcy_weisbach",
                     "diameter_mm": 30, "length_m": 50, "roughness_mm": 0.045,
                     "minor_loss_coefficient": 20},
                    {"object_id": "darcy-tank", "type": "tank", "name": "Darcy receiver",
                     "capacity_liters": 100000, "initial_level_liters": 0,
                     "outlet_flow_lpm": 0},
                    {"object_id": "darcy-pressure", "type": "analog_sensor",
                     "name": "Darcy outlet pressure sensor", "unit": "kPa",
                     "min_value": 0, "max_value": 150,
                     "simulation": {"mode": "process"}},
                ],
                "signal_connections": [
                    {"connection_id": "pump-command", "source": {"kind": "device", "node_id": "plc", "address": "DB1.DBX0.0"}, "target": {"kind": "field", "object_id": "pump-field", "port": "command"}},
                    {"connection_id": "valve-setpoint", "source": {"kind": "device", "node_id": "plc", "channel_id": "valve-setpoint", "address": "DB1.DBD2"}, "target": {"kind": "field", "object_id": "valve-field", "port": "command"}},
                    {"connection_id": "modbus-valve-setpoint", "source": {"kind": "device", "node_id": "modbus", "address": "holding_register:0"}, "target": {"kind": "field", "object_id": "modbus-valve-field", "port": "command"}, "conversion": {"input_min": 0, "input_max": 1000, "output_min": 0, "output_max": 100}},
                    {"connection_id": "darcy-pressure-feedback", "source": {"kind": "field", "object_id": "darcy-pressure", "port": "value"}, "target": {"kind": "device", "node_id": "plc", "channel_id": "darcy-pressure", "address": "DB1.DBD20"}},
                    {"connection_id": "darcy-pump-command", "source": {"kind": "device", "node_id": "plc", "channel_id": "darcy-pump-command", "address": "DB1.DBX24.0"}, "target": {"kind": "field", "object_id": "darcy-pump", "port": "command"}},
                    {"connection_id": "darcy-pump-feedback", "source": {"kind": "field", "object_id": "darcy-pump", "port": "state"}, "target": {"kind": "device", "node_id": "plc", "channel_id": "darcy-pump-feedback", "address": "DB1.DBX25.0"}},
                ],
                "process_connections": [
                    {"connection_id": "pump-to-valve", "source": {"object_id": "pump-field", "port": "flow"}, "target": {"object_id": "valve-field", "port": "process_in"}},
                    {"connection_id": "valve-to-tank", "source": {"object_id": "valve-field", "port": "process_out"}, "target": {"object_id": "tank-field", "port": "inlet"}},
                    {"connection_id": "darcy-pump-pipe", "source": {"object_id": "darcy-pump", "port": "flow"}, "target": {"object_id": "darcy-pipe", "port": "process_in"}},
                    {"connection_id": "darcy-pipe-tank", "source": {"object_id": "darcy-pipe", "port": "process_out"}, "target": {"object_id": "darcy-tank", "port": "inlet"}},
                    {"connection_id": "darcy-pressure-tap", "source": {"object_id": "darcy-pipe", "port": "pressure"}, "target": {"object_id": "darcy-pressure", "port": "measurement"}},
                ],
            })
            if created.status_code != 201:
                raise AssertionError(f"scenario creation failed: {created.status_code} {created.text}")
            scenario_id = created.json()["id"]
            deployed = api.post(f"/api/scenarios/{scenario_id}/deploy")
            if deployed.status_code != 200 or deployed.json().get("status") != "running":
                raise AssertionError(f"scenario deployment failed: {deployed.status_code} {deployed.text}")
            runtime_containers = deployed.json().get("containers", [])
            metric_fields = {"cpu_percent", "memory_usage_bytes", "memory_limit_bytes", "pids"}
            expected_nodes = {"scada", "plc", "hmi", "modbus", "unselected"}
            runtime_node_ids = {item.get("node_id") for item in runtime_containers}
            if (not expected_nodes.issubset(runtime_node_ids)
                    or any(not metric_fields.issubset(item) for item in runtime_containers)):
                raise AssertionError(f"Docker runtime resource metrics were not exposed for every node: {runtime_containers}")

            # Sample the REAL pressure and BOOL actuator feedback in a single
            # native S7 read while the physical signal traverses the HTTP field
            # bridge and the PLC scan applies its hysteresis rule.
            probe = r'''import json,struct,time
from snap7.client import Client
s=Client();s.connect(sys.argv[1],0,1,tcp_port=102)
low=high=running=stopped=False; pressures=[]
try:
 deadline=time.monotonic()+15
 while time.monotonic()<deadline:
  raw=s.db_read(1,20,6)
  pressure=struct.unpack(">f",raw[:4])[0]
  pump_feedback=bool(raw[5]&1)
  pressures.append(pressure)
  low |= pressure < 0.1
  high |= pressure > 0.2
  running |= pump_feedback
  stopped |= not pump_feedback
  if low and high and running and stopped: break
  time.sleep(0.05)
 else: raise AssertionError((low,high,running,stopped,pressures[-10:]))
 print(json.dumps({"low_pressure_seen":low,"high_pressure_seen":high,"pump_running_seen":running,"pump_stopped_seen":stopped,"sample_count":len(pressures),"pressure_min_kpa":min(pressures),"pressure_max_kpa":max(pressures)}))
finally:
 if s.get_connected():s.disconnect()
'''
            subnet_id = f"anvil-{scenario_id[:12]}"
            probe_result = subprocess.run(
                ["docker", "run", "--rm", "--network", subnet_id,
                 "--entrypoint", "python", os.environ["ANVIL_PLC_IMAGE"],
                 "-c", "import sys\n" + probe, str(subnet.network_address + 11)],
                check=True, capture_output=True, text=True, timeout=25,
            )
            probe_result_json = json.loads(probe_result.stdout.strip().splitlines()[-1])
            field_response = api.get(f"/api/scenarios/{scenario_id}/field/values")
            if field_response.status_code != 200:
                raise AssertionError(f"Darcy field state read failed: {field_response.status_code} {field_response.text}")
            darcy_quality = next(
                item["quality"] for item in field_response.json()["connections"]
                if item["connection_id"] == "darcy-pressure-feedback"
            )
            observed = ("low_pressure_seen", "high_pressure_seen",
                        "pump_running_seen", "pump_stopped_seen")
            if darcy_quality != "good" or not all(probe_result_json.get(key) is True for key in observed):
                raise AssertionError(f"Darcy closed loop did not converge: {probe_result_json}, quality={darcy_quality}")
            print(
                "Darcy S7 closed loop: "
                f"pressure {probe_result_json['pressure_min_kpa']:.3f}–"
                f"{probe_result_json['pressure_max_kpa']:.3f} kPa, pump feedback "
                f"on/off observed, field binding quality={darcy_quality}"
            )

            base = f"/api/scenarios/{scenario_id}/scada/scada"
            for point in (
                {"target_node_id": "plc", "address": "DB1.DBX0.0", "value": True},
                {"target_node_id": "plc", "address": "DB1.DBD2", "value": 37.5},
                {"target_node_id": "modbus", "address": "coil:0", "value": True},
                {"target_node_id": "modbus", "address": "holding_register:0", "value": 789},
            ):
                response = api.post(base + "/write", json=point)
                if response.status_code != 200:
                    raise AssertionError(f"SCADA write failed for {point}: {response.status_code} {response.text}")

            hmi_write = api.post(f"/api/scenarios/{scenario_id}/hmi/hmi/write", json={
                "target_node_id": "plc", "address": "DB1.DBD2", "value": 51.25,
            })
            if hmi_write.status_code != 200 or hmi_write.json().get("value") != 51.25:
                raise AssertionError(f"HMI S7 REAL write failed: {hmi_write.status_code} {hmi_write.text}")
            out_of_range = api.post(base + "/write", json={
                "target_node_id": "plc", "address": "DB1.DBD2", "value": 100.1,
            })
            if out_of_range.status_code != 409:
                raise AssertionError(f"SCADA must reject REAL command outside 0–100%: {out_of_range.status_code} {out_of_range.text}")

            # A BOOL PLC output starts the pump while the REAL output sets valve opening.
            for _ in range(30):
                field = api.get(f"/api/scenarios/{scenario_id}/field/values")
                if field.status_code == 200:
                    states = {item["object_id"]: item for item in field.json()["objects"]}
                    if states["tank-field"]["inflow_lpm"] > 30:
                        break
                import time
                time.sleep(.2)
            if field.status_code != 200 or states["tank-field"]["inflow_lpm"] <= 30 or abs(states["modbus-valve-field"]["opening_pct"] - 78.9) > 0.1:
                raise AssertionError(f"S7 REAL setpoint did not drive field flow: {field.status_code} {field.text if field.status_code != 200 else states}")

            for point in (
                {"target_node_id": "modbus", "address": "input_register:0", "value": 99},
                {"target_node_id": "unselected", "address": "coil:0", "value": True},
            ):
                response = api.post(base + "/write", json=point)
                if response.status_code != 403:
                    raise AssertionError(f"SCADA must reject {point}: got {response.status_code} {response.text}")

            with Session(engine) as session:
                record = ScenarioService(session).get_record(scenario_id)
                runtime = {device["node_id"]: device for device in record.runtime_devices()}
                plc_values = read_plc_values(manager, scenario_id, runtime["plc"])["values"]
                modbus_values = read_modbus_values(manager, scenario_id, runtime["modbus"])["values"]
            value_map = {(item["node_id"], item["address"]): item["value"] for item in plc_values + modbus_values}
            assert value_map[("plc", "DB1.DBX0.0")] is True
            assert value_map[("plc", "DB1.DBD2")] == 51.25
            assert value_map[("modbus", "coil:0")] is True
            assert value_map[("modbus", "holding_register:0")] == 789
            assert value_map[("modbus", "input_register:0")] == 42

            events = api.get(f"/api/scenarios/{scenario_id}/audit-events?limit=100")
            if events.status_code != 200:
                raise AssertionError(f"audit query failed: {events.status_code} {events.text}")
            writes = [event for event in events.json()["events"]
                      if event["event_type"] == "operator.point_written" and event["details"].get("source") == "scada"]
            if len(writes) != 4:
                raise AssertionError(f"expected 4 audited SCADA writes, found {len(writes)}")
            if states["valve-field"]["opening_pct"] != 51.25 or states["tank-field"]["inflow_lpm"] <= 30 or abs(states["modbus-valve-field"]["opening_pct"] - 78.9) > 0.1:
                raise AssertionError(f"REAL setpoint did not reach the proportional valve/process: {states}")
            print("PASS: HMI/SCADA APIs wrote real S7 BOOL/REAL and Modbus outputs, read them back and audited writes; S7 REAL drove a proportional valve and measurable flow, Modbus UINT16 scaled to a second proportional valve; SCADA rejected unselected/read-only points")
    finally:
        cleanup_error = None
        if scenario_id:
            try:
                with TestClient(app) as cleanup_api:
                    stopped = cleanup_api.post(f"/api/scenarios/{scenario_id}/stop")
                    if stopped.status_code != 200:
                        raise RuntimeError(
                            f"Could not stop temporary scenario {scenario_id}: "
                            f"HTTP {stopped.status_code} {stopped.text}"
                        )
                    deleted = cleanup_api.delete(f"/api/scenarios/{scenario_id}")
                    if deleted.status_code != 204:
                        raise RuntimeError(
                            f"Could not delete temporary scenario {scenario_id}: "
                            f"HTTP {deleted.status_code} {deleted.text}"
                        )
            except Exception as error:
                cleanup_error = error
                try:
                    manager.stop(scenario_id)
                except Exception:
                    pass
        engine.dispose()
        client.close()
        if cleanup_error is not None:
            raise RuntimeError(
                f"Cleanup failed for temporary scenario {scenario_id}; "
                "the scenario may need manual inspection"
            ) from cleanup_error


if __name__ == "__main__":
    main()

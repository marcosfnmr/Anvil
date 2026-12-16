"""Docker/API integration test for timed Modbus route interception."""
from __future__ import annotations

import json
import os
import re
import socket
import time
from datetime import timedelta
from ipaddress import ip_network

import docker
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from main import create_app
from models.audit import ScenarioAuditEvent
from models.db import get_session
from models.exercise import ExerciseRun
from routes.scenarios import get_docker_manager
from services.docker_manager import DockerManager
from services.exercise_runtime import run_due_exercises
from models.scenario import ScenarioRecord


def free_subnet(client) -> str:
    used = [ip_network(entry["Subnet"]) for network in client.networks.list()
            for entry in ((network.attrs.get("IPAM") or {}).get("Config") or []) if entry.get("Subnet")]
    for third in range(20, 240):
        candidate = ip_network(f"10.247.{third}.0/24")
        if all(not candidate.overlaps(item) for item in used):
            return str(candidate)
    raise RuntimeError("No free subnet in the Modbus duration smoke range")


def main() -> None:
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
    terminal = None
    try:
        client.images.get(os.environ.get("ANVIL_MODBUS_IMAGE", "anvil/modbus-tcp:dev"))
        client.images.get(os.environ.get("ANVIL_PLC_IMAGE", "anvil/plc-s7:dev"))
        with TestClient(app) as api:
            subnet = ip_network(free_subnet(client))
            control, participant_zone = subnet.subnets(new_prefix=25)
            created = api.post("/api/scenarios", json={
                "name": "Timed Modbus interception integration",
                "network": {"subnet": str(subnet), "zones": [
                    {"zone_id": "control", "name": "Control", "purdue_level": "L1", "subnet": str(control)},
                    {"zone_id": "participant", "name": "Participant", "purdue_level": "L2", "subnet": str(participant_zone)},
                ]},
                "devices": [{
                    "node_id": "modbus", "device_type": "modbus-tcp", "name": "Modbus target",
                    "ip": str(control.network_address + 10), "zone_id": "control",
                    "config": {"unit_id": 1, "points": [{
                        "type": "holding_register", "name": "Pressure", "address": 10,
                        "initial_value": 123,
                    }]},
                }, {
                    "node_id": "participant", "device_type": "attacker-station",
                    "name": "Participant station", "ip": str(participant_zone.network_address + 10),
                    "zone_id": "participant", "config": {
                        "role": "attacker", "summary": "Timed interception smoke",
                        "participant_access_enabled": True,
                    },
                }],
                "network_routes": [{"route_id": "participant-modbus",
                    "source_node_id": "participant", "target_node_id": "modbus",
                    "protocol": "tcp", "tcp_port": 502}],
            })
            if created.status_code != 201:
                raise AssertionError(f"scenario creation failed: {created.status_code} {created.text}")
            scenario_id = created.json()["id"]
            deployed = api.post(f"/api/scenarios/{scenario_id}/deploy")
            if deployed.status_code != 200:
                raise AssertionError(f"deployment failed: {deployed.status_code} {deployed.text}")

            with Session(engine) as session:
                scenario = session.get(ScenarioRecord, scenario_id)
                runtimes = {item["node_id"]: item for item in scenario.runtime_devices()}
            endpoint = runtimes["participant"]["config"]["tcp_routes"]["participant-modbus"]
            target_config = runtimes["modbus"]["config"]
            deadline = time.monotonic() + 20
            while True:
                route = manager.probe_network_route(
                    scenario_id, source_node_id="participant", host=endpoint["host"],
                    port=endpoint["port"], protocol="tcp", target_config=target_config,
                )
                if route["status"] == "reachable":
                    break
                if time.monotonic() >= deadline:
                    raise AssertionError(f"participant-to-Modbus route did not become reachable: {route}")
                time.sleep(0.25)

            _, terminal = manager.open_participant_terminal(scenario_id, "participant")
            terminal.settimeout(1.0)
            greeting = bytearray()
            deadline = time.monotonic() + 8
            while b"anvil$" not in greeting and time.monotonic() < deadline:
                try:
                    greeting.extend(terminal.recv(16_384))
                except socket.timeout:
                    continue
            if b"anvil$" not in greeting:
                raise AssertionError(f"participant terminal did not become ready: {greeting!r}")
            terminal.sendall(b"stty -echo\n")
            time.sleep(0.1)

            def read_pressure(marker: str) -> int:
                code = (
                    "from pymodbus.client import ModbusTcpClient; "
                    f"c=ModbusTcpClient({json.dumps(endpoint['host'])},port={endpoint['port']},timeout=3); "
                    "assert c.connect(), 'connect failed'; "
                    "r=c.read_holding_registers(address=10,count=1,device_id=1); "
                    "assert r is not None and not r.isError(), str(r); "
                    f"print('{marker}='+str(r.registers[0])); c.close()"
                )
                terminal.sendall(f"python -c {json.dumps(code)}\n".encode())
                output = bytearray()
                pattern = re.compile(rb"SMOKE_[A-Z_]+=([0-9]+)")
                deadline = time.monotonic() + 10
                while pattern.search(output) is None and time.monotonic() < deadline:
                    try:
                        output.extend(terminal.recv(16_384))
                    except socket.timeout:
                        continue
                match = pattern.search(output)
                if match is None:
                    raise AssertionError(f"participant Modbus read {marker} failed: {output[-1000:]!r}")
                return int(match.group(1))

            original = read_pressure("SMOKE_BEFORE")
            if original != 123:
                raise AssertionError(f"unexpected baseline value: {original}")
            definition = {"name": "Timed Modbus rewrite", "events": [{
                "event_id": "timed-set", "at_seconds": 0, "kind": "modbus_interception",
                "route_id": "participant-modbus", "action": "set", "duration_seconds": 4,
                "rules": [{"rule_id": "timed-pressure", "unit_id": 1,
                           "function_code": 3, "address": 10, "replacement_value": 65000}],
            }]}
            exercise = api.post(f"/api/scenarios/{scenario_id}/exercises", json=definition)
            if exercise.status_code != 201:
                raise AssertionError(f"exercise creation failed: {exercise.status_code} {exercise.text}")
            exercise_id = exercise.json()["id"]
            started = api.post(f"/api/scenarios/{scenario_id}/exercises/{exercise_id}/start")
            if started.status_code != 200:
                raise AssertionError(f"exercise start failed: {started.status_code} {started.text}")
            with Session(engine) as session:
                run = session.get(ExerciseRun, exercise_id)
                started_at = run.started_at
                run_due_exercises(session, manager, now=started_at + timedelta(seconds=1))
                session.refresh(run)
                if run.next_event_index != 1 or run.status != "running":
                    raise AssertionError(
                        "duration-bound interception was not kept active: "
                        f"status={run.status}, next_event_index={run.next_event_index}, "
                        f"event_results={run.event_results_json}"
                    )
            during = read_pressure("SMOKE_DURING")
            if during != 65000:
                raise AssertionError(f"client did not read the active rewrite: {during}")

            route_node_id = "__anvil_route_participant-modbus"
            route_container = next((container for container in manager._scenario_containers(scenario_id)
                                    if container.labels.get("anvil.node_id") == route_node_id), None)
            if route_container is None:
                raise AssertionError("Modbus inspection gateway was not deployed")
            route_container.restart(timeout=5)
            with Session(engine) as session:
                run = session.get(ExerciseRun, exercise_id)
                run_due_exercises(session, manager, now=started_at + timedelta(seconds=2))
                session.refresh(run)
                recovered = session.exec(select(ScenarioAuditEvent).where(
                    ScenarioAuditEvent.scenario_id == scenario_id,
                    ScenarioAuditEvent.event_type == "security.modbus_interception_recovered",
                )).all()
                if len(recovered) != 1 or run.status != "running":
                    raise AssertionError("gateway restart did not rehydrate the still-active timed rule")
            after_restart = read_pressure("SMOKE_RECOVERED")
            if after_restart != 65000:
                raise AssertionError(f"rewrite was not restored after gateway restart: {after_restart}")

            with Session(engine) as session:
                run = session.get(ExerciseRun, exercise_id)
                run_due_exercises(session, manager, now=started_at + timedelta(seconds=4))
                session.refresh(run)
                if run.status != "completed":
                    raise AssertionError(f"duration expiry did not complete the exercise: {run.status}")
                entries = json.loads(run.event_results_json)
                if not any(item.get("result", {}).get("source") == "duration"
                           and item.get("result", {}).get("action") == "clear" for item in entries):
                    raise AssertionError("automatic clear was not persisted in the run results")
            after = read_pressure("SMOKE_AFTER")
            if after != original:
                raise AssertionError(f"server value did not return after automatic expiry: {after}")

            outage = api.post(f"/api/scenarios/{scenario_id}/exercises", json={
                "name": "Timed network route outage", "events": [{
                    "event_id": "timed-outage", "at_seconds": 0,
                    "kind": "network_route", "route_id": "participant-modbus",
                    "action": "interrupt", "duration_seconds": 3,
                }],
            })
            if outage.status_code != 201:
                raise AssertionError(f"route outage exercise creation failed: {outage.status_code} {outage.text}")
            outage_id = outage.json()["id"]
            started = api.post(f"/api/scenarios/{scenario_id}/exercises/{outage_id}/start")
            if started.status_code != 200:
                raise AssertionError(f"route outage exercise start failed: {started.status_code} {started.text}")
            with Session(engine) as session:
                run = session.get(ExerciseRun, outage_id)
                outage_started_at = run.started_at
                run_due_exercises(session, manager, now=outage_started_at + timedelta(seconds=1))
                session.refresh(run)
                if run.status != "running":
                    raise AssertionError(f"timed route outage ended before its duration: {run.status}")
            interrupted = manager.probe_network_route(
                scenario_id, source_node_id="participant", host=endpoint["host"],
                port=endpoint["port"], protocol="tcp", target_config=target_config,
            )
            if interrupted["status"] != "unreachable":
                raise AssertionError(f"timed route interruption did not block its service: {interrupted}")
            with Session(engine) as session:
                run = session.get(ExerciseRun, outage_id)
                run_due_exercises(session, manager, now=outage_started_at + timedelta(seconds=3))
                session.refresh(run)
                if run.status != "completed":
                    raise AssertionError(f"timed route outage did not complete after restoring: {run.status}")
            restored = manager.probe_network_route(
                scenario_id, source_node_id="participant", host=endpoint["host"],
                port=endpoint["port"], protocol="tcp", target_config=target_config,
            )
            if restored["status"] != "reachable":
                raise AssertionError(f"timed route was not restored: {restored}")
            print(json.dumps({"result": "passed", "before": original, "during": during,
                              "after_gateway_restart": after_restart, "after_duration": after,
                              "duration_seconds": 4, "gateway_recovered": True,
                              "exercise_completed": True, "route_outage_restored": True},
                             separators=(",", ":")))
    finally:
        if terminal is not None:
            try:
                terminal.close()
            except OSError:
                pass
        if scenario_id is not None:
            with TestClient(app) as api:
                api.post(f"/api/scenarios/{scenario_id}/stop").close()
                api.delete(f"/api/scenarios/{scenario_id}").close()
        engine.dispose()
        manager.client.close()
        client.close()


if __name__ == "__main__":
    main()

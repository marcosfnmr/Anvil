"""Exercise Modbus audit persistence across container recreation with Docker."""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
import tempfile
from pathlib import Path
from uuid import uuid4

import docker
from docker.errors import DockerException
from pymodbus.client import ModbusTcpClient


IMAGE = os.environ.get("ANVIL_MODBUS_IMAGE", "anvil/modbus-tcp:rf35-audit-check")
ACK_TOKEN = secrets.token_urlsafe(32)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
config_for_backend = {
    "unit_id": 17,
    "port": 502,
    "points": [
        {"type": "coil", "name": "pump-command", "address": 0, "initial_value": False},
        {"type": "holding_register", "name": "speed-command", "address": 4, "initial_value": 100},
    ],
}


def wait_for_modbus(container, timeout: float = 15.0) -> int:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        container.reload()
        if container.status != "running":
            raise RuntimeError(f"Modbus runtime exited: {container.logs(tail=100).decode(errors='replace')}")
        mapping = container.attrs.get("NetworkSettings", {}).get("Ports", {}).get("502/tcp") or []
        if mapping:
            host_port = int(mapping[0]["HostPort"])
            probe = ModbusTcpClient("127.0.0.1", port=host_port, timeout=0.5)
            try:
                if probe.connect():
                    response = probe.read_coils(0, count=1, device_id=17)
                    if response is not None and not response.isError():
                        return host_port
            except OSError:
                pass
            finally:
                probe.close()
        time.sleep(0.1)
    raise TimeoutError("Modbus TCP did not become reachable on its loopback-only test port")


def queue_payload(container) -> dict:
    result = container.exec_run(
        ["python", "protocol_audit.py", "pending", "1000"],
        user="65534:65534", workdir="/app", stdout=True, stderr=True,
    )
    output = result.output.decode("utf-8", errors="replace") if isinstance(result.output, bytes) else str(result.output)
    if result.exit_code:
        raise RuntimeError(f"Could not read durable protocol queue: {output}")
    return json.loads(output.strip().splitlines()[-1])


class QueueManager:
    """Expose the real temporary container through the collector's manager API."""

    def __init__(self, container, node_id: str):
        self.container = container
        self.node_id = node_id

    def protocol_audit_queue_nodes(self, scenario_id: str) -> set[str]:
        return {self.node_id}

    def read_protocol_audit_queue(self, scenario_id: str, node_id: str, *, limit: int = 1000) -> dict:
        return queue_payload(self.container)

    def acknowledge_protocol_audit_queue(self, scenario_id: str, node_id: str, cursor: int) -> None:
        result = self.container.exec_run(
            ["python", "protocol_audit.py", "ack", str(cursor)], user="65534:65534",
            workdir="/app", stdout=True, stderr=True,
            environment={"ANVIL_PROTOCOL_AUDIT_EXEC_TOKEN": ACK_TOKEN},
        )
        if result.exit_code:
            raise RuntimeError(f"Queue acknowledgement failed: {result.output!r}")


def prepare_backend_database(database_path: str, scenario_id: str, node_id: str):
    """Create an isolated backend database and a running Modbus scenario record."""
    os.environ["ANVIL_DATABASE_URL"] = f"sqlite:///{database_path}"
    from sqlmodel import Session, create_engine
    from models.db import create_db_and_tables
    from models.scenario import ScenarioRecord

    engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
    create_db_and_tables(engine)
    device = {"node_id": node_id, "device_type": "modbus-tcp", "config": config_for_backend}
    with Session(engine) as session:
        session.add(ScenarioRecord(
            id=scenario_id, name="RF-35 protocol queue integration", network_json="{}",
            devices_json="[]", runtime_devices_json=json.dumps([device]), status="running",
        ))
        session.commit()
    return engine


def read_backend_audit(engine, scenario_id: str):
    from sqlmodel import Session, select
    from models.audit import ScenarioAuditEvent, ScenarioProtocolTraceCursor

    with Session(engine) as session:
        events = session.exec(select(ScenarioAuditEvent).where(
            ScenarioAuditEvent.scenario_id == scenario_id
        ).order_by(ScenarioAuditEvent.id)).all()
        cursor = session.get(ScenarioProtocolTraceCursor, (scenario_id, "modbus"))
        return [(event.event_type, json.loads(event.details_json)) for event in events], cursor


def main() -> int:
    client = docker.from_env()
    suffix = secrets.token_hex(5)
    container_name = f"anvil-rf35-audit-{suffix}"
    volume_name = f"anvil-rf35-audit-{suffix}"
    volume = container = None
    config = config_for_backend

    def create_runtime():
        return client.containers.run(
            IMAGE,
            detach=True,
            name=container_name,
            environment={
                "MODBUS_CONFIG": json.dumps(config, separators=(",", ":")),
                "ANVIL_PROTOCOL_AUDIT_ACK_TOKEN": ACK_TOKEN,
            },
            ports={"502/tcp": ("127.0.0.1", None)},
            volumes={volume_name: {"bind": "/var/lib/anvil/protocol-audit", "mode": "rw"}},
            user="65534:65534",
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges:true"],
            mem_limit="128m",
            nano_cpus=500_000_000,
            pids_limit=32,
        )

    try:
        volume = client.volumes.create(name=volume_name, driver="local")
        container = create_runtime()
        port = wait_for_modbus(container)
        protocol_client = ModbusTcpClient("127.0.0.1", port=port, timeout=2)
        try:
            if not protocol_client.connect():
                raise RuntimeError("Could not connect to the temporary Modbus runtime")
            response = protocol_client.write_coil(0, True, device_id=17)
            if response.isError():
                raise AssertionError(f"coil write failed: {response}")
            response = protocol_client.write_register(4, 4321, device_id=17)
            if response.isError():
                raise AssertionError(f"holding register write failed: {response}")
        finally:
            protocol_client.close()

        container.stop(timeout=5)
        container.remove()
        container = create_runtime()
        wait_for_modbus(container)
        pending = queue_payload(container)
        lines = [item["line"] for item in pending["events"]]
        original_generation = pending["queue_generation"]
        assert len(original_generation) == 32 and all(char in "0123456789abcdef" for char in original_generation)
        assert pending["pending_count"] == 2, pending
        assert any("operation=write_coil" in line and "address=0" in line for line in lines), lines
        assert any("operation=write_holding_register" in line and "address=4" in line for line in lines), lines
        assert all("4321" not in line for line in lines), "protocol audit queue must not store written values"

        # Exercise the production collector against the real container queue
        # and an isolated SQLite scenario, not just its parser in unit tests.
        with tempfile.TemporaryDirectory(prefix="anvil-rf35-backend-") as temp_dir:
            scenario_id = str(uuid4())
            node_id = "modbus"
            engine = prepare_backend_database(
                str(Path(temp_dir) / "backend.db"), scenario_id, node_id
            )
            from services.protocol_trace_collector import collect_protocol_traces_once

            manager = QueueManager(container, node_id)
            assert collect_protocol_traces_once(engine, manager, scenario_id, node_id) == 2
            audit_events, backend_cursor = read_backend_audit(engine, scenario_id)
            operations = [details["operation"] for event_type, details in audit_events
                          if event_type == "protocol.modbus_operation"]
            assert operations == ["write_coil", "write_holding_register"], audit_events
            assert backend_cursor is not None
            assert backend_cursor.queue_generation == original_generation
            assert backend_cursor.last_queue_id == 2
            engine.dispose()
        acknowledged = queue_payload(container)
        assert acknowledged["pending_count"] == 0
        assert acknowledged["queue_generation"] == original_generation

        # Replacing the queue volume creates a new ID namespace. This runtime
        # smoke confirms the generation survives an ordinary container restart
        # but changes after loss/recreation of the durable volume.
        container.stop(timeout=5)
        container.remove()
        container = None
        volume.remove(force=True)
        volume = client.volumes.create(name=volume_name, driver="local")
        container = create_runtime()
        wait_for_modbus(container)
        replacement = queue_payload(container)
        assert replacement["queue_generation"] != original_generation
        assert replacement["cursor"] == 0 and replacement["pending_count"] == 0
        protocol_client = ModbusTcpClient("127.0.0.1", port=int(
            container.attrs["NetworkSettings"]["Ports"]["502/tcp"][0]["HostPort"]
        ), timeout=2)
        try:
            if not protocol_client.connect():
                raise RuntimeError("Could not connect to the replacement Modbus runtime")
            if protocol_client.write_coil(0, False, device_id=17).isError():
                raise AssertionError("replacement coil write failed")
            if protocol_client.write_register(4, 1234, device_id=17).isError():
                raise AssertionError("replacement holding-register write failed")
        finally:
            protocol_client.close()

        with tempfile.TemporaryDirectory(prefix="anvil-rf35-backend-") as temp_dir:
            scenario_id = str(uuid4())
            node_id = "modbus"
            engine = prepare_backend_database(
                str(Path(temp_dir) / "backend.db"), scenario_id, node_id
            )
            from services.protocol_trace_collector import collect_protocol_traces_once

            manager = QueueManager(container, node_id)
            # Seed the previous volume identity and high-water mark to model
            # a backend which committed events before the durable queue volume
            # was lost. A new generation must still deliver its low IDs.
            from sqlmodel import Session
            from models.audit import ScenarioProtocolTraceCursor
            with Session(engine) as session:
                session.add(ScenarioProtocolTraceCursor(
                    scenario_id=scenario_id, node_id=node_id,
                    queue_generation=original_generation, last_queue_id=2, last_queue_cursor=2,
                ))
                session.commit()
            assert collect_protocol_traces_once(engine, manager, scenario_id, node_id) == 2
            audit_events, backend_cursor = read_backend_audit(engine, scenario_id)
            event_types = [event_type for event_type, _details in audit_events]
            assert event_types.count("protocol.audit_queue_reinitialized") == 1, audit_events
            operations = [details["operation"] for event_type, details in audit_events
                          if event_type == "protocol.modbus_operation"]
            assert operations == ["write_coil", "write_holding_register"], audit_events
            assert backend_cursor is not None
            assert backend_cursor.queue_generation == replacement["queue_generation"]
            assert backend_cursor.last_queue_id == 2
            engine.dispose()
        print("RF-35 integration OK: real Modbus writes reached backend audit, queue ack was durable, and new-generation low IDs were ingested after volume loss")
        return 0
    finally:
        if container is not None:
            try:
                container.remove(force=True)
            except DockerException:
                pass
        if volume is not None:
            try:
                volume.remove(force=True)
            except DockerException:
                pass
        client.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (DockerException, OSError, ValueError, AssertionError, RuntimeError, TimeoutError) as error:
        print(f"RF-35 durable queue smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)

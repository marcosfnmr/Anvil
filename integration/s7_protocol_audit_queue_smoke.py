"""Verify S7 write metadata survives PLC container recreation in its volume."""

from __future__ import annotations

import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path
from uuid import uuid4

import docker
from docker.errors import DockerException
from snap7.client import Client


IMAGE = os.environ.get("ANVIL_PLC_IMAGE", "anvil/plc-s7:rf35-audit-check")
ACK_TOKEN = secrets.token_urlsafe(32)
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def read_queue(container) -> dict:
    result = container.exec_run(
        ["python", "protocol_audit.py", "pending", "1000"],
        user="65534:65534", workdir="/app", stdout=True, stderr=True,
    )
    output = result.output.decode("utf-8", errors="replace") if isinstance(result.output, bytes) else str(result.output)
    if result.exit_code:
        raise RuntimeError(f"Could not read durable S7 audit queue: {output}")
    return json.loads(output.strip().splitlines()[-1])


class QueueManager:
    """Expose the real temporary PLC through the production collector API."""

    def __init__(self, container, node_id: str):
        self.container = container
        self.node_id = node_id

    def protocol_audit_queue_nodes(self, scenario_id: str) -> set[str]:
        return {self.node_id}

    def read_protocol_audit_queue(self, scenario_id: str, node_id: str, *, limit: int = 1000) -> dict:
        return read_queue(self.container)

    def acknowledge_protocol_audit_queue(self, scenario_id: str, node_id: str, cursor: int) -> None:
        result = self.container.exec_run(
            ["python", "protocol_audit.py", "ack", str(cursor)],
            user="65534:65534", workdir="/app", stdout=True, stderr=True,
            environment={"ANVIL_PROTOCOL_AUDIT_EXEC_TOKEN": ACK_TOKEN},
        )
        if result.exit_code:
            raise RuntimeError(f"S7 queue acknowledgement failed: {result.output!r}")


def create_backend_database(database_path: str, scenario_id: str, node_id: str):
    os.environ["ANVIL_DATABASE_URL"] = f"sqlite:///{database_path}"
    from sqlmodel import Session, create_engine
    from models.db import create_db_and_tables
    from models.scenario import ScenarioRecord

    engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
    create_db_and_tables(engine)
    with Session(engine) as session:
        session.add(ScenarioRecord(
            id=scenario_id, name="RF-35 S7 protocol queue integration", network_json="{}",
            devices_json="[]", runtime_devices_json=json.dumps([{
                "node_id": node_id, "device_type": "plc-s7", "config": {},
            }]), status="running",
        ))
        session.commit()
    return engine


def read_backend_audit(engine, scenario_id: str, node_id: str):
    from sqlmodel import Session, select
    from models.audit import ScenarioAuditEvent, ScenarioProtocolTraceCursor

    with Session(engine) as session:
        events = session.exec(select(ScenarioAuditEvent).where(
            ScenarioAuditEvent.scenario_id == scenario_id
        ).order_by(ScenarioAuditEvent.id)).all()
        cursor = session.get(ScenarioProtocolTraceCursor, (scenario_id, node_id))
        return [(event.event_type, json.loads(event.details_json)) for event in events], cursor


def connect(host_port: int, timeout_seconds: float = 20) -> Client:
    deadline = time.monotonic() + timeout_seconds
    last_error = None
    while time.monotonic() < deadline:
        client = Client()
        try:
            client.connect("127.0.0.1", 0, 1, tcp_port=host_port)
            if client.get_connected():
                return client
        except Exception as error:
            last_error = error
        try:
            client.disconnect()
        except Exception:
            pass
        time.sleep(0.2)
    raise TimeoutError(f"S7 server did not start: {last_error}")


def wait_for_host_port(container, timeout_seconds: float = 15) -> int:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        container.reload()
        if container.status != "running":
            raise RuntimeError(f"S7 runtime exited: {container.logs(tail=100).decode(errors='replace')}")
        mappings = container.attrs.get("NetworkSettings", {}).get("Ports", {}).get("102/tcp") or []
        if mappings:
            return int(mappings[0]["HostPort"])
        time.sleep(0.1)
    raise TimeoutError("S7 runtime did not publish its loopback-only test port")


def main() -> int:
    engine = docker.from_env()
    suffix = secrets.token_hex(5)
    container_name = f"anvil-rf35-s7-audit-{suffix}"
    volume_name = f"anvil-rf35-s7-audit-{suffix}"
    token = ACK_TOKEN
    config = {
        "plc_id": "audit-plc", "rack": 0, "slot": 1, "db_size": 8,
        "components": [{"type": "valve", "name": "audit-valve", "db": 1,
                        "byte_offset": 0, "bit_offset": 0, "initial_state": False}],
    }
    volume = container = None

    def create_runtime():
        return engine.containers.run(
            IMAGE, detach=True, name=container_name,
            environment={"PLC_CONFIG": json.dumps(config, separators=(",", ":")),
                         "ANVIL_PROTOCOL_AUDIT_ACK_TOKEN": token},
            ports={"102/tcp": ("127.0.0.1", None)},
            volumes={volume_name: {"bind": "/var/lib/anvil/protocol-audit", "mode": "rw"}},
            user="65534:65534", read_only=True, cap_drop=["ALL"],
            cap_add=["NET_BIND_SERVICE"], security_opt=["no-new-privileges:true"],
            mem_limit="128m", nano_cpus=500_000_000, pids_limit=32,
        )

    try:
        volume = engine.volumes.create(name=volume_name, driver="local")
        container = create_runtime()
        host_port = wait_for_host_port(container)
        client = connect(host_port)
        try:
            initial = client.db_read(1, 0, 1)
            client.db_write(1, 0, bytes([initial[0] ^ 1]))
            client.db_read(1, 0, 1)
        finally:
            client.disconnect()

        container.stop(timeout=5)
        container.remove()
        container = create_runtime()
        container.reload()
        host_port = int(container.attrs["NetworkSettings"]["Ports"]["102/tcp"][0]["HostPort"])
        client = connect(host_port)
        try:
            client.db_read(1, 0, 1)
        finally:
            client.disconnect()
        pending = read_queue(container)
        lines = [item["line"] for item in pending["events"]]
        assert pending["pending_count"] >= 1, pending
        original_generation = pending["queue_generation"]
        assert len(original_generation) == 32 and all(char in "0123456789abcdef" for char in original_generation)
        assert any("operation=write" in line and "area=DB db=1 byte_offset=0" in line for line in lines), lines
        assert all("data=" not in line and "raw_hex" not in line for line in lines), lines

        with tempfile.TemporaryDirectory(prefix="anvil-rf35-s7-backend-") as temp_dir:
            scenario_id = str(uuid4())
            node_id = "plc"
            backend = create_backend_database(
                str(Path(temp_dir) / "backend.db"), scenario_id, node_id
            )
            from services.protocol_trace_collector import collect_protocol_traces_once

            manager = QueueManager(container, node_id)
            assert collect_protocol_traces_once(backend, manager, scenario_id, node_id) == 1
            events, backend_cursor = read_backend_audit(backend, scenario_id, node_id)
            operations = [details for event_type, details in events
                          if event_type == "protocol.s7_operation"]
            assert len(operations) == 1 and operations[0]["operation"] == "write", events
            assert backend_cursor is not None and backend_cursor.queue_generation == original_generation
            assert backend_cursor.last_queue_id == pending["cursor"]
            backend.dispose()
        assert read_queue(container)["pending_count"] == 0

        # A lost queue volume must not make the backend ignore low S7 queue IDs.
        container.stop(timeout=5)
        container.remove()
        container = None
        volume.remove(force=True)
        volume = engine.volumes.create(name=volume_name, driver="local")
        container = create_runtime()
        host_port = wait_for_host_port(container)
        client = connect(host_port)
        try:
            initial = client.db_read(1, 0, 1)
            client.db_write(1, 0, bytes([initial[0] ^ 1]))
        finally:
            client.disconnect()
        replacement = read_queue(container)
        assert replacement["queue_generation"] != original_generation
        assert replacement["cursor"] == 1 and replacement["pending_count"] == 1, replacement

        with tempfile.TemporaryDirectory(prefix="anvil-rf35-s7-backend-") as temp_dir:
            scenario_id = str(uuid4())
            node_id = "plc"
            backend = create_backend_database(
                str(Path(temp_dir) / "backend.db"), scenario_id, node_id
            )
            from services.protocol_trace_collector import collect_protocol_traces_once
            from sqlmodel import Session
            from models.audit import ScenarioProtocolTraceCursor

            with Session(backend) as session:
                session.add(ScenarioProtocolTraceCursor(
                    scenario_id=scenario_id, node_id=node_id,
                    queue_generation=original_generation,
                    last_queue_id=pending["cursor"], last_queue_cursor=pending["cursor"],
                ))
                session.commit()
            manager = QueueManager(container, node_id)
            assert collect_protocol_traces_once(backend, manager, scenario_id, node_id) == 1
            events, backend_cursor = read_backend_audit(backend, scenario_id, node_id)
            event_types = [event_type for event_type, _details in events]
            operations = [details for event_type, details in events
                          if event_type == "protocol.s7_operation"]
            assert event_types.count("protocol.audit_queue_reinitialized") == 1, events
            assert len(operations) == 1 and operations[0]["operation"] == "write", events
            assert backend_cursor is not None
            assert backend_cursor.queue_generation == replacement["queue_generation"]
            assert backend_cursor.last_queue_id == 1
            backend.dispose()
        assert read_queue(container)["pending_count"] == 0
        print("RF-35 S7 integration OK: Snap7 writes reached backend audit; queue ack drained them; new-generation low IDs were ingested after volume loss")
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
        engine.close()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (DockerException, OSError, ValueError, AssertionError, RuntimeError, TimeoutError) as error:
        print(f"RF-35 S7 durable queue smoke failed: {error}", file=sys.stderr)
        raise SystemExit(1)

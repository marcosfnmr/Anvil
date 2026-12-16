"""Protocol capability registry exposed by the scenario API.

Entries describe implementation maturity; registering a planned protocol does
not create a runtime. Device adapters may only advertise implemented entries.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Literal


ProtocolStatus = Literal["implemented", "planned"]
ProtocolRole = Literal["client", "server"]


@dataclass(frozen=True)
class ProtocolDescriptor:
    protocol_id: str
    label: str
    transport: str
    roles: tuple[ProtocolRole, ...]
    status: ProtocolStatus
    evidence: tuple[str, ...] = ()

    def catalog_entry(self) -> dict[str, object]:
        return {
            "id": self.protocol_id,
            "label": self.label,
            "transport": self.transport,
            "roles": list(self.roles),
            "status": self.status,
            "available": self.status == "implemented",
            "evidence": list(self.evidence),
        }


PROTOCOL_REGISTRY: dict[str, ProtocolDescriptor] = {}


def register_protocol(descriptor: ProtocolDescriptor) -> ProtocolDescriptor:
    """Register one protocol profile; duplicate IDs never replace entries."""
    if not isinstance(descriptor, ProtocolDescriptor):
        raise TypeError("Protocol registration requires a ProtocolDescriptor")
    if (not isinstance(descriptor.protocol_id, str)
            or len(descriptor.protocol_id) > 64
            or not re.fullmatch(r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*", descriptor.protocol_id)):
        raise ValueError("Protocol ID must be a lowercase identifier with optional hyphens")
    if descriptor.protocol_id in PROTOCOL_REGISTRY:
        raise ValueError(f"Protocol '{descriptor.protocol_id}' is already registered")
    if not isinstance(descriptor.label, str) or not descriptor.label.strip():
        raise ValueError("Protocol label must be non-empty")
    if not isinstance(descriptor.transport, str) or not descriptor.transport.strip():
        raise ValueError("Protocol transport must be non-empty")
    if descriptor.status not in ("implemented", "planned"):
        raise ValueError("Protocol status must be 'implemented' or 'planned'")
    if (not isinstance(descriptor.roles, tuple) or not descriptor.roles
            or any(role not in ("client", "server") for role in descriptor.roles)
            or len(set(descriptor.roles)) != len(descriptor.roles)):
        raise ValueError("Protocol roles must be a non-empty tuple of unique client/server values")
    if (not isinstance(descriptor.evidence, tuple)
            or any(not isinstance(item, str) or not item.strip() for item in descriptor.evidence)):
        raise ValueError("Protocol evidence must be a tuple of non-empty strings")
    PROTOCOL_REGISTRY[descriptor.protocol_id] = descriptor
    return descriptor


def unregister_protocol(protocol_id: str) -> None:
    """Remove a protocol profile, primarily for isolated extension tests."""
    PROTOCOL_REGISTRY.pop(protocol_id, None)


def list_protocol_catalog() -> list[dict[str, object]]:
    return [descriptor.catalog_entry() for descriptor in PROTOCOL_REGISTRY.values()]


def _builtin(protocol_id: str, label: str, transport: str,
             roles: tuple[ProtocolRole, ...], *evidence: str) -> None:
    register_protocol(ProtocolDescriptor(
        protocol_id=protocol_id, label=label, transport=transport,
        roles=roles, status="implemented", evidence=tuple(evidence),
    ))


_builtin("s7comm", "Siemens S7comm", "TCP", ("server",), "integration/external_protocol_probe.py")
_builtin("s7comm-client", "Siemens S7comm client", "TCP", ("client",), "integration/scada_control_smoke.py")
_builtin("modbus-tcp", "Modbus TCP", "TCP", ("server",), "integration/modbus_protocol_test.py")
_builtin("modbus-tcp-client", "Modbus TCP client", "TCP", ("client",), "integration/scada_control_smoke.py")
_builtin("modbus-rtu-virtual-client", "Modbus RTU virtual client",
         "RTU 8N1 over pseudo-terminal/raw TCP tunnel", ("client",),
         "integration/modbus_rtu_smoke.py")
_builtin("modbus-rtu-virtual", "Modbus RTU virtual", "RTU 8N1 over pseudo-terminal/raw TCP tunnel",
         ("server",), "integration/modbus_rtu_smoke.py")

for _protocol_id, _label, _transport in (
    ("opc-ua", "OPC UA", "TCP"),
    ("dnp3", "DNP3", "TCP/serial"),
    ("iec-60870-5-104", "IEC 60870-5-104", "TCP"),
    ("ethernet-ip", "EtherNet/IP", "TCP/UDP"),
    ("profinet", "PROFINET", "Ethernet"),
    ("iec-61850", "IEC 61850", "Ethernet"),
):
    register_protocol(ProtocolDescriptor(
        protocol_id=_protocol_id, label=_label, transport=_transport,
        roles=("client", "server"), status="planned",
    ))

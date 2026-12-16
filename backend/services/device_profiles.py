"""Build portable device profiles from persisted, validated device inputs."""

from __future__ import annotations

import csv
import io
from typing import Any

from devices import DEVICE_REGISTRY
from models.device_profile import DeviceProfile


_MAPPING_FIELDS = (
    "component_name", "component_type", "address", "data_type", "access", "unit",
    "area", "db", "direction", "min_value", "max_value",
)
_PROFILE_CSV_FIELDS = (
    "device_type", "device_name", "protocol", "transport", "unit_id", "port", "rack", "slot",
    "component_name", "component_type", "address", "data_type", "access", "area", "db",
    "direction", "unit", "min_value", "max_value",
    "protocol_address_zero_based", "protocol_reference_hint", "read_function_codes", "write_function_codes",
)

_MODBUS_MAP = {
    "coil": ("00001", "01", "05/15"),
    "discrete_input": ("10001", "02", ""),
    "input_register": ("30001", "04", ""),
    "holding_register": ("40001", "03", "06/16/22/23"),
}


def build_device_profile(device: Any) -> DeviceProfile:
    adapter_class = DEVICE_REGISTRY.get(device.device_type)
    if adapter_class is None:
        raise ValueError(f"Unsupported device type '{device.device_type}'")
    adapter = adapter_class()
    runtime = adapter.build_runtime_device(device)
    points = adapter.build_io_map(runtime)
    if device.device_type == "plc-s7":
        protocol = "S7comm"
    elif device.device_type == "modbus-tcp":
        protocol = "Modbus RTU" if runtime["config"].get("transport") == "rtu" else "Modbus TCP"
    else:
        protocol = "none"
    mapping = [{key: point[key] for key in _MAPPING_FIELDS if key in point} for point in points]
    return DeviceProfile(
        schema_version=1,
        device_type=device.device_type,
        name=device.name,
        protocol=protocol,
        config=device.config.model_dump(mode="json"),
        resolved_mapping=mapping,
        fidelity_note=(
            "El perfil contiene configuración y direcciones de Anvil; no es un archivo de fabricante. "
            "Verifica áreas, permisos, escalas, orden de bytes y límites con la documentación del equipo real."
        ),
    )


def serialize_device_profile_mapping_csv(profile: DeviceProfile) -> str:
    """Serialize a portable profile's resolved I/O map for spreadsheet review.

    This is a comparison/export format, not an import format. The JSON profile
    remains the authoritative Anvil format and is revalidated on import.
    """
    config = profile.config
    metadata = {
        "device_type": profile.device_type,
        "device_name": profile.name,
        "protocol": profile.protocol,
        "transport": config.get("transport", ""),
        "unit_id": config.get("unit_id", ""),
        "port": config.get("port", 102 if profile.device_type == "plc-s7" else ""),
        "rack": config.get("rack", ""),
        "slot": config.get("slot", ""),
    }
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=_PROFILE_CSV_FIELDS, extrasaction="ignore")
    writer.writeheader()
    for point in profile.resolved_mapping:
        row = {**metadata, **point}
        component_type = point.get("component_type")
        if profile.protocol in {"Modbus TCP", "Modbus RTU"} and component_type in _MODBUS_MAP:
            reference_base, read_functions, write_functions = _MODBUS_MAP[component_type]
            try:
                address = int(str(point.get("address", "")).split(":", 1)[1])
            except (IndexError, ValueError):
                address = None
            if address is not None and 0 <= address <= 65535:
                row["protocol_address_zero_based"] = address
                row["protocol_reference_hint"] = f"{int(reference_base) + address:05d}"
            row["read_function_codes"] = read_functions
            row["write_function_codes"] = write_functions if point.get("access") == "read_write" else ""
        # Spreadsheet applications may execute formula-like text from user
        # supplied names/units/addresses. Numeric cells stay numeric.
        for key, value in tuple(row.items()):
            if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
                row[key] = f"'{value}"
        writer.writerow(row)
    return "\ufeff" + output.getvalue()

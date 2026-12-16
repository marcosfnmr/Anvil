"""SZL identity records for the supported S7 compatibility profiles."""

from __future__ import annotations

import struct
from hashlib import sha256


S7_315_PROFILE = "s7-315-2-pn-dp"
ANVIL_PROFILE = "anvil-s7-simulator"
S7_CPU_PROFILES = (S7_315_PROFILE, ANVIL_PROFILE)


def _fixed_text(value: str, size: int) -> bytes:
    """Encode an ASCII SZL text field, leaving a NUL terminator when possible."""
    encoded = value.encode("ascii", errors="replace")[: max(0, size - 1)]
    return encoded.ljust(size, b"\x00")


def szl_data_for_profile(profile: str, szl_id: int, plc_id: str = "") -> bytes | None:
    """Return Anvil profile identity payloads; None delegates to Snap7 defaults."""
    if profile == S7_315_PROFILE:
        return None
    if profile != ANVIL_PROFILE:
        raise ValueError(f"unsupported S7 CPU profile: {profile}")

    if szl_id == 0x001C:
        data = bytearray(210)
        data[6:30] = _fixed_text("ANVIL-S7-SIM", 24)
        data[40:64] = _fixed_text("Anvil S7 Simulator", 24)
        data[108:134] = _fixed_text("Anvil sim; not Siemens", 26)
        serial = f"ANVIL-S7-{sha256(plc_id.encode('utf-8')).hexdigest()[:8].upper()}" if plc_id else "ANVIL-S7-SIM-0001"
        data[142:166] = _fixed_text(serial, 24)
        data[176:208] = _fixed_text("Anvil S7 Simulator", 32)
        return bytes(data)

    if szl_id == 0x0011:
        record_len = 26
        record = struct.pack(">H", 0x0001)
        record += _fixed_text("ANVIL-S7-SIM", 20)
        record += struct.pack("BBBB", 0x00, 1, 0, 0)
        return struct.pack(">HH", record_len, 1) + record

    return None

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

PLC_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLC_DIR))

from config_schema import PLCConfig  # noqa: E402
from s7_identity import ANVIL_PROFILE, S7_315_PROFILE, szl_data_for_profile  # noqa: E402


class S7IdentityProfileTests(unittest.TestCase):
    def test_anvil_szl_component_identity_is_explicit_and_bounded(self) -> None:
        data = szl_data_for_profile(ANVIL_PROFILE, 0x001C)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(data[6:30].split(b"\0", 1)[0], b"ANVIL-S7-SIM")
        self.assertEqual(data[40:64].split(b"\0", 1)[0], b"Anvil S7 Simulator")
        self.assertEqual(data[108:134].split(b"\0", 1)[0], b"Anvil sim; not Siemens")
        self.assertEqual(data[142:166].split(b"\0", 1)[0], b"ANVIL-S7-SIM-0001")
        self.assertEqual(data[176:208].split(b"\0", 1)[0], b"Anvil S7 Simulator")

    def test_anvil_szl_order_code_has_supported_record_layout(self) -> None:
        data = szl_data_for_profile(ANVIL_PROFILE, 0x0011)
        self.assertIsNotNone(data)
        assert data is not None
        self.assertEqual(struct.unpack(">HH", data[:4]), (26, 1))
        self.assertEqual(struct.unpack(">H", data[4:6])[0], 1)
        self.assertEqual(data[6:26].split(b"\0", 1)[0], b"ANVIL-S7-SIM")
        self.assertEqual(tuple(data[26:30]), (0, 1, 0, 0))

    def test_s7_315_profile_delegates_to_pinned_snap7_identity(self) -> None:
        self.assertIsNone(szl_data_for_profile(S7_315_PROFILE, 0x001C))
        self.assertIsNone(szl_data_for_profile(S7_315_PROFILE, 0x0011))

    def test_anvil_serial_is_deterministic_and_distinct_per_plc_id(self) -> None:
        first = szl_data_for_profile(ANVIL_PROFILE, 0x001C, "plc-a")
        repeat = szl_data_for_profile(ANVIL_PROFILE, 0x001C, "plc-a")
        other = szl_data_for_profile(ANVIL_PROFILE, 0x001C, "plc-b")
        assert first is not None and repeat is not None and other is not None
        first_serial = first[142:166].split(b"\0", 1)[0]
        self.assertEqual(first_serial, repeat[142:166].split(b"\0", 1)[0])
        self.assertNotEqual(first_serial, other[142:166].split(b"\0", 1)[0])
        self.assertTrue(first_serial.startswith(b"ANVIL-S7-"))

    def test_unknown_cpu_profile_is_rejected_by_identity_provider(self) -> None:
        with self.assertRaises(ValueError):
            szl_data_for_profile("unrecognized", 0x001C)

    def test_plc_config_accepts_only_declared_cpu_profiles(self) -> None:
        base = {"plc_id": "plc", "rack": 0, "slot": 1, "db_size": 32}
        self.assertEqual(PLCConfig.model_validate(base).cpu_profile, S7_315_PROFILE)
        self.assertEqual(PLCConfig.model_validate({**base, "cpu_profile": ANVIL_PROFILE}).cpu_profile, ANVIL_PROFILE)
        with self.assertRaises(ValueError):
            PLCConfig.model_validate({**base, "cpu_profile": "unknown"})


if __name__ == "__main__":
    unittest.main()

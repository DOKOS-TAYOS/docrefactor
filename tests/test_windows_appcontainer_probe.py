"""Pure checks of native token-observation diagnostics, not isolation proof."""
from __future__ import annotations

import ctypes as c
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import windows_appcontainer_probe as probe


class FakeToken:
    def __init__(self, values):
        self.values = values

    def token_data(self, token, kind):
        value = self.values[kind]
        return c.create_string_buffer(struct.pack("<I", value), 4) if type(value) is int else value


class AppContainerTokenTests(unittest.TestCase):
    def test_only_confirmed_identity_zero_capabilities_non_elevated(self):
        for flag in (1, 2):
            probe.token_scope(FakeToken({29: flag, 30: 0, 20: 0}), None)

    def test_each_security_gate_fails_closed(self):
        for kind, value, reason in (
            (29, 0, "appcontainer_identity_missing"),
            (30, 1, "appcontainer_capabilities_present"),
            (20, 1, "appcontainer_elevation_present"),
            (29, b"", "appcontainer_token_identity_invalid"),
            (30, b"", "appcontainer_token_capabilities_invalid"),
            (20, b"", "appcontainer_token_elevation_invalid"),
        ):
            with self.subTest(kind=kind, value=value):
                values = {29: 1, 30: 0, 20: 0}
                values[kind] = value
                with self.assertRaisesRegex(RuntimeError, "^" + reason + "$"):
                    probe.token_scope(FakeToken(values), None)


if __name__ == "__main__":
    unittest.main()

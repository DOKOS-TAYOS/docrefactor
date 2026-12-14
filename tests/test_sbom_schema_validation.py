"""Offline synthetic controls for the CI-only formal schema validator."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from scripts.sbom_schema_validation import MAIN, parse, pins, verified_schemas


class SchemaInputTests(unittest.TestCase):
    def test_strict_json(self) -> None:
        self.assertEqual(parse(b'{"x":1}'), {"x": 1})
        for raw in (b'{"x":1,"x":2}', b'{"x":NaN}', b'[]', b''):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse(raw)

    def test_exact_schema_set_and_hash(self) -> None:
        with self.assertRaisesRegex(ValueError, "schema_set_mismatch"):
            verified_schemas({MAIN: b"{}"})
        from scripts.sbom_schema_validation import SCHEMAS
        with self.assertRaisesRegex(ValueError, "schema_hash_mismatch"):
            verified_schemas({name: b"{}" for name in SCHEMAS})

    def test_ci_tools_are_exact_pins(self) -> None:
        self.assertEqual(len(pins()), 6)
        self.assertIn(("jsonschema", "4.26.0"), pins())
        self.assertIn(("typing-extensions", "4.16.0"), pins())


if __name__ == "__main__":
    unittest.main()

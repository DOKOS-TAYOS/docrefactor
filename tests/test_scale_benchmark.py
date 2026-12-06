"""Small execution of the opt-in large-fixture benchmark."""

from __future__ import annotations

import json
from types import SimpleNamespace
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.scale_benchmark import payload, required_free_bytes, run


class ScaleBenchmarkTests(unittest.TestCase):
    def test_two_groups_exact_validation_and_resources(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "scale"
            result = run(path, files=260, modify_every=11)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["directories"], 3)
            self.assertEqual(result["modified_files"], 24)
            self.assertEqual(result["delta_counts"],
                             {"added": 0, "missing": 0, "metadata_changed": 24})
            self.assertEqual(result["final_logical_bytes"],
                             sum(len(payload(i, i % 11 == 0)) for i in range(260)))
            self.assertTrue(result["manifest_verified"])
            self.assertNotEqual(result["initial_manifest_sha256"], result["final_manifest_sha256"])
            self.assertGreater(result["db_bytes"], 0)
            for name in ("fixture", "initial_scan", "final_scan", "final_validation", "delta_summary"):
                self.assertGreaterEqual(result["phases"][name]["seconds"], 0)
                self.assertIsInstance(result["phases"][name]["io_counter_delta"], dict)
            self.assertEqual(json.loads((path / "scale-result.json").read_text()), result)
            with self.assertRaises(FileExistsError):
                run(path, files=260, modify_every=11)

    def test_large_admission_bounds_and_free_space_before_creation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "scale"
            for count in (100_000, 1_000_000):
                self.assertGreater(required_free_bytes(count), count * 4096)
                with patch("docrefactor.scale_benchmark.shutil.disk_usage",
                           return_value=SimpleNamespace(free=0)):
                    with self.assertRaisesRegex(AuditError, "benchmark_insufficient_free_space"):
                        run(path, files=count)
                self.assertFalse(path.exists())
            for count in (9, 1_000_001, True):
                with self.assertRaisesRegex(AuditError, "invalid_scale_benchmark_size"):
                    run(path, files=count, modify_every=1)
            self.assertFalse(path.exists())

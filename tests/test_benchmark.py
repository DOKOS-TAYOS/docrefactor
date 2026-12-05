"""Small end-to-end synthetic benchmark contract; larger case runs in CI."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docrefactor.benchmark import run


class BenchmarkTests(unittest.TestCase):
    def test_manifest_and_materialized_comparison(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "synthetic"
            result = run(path, files=50, modified=7)
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["files"], 50)
            self.assertEqual(result["delta_counts"]["metadata_changed"], 7)
            self.assertTrue(result["manifest_verified"])
            self.assertTrue(result["source_bytes_verified_after_analysis"])
            self.assertEqual(result["model_calls"], 0)
            self.assertTrue((path / "benchmark-manifest.json").is_file())
            with self.assertRaises(FileExistsError):
                run(path, files=50, modified=7)

    def test_varied_fixture_sizes_and_pagination(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "varied"
            result = run(path, files=260, modified=13, varied=True)
            self.assertEqual(result["fixture_profile"], "varied_sizes_and_names")
            self.assertEqual(result["files"], 260)
            self.assertEqual(result["delta_counts"]["metadata_changed"], 13)
            self.assertGreater(result["final_logical_bytes"], 1000000)
            self.assertTrue(result["manifest_verified"])

"""Fictional MVP demo regression; no real source paths."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from docrefactor.core import load_config
from docrefactor.demo import initialize
from docrefactor.duplicates import duplicates
from docrefactor.inventory import scan
from docrefactor.query import page
from scripts.l1_demo_check import snapshot


class RepresentativeDemoTests(unittest.TestCase):
    def test_original_demo_contract_preserved(self) -> None:
        # Exercise fresh creation, not repeated retries on a single fixture.
        for _ in range(3):
            with tempfile.TemporaryDirectory() as temp:
                workspace = Path(temp).resolve() / "synthetic-demo"
                initialize(workspace, synthetic=True)
                result = snapshot(workspace)
                self.assertEqual(result["status"], "verified")
                self.assertEqual(result["files"], 5)
                self.assertEqual(result["directories"], 6)

    def test_representative_fixture_audit_and_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "fictional-mvp"
            initialize(workspace, synthetic=True, representative=True)
            root = workspace / "copy"
            manifest = json.loads((workspace / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["profile"], "representative-v1")
            self.assertEqual(len(manifest["files"]), 20)
            self.assertEqual(len(manifest["directories"]), 9)
            self.assertEqual(manifest["expected_scan_denied"], ["restricted/example.secret"])
            self.assertEqual(manifest["unsupported_content"], ["operations/opaque.bin"])
            self.assertEqual(manifest["example_current_version"], "engineering/project-a/design_v1.txt")
            self.assertLess((root / "engineering/project-a/design_v1.txt").stat().st_mtime_ns,
                            (root / "engineering/project-a/design_v3.txt").stat().st_mtime_ns)

            def fingerprint() -> tuple[list[str], list[tuple[str, int, str]]]:
                dirs = ["."] + sorted(p.relative_to(root).as_posix()
                                     for p in root.rglob("*") if p.is_dir())
                records = [(p.relative_to(root).as_posix(), p.stat().st_mtime_ns,
                            hashlib.sha256(p.read_bytes()).hexdigest())
                           for p in sorted(root.rglob("*")) if p.is_file()]
                return dirs, records

            before = fingerprint()
            self.assertEqual(sorted(before[0]), manifest["directories"])
            self.assertEqual(sorted(row[0] for row in before[1]), manifest["files"])
            self.assertEqual(sum((root / name).stat().st_size for name in manifest["files"]),
                             manifest["expected_file_bytes"])
            config = load_config(workspace / "docrefactor.toml")
            report = scan(config)
            self.assertEqual(report["counts"]["file"], 19)
            self.assertEqual(report["counts"]["directory"], 9)
            self.assertEqual(report["status"], "partial")
            self.assertTrue(report["issues"])
            hits = page(config, 0, term="notes.md")
            self.assertEqual({row["relative_path"] for row in hits["items"]},
                             {"engineering/project-a/notes.md", "engineering/project-b/notes.md"})
            self.assertEqual(page(config, 0, term="example.secret")["items"], [])
            equality = duplicates(config, confirm_read=True)
            self.assertEqual(
                [{item["path"] for item in group["items"]} for group in equality["groups"]],
                [{"engineering/project-a/report.txt", "engineering/project-a/report-copy.txt"}],
            )
            self.assertEqual(fingerprint(), before)
            with self.assertRaises(FileExistsError):
                initialize(workspace, synthetic=True, representative=True)
            self.assertEqual(fingerprint(), before)

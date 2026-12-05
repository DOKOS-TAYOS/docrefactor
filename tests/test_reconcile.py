"""Snapshot comparison is scope-bound, bounded and metadata-only."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.jobs import start_job
from docrefactor.reconcile import compare, history


class ReconcileTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def test_detect_added_missing_and_metadata_changed(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "new.txt").write_text("fictional")
        (self.root / "administration/registro.txt").unlink()
        changed = self.root / "engineering/project-a/notes.md"
        changed.write_text("changed fictional notes with different size")
        target = scan(self.cfg)["scan_id"]
        result = compare(self.cfg, base, target, limit=1)
        expected = result["counts"]
        observed = []
        while True:
            observed.extend(result["items"])
            cursor = result["next_after"]
            if cursor is None:
                break
            result = compare(self.cfg, base, target, limit=1, after=cursor)
            self.assertEqual(result["counts"], expected)
        by_path = {row["relative_path"]: row["change"] for row in observed}
        self.assertEqual(len(observed), len(by_path))
        self.assertEqual(by_path["new.txt"], "added")
        self.assertEqual(by_path["administration/registro.txt"], "missing")
        self.assertEqual(by_path["engineering/project-a/notes.md"], "metadata_changed")
        self.assertFalse(result["deletion_authorized"])
        self.assertFalse(result["rename_inference"])
        self.assertEqual(expected["added"], 1)
        self.assertEqual(expected["missing"], 1)

    def test_identical_metadata_is_not_content_equality(self) -> None:
        base = scan(self.cfg)["scan_id"]
        path = self.root / "engineering/project-a/report.txt"
        info = path.stat()
        path.write_bytes(b"x" * info.st_size)
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        target = scan(self.cfg)["scan_id"]
        result = compare(self.cfg, base, target)
        self.assertEqual(result["comparison_kind"], "observed_metadata_only")
        self.assertNotIn(
            "engineering/project-a/report.txt",
            {row["relative_path"] for row in result["items"]},
        )

    def test_partial_never_infers_missing(self) -> None:
        self.path.write_text(CONFIG + '\n[[exclude]]\nkind="subtree"\npattern="engineering"\n')
        cfg = load_config(self.path)
        first = scan(cfg)["scan_id"]
        second = scan(cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "comparison_requires_complete_scans"):
            compare(cfg, first, second)

    def test_history_excludes_active_and_other_scope(self) -> None:
        first = scan(self.cfg)["scan_id"]
        active = start_job(self.cfg)["scan_id"]
        self.assertEqual([x["scan_id"] for x in history(self.cfg)["scans"]], [first])
        with self.assertRaises(AuditError):
            compare(self.cfg, first, active)
        self.path.write_text(CONFIG.replace("max_entries = 100000", "max_entries = 999"))
        cfg = load_config(self.path)
        self.assertEqual(history(cfg)["scans"], [])
        other = scan(cfg)["scan_id"]
        with self.assertRaises(AuditError):
            compare(cfg, first, other)

    def test_invalid_page_and_same_scan(self) -> None:
        first = scan(self.cfg)["scan_id"]
        second = scan(self.cfg)["scan_id"]
        for options in ({"limit": 0}, {"root_index": 1}, {"after": "\x00"}):
            with self.assertRaises(AuditError):
                compare(self.cfg, first, second, **options)
        with self.assertRaises(AuditError):
            compare(self.cfg, first, first)

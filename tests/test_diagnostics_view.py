"""Scope and path-redaction regressions for recorded issue views."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.diagnostics import issues, scoped_report
from docrefactor.inventory import scan


class DiagnosticViewTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="scan"\nkind="extension"\npattern=".secret"\n')
        directory = self.workspace / "copy/engineering/project-a"
        (directory / "fictional-hidden.secret").write_text("synthetic")
        (directory / "another-hidden.secret").write_text("synthetic")
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]

    def test_issue_page_redacts_restricted_paths(self) -> None:
        first = issues(self.cfg, scan_id=self.scan_id, parent="engineering/project-a", limit=1)
        self.assertEqual(first["items"], [{"relative_path": None, "category": "restricted", "path_redacted": True}])
        self.assertIsNotNone(first["next_after"])
        second = issues(self.cfg, scan_id=self.scan_id, parent="engineering/project-a", after=first["next_after"], limit=1)
        self.assertEqual(second["items"], first["items"])
        self.assertIsNone(second["next_after"])
        self.assertFalse(second["live_filesystem_checked"])
        self.assertEqual(issues(self.cfg, scan_id=self.scan_id, parent="administration")["items"], [])

    def test_rejects_unknown_parent_scope_and_unbound_cursor(self) -> None:
        for parent in ("engineering/project-a/fictional-hidden.secret", "../outside", "missing"):
            with self.assertRaises(AuditError):
                issues(self.cfg, parent=parent)
        with self.assertRaisesRegex(AuditError, "issue_cursor_requires_scan"):
            issues(self.cfg, after=1)
        with self.assertRaises(AuditError):
            issues(self.cfg, limit=101)
        self.path.write_text(CONFIG)
        with self.assertRaisesRegex(AuditError, "no_scan_for_current_scope"):
            issues(load_config(self.path), scan_id=self.scan_id)

    def test_scoped_report_preserves_global_partial_status_and_literal_prefix(self) -> None:
        root = self.workspace / "copy"
        for name, value in (("x_%", b"one"), ("xab", b"longer")):
            (root / name).mkdir()
            (root / name / "file.txt").write_bytes(value)
        (root / "x_%" / "hidden.secret").write_bytes(b"synthetic")
        second = self.workspace / "second"
        second.mkdir()
        (second / "other.txt").write_bytes(b"other")
        self.path.write_text(self.path.read_text().replace('roots = ["./copy"]',
                             'roots = ["./copy", "./second"]'), encoding="utf-8")
        cfg = load_config(self.path)
        scan_id = scan(cfg)["scan_id"]
        report = scoped_report(cfg, scan_id=scan_id, parent="x_%")
        self.assertEqual(report["counts"], {"directory": 1, "file": 1})
        self.assertEqual(report["logical_file_bytes"], 3)
        self.assertEqual(report["issues"], {"restricted": 1})
        self.assertEqual(report["status"], "partial")
        other = scoped_report(cfg, 1, scan_id=scan_id)
        self.assertEqual(other["counts"], {"directory": 1, "file": 1})
        self.assertEqual(other["logical_file_bytes"], 5)
        self.assertEqual(other["issues"], {})
        self.assertEqual(other["status"], "partial")
        self.assertFalse(other["live_filesystem_checked"])
        for parent in ("x_%/hidden.secret", "missing", "../outside"):
            with self.assertRaises(AuditError):
                scoped_report(cfg, parent=parent)

    def test_issue_category_filter_and_pagination(self) -> None:
        first = issues(self.cfg, scan_id=self.scan_id, category="restricted", limit=1)
        self.assertEqual(first["items"][0]["relative_path"], None)
        self.assertEqual(first["category"], "restricted")
        second = issues(self.cfg, scan_id=self.scan_id, category="restricted",
                        after=first["next_after"], limit=1)
        self.assertEqual(second["items"], first["items"])
        self.assertIsNone(second["next_after"])
        self.assertEqual(issues(self.cfg, category="metadata_unavailable")["items"], [])
        for category in ("", "restricted' OR 1=1", "%", "a" * 65):
            with self.assertRaisesRegex(AuditError, "invalid_issue_category"):
                issues(self.cfg, category=category)

"""Refresh capability cannot establish completeness from a path identity."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from docrefactor.change_source import capabilities, refresh_status
from docrefactor.changeset import inspect_changes
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import report, scan
from docrefactor.jobs import cancel_job, start_job
from docrefactor.policy import approve, preview


class ChangeSourceTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def test_capability_matrix_and_no_baseline_no_state(self) -> None:
        matrix = {row["source"]: row for row in capabilities()}
        self.assertTrue(matrix["full_scan"]["can_publish_inventory"])
        self.assertFalse(matrix["operator_hints"]["can_publish_inventory"])
        self.assertFalse(matrix["native_journal"]["available"])
        result = refresh_status(self.cfg)
        self.assertIn("no_current_scope_baseline", result["reasons"])
        self.assertEqual(result["recommended_action"], "full_scan")
        self.assertFalse(result["operator_hints_available"])
        self.assertFalse(self.cfg.state.exists())

    def test_complete_baseline_and_omitted_change_never_allow_incremental(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "unlisted.txt").write_bytes(b"synthetic omitted change")
        state = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(state.read_bytes()).hexdigest()
        with patch("docrefactor.change_source.os.scandir", side_effect=AssertionError("enumeration")):
            result = refresh_status(self.cfg)
        self.assertEqual(result["baseline_scan_id"], base)
        self.assertEqual(result["roots"][0]["identity_status"], "matches_observation")
        self.assertTrue(result["operator_hints_available"])
        self.assertFalse(result["identity_continuity_proven"])
        self.assertFalse(result["incremental_inventory_supported"])
        self.assertFalse(result["trusted_change_token_available"])
        self.assertTrue(result["full_scan_required_for_complete_inventory"])
        hints = inspect_changes(self.cfg, base, ["engineering/project-a/report.txt"], confirmed=True)
        self.assertEqual(hints["change_source"], "operator_hints")
        self.assertEqual(hints["recommended_action"], "full_scan")
        self.assertFalse(hints["inventory_published"])
        self.assertEqual(report(self.cfg)["scan_id"], base)
        self.assertEqual(hashlib.sha256(state.read_bytes()).hexdigest(), before)

    def test_active_scan_prefers_resume_or_cancel(self) -> None:
        baseline = scan(self.cfg)["scan_id"]
        job = start_job(self.cfg)
        result = refresh_status(self.cfg)
        self.assertEqual(result["recommended_action"], "resume_or_cancel_active_scan")
        self.assertFalse(result["operator_hints_available"])
        with patch("docrefactor.changeset._observe") as observe:
            with self.assertRaisesRegex(AuditError, "change_inspection_requires_idle_scan"):
                inspect_changes(self.cfg, baseline, ["engineering/project-a/report.txt"], confirmed=True)
        observe.assert_not_called()
        cancel_job(self.cfg, job["scan_id"])
        self.assertEqual(refresh_status(self.cfg)["recommended_action"], "full_scan")
        self.assertEqual(inspect_changes(self.cfg, baseline, ["engineering/project-a/report.txt"],
                                         confirmed=True)["status"], "partial")

    def test_partial_and_changed_scope_require_full_scan(self) -> None:
        scan(self.cfg)
        self.path.write_text(CONFIG + '\n[[exclude]]\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        self.assertIn("no_current_scope_baseline", refresh_status(cfg)["reasons"])
        scan(cfg)
        result = refresh_status(cfg)
        self.assertIn("incomplete_baseline", result["reasons"])
        self.assertFalse(result["operator_hints_available"])

    def test_root_replacement_and_unavailability(self) -> None:
        scan(self.cfg)
        self.root.rename(self.workspace / "old-copy")
        self.root.mkdir()
        result = refresh_status(self.cfg)
        self.assertIn("identity_changed", result["reasons"])
        self.assertFalse(result["operator_hints_available"])
        self.root.rmdir()
        result = refresh_status(self.cfg)
        self.assertIn("root_unavailable", result["reasons"])
        self.assertFalse(result["operator_hints_available"])

    def test_missing_managed_state_fails_closed(self) -> None:
        scan(self.cfg)
        rule = {"operation": "read", "kind": "extension", "pattern": ".txt"}
        result = preview(self.cfg, rule)
        approve(self.cfg, rule, result["approval_digest"], confirmed=True)
        current = load_config(self.path)
        self.assertGreater(current.managed_revision, 0)
        current.state.rename(self.workspace / "saved-state")
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            refresh_status(current)
        current.state.mkdir()
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            refresh_status(current)

    def test_unavailable_root_identity_never_establishes_continuity(self) -> None:
        scan(self.cfg)
        actual = Path.lstat
        def without_identity(path: Path) -> os.stat_result:
            info = actual(path)
            if path == self.root:
                return Mock(spec=info, st_mode=info.st_mode, st_dev=info.st_dev, st_ino=0,
                            st_file_attributes=getattr(info, "st_file_attributes", 0))
            return info

        with patch.object(Path, "lstat", without_identity):
            result = refresh_status(self.cfg)
        self.assertIn("identity_unavailable", result["reasons"])
        self.assertFalse(result["operator_hints_available"])
        self.assertFalse(result["trusted_change_token_available"])

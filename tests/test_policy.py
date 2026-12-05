"""Deny-only operation policy, scope invalidation and preview regressions."""

from __future__ import annotations

import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.duplicates import duplicates
from docrefactor.inventory import report, scan
from docrefactor.policy import approve, describe, preview
from docrefactor.jobs import start_job, cancel_job
from docrefactor.query import page


class PolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"

    def set_rule(self, operation: str, kind: str, pattern: str) -> None:
        self.path.write_text(CONFIG + f'\n[[deny]]\noperation="{operation}"\nkind="{kind}"\npattern="{pattern}"\n')

    def test_read_deny_inherits_directory_and_keeps_metadata(self) -> None:
        self.set_rule("read", "exact", "engineering/project-a")
        cfg = load_config(self.path)
        self.assertEqual(scan(cfg)["status"], "completed")
        self.assertEqual(len(page(cfg, 0, term="report")["items"]), 3)
        with patch("docrefactor.duplicates.verified_open") as open_file:
            result = duplicates(cfg, confirm_read=True)
        open_file.assert_not_called()
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["issues"]["read_restricted"], 2)

    def test_scan_deny_prunes_and_invalidates_previous_scope(self) -> None:
        old = scan(load_config(self.path))["scan_id"]
        self.set_rule("scan", "subtree", "engineering")
        cfg = load_config(self.path)
        with self.assertRaises(AuditError):
            report(cfg, old)
        self.assertEqual(scan(cfg)["issues"], {"restricted": 1})
        self.assertEqual(page(cfg, 0, term="report")["items"], [])
        self.assertFalse(cfg.allows("read", 0, "engineering/project-a/report.txt", directory=False))

    def test_unavailable_operations_remain_denied(self) -> None:
        cfg = load_config(self.path)
        for operation in ("ai", "cloud", "export", "move", "rename", "modify", "delete", "unknown"):
            self.assertFalse(cfg.allows(operation, 0, "file.txt", directory=False))

    def test_root_scope_and_invalid_rules(self) -> None:
        (self.workspace / "second").mkdir()
        self.path.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["./copy","./second"]')
                             + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".txt"\nroot_index=1\n')
        cfg = load_config(self.path)
        self.assertTrue(cfg.allows("read", 0, "file.txt", directory=False))
        self.assertFalse(cfg.allows("read", 1, "file.txt", directory=False))
        for bad in ("true", "-1", "2"):
            self.path.write_text(self.path.read_text().replace("root_index=1", f"root_index={bad}"))
            with self.assertRaises(AuditError):
                load_config(self.path)
            self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".txt"\nroot_index=1\n')

    def test_preview_counts_snippet_and_no_writes(self) -> None:
        cfg = load_config(self.path)
        scan(cfg)
        before = self.path.read_bytes()
        result = preview(cfg, {"operation": "read", "kind": "exact", "pattern": "engineering/project-a"})
        self.assertEqual(result["counts"], {"files": 3, "directories": 1, "other": 0})
        self.assertTrue(result["preview_only"])
        self.assertEqual(tomllib.loads(result["toml"])["deny"][0]["operation"], "read")
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(describe(cfg)["deny_rules"], [])
        with patch("docrefactor.policy.PREVIEW_LIMIT", 1):
            self.assertEqual(preview(cfg, {"operation": "scan", "kind": "glob", "pattern": "*"})["status"], "partial")

    def test_invalid_operation_and_rule_never_grants(self) -> None:
        for operation, kind, pattern in (("allow", "exact", "file.txt"),
                                         ("read", "regex", "(a+)+"),
                                         ("read", "exact", "../outside")):
            self.set_rule(operation, kind, pattern)
            with self.assertRaises(AuditError):
                load_config(self.path)

    def test_explicit_approval_persists_and_revokes_old_config(self) -> None:
        cfg = load_config(self.path)
        old_id = scan(cfg)["scan_id"]
        raw = {"operation": "read", "kind": "exact", "pattern": "engineering/project-a"}
        data = preview(cfg, raw)
        digest = data["approval_digest"]
        before = self.path.read_bytes()
        with self.assertRaisesRegex(AuditError, "policy_confirmation_required"):
            approve(cfg, raw, digest, confirmed=False)
        with self.assertRaisesRegex(AuditError, "stale_policy_preview"):
            approve(cfg, {**raw, "pattern": "administration"}, digest, confirmed=True)
        result = approve(cfg, raw, digest, confirmed=True)
        self.assertEqual(result["managed_revision"], 1)
        self.assertEqual(self.path.read_bytes(), before)
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            report(cfg, old_id)
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            start_job(cfg)
        current = load_config(self.path)
        self.assertEqual(current.scope_digest, result["scope_digest"])
        self.assertEqual(describe(current)["managed_revision"], 1)
        with self.assertRaises(AuditError):
            report(current, old_id)
        scan(current)
        with patch("docrefactor.duplicates.verified_open") as open_file:
            duplicates(current, confirm_read=True)
        open_file.assert_not_called()

    def test_approval_rejects_stale_preview_and_active_job(self) -> None:
        cfg = load_config(self.path)
        scan(cfg)
        raw = {"operation": "scan", "kind": "subtree", "pattern": "engineering"}
        data = preview(cfg, raw)
        active = start_job(cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "cancel_or_finish_scan"):
            approve(cfg, raw, data["approval_digest"], confirmed=True)
        cancel_job(cfg, active)
        scan(cfg)
        with self.assertRaisesRegex(AuditError, "stale_policy_preview"):
            approve(cfg, raw, data["approval_digest"], confirmed=True)

    def test_managed_root_binding_fails_closed(self) -> None:
        cfg = load_config(self.path)
        scan(cfg)
        raw = {"operation": "read", "kind": "extension", "pattern": ".txt", "root_index": 0}
        data = preview(cfg, raw)
        approve(cfg, raw, data["approval_digest"], confirmed=True)
        (self.workspace / "second").mkdir()
        self.path.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["./second"]'))
        with self.assertRaisesRegex(AuditError, "managed_policy_roots_changed"):
            load_config(self.path)

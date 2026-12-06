"""Synthetic, bounded naming-preference assessment without source mutations."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.inventory import scan
from docrefactor.taxonomy import assess_naming, approve_revision, history, preview_revision


class NamingAssessmentTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"
        self.scan_id = scan(self.cfg)["scan_id"]

    def approve(self, naming: list[str], *, withdrawn: bool = False,
                root_index: int = 0) -> dict[str, object]:
        rules = [] if withdrawn else [".txt=records"]
        proposal = preview_revision(self.cfg, rules, naming, root_index=root_index,
                                    withdrawn=withdrawn)
        return approve_revision(self.cfg, rules, naming, proposal["approval_digest"],
                                root_index=root_index, withdrawn=withdrawn, confirmed=True)["revision"]

    def test_exact_overlapping_literal_filename_counts(self) -> None:
        extra = {
            "Quarter Plan.TXT": b"fictional",
            "under_score.txt": b"fictional",
            ".hidden": b"fictional",
            "caf\u00e9.txt": b"fictional",
            "dash-name.txt": b"fictional",
        }
        for name, value in extra.items():
            (self.root / name).write_bytes(value)
        self.scan_id = scan(self.cfg)["scan_id"]
        revision = self.approve(["no_whitespace", "lowercase_ascii",
                                 "no_leading_dot", "underscore_separator"])
        before = history(self.cfg)
        result = assess_naming(self.cfg, scan_id=self.scan_id, revision_id=revision["id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["files_assessed"], 10)
        self.assertEqual(result["matching_all"], 5)
        self.assertEqual(result["violating_any"], 5)
        self.assertEqual({row["pattern"]: row["violating"] for row in result["items"]}, {
            "lowercase_ascii": 2, "no_whitespace": 1, "no_leading_dot": 1,
            "underscore_separator": 2,
        })
        self.assertTrue(result["patterns_overlap"])
        self.assertTrue(result["naming_assessed"])
        for row in result["items"]:
            self.assertEqual(row["matching"] + row["violating"], 10)
        for flag in ("source_content_read", "source_writes", "egress_authorized",
                     "rename_authorized", "effective_policy", "effective_acl_evaluated",
                     "placement_authorized"):
            self.assertIs(result[flag], False)
        self.assertEqual(result["model_calls"], 0)
        encoded = json.dumps(result, ensure_ascii=False)
        for name in extra:
            self.assertNotIn(name, encoded)
        self.assertEqual(history(self.cfg), before)
        for name, value in extra.items():
            self.assertEqual((self.root / name).read_bytes(), value)
        for name, value in FIXTURE.items():
            self.assertEqual((self.root / name).read_bytes(), value.encode("utf-8"))
        self.approve(["hyphen_separator"])
        other = assess_naming(self.cfg)
        self.assertEqual(other["items"], [{"pattern": "hyphen_separator",
                                           "matching": 9, "violating": 1}])

    def test_abstention_stale_scan_and_exact_revision(self) -> None:
        result = assess_naming(self.cfg)
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(result["reason"], "not_configured")
        self.assertNotIn("files_assessed", result)
        self.assertFalse(result["naming_assessed"])
        self.approve([])
        self.assertEqual(assess_naming(self.cfg)["reason"], "no_naming_patterns")
        first = self.approve(["no_whitespace"])
        with self.assertRaisesRegex(AuditError, "invalid_naming_revision"):
            assess_naming(self.cfg, revision_id=True)
        scan(self.cfg)
        stale = assess_naming(self.cfg, revision_id=first["id"])
        self.assertEqual(stale["reason"], "stale_scan")
        self.assertNotIn("items", stale)
        with self.assertRaisesRegex(AuditError, "stale_analytics_scan"):
            assess_naming(self.cfg, scan_id=self.scan_id)
        second = self.approve(["no_whitespace"])
        with self.assertRaisesRegex(AuditError, "stale_naming_revision"):
            assess_naming(self.cfg, revision_id=first["id"])
        self.assertTrue(assess_naming(self.cfg, revision_id=second["id"])["naming_assessed"])
        self.approve([], withdrawn=True)
        self.assertEqual(assess_naming(self.cfg)["reason"], "withdrawn")
        self.assertNotIn("items", assess_naming(self.cfg))

    def test_denials_precede_counting_and_budget_is_visible(self) -> None:
        (self.root / "TOP SECRET.md").write_bytes(b"fictional")
        (self.root / "administration/Secret Name.txt").write_bytes(b"fictional")
        self.path.write_text(CONFIG +
                             '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve(["no_whitespace", "lowercase_ascii"])
        result = assess_naming(self.cfg)
        self.assertEqual(result["status"], "partial")
        self.assertGreater(result["omitted"], 0)
        self.assertEqual(result["files_assessed"], 3)
        self.assertEqual(result["matching_all"], 3)
        self.assertEqual(result["violating_any"], 0)
        for value in ("TOP SECRET", "Secret Name", "administration", "notes.md"):
            self.assertNotIn(value, json.dumps(result))
        with patch("docrefactor.analytics.MAX_ROWS", 2):
            limited = assess_naming(self.cfg)
        self.assertEqual(limited["status"], "partial")
        self.assertEqual(limited["examined"], 2)
        self.assertTrue(limited["row_limit_hit"])

    def test_scope_and_root_isolation(self) -> None:
        other = self.workspace / "other"
        other.mkdir()
        (other / "SECOND.txt").write_bytes(b"fictional")
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./other"]'),
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        first = self.approve(["lowercase_ascii"])
        self.assertEqual(assess_naming(self.cfg, root_index=1)["reason"], "not_configured")
        with self.assertRaisesRegex(AuditError, "stale_naming_revision"):
            assess_naming(self.cfg, root_index=1, revision_id=first["id"])
        second = self.approve(["lowercase_ascii"], root_index=1)
        self.assertEqual(assess_naming(self.cfg, root_index=1,
                                       revision_id=second["id"])["violating_any"], 1)
        self.assertEqual(assess_naming(self.cfg)["violating_any"], 0)
        self.path.write_text(self.path.read_text(encoding="utf-8") +
                             '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.assertEqual(assess_naming(self.cfg)["reason"], "not_configured")
        self.assertEqual(assess_naming(self.cfg, root_index=1)["reason"], "not_configured")
        self.assertEqual(history(self.cfg)["revisions"], [])

    def test_cli_returns_structured_report_and_rejects_stale_revision(self) -> None:
        revision = self.approve(["underscore_separator"])

        def invoke(*args: str) -> tuple[int, dict[str, object]]:
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main(["naming-assess", str(self.path), *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        code, result = invoke("--scan-id", self.scan_id, "--revision-id", str(revision["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(result["files_assessed"], 5)
        self.assertEqual(result["violating_any"], 1)
        code, error = invoke("--revision-id", "999999")
        self.assertEqual(code, 1)
        self.assertEqual(error["category"], "stale_naming_revision")
        with patch("docrefactor.analytics.MAX_ROWS", 2):
            code, result = invoke()
        self.assertEqual(code, 3)
        self.assertTrue(result["row_limit_hit"])

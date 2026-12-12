"""Synthetic historical candidate previews; all operations remain blocked."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.inventory import scan
from docrefactor.placement import BASE_BLOCKERS, manual_preview, preview
from docrefactor.storage import database
from docrefactor.taxonomy import approve_revision, history, preview_revision


class PlacementTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"
        self.scan_id = scan(self.cfg)["scan_id"]

    def approve(self, *, root_index=0, withdrawn=False):
        rules = [] if withdrawn else [".txt=records", ".md=notes"]
        naming = [] if withdrawn else ["underscore_separator"]
        proposal = preview_revision(self.cfg, rules, naming, root_index=root_index, withdrawn=withdrawn)
        return approve_revision(self.cfg, rules, naming, proposal["approval_digest"],
                                root_index=root_index, withdrawn=withdrawn, confirmed=True)["revision"]

    def present(self, targets=None, **kwargs):
        return preview(self.cfg, ["records=empty"] if targets is None else targets,
                       expected_scope=self.cfg.scope_digest, **kwargs)

    def manual_id(self, path: str) -> str:
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            return db.execute("SELECT item_id FROM entries WHERE scan_id=? AND relative_path=?",
                              (self.scan_id, path)).fetchone()["item_id"]

    def manual(self, moves: list[str], **kwargs: object) -> dict:
        return manual_preview(self.cfg, moves, expected_scope=self.cfg.scope_digest, **kwargs)

    def test_manual_preview_without_taxonomy_and_cli(self) -> None:
        item = self.manual_id("engineering/project-a/notes.md")
        moves = [item + "=administration/renamed.md"]
        before = history(self.cfg)
        result = self.manual(moves, scan_id=self.scan_id)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["planning_mode"], "manual")
        self.assertIsNone(result["revision_id"])
        self.assertFalse(result["taxonomy_used"])
        self.assertFalse(result["naming_assessed"])
        self.assertEqual(result["candidate_count"], 1)
        self.assertEqual(result["actionable_count"], 0)
        self.assertEqual(result["candidates"][0]["target_path"], "administration/renamed.md")
        self.assertEqual(set(result["candidates"][0]["blockers"]), set(BASE_BLOCKERS))
        self.assertEqual(result, self.manual(moves))
        for flag in ("plan_persisted", "plan_approved", "source_writes",
                     "source_content_read", "live_metadata_read", "placement_authorized"):
            self.assertFalse(result[flag])
        self.assertEqual(history(self.cfg), before)
        self.assertFalse((self.root / "administration/renamed.md").exists())
        for path, data in FIXTURE.items():
            self.assertEqual((self.root / path).read_bytes(), data.encode("utf-8"))
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["manual-placement-preview", str(self.path),
                                   "--expected-scope", self.cfg.scope_digest,
                                   "--move", moves[0], "--scan-id", self.scan_id]), 0)
        self.assertEqual(json.loads(output.getvalue()), result)
        self.approve()
        self.assertEqual(self.manual(moves), result)

    def test_manual_collision_and_invalid_choices(self) -> None:
        first = self.manual_id("engineering/project-a/report.txt")
        second = self.manual_id("engineering/project-b/report.txt")
        moves = [first + "=empty/report.txt", second + "=empty/REPORT.txt"]
        result = self.manual(moves)
        self.assertEqual(result["candidate_count"], 2)
        self.assertEqual(result, self.manual(list(reversed(moves))))
        self.assertTrue(all("candidate_target_collision" in c["blockers"]
                            for c in result["candidates"]))
        result = self.manual([first + "=engineering/project-b/report.txt"])
        self.assertIn("observed_target_collision", result["candidates"][0]["blockers"])
        for bad in ([], [first + "=../escape.txt"], [first + "=empty/report.md"],
                    [first + "=engineering/project-a/report.txt"], [first + "=root.txt"],
                    [first + "=empty/report.txt"] * 2,
                    ["00000000-0000-0000-0000-000000000000=empty/report.txt"],
                    [self.manual_id("empty") + "=administration/empty"]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(AuditError, "invalid_manual_moves"):
                    self.manual(bad)
        self.assertEqual(self.manual([first + "=missing/report.txt"])["reason"],
                         "target_directory_unavailable")
        with self.assertRaisesRegex(AuditError, "stale_placement_scope"):
            manual_preview(self.cfg, moves, expected_scope="0" * 64)
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_placement_scan"):
            self.manual(moves, scan_id=self.scan_id)

    def test_manual_restrictions_and_denials(self) -> None:
        for operation, pattern, reason in (
                ("read", "administration", "restricted_or_unsupported_inventory"),
                ("ai", "administration", "restricted_or_unsupported_inventory"),
                ("scan", "administration", "partial_inventory"),
                ("read", "empty/report.txt", "target_restricted"),
                ("move", "empty/report.txt", None)):
            with self.subTest(operation=operation, pattern=pattern):
                kind = "subtree" if pattern == "administration" else "exact"
                self.path.write_text(CONFIG + f'\n[[deny]]\noperation="{operation}"\n'
                                     f'kind="{kind}"\npattern="{pattern}"\n', encoding="utf-8")
                self.cfg = load_config(self.path)
                self.scan_id = scan(self.cfg)["scan_id"]
                item = self.manual_id("engineering/project-a/report.txt")
                result = self.manual([item + "=empty/report.txt"])
                if reason is None:
                    self.assertIn("explicit_operation_denial", result["candidates"][0]["blockers"])
                else:
                    self.assertEqual(result["reason"], reason)
                    self.assertEqual(result["candidates"], [])
                    self.assertIsNone(result["preview_digest"])
                    self.assertNotIn("administration", json.dumps(result))
                    self.assertNotIn("empty/report.txt", json.dumps(result))

    def test_exact_candidates_conflicts_minimum_moves_and_no_writes(self) -> None:
        revision = self.approve()
        before = history(self.cfg)
        result = self.present(["notes=engineering/project-a", "records=empty"],
                              scan_id=self.scan_id, revision_id=revision["id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["candidate_count"], 4)
        self.assertEqual(result["blocked_count"], 4)
        self.assertEqual(result["actionable_count"], 0)
        self.assertEqual(result["unchanged"], 1)
        self.assertEqual(result, self.present(["records=empty", "notes=engineering/project-a"]))
        for candidate in result["candidates"]:
            self.assertEqual(candidate["status"], "blocked")
            self.assertIn("effective_rights_unknown", candidate["blockers"])
            self.assertIn("dependency_coverage_unknown", candidate["blockers"])
            self.assertIn("recovery_unverified", candidate["blockers"])
            if candidate["target_path"] == "empty/report.txt":
                self.assertIn("candidate_target_collision", candidate["blockers"])
            if candidate["target_path"] == "empty/report-copy.txt":
                self.assertEqual(candidate["naming_violations"], ["underscore_separator"])
        self.assertEqual(len(result["preview_digest"]), 64)
        self.assertFalse(result["plan_persisted"])
        self.assertFalse(result["plan_approved"])
        self.assertFalse(result["source_writes"])
        self.assertFalse(result["live_metadata_read"])
        self.assertEqual(history(self.cfg), before)
        self.assertEqual(list((self.root / "empty").iterdir()), [])
        for path, value in FIXTURE.items():
            self.assertEqual((self.root / path).read_bytes(), value.encode("utf-8"))

    def test_existing_collision_and_noop(self) -> None:
        (self.root / "empty" / "REPORT.TXT").write_text("fictional", encoding="utf-8")
        self.scan_id = scan(self.cfg)["scan_id"]
        self.approve()
        result = self.present()
        for candidate in result["candidates"]:
            if candidate["target_path"] == "empty/report.txt":
                self.assertIn("observed_target_collision", candidate["blockers"])
        self.assertEqual(result["unchanged"], 1)
        result = self.present(["notes=engineering/project-a"])
        self.assertEqual(result["reason"], "no_candidate_moves")
        self.assertEqual(result["candidates"], [])
        self.assertIsNone(result["preview_digest"])

    def test_abstention_revision_scope_scan_and_root(self) -> None:
        self.assertEqual(self.present()["reason"], "not_configured")
        revision = self.approve()
        with self.assertRaisesRegex(AuditError, "stale_placement_scope"):
            preview(self.cfg, ["records=empty"], expected_scope="0" * 64)
        with self.assertRaisesRegex(AuditError, "stale_placement_revision"):
            self.present(revision_id=revision["id"] + 1)
        new_scan = scan(self.cfg)["scan_id"]
        self.assertEqual(self.present()["reason"], "stale_scan")
        with self.assertRaisesRegex(AuditError, "stale_placement_scan"):
            self.present(scan_id=self.scan_id)
        self.scan_id = new_scan
        self.approve()
        self.approve(withdrawn=True)
        self.assertEqual(self.present()["reason"], "withdrawn")
        (self.workspace / "other").mkdir()
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./other"]'), encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve(root_index=0)
        self.assertEqual(self.present(root_index=1)["reason"], "not_configured")

    def test_explicit_target_validation_and_missing_directory(self) -> None:
        self.approve()
        for targets in ([], ["records=../escape"], ["records=C:/bad"], ["records=empty/CON"],
                        ["records=empty/"], ["records=empty", "records=administration"],
                        ["unclassified=empty"], ["records=empty\\outside"]):
            with self.subTest(targets=targets):
                with self.assertRaisesRegex(AuditError, "invalid_placement_targets"):
                    self.present(targets)
        with self.assertRaisesRegex(AuditError, "unknown_placement_category"):
            self.present(["other=empty"])
        self.assertEqual(self.present(["records=missing"])["reason"], "target_directory_unavailable")
        self.assertEqual(self.present(["records=administration/registro.txt"])["reason"],
                         "target_directory_unavailable")

    def test_restricted_and_partial_inventory_do_not_disclose_paths(self) -> None:
        for operation, reason in (("read", "restricted_or_unsupported_inventory"),
                                  ("ai", "restricted_or_unsupported_inventory"),
                                  ("scan", "partial_inventory")):
            with self.subTest(operation=operation):
                self.path.write_text(CONFIG + f'\n[[deny]]\noperation="{operation}"\n'
                                     'kind="subtree"\npattern="administration"\n', encoding="utf-8")
                self.cfg = load_config(self.path)
                scan(self.cfg)
                self.approve()
                result = self.present()
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["candidates"], [])
                self.assertNotIn("administration", json.dumps(result))
                self.assertIsNone(result["preview_digest"])

    def test_future_target_denial_and_explicit_operation_block(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="empty/report.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        result = self.present()
        self.assertEqual(result["reason"], "target_restricted")
        self.assertEqual(result["candidates"], [])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="move"\nkind="subtree"\n'
                             'pattern="empty"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        result = self.present()
        self.assertTrue(result["candidates"])
        self.assertTrue(all("explicit_operation_denial" in candidate["blockers"]
                            for candidate in result["candidates"]))

    def test_bounds_and_unsupported_path_never_publish_partial_candidates(self) -> None:
        self.approve()
        for key, value, reason in (("MAX_ROWS", 2, "row_limit"),
                                   ("MAX_CANDIDATES", 1, "candidate_limit"),
                                   ("MAX_OUTPUT_BYTES", 1, "presentation_limit")):
            with patch("docrefactor.placement." + key, value):
                result = self.present()
                self.assertEqual(result["reason"], reason)
                self.assertEqual(result["candidates"], [])
                self.assertIsNone(result["preview_digest"])
        (self.root / "caf\u00e9.txt").write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        self.approve()
        self.assertEqual(self.present()["reason"], "unsupported_candidate_path")

    def test_cli_and_exact_binding(self) -> None:
        revision = self.approve()
        def invoke(*args):
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main(["placement-preview", str(self.path), "--expected-scope",
                               self.cfg.scope_digest, "--target", "records=empty", *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        code, result = invoke("--scan-id", self.scan_id, "--revision-id", str(revision["id"]))
        self.assertEqual(code, 0)
        self.assertEqual(result, self.present())
        other = self.present(["records=administration"])
        self.assertNotEqual(other["preview_digest"], result["preview_digest"])
        code, error = invoke("--scan-id", "missing")
        self.assertEqual(code, 1)
        self.assertEqual(error["category"], "stale_placement_scan")

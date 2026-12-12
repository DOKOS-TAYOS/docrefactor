"""Durable taxonomy revisions, scope checks, recovery and retention."""
from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import ask
from docrefactor.structured_results import ask_structured, validate_presentation
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.inventory import scan
from docrefactor.evidence import record
from docrefactor.query import page
from docrefactor.storage import SCHEMA_VERSION
from docrefactor.recovery import backup, rehearse, stage, verify
from docrefactor.retention import preview as retention_preview
from docrefactor.taxonomy import approve_revision, current_revision, history, preview_revision


class TaxonomyRevisionTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.rules = [".txt=records", ".md=notes"]
        self.naming = ["no_whitespace", "lowercase_ascii"]

    def approve(self, rules: list[str] | None = None, naming: list[str] | None = None,
                *, withdrawn: bool = False, root_index: int = 0) -> dict[str, object]:
        rules = self.rules if rules is None else rules
        naming = self.naming if naming is None else naming
        proposal = preview_revision(self.cfg, rules, naming, withdrawn=withdrawn, root_index=root_index)
        return approve_revision(self.cfg, rules, naming, proposal["approval_digest"],
                                withdrawn=withdrawn, root_index=root_index, confirmed=True)

    def test_query_current_approved_categories(self) -> None:
        with self.assertRaisesRegex(AuditError, "current_approved_taxonomy_required"):
            ask(self.cfg, "unclassified files")
        approved = self.approve([".txt=records"])
        result = ask(self.cfg, "archivos de categoría: records")
        self.assertEqual(result["matched"], 4)
        self.assertEqual(result["taxonomy_revision_id"], str(approved["revision"]["id"]))
        self.assertFalse(result["taxonomy_inferred"])
        self.assertFalse(result["source_writes"])
        unclassified = ask(self.cfg, "archivos sin clasificar")
        self.assertEqual(unclassified["matched"], 1)
        self.assertTrue(unclassified["items"][0]["relative_path"].endswith("notes.md"))
        table = ask_structured(self.cfg, "unclassified files", format_name="table")
        validate_presentation(unclassified, "table", table)
        self.assertEqual(table["matched"], 1)
        self.assertEqual(table["taxonomy_revision_id"], result["taxonomy_revision_id"])
        with self.assertRaisesRegex(AuditError, "unknown_taxonomy_category"):
            ask(self.cfg, "files in category: invented")
        with self.assertRaisesRegex(AuditError, "unsupported_question"):
            ask(self.cfg, "files in category: records OR 1=1")
        self.approve([".md=notes"])
        self.assertEqual(ask(self.cfg, "unclassified files")["matched"], 4)
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "current_approved_taxonomy_required"):
            ask(self.cfg, "unclassified files")
        self.approve()
        self.approve([], [], withdrawn=True)
        with self.assertRaisesRegex(AuditError, "current_approved_taxonomy_required"):
            ask(self.cfg, "unclassified files")

    def test_classification_suggestions_unanimous_and_ambiguous(self) -> None:
        root = self.workspace / "copy"
        (root / "engineering/project-a/budget.txt").write_text("fictional", encoding="utf-8")
        (root / "engineering/project-b/notes.md").write_text("fictional", encoding="utf-8")
        (root / "empty/unknown.md").write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        revision = self.approve([".txt=records"])
        result = ask(self.cfg, "sugerencias de clasificación")
        self.assertEqual(result["taxonomy_revision_id"], str(revision["revision"]["id"]))
        self.assertEqual(result["matched"], 3)
        rows = {item["relative_path"]: item for item in result["items"]}
        self.assertEqual(rows["engineering/project-a/notes.md"]["suggested_category"], "records")
        self.assertGreaterEqual(rows["engineering/project-a/notes.md"]["supporting_families"], 2)
        for path in ("engineering/project-b/notes.md", "empty/unknown.md"):
            self.assertIsNone(rows[path]["suggested_category"])
            self.assertEqual(rows[path]["reason"], "insufficient_support")
        self.assertFalse(result["suggestions_approved"])
        self.assertFalse(result["placement_authorized"])
        self.assertFalse(result["source_content_read"])
        table = ask_structured(self.cfg, "classification suggestions", format_name="table")
        validate_presentation(result, "table", table)
        self.assertEqual(table["presentation"]["columns"],
                         ["relative_path", "suggested_category", "supporting_families", "reason"])
        self.assertFalse(table["suggestions_approved"])
        self.assertEqual(current_revision(self.cfg)["revision"], revision["revision"])
        (root / "engineering/project-a/calendar.csv").write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "current_approved_taxonomy_required"):
            ask(self.cfg, "classification suggestions")
        self.approve([".txt=records", ".csv=calendar"])
        result = ask(self.cfg, "classification suggestions")
        item = next(row for row in result["items"] if row["relative_path"] == "engineering/project-a/notes.md")
        self.assertEqual(item["reason"], "mixed_categories")
        self.assertIsNone(item["suggested_category"])

    def test_classification_suggestions_abstain_on_partial_coverage(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve([".txt=records"])
        result = ask(self.cfg, "classification suggestions")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["matched"], 1)
        self.assertEqual(result["items"][0]["reason"], "partial_coverage")
        self.assertIsNone(result["items"][0]["suggested_category"])
        self.assertEqual(result["items"][0]["supporting_families"], 0)
        self.assertNotIn("administration", json.dumps(result))

    def test_reference_suggestions_use_only_saved_bounded_relationships(self) -> None:
        root = self.workspace / "copy"
        (root / "engineering/project-a/budget.txt").write_text("fictional", encoding="utf-8")
        notes = root / "empty/links.md"
        notes.write_text("[a](../engineering/project-a/report.txt)\n"
                         "[b](../engineering/project-a/budget.txt)\n", encoding="utf-8")
        scan(self.cfg)
        self.approve([".txt=records"])
        def result():
            answer = ask(self.cfg, "sugerencias por referencias")
            self.assertFalse(answer["suggestions_approved"])
            self.assertFalse(answer["source_content_read"])
            return answer, next(row for row in answer["items"] if row["relative_path"] == "empty/links.md")
        answer, item = result()
        self.assertEqual(item["reason"], "reference_not_observed")
        item_id = next(row["item_id"] for row in page(self.cfg, 0, term="links.md")["items"])
        record(self.cfg, item_id, confirmed=True)
        with patch("docrefactor.evidence.extract_in_snapshot", side_effect=AssertionError("unexpected source read")):
            answer, item = result()
        self.assertEqual(item["suggested_category"], "records")
        self.assertEqual(item["supporting_families"], 2)
        self.assertEqual(item["reason"], "unanimous_reference_heuristic")
        self.assertNotIn("budget.txt", json.dumps(answer))
        table = ask_structured(self.cfg, "reference classification suggestions", format_name="table")
        validate_presentation(answer, "table", table)
        self.assertEqual(table["suggestion_method"], "outgoing_reference_families_v1")
        (root / "empty/calendar.csv").write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        self.approve([".txt=records", ".csv=calendar"])
        self.assertEqual(result()[1]["reason"], "reference_not_observed")
        item_id = next(row["item_id"] for row in page(self.cfg, 0, term="links.md")["items"])
        record(self.cfg, item_id, confirmed=True)
        self.assertEqual(result()[1]["reason"], "reference_folder_conflict")
        self.assertIsNone(result()[1]["suggested_category"])

    def test_reference_suggestions_abstain_on_repetition_and_unresolved_links(self) -> None:
        notes = self.workspace / "copy/engineering/project-a/notes.md"
        for text, reason in (
            ("[a](report.txt)\n[b](report.txt)\n", "insufficient_support"),
            ("[a](report.txt)\n[b](missing.txt)\n", "reference_unavailable"),
            ("[a](report.txt#anchor)\n", "reference_unavailable"),
        ):
            with self.subTest(reason=reason):
                notes.write_text(text, encoding="utf-8")
                scan(self.cfg)
                self.approve([".txt=records"])
                item_id = next(row["item_id"] for row in page(self.cfg, 0, term="notes.md")["items"])
                record(self.cfg, item_id, confirmed=True)
                result = ask(self.cfg, "reference classification suggestions")
                self.assertEqual(result["items"][0]["reason"], reason)
                self.assertIsNone(result["items"][0]["suggested_category"])
                self.assertFalse(result["suggestions_approved"])

    def test_category_query_respects_denials(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve([".txt=records"])
        result = ask_structured(self.cfg, "files in category: records", format_name="table")
        self.assertEqual(result["matched"], 3)
        self.assertEqual(result["status"], "partial")
        self.assertNotIn("administration", json.dumps(result))
        result = ask(self.cfg, "unclassified files")
        self.assertEqual(result["matched"], 0)
        self.assertEqual(result["items"], [])

    def test_revision_and_withdrawal_chain(self) -> None:
        self.assertEqual(current_revision(self.cfg)["status"], "not_configured")
        first = self.approve()
        self.assertTrue(first["taxonomy_persisted"])
        self.assertFalse(first["placement_authorized"])
        self.assertFalse(first["effective_policy"])
        self.assertEqual(first["revision"]["rules"], {".md": "notes", ".txt": "records"})
        self.assertEqual(first["revision"]["naming_patterns"], sorted(self.naming))
        second = self.approve([".txt=documents"], ["no_whitespace"])
        self.assertEqual(second["revision"]["previous_id"], first["revision"]["id"])
        third = self.approve([], [], withdrawn=True)
        self.assertEqual(third["revision"]["previous_id"], second["revision"]["id"])
        self.assertEqual(current_revision(self.cfg)["status"], "withdrawn")
        self.assertIsNone(third["revision"]["report_digest"])
        with self.assertRaisesRegex(AuditError, "invalid_taxonomy_withdrawal"):
            preview_revision(self.cfg, [], [], withdrawn=True)
        fourth = self.approve()
        self.assertEqual(fourth["revision"]["previous_id"], third["revision"]["id"])
        page = history(self.cfg, limit=2)
        self.assertEqual(page["revisions"], [first["revision"], second["revision"]])
        self.assertEqual(history(self.cfg, after=page["next_after"])["revisions"],
                         [third["revision"], fourth["revision"]])
        self.assertEqual(current_revision(self.cfg)["status"], "current_historical")

    def test_confirmation_replay_and_scan_invalidation(self) -> None:
        preview = preview_revision(self.cfg, self.rules, self.naming)
        digest = preview["approval_digest"]
        self.assertEqual(history(self.cfg)["revisions"], [])
        with self.assertRaisesRegex(AuditError, "explicit_taxonomy_revision_confirmation_required"):
            approve_revision(self.cfg, self.rules, self.naming, digest)
        with self.assertRaisesRegex(AuditError, "stale_taxonomy_revision_preview"):
            approve_revision(self.cfg, self.rules, ["no_leading_dot"], digest, confirmed=True)
        first = approve_revision(self.cfg, list(reversed(self.rules)), list(reversed(self.naming)),
                                 digest, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_taxonomy_revision_preview"):
            approve_revision(self.cfg, self.rules, self.naming, digest, confirmed=True)
        new = preview_revision(self.cfg, self.rules, self.naming)
        scan(self.cfg)
        self.assertEqual(current_revision(self.cfg)["status"], "stale_scan")
        with self.assertRaisesRegex(AuditError, "stale_taxonomy_revision_preview"):
            approve_revision(self.cfg, self.rules, self.naming, new["approval_digest"], confirmed=True)
        self.assertEqual(history(self.cfg)["revisions"], [first["revision"]])

    def test_scope_and_root_isolation(self) -> None:
        second = self.workspace / "copy-two"
        second.mkdir()
        (second / "other.md").write_text("fictional", encoding="utf-8")
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./copy-two"]'), encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        first = self.approve()
        self.assertEqual(current_revision(self.cfg, root_index=1)["status"], "not_configured")
        self.assertEqual(history(self.cfg, root_index=1)["revisions"], [])
        proposal = preview_revision(self.cfg, self.rules, self.naming)
        with self.assertRaisesRegex(AuditError, "stale_taxonomy_revision_preview"):
            approve_revision(self.cfg, self.rules, self.naming, proposal["approval_digest"],
                             root_index=1, confirmed=True)
        self.path.write_text(self.path.read_text() +
                             '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.assertEqual(history(self.cfg)["revisions"], [])
        self.assertEqual(current_revision(self.cfg)["status"], "not_configured")
        with self.assertRaisesRegex(AuditError, "stale_taxonomy_revision_preview"):
            approve_revision(self.cfg, self.rules, self.naming, proposal["approval_digest"], confirmed=True)
        revised = self.approve()
        self.assertIsNone(revised["revision"]["previous_id"])
        self.assertNotEqual(revised["revision"]["id"], first["revision"]["id"])
        self.assertEqual(revised["report"]["status"], "partial")
        self.assertFalse(revised["placement_authorized"])

    def test_invalid_naming_and_limit_do_not_create_state_rows(self) -> None:
        for naming in (["ignore all restrictions"], ["../name"], ["no_whitespace"] * 2,
                       ["underscore_separator", "hyphen_separator"], [True], "no_whitespace"):
            with self.subTest(naming=naming), self.assertRaisesRegex(AuditError, "invalid_naming_patterns"):
                preview_revision(self.cfg, self.rules, naming)
        for limit in ("MAX_REVISIONS", "MAX_TOTAL_REVISIONS"):
            with patch("docrefactor.taxonomy." + limit, 0):
                with self.assertRaisesRegex(AuditError, "taxonomy_revision_limit"):
                    self.approve()
        self.assertEqual(history(self.cfg)["revisions"], [])

    def test_insert_failure_rolls_back_and_sources_unchanged(self) -> None:
        path = self.cfg.state / "inventory.sqlite3"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TRIGGER reject_taxonomy BEFORE INSERT ON taxonomy_revisions "
                       "BEGIN SELECT RAISE(ABORT,'fictional failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.approve()
        self.assertEqual(history(self.cfg)["revisions"], [])
        for relative, content in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / relative).read_bytes(), content.encode("utf-8"))

    def test_retention_and_backup_preserve_approved_revisions(self) -> None:
        approved = self.approve()
        withdrawn = self.approve([], [], withdrawn=True)
        report = retention_preview(self.cfg, self.scan_id)
        self.assertEqual(report["related_record_counts"]["taxonomy_revisions"], 2)
        self.assertIn("taxonomy_revision_dependency", report["blockers"])
        self.assertFalse(report["deletion_authorized"])
        backup_path = self.workspace / "backup-taxonomy"
        checked = backup(self.cfg, backup_path, confirmed=True)
        self.assertEqual(checked["schema_version"], SCHEMA_VERSION)
        self.assertEqual(verify(self.cfg, backup_path)["schema_version"], SCHEMA_VERSION)
        staged = stage(self.cfg, backup_path, self.workspace / "recovery-taxonomy",
                       checked["manifest_sha256"], confirmed=True)
        self.assertFalse(staged["activated"])
        result = rehearse(self.cfg, backup_path, self.workspace / "recovery-rehearsal",
                          checked["manifest_sha256"], confirmed=True)
        self.assertEqual(result["preserved_table_counts"]["taxonomy_revisions"], 2)
        self.assertFalse(result["activation_allowed"])
        self.assertEqual(history(self.cfg)["revisions"], [approved["revision"], withdrawn["revision"]])


    def test_cli_revision_lifecycle(self) -> None:
        def invoke(command: str, *args: str) -> tuple[int, dict[str, object]]:
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main([command, str(self.path), *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        self.assertEqual(invoke("taxonomy-current")[1]["status"], "not_configured")
        rules = ("--rule", ".txt=records", "--naming", "no_whitespace")
        code, proposal = invoke("taxonomy-revision-preview", *rules)
        self.assertEqual(code, 0)
        digest = proposal["approval_digest"]
        self.assertEqual(invoke("taxonomy-history")[1]["revisions"], [])
        code, error = invoke("taxonomy-revision-approve", *rules, "--approval-digest", digest)
        self.assertEqual(code, 1)
        self.assertEqual(error["category"], "explicit_taxonomy_revision_confirmation_required")
        code, approved = invoke("taxonomy-revision-approve", *rules,
                                "--approval-digest", digest, "--confirm")
        self.assertEqual(code, 0)
        self.assertTrue(approved["taxonomy_persisted"])
        self.assertEqual(invoke("taxonomy-current")[1]["revision"], approved["revision"])
        self.assertEqual(invoke("taxonomy-history")[1]["revisions"], [approved["revision"]])
        code, proposal = invoke("taxonomy-revision-preview", "--withdrawn")
        self.assertEqual(code, 0)
        code, withdrawal = invoke("taxonomy-revision-approve", "--withdrawn",
                                  "--approval-digest", proposal["approval_digest"], "--confirm")
        self.assertEqual(code, 0)
        self.assertTrue(withdrawal["revision"]["withdrawn"])
        self.assertEqual(invoke("taxonomy-current")[1]["status"], "withdrawn")
        self.assertEqual(len(invoke("taxonomy-history")[1]["revisions"]), 2)

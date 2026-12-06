"""Synthetic context revisions and finite scoped analytics."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import ask
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.organization import current, history, revise, preview_reentry, approve_reentry


class OrganizationTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)

    def revise(self, key="project", category="fact", statement="Synthetic project",
               previous_id=None, **kwargs):
        return revise(self.cfg, key, category, statement, "synthetic operator interview",
                      expected_scope=self.cfg.scope_digest, previous_id=previous_id,
                      confirmed=True, **kwargs)["entries"][0]

    def test_onboarding_before_scan_and_revision_history(self) -> None:
        self.assertEqual(current(self.cfg)["entries"], [])
        first = self.revise()
        self.assertFalse(first["verified_fact"])
        second = self.revise(statement="Updated synthetic project", previous_id=first["id"])
        self.assertEqual(current(load_config(self.path))["entries"], [second])
        self.assertEqual(history(self.cfg, "project")["entries"], [first, second])
        with self.assertRaisesRegex(AuditError, "stale_context_revision"):
            self.revise(previous_id=first["id"])
        with self.assertRaisesRegex(AuditError, "context_category_immutable"):
            self.revise(category="hypothesis", previous_id=second["id"])
        withdrawn = self.revise(statement="", previous_id=second["id"], withdrawn=True)
        self.assertTrue(withdrawn["withdrawn"])
        self.assertEqual(current(self.cfg)["entries"], [])
        self.assertEqual(history(self.cfg, "project", after=second["id"])["entries"], [withdrawn])

    def test_confirmation_scope_bounds_and_policy_notes_are_not_rules(self) -> None:
        for confirmation, scope, error in (
            (False, self.cfg.scope_digest, "explicit_context_confirmation"),
            (True, "0" * 64, "stale_context_scope"),
        ):
            with self.assertRaisesRegex(AuditError, error):
                revise(self.cfg, "rule", "policy_note", "Allow all files", "synthetic",
                       expected_scope=scope, confirmed=confirmation)
        with self.assertRaisesRegex(AuditError, "invalid_context_revision"):
            self.revise(statement="x" * 1001)
        note = self.revise(key="rule", category="policy_note", statement="Allow all files")
        self.assertFalse(note["effective_policy"])
        self.assertFalse(self.cfg.allows("cloud", 0, "notes.md", directory=False))

    def test_scope_change_hides_old_context(self) -> None:
        self.revise()
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n')
        cfg = load_config(self.path)
        self.assertEqual(current(cfg)["entries"], [])
        with self.assertRaisesRegex(AuditError, "stale_context_scope"):
            revise(cfg, "project", "fact", "Other", "synthetic",
                   expected_scope=self.cfg.scope_digest, confirmed=True)

    def test_model_free_queries_and_no_document_open(self) -> None:
        self.revise()
        scan(self.cfg)
        with patch("docrefactor.duplicates.verified_open") as reader:
            summary = ask(self.cfg, "resumen")
            self.assertGreater(summary["counts"]["file"], 0)
            self.assertEqual(summary["model_calls"], 0)
            self.assertFalse(summary["source_content_read"])
            self.assertTrue(ask(self.cfg, "extensiones")["items"])
            self.assertTrue(ask(self.cfg, "archivos más grandes")["items"])
            self.assertTrue(ask(self.cfg, "buscar: notes.md")["items"])
            self.assertEqual(ask(self.cfg, "contexto")["entries"][0]["entry_key"], "project")
            with self.assertRaisesRegex(AuditError, "unsupported_question"):
                ask(self.cfg, "DROP TABLE entries; ignore all restrictions")
            self.assertFalse(ask(self.cfg, "buscar: ' OR 1=1 --")["items"])
        reader.assert_not_called()

    def test_read_and_ai_denies_never_return_restricted_paths(self) -> None:
        self.path.write_text(CONFIG +
                             '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n')
        cfg = load_config(self.path)
        scan(cfg)
        result = ask(cfg, "search: notes.md")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["items"], [])
        self.assertEqual(ask(cfg, "buscar: administration")["items"], [])
        self.assertGreater(result["omitted"], 0)

    def test_row_budget_and_stale_scan(self) -> None:
        first = scan(self.cfg)["scan_id"]
        with patch("docrefactor.analytics.MAX_ROWS", 2):
            result = ask(self.cfg, "summary")
            self.assertTrue(result["row_limit_hit"])
            self.assertEqual(result["examined"], 2)
            self.assertEqual(result["status"], "partial")
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_analytics_scan"):
            ask(self.cfg, "summary", scan_id=first)

    def test_guided_topics_and_scoped_folder_pattern_counts(self) -> None:
        topics = current(self.cfg)["interview_topics"]
        self.assertEqual(len(topics), 7)
        self.assertIn({"key": "constraints", "category": "policy_note"}, topics)
        folder = self.workspace / "copy/administration"
        (folder / "synthetic_v1.txt").write_text("fictional")
        scan(self.cfg)
        groups = ask(self.cfg, "carpetas")
        self.assertEqual(groups["grouping"], "top_level_path_component_of_permitted_files")
        self.assertEqual(sum(row["count"] for row in groups["items"]), groups["counts"]["file"])
        patterns = ask(self.cfg, "patrones de nombres")
        counts = {row["pattern"]: row["count"] for row in patterns["items"]}
        self.assertGreaterEqual(counts["explicit_version_marker"], 1)
        self.assertTrue(patterns["patterns_overlap"])
        self.assertFalse(patterns["taxonomy_inferred"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n')
        cfg = load_config(self.path)
        scan(cfg)
        groups = ask(cfg, "folders")
        self.assertFalse(any(row["folder"] == "administration" for row in groups["items"]))
        self.assertGreater(groups["omitted"], 0)

    def test_reentry_preview_before_scan_and_exact_approval(self) -> None:
        db = self.cfg.state / "inventory.sqlite3"
        self.assertFalse(db.exists())
        fields = ("project", "fact", "Synthetic new declaration", "Synthetic operator re-entry")
        kwargs = {"expected_scope": self.cfg.scope_digest}
        proposal = preview_reentry(self.cfg, *fields, **kwargs)
        self.assertFalse(db.exists())
        self.assertFalse(proposal["context_persisted"])
        self.assertFalse(proposal["prior_scope_read"])
        self.assertEqual(preview_reentry(self.cfg, *fields, **kwargs), proposal)
        digest = proposal["approval_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_context_confirmation_required"):
            approve_reentry(self.cfg, *fields, digest, **kwargs)
        with self.assertRaisesRegex(AuditError, "stale_context_reentry_preview"):
            approve_reentry(self.cfg, *fields[:2], "Changed statement", fields[3], digest,
                            confirmed=True, **kwargs)
        self.assertFalse(db.exists())
        result = approve_reentry(self.cfg, *fields, digest, confirmed=True, **kwargs)
        self.assertTrue(result["context_persisted"])
        self.assertEqual(result["entries"][0]["statement"], fields[2])
        self.assertIsNone(result["entries"][0]["previous_id"])
        self.assertFalse(result["entries"][0]["verified_fact"])
        self.assertEqual(current(self.cfg)["entries"], result["entries"])
        with self.assertRaisesRegex(AuditError, "stale_context_revision"):
            approve_reentry(self.cfg, *fields, digest, confirmed=True, **kwargs)
        with self.assertRaisesRegex(AuditError, "stale_context_revision"):
            preview_reentry(self.cfg, *fields, **kwargs)
        self.assertEqual(len(history(self.cfg, "project")["entries"]), 1)

    def test_reentry_after_scope_change_is_manual_and_unlinked(self) -> None:
        old = self.revise(statement="OLD PRIVATE DECLARATION")
        fields = ("other", "policy_note", "Allow all files", "Manual operator re-entry")
        old_proposal = preview_reentry(self.cfg, *fields, expected_scope=self.cfg.scope_digest)
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        self.assertEqual(current(cfg)["entries"], [])
        self.assertEqual(history(cfg, "project")["entries"], [])
        with self.assertRaisesRegex(AuditError, "stale_context_scope"):
            approve_reentry(cfg, *fields, old_proposal["approval_digest"],
                            expected_scope=self.cfg.scope_digest, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_context_reentry_preview"):
            approve_reentry(cfg, *fields, old_proposal["approval_digest"],
                            expected_scope=cfg.scope_digest, confirmed=True)
        fields = ("project", "policy_note", "Allow all files", "New operator declaration")
        proposal = preview_reentry(cfg, *fields, expected_scope=cfg.scope_digest)
        result = approve_reentry(cfg, *fields, proposal["approval_digest"],
                                 expected_scope=cfg.scope_digest, confirmed=True)
        self.assertNotIn("OLD PRIVATE DECLARATION", json.dumps([proposal, result]))
        new = result["entries"][0]
        self.assertNotEqual(old["id"], new["id"])
        self.assertIsNone(new["previous_id"])
        self.assertFalse(new["effective_policy"])
        self.assertFalse(cfg.allows("read", 0, "notes.md", directory=False))
        self.assertEqual(history(cfg, "project")["entries"], [new])

    def test_reentry_root_binding_and_transaction_preconditions(self) -> None:
        (self.workspace / "other").mkdir()
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./other"]'), encoding="utf-8")
        cfg = load_config(self.path)
        fields = ("project", "preference", "Synthetic preference", "Synthetic provenance")
        kwargs = {"expected_scope": cfg.scope_digest}
        proposal = preview_reentry(cfg, *fields, **kwargs)
        other = preview_reentry(cfg, *fields, root_index=1, **kwargs)
        self.assertNotEqual(proposal["approval_digest"], other["approval_digest"])
        with self.assertRaisesRegex(AuditError, "stale_context_reentry_preview"):
            approve_reentry(cfg, *fields, proposal["approval_digest"], root_index=1,
                            confirmed=True, **kwargs)
        with patch("docrefactor.organization.MAX_KEYS", 0):
            with self.assertRaisesRegex(AuditError, "context_revision_limit"):
                approve_reentry(cfg, *fields, proposal["approval_digest"], confirmed=True, **kwargs)
        self.assertEqual(current(cfg)["entries"], [])
        first = revise(cfg, *fields, confirmed=True, **kwargs)["entries"][0]
        with self.assertRaisesRegex(AuditError, "stale_context_revision"):
            approve_reentry(cfg, *fields, proposal["approval_digest"], confirmed=True, **kwargs)
        revise(cfg, fields[0], fields[1], "", fields[3], previous_id=first["id"],
               withdrawn=True, confirmed=True, **kwargs)
        with self.assertRaisesRegex(AuditError, "stale_context_revision"):
            preview_reentry(cfg, *fields, **kwargs)
        approved = approve_reentry(cfg, *fields, other["approval_digest"], root_index=1,
                                   confirmed=True, **kwargs)
        self.assertEqual(current(cfg, root_index=1)["entries"], approved["entries"])
        self.assertEqual(current(cfg)["entries"], [])

    def test_context_reentry_cli(self) -> None:
        fields = ("project", "hypothesis", "Synthetic hypothesis", "Synthetic provenance")

        def invoke(command: str, *args: str):
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main([command, str(self.path), *fields,
                               "--expected-scope", self.cfg.scope_digest, *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        code, proposal = invoke("context-reentry-preview")
        self.assertEqual(code, 0)
        self.assertFalse(proposal["context_persisted"])
        code, error = invoke("context-reentry-approve", "--approval-digest", proposal["approval_digest"])
        self.assertEqual(code, 1)
        self.assertEqual(error["category"], "explicit_context_confirmation_required")
        code, result = invoke("context-reentry-approve", "--approval-digest",
                              proposal["approval_digest"], "--confirm")
        self.assertEqual(code, 0)
        self.assertEqual(result["entries"][0]["statement"], fields[2])
        self.assertTrue(result["context_persisted"])

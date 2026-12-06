"""Immutable blocked draft revisions and current-evidence revalidation."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import plans
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.inventory import scan
from docrefactor.organization import revise
from docrefactor.recovery import backup, rehearse
from docrefactor.retention import preview as retention_preview
from docrefactor.storage import database
from docrefactor.taxonomy import approve_revision, preview_revision


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.approve()
        self.targets = ["records=empty"]

    def approve(self) -> None:
        proposal = preview_revision(self.cfg, [".txt=records"], [])
        approve_revision(self.cfg, [".txt=records"], [], proposal["approval_digest"], confirmed=True)

    def draft(self, **kwargs):
        return plans.preview(self.cfg, self.targets, expected_scope=self.cfg.scope_digest, **kwargs)

    def save(self, proposal, **kwargs):
        return plans.save(self.cfg, self.targets, proposal["revision_digest"],
                          expected_scope=self.cfg.scope_digest, confirmed=True, **kwargs)

    def test_exact_save_replay_and_append_only(self) -> None:
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")
        first = self.draft()
        self.assertFalse(first["plan_persisted"])
        self.assertFalse(first["validation"]["dry_run_complete"])
        self.assertEqual(first["validation"]["actionable_count"], 0)
        with self.assertRaisesRegex(AuditError, "explicit_plan_draft_confirmation_required"):
            plans.save(self.cfg, self.targets, first["revision_digest"], expected_scope=self.cfg.scope_digest)
        saved = self.save(first)
        self.assertFalse(saved["execution_authorized"])
        self.assertFalse(saved["plan_approved"])
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        with self.assertRaisesRegex(AuditError, "stale_plan_predecessor"):
            self.save(first)
        self.targets = ["records=administration"]
        second = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        self.assertEqual(second["previous_id"], saved["id"])
        self.assertNotEqual(second["revision_digest"], saved["revision_digest"])
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            rows = db.execute("SELECT id,previous_id,revision_digest FROM plan_revisions ORDER BY id").fetchall()
            self.assertEqual([tuple(row) for row in rows], [
                (saved["id"], None, saved["revision_digest"]),
                (second["id"], saved["id"], second["revision_digest"])])
        for path, value in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / path).read_bytes(), value.encode("utf-8"))

    def test_context_and_taxonomy_invalidation(self) -> None:
        first = self.draft()
        revise(self.cfg, "goals", "preference", "fictional change", "synthetic",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(first)
        saved = self.save(self.draft())
        revise(self.cfg, "constraints", "policy_note", "fictional note", "synthetic",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        current = plans.current(self.cfg)
        self.assertEqual(current["status"], "stale")
        self.assertIsNone(current["revision"])
        self.assertEqual(current["id"], saved["id"])
        second = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        proposal = preview_revision(self.cfg, [".txt=records"], ["no_whitespace"])
        approve_revision(self.cfg, [".txt=records"], ["no_whitespace"], proposal["approval_digest"], confirmed=True)
        self.assertEqual(plans.current(self.cfg)["status"], "stale")
        self.assertIsNone(plans.current(self.cfg)["revision"])
        self.assertNotEqual(second["revision_digest"], saved["revision_digest"])

    def test_scan_scope_and_target_changes(self) -> None:
        first = self.draft()
        self.targets = ["records=administration"]
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(first)
        self.save(self.draft())
        scan(self.cfg)
        self.assertEqual(plans.current(self.cfg)["status"], "stale")
        self.assertIsNone(plans.current(self.cfg)["revision"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")
        self.assertIsNone(plans.current(self.cfg)["id"])

    def test_exclusions_bind_exact_revision_and_validation(self) -> None:
        initial = self.draft()
        item = initial["placement"]["candidates"][0]["item_id"]
        excluded = self.draft(excluded_item_ids=[item])
        self.assertNotEqual(initial["revision_digest"], excluded["revision_digest"])
        self.assertEqual(excluded["validation"]["selected_count"], 3)
        self.assertEqual(excluded["validation"]["excluded_count"], 1)
        self.assertEqual(excluded["validation"]["blocker_counts"]["effective_rights_unknown"], 3)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(excluded)
        saved = self.save(excluded, excluded_item_ids=[item])
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        for invalid in ([item, item], ["unknown"]):
            with self.assertRaisesRegex(AuditError, "invalid_plan_exclusions"):
                self.draft(previous_id=saved["id"], excluded_item_ids=invalid)

    def test_corrupted_saved_placement_never_returned(self) -> None:
        saved = self.save(self.draft())
        with database(self.cfg.state, create=True) as db, db:
            row = db.execute("SELECT payload_json FROM plan_revisions WHERE id=?", (saved["id"],)).fetchone()
            payload = json.loads(row["payload_json"])
            payload["placement"]["candidates"][0]["target_path"] = "invented/private.txt"
            db.execute("UPDATE plan_revisions SET payload_json=? WHERE id=?", (json.dumps(payload), saved["id"]))
        with self.assertRaisesRegex(AuditError, "invalid_plan_state"):
            plans.current(self.cfg)

    def test_paired_tree_preserves_conflicts_and_excluded_files(self) -> None:
        draft = self.draft()
        excluded = next(item["item_id"] for item in draft["placement"]["candidates"]
                        if item["source_path"] == "administration/registro.txt")
        saved = self.save(self.draft(excluded_item_ids=[excluded]), excluded_item_ids=[excluded])
        digest = saved["revision_digest"]
        page = plans.tree(self.cfg, digest, parent="empty", limit=1)
        self.assertEqual(page["before_count"], 0)
        self.assertEqual(page["after_count"], 3)
        self.assertEqual(page["next_offset"], 1)
        all_items = plans.tree(self.cfg, digest, parent="empty")["after"]
        report = [item for item in all_items if item["relative_path"] == "empty/report.txt"]
        self.assertEqual(len(report), 2)
        self.assertNotEqual(report[0]["item_id"], report[1]["item_id"])
        self.assertTrue(all(item["collision"] for item in report))
        kept = plans.tree(self.cfg, digest, parent="administration")
        self.assertEqual(kept["before"], kept["after"])
        search = plans.tree(self.cfg, digest, term="notes.md")
        self.assertEqual(search["before"], search["after"])
        self.assertFalse(page["execution_authorized"])
        with self.assertRaisesRegex(AuditError, "plan_directory_unavailable"):
            plans.tree(self.cfg, digest, parent="missing")
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision"):
            plans.tree(self.cfg, digest)

    def test_live_preflight_detects_source_change_and_target_conflict(self) -> None:
        saved = self.save(self.draft())
        digest = saved["revision_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_plan_inspection_required"):
            plans.preflight(self.cfg, digest)
        result = plans.preflight(self.cfg, digest, confirmed=True)
        self.assertEqual(result["selected_count"], 4)
        self.assertTrue(all(item["source_state"] == "matches_observation" and
                            item["target_state"] == "not_observed" for item in result["operations"]))
        self.assertFalse(result["dry_run_complete"])
        self.assertFalse(result["source_content_read"])
        self.assertEqual(result["actionable_count"], 0)
        root = self.workspace / "copy"
        (root / "administration/registro.txt").write_bytes(b"changed")
        (root / "empty/report.txt").write_bytes(b"conflict")
        changed = plans.preflight(self.cfg, digest, confirmed=True)
        self.assertNotEqual(result["inspection_digest"], changed["inspection_digest"])
        self.assertEqual(next(item for item in changed["operations"] if
                              item["source_path"] == "administration/registro.txt")["source_state"], "revision_changed")
        self.assertTrue(all(item["target_state"] == "occupied" for item in changed["operations"]
                            if item["target_path"] == "empty/report.txt"))
        self.assertEqual((root / "empty/report.txt").read_bytes(), b"conflict")
        self.assertFalse(changed["execution_authorized"])

    def test_preflight_denial_never_probes_paths(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="move"\nkind="subtree"\npattern="empty"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        saved = self.save(self.draft())
        with patch("docrefactor.plans.verified_path", side_effect=AssertionError("unexpected path probe")):
            result = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertTrue(all(item["source_state"] == "unverified" for item in result["operations"]))
        self.assertEqual(result["actionable_count"], 0)

    def test_bounds_and_retention_and_backup(self) -> None:
        first = self.save(self.draft())
        with patch("docrefactor.plans.MAX_REVISIONS", 1):
            proposal = self.draft(previous_id=first["id"])
            with self.assertRaisesRegex(AuditError, "plan_revision_limit"):
                self.save(proposal, previous_id=first["id"])
        result = retention_preview(self.cfg, self.scan_id)
        self.assertEqual(result["related_record_counts"]["plan_revisions"], 1)
        self.assertIn("plan_revision_dependency", result["blockers"])
        directory = self.workspace / "backup-plans"
        saved = backup(self.cfg, directory, confirmed=True)
        active = (self.cfg.state / "inventory.sqlite3").read_bytes()
        restored = rehearse(self.cfg, directory, self.workspace / "recovery-plans",
                            saved["manifest_sha256"], confirmed=True)
        self.assertEqual(restored["preserved_table_counts"]["plan_revisions"], 1)
        self.assertFalse(restored["activated"])
        self.assertEqual((self.cfg.state / "inventory.sqlite3").read_bytes(), active)

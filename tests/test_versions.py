"""Metadata-only candidates and explicit human current-version choice."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.query import page
from docrefactor.versions import candidates, compare_content, designate, name_key


class VersionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.folder = self.workspace / "copy/engineering/project-a"
        self.old = self.folder / "design_v1.txt"
        self.new = self.folder / "design_v2_final.txt"
        self.old.write_text("approved old version")
        self.new.write_text("new draft")
        (self.folder / "design.txt").write_text("unmarked version")
        (self.folder / "design_v2.md").write_text("different format")
        (self.folder / "design 2026.txt").write_text("not a version marker")
        os.utime(self.old, ns=(1_700_000_000_000_000_000,) * 2)
        os.utime(self.new, ns=(1_800_000_000_000_000_000,) * 2)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.first = self.find("design_v1.txt")
        self.second = self.find("design_v2_final.txt")

    def find(self, suffix: str) -> str:
        return next(x["item_id"] for x in page(self.cfg, 0, term=suffix)["items"]
                    if x["relative_path"].endswith(suffix))

    def test_explicit_markers_and_candidates_no_automatic_current(self) -> None:
        result = candidates(self.cfg, self.first)
        self.assertEqual(len(result["members"]), 3)
        self.assertTrue(result["candidate_found"])
        self.assertFalse(result["lineage_verified"])
        self.assertFalse(result["automatic_current"])
        self.assertIsNone(result["designation"])
        self.assertEqual(result["family_digest"], candidates(self.cfg, self.second)["family_digest"])
        self.assertEqual(name_key("design 2026.txt"), ("design 2026", ".txt", False))
        self.assertEqual(name_key("design_v2_final.txt"), ("design", ".txt", True))

    def test_older_version_selected_explicitly_and_revised(self) -> None:
        result = candidates(self.cfg, self.first)
        digest = result["approval_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_version"):
            designate(self.cfg, self.first, self.first, digest)
        approved = designate(self.cfg, self.first, self.first, digest, confirmed=True)
        self.assertEqual(approved["designation"]["selected_item_id"], self.first)
        self.assertFalse(approved["content_verified"])
        self.assertFalse(approved["archive_authorized"])
        self.assertEqual(candidates(load_config(self.path), self.second)["designation"],
                         approved["designation"])
        with self.assertRaisesRegex(AuditError, "stale_version_preview"):
            designate(self.cfg, self.first, self.second, digest, confirmed=True)
        updated = designate(self.cfg, self.first, self.second, approved["approval_digest"], confirmed=True)
        self.assertEqual(updated["designation"]["selected_item_id"], self.second)
        self.assertGreater(updated["designation"]["id"], approved["designation"]["id"])
        self.assertEqual(self.old.read_text(), "approved old version")

    def test_blocked_version_retirement_revision_and_staleness(self) -> None:
        from docrefactor import plans

        family = candidates(self.cfg, self.first)
        approved = designate(self.cfg, self.first, self.first, family["approval_digest"], confirmed=True)
        binding = {"keep_item_id": self.first, "designation_id": approved["designation"]["id"],
                   "family_digest": approved["family_digest"]}
        inputs = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan_id,
                  "manual_moves": [self.second + "=empty/design_v2_final.txt"]}
        with patch("docrefactor.versions.verified_open") as reader:
            ordinary = plans.preview(self.cfg, [], **inputs)
            proposal = plans.preview(self.cfg, [], **inputs, version_retirement=binding)
            self.assertNotEqual(proposal["revision_digest"], ordinary["revision_digest"])
            self.assertNotIn("version_retirement", ordinary)
            self.assertEqual(proposal["version_retirement"]["keep_path"], "engineering/project-a/design_v1.txt")
            for flag in ("archive_authorized", "lineage_verified", "content_verified"):
                self.assertIs(proposal["version_retirement"][flag], False)
            self.assertFalse(proposal["execution_authorized"])
            with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
                plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **inputs)
            with self.assertRaisesRegex(AuditError, "explicit_plan_draft_confirmation_required"):
                plans.save(self.cfg, [], proposal["revision_digest"], **inputs, version_retirement=binding)
            saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True,
                               **inputs, version_retirement=binding)
            self.assertEqual(plans.current(self.cfg)["revision"], saved)
            reader.assert_not_called()
        self.assertEqual(self.old.read_text(), "approved old version")
        self.assertEqual(self.new.read_text(), "new draft")
        self.assertFalse((self.workspace / "copy/empty/design_v2_final.txt").exists())
        designate(self.cfg, self.first, self.second, approved["approval_digest"], confirmed=True)
        current = plans.current(self.cfg)
        self.assertEqual(current["status"], "stale")
        self.assertIsNone(current["revision"])
        with self.assertRaisesRegex(AuditError, "stale_plan_revision"):
            plans.tree(self.cfg, saved["revision_digest"])

    def test_version_archival_impact_distinguishes_retained_and_selected(self) -> None:
        from docrefactor import plans
        from docrefactor.evidence import record

        contents = {
            "workflow_v1.md": "[Second](workflow_v2.md)\n",
            "workflow_v2.md": "[Current](workflow_v1.md)\n[Third](workflow_v3.md)\n",
            "workflow_v3.md": "[Second](workflow_v2.md)\n",
        }
        for name, data in contents.items():
            (self.folder / name).write_text(data, encoding="utf-8")
        scan_id = scan(self.cfg)["scan_id"]
        keep, second, third = (self.find(name) for name in contents)
        for item in (keep, second, third):
            record(self.cfg, item, confirmed=True)
        family = candidates(self.cfg, keep)
        approved = designate(self.cfg, keep, keep, family["approval_digest"], confirmed=True)
        binding = {"keep_item_id": keep, "designation_id": approved["designation"]["id"],
                   "family_digest": approved["family_digest"]}
        inputs = {"expected_scope": self.cfg.scope_digest, "scan_id": scan_id,
                  "manual_moves": [second + "=empty/workflow_v2.md",
                                   third + "=empty/workflow_v3.md"],
                  "version_retirement": binding}
        proposal = plans.preview(self.cfg, [], **inputs)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **inputs)
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        impact = report["retirement_impact"]
        self.assertEqual(impact["kind"], "version")
        self.assertEqual(impact["observed_candidates"], 2)
        self.assertEqual(impact["counts"], {
            "incoming_from_retained": 1, "incoming_from_selected": 2,
            "incoming_from_other": 0, "incoming_from_unmoved_changed": 1,
            "outgoing_to_retained": 1, "outgoing_to_retained_changed": 1,
        })
        self.assertFalse(impact["reference_redirect_authorized"])
        self.assertFalse(report["complete_dependencies_verified"])
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["actionable_count"], 0)
        self.assertEqual({name: (self.folder / name).read_text(encoding="utf-8")
                          for name in contents}, contents)

    def test_retirement_rejects_nonmembers_keep_and_same_parent(self) -> None:
        from docrefactor import plans

        family = candidates(self.cfg, self.first)
        approved = designate(self.cfg, self.first, self.first, family["approval_digest"], confirmed=True)
        binding = {"keep_item_id": self.first, "designation_id": approved["designation"]["id"],
                   "family_digest": approved["family_digest"]}
        inputs = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan_id}
        for move in (self.first + "=empty/design_v1.txt",
                     self.find("design 2026.txt") + "=empty/design 2026.txt",
                     self.second + "=engineering/project-a/design_v3.txt"):
            with self.subTest(move=move), self.assertRaisesRegex(AuditError, "invalid_version_retirement_selection"):
                plans.preview(self.cfg, [], **inputs, manual_moves=[move], version_retirement=binding)
        with self.assertRaisesRegex(AuditError, "invalid_version_retirement_binding"):
            plans.preview(self.cfg, [], **inputs, manual_moves=[self.second + "=empty/design_v2_final.txt"],
                          excluded_item_ids=[self.second], version_retirement=binding)
        with self.assertRaisesRegex(AuditError, "stale_version_retirement_designation"):
            plans.preview(self.cfg, [], **inputs, manual_moves=[self.second + "=empty/design_v2_final.txt"],
                          version_retirement={**binding, "family_digest": "0" * 64})
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")

    def test_outside_selection_and_changed_metadata_block(self) -> None:
        result = candidates(self.cfg, self.first)
        with self.assertRaisesRegex(AuditError, "selection_outside"):
            designate(self.cfg, self.first, self.find("design_v2.md"), result["approval_digest"], confirmed=True)
        self.new.write_text("changed size since inventory")
        with self.assertRaisesRegex(AuditError, "version_member_revision_changed"):
            designate(self.cfg, self.first, self.first, result["approval_digest"], confirmed=True)
        self.assertIsNone(candidates(self.cfg, self.first)["designation"])

    def test_scope_and_rescan_invalidate_designation(self) -> None:
        result = candidates(self.cfg, self.first)
        designate(self.cfg, self.first, self.first, result["approval_digest"], confirmed=True)
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            candidates(self.cfg, self.first, scan_id=self.scan_id)
        self.assertIsNone(candidates(self.cfg, self.first)["designation"])

    def test_denied_sibling_and_limits_block_designation(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="engineering/project-a/design_v2_final.txt"\n')
        cfg = load_config(self.path)
        scan(cfg)
        result = candidates(cfg, self.first)
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["designation_available"])
        self.assertNotIn(self.second, [member["item_id"] for member in result["members"]])
        with self.assertRaisesRegex(AuditError, "read_restricted"):
            candidates(cfg, self.second)
        with self.assertRaisesRegex(AuditError, "version_candidates_incomplete"):
            designate(cfg, self.first, self.first, result["approval_digest"], confirmed=True)
        with patch("docrefactor.versions.MAX_SIBLINGS", 1):
            self.assertFalse(candidates(cfg, self.first)["designation_available"])

    def test_no_version_inference_from_unmarked_names(self) -> None:
        result = candidates(self.cfg, self.find("design 2026.txt"))
        self.assertFalse(result["candidate_found"])
        self.assertFalse(result["designation_available"])

    def test_v5_migration(self) -> None:
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            db.execute("DROP TABLE plan_revisions")
            db.execute("DROP TABLE taxonomy_revisions")
            db.execute("DROP TABLE extraction_batch_items")
            db.execute("DROP TABLE extraction_batches")
            db.execute("DROP TABLE scan_events")
            db.execute("DROP TABLE inventory_delta_items")
            db.execute("DROP TABLE inventory_deltas")
            db.execute("DROP TABLE organization_revisions")
            db.execute("DROP TABLE scan_efficiency")
            db.execute("DROP TABLE review_revisions")
            db.execute("DROP TABLE version_designations")
            db.execute("PRAGMA user_version=5")
        cfg = load_config(self.path)
        scan(cfg)
        result = candidates(cfg, self.first)
        self.assertTrue(result["designation_available"])

    def test_exact_byte_equality_and_lexical_similarity(self) -> None:
        text = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen"
        self.old.write_text(text, encoding="utf-8")
        self.new.write_text(text, encoding="utf-8")
        scan(self.cfg)
        family = candidates(self.cfg, self.first)
        result = compare_content(self.cfg, self.first, self.second, family["family_digest"], confirmed=True)
        self.assertTrue(result["byte_equality"])
        self.assertEqual(result["members"][0]["sha256"], result["members"][1]["sha256"])
        lexical = result["lexical_similarity"]
        self.assertEqual(lexical["intersection"], lexical["union"])
        self.assertGreater(lexical["union"], 0)
        self.assertFalse(result["lineage_verified"])
        self.assertFalse(result["eligible_for_removal"])
        self.assertNotIn(text, str(result))
        self.new.write_text(text.replace("seven", "changed"), encoding="utf-8")
        scan(self.cfg)
        family = candidates(self.cfg, self.first)
        result = compare_content(self.cfg, self.first, self.second, family["family_digest"], confirmed=True)
        self.assertFalse(result["byte_equality"])
        lexical = result["lexical_similarity"]
        self.assertLess(lexical["intersection"], lexical["union"])
        self.assertFalse(result["semantic_similarity_verified"])
        self.assertIsNone(candidates(self.cfg, self.first)["designation"])

    def test_short_text_abstains(self) -> None:
        family = candidates(self.cfg, self.first)
        result = compare_content(self.cfg, self.first, self.second, family["family_digest"], confirmed=True)
        self.assertFalse(result["byte_equality"])
        self.assertEqual(result["lexical_similarity"]["status"], "insufficient_text_tokens")
        self.assertIsNone(result["lexical_similarity"]["intersection"])

    def test_confirmation_family_and_limits_before_open(self) -> None:
        family = candidates(self.cfg, self.first)
        digest = family["family_digest"]
        with patch("docrefactor.versions.verified_open") as reader:
            for other, value, confirmed, error in (
                (self.second, digest, False, "explicit_version_comparison"),
                (self.first, digest, True, "distinct_version_members"),
                (self.second, "0" * 64, True, "stale_version_preview"),
                (self.find("design_v2.md"), digest, True, "selection_outside"),
            ):
                with self.subTest(error=error), self.assertRaisesRegex(AuditError, error):
                    compare_content(self.cfg, self.first, other, value, confirmed=confirmed)
            with patch("docrefactor.versions.MAX_COMPARISON_BYTES", 1):
                with self.assertRaisesRegex(AuditError, "version_comparison_size_limit"):
                    compare_content(self.cfg, self.first, self.second, digest, confirmed=True)
            reader.assert_not_called()

    def test_restricted_and_stale_scan_rejected_before_open(self) -> None:
        family = candidates(self.cfg, self.first)
        old = family["scan_id"]
        scan(self.cfg)
        with patch("docrefactor.versions.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
                compare_content(self.cfg, self.first, self.second, family["family_digest"],
                                scan_id=old, confirmed=True)
            self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="engineering/project-a/design_v2_final.txt"\n')
            cfg = load_config(self.path)
            scan(cfg)
            family = candidates(cfg, self.first)
            with self.assertRaisesRegex(AuditError, "selection_outside|version_candidates_incomplete"):
                compare_content(cfg, self.first, self.second, family["family_digest"], confirmed=True)
            reader.assert_not_called()

    def test_changed_file_refuses_comparison(self) -> None:
        family = candidates(self.cfg, self.first)
        self.new.write_text("changed size since inventory")
        with self.assertRaisesRegex(AuditError, "file_revision_changed"):
            compare_content(self.cfg, self.first, self.second, family["family_digest"], confirmed=True)

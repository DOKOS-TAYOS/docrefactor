"""Persistent local evidence, reference graph and revision-bound review."""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import dependencies, get_evidence, record, review, review_history
from docrefactor.inventory import scan
from docrefactor.policy import approve, preview
from docrefactor.query import page


class EvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.file = self.workspace / "copy/engineering/project-a/notes.md"
        self.file.write_text("[x](report.txt)\n[y](report.txt)\n[z](missing.txt)\n"
                             "password=fictional-secret\n", encoding="utf-8")
        self.scan_id = scan(self.cfg)["scan_id"]
        self.item = self.find("notes.md")
        self.target = self.find("project-a/report.txt")

    def find(self, suffix: str) -> str:
        return next(x["item_id"] for x in page(self.cfg, 0, term=suffix)["items"]
                    if x["relative_path"].endswith(suffix))

    def test_persistence_graph_and_no_raw_secret(self) -> None:
        self.assertEqual(get_evidence(self.cfg, self.item)["status"], "not_observed")
        result = record(self.cfg, self.item, confirmed=True)
        self.assertEqual(get_evidence(load_config(self.path), self.item), result)
        self.assertFalse(result["observation"]["content_persisted"])
        self.assertNotIn("fictional-secret", json.dumps(result))
        self.assertNotIn("missing.txt", json.dumps(result))
        incoming = dependencies(self.cfg, self.target, limit=1)
        self.assertEqual(len(incoming["items"]), 1)
        self.assertIsNotNone(incoming["next_after"])
        rest = dependencies(self.cfg, self.target, after=incoming["next_after"], limit=1)
        self.assertEqual(len(rest["items"]), 1)
        self.assertIsNone(rest["next_after"])
        self.assertFalse(rest["absence_proven"])
        with self.assertRaisesRegex(AuditError, "invalid_dependency_page"):
            dependencies(self.cfg, self.target, after=2**64)
        out = dependencies(self.cfg, self.item, direction="outgoing")
        self.assertEqual([x["status"] for x in out["items"]],
                         ["observed_target", "observed_target", "not_observed"])
        self.assertNotIn("source_path", out["items"][0])
        with self.assertRaisesRegex(AuditError, "invalid_dependency_page"):
            dependencies(self.cfg, self.item, include_paths=1)
        named = dependencies(self.cfg, self.item, direction="outgoing", include_paths=True)
        for edge in named["items"][:2]:
            self.assertEqual(edge["source_path"], "engineering/project-a/notes.md")
            self.assertEqual(edge["target_path"], "engineering/project-a/report.txt")
        self.assertIsNone(named["items"][2]["target_path"])
        self.assertNotIn("missing.txt", json.dumps(named))
        self.assertFalse(named["absence_proven"])
        self.assertFalse(named["eligible_for_removal"])

    def test_review_explicit_conservative_and_immutable(self) -> None:
        result = record(self.cfg, self.item, confirmed=True)
        digest = result["evidence_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_sensitivity_review"):
            review(self.cfg, self.item, digest, "S3")
        with self.assertRaisesRegex(AuditError, "unsupported_sensitivity_label"):
            review(self.cfg, self.item, digest, "S0", confirmed=True)
        reviewed = review(self.cfg, self.item, digest, "S3", confirmed=True)
        self.assertEqual(reviewed["review"]["label"], "S3")
        self.assertEqual(reviewed["observation"]["sensitivity"], "unclassified")
        self.assertFalse(reviewed["egress_authorized"])
        with self.assertRaisesRegex(AuditError, "already_reviewed"):
            review(self.cfg, self.item, digest, "S2", confirmed=True)
        self.assertEqual(get_evidence(self.cfg, self.item), reviewed)

    def test_new_observation_invalidates_old_review_and_graph(self) -> None:
        first = record(self.cfg, self.item, confirmed=True)
        review(self.cfg, self.item, first["evidence_digest"], "S4", confirmed=True)
        second = record(self.cfg, self.item, confirmed=True)
        self.assertNotEqual(first["evidence_digest"], second["evidence_digest"])
        self.assertIsNone(second["review"])
        with self.assertRaisesRegex(AuditError, "stale_evidence_digest"):
            review(self.cfg, self.item, first["evidence_digest"], "S3", confirmed=True)
        self.assertEqual(len(dependencies(self.cfg, self.target)["items"]), 2)

    def test_adapter_upgrade_keeps_historical_evidence_and_requires_new_observation(self) -> None:
        from docrefactor.extraction import extract_in_snapshot
        def historical(*args, **kwargs):
            result = extract_in_snapshot(*args, **kwargs)
            return {**result, "adapter": "markdown_utf8_v1"}

        with patch("docrefactor.evidence.extract_in_snapshot", side_effect=historical):
            first = record(self.cfg, self.item, confirmed=True)
        self.assertEqual(get_evidence(self.cfg, self.item), first)
        with self.assertRaisesRegex(AuditError, "evidence_revision_changed"):
            review(self.cfg, self.item, first["evidence_digest"], "S3", confirmed=True)
        second = record(self.cfg, self.item, confirmed=True)
        self.assertEqual(second["observation"]["adapter"], "markdown_utf8_v2")
        self.assertNotEqual(first["evidence_digest"], second["evidence_digest"])
        self.assertIsNone(second["review"])
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db:
            prior = db.execute("SELECT payload_json FROM document_evidence WHERE id=?",
                               (first["evidence_id"],)).fetchone()
        self.assertEqual(json.loads(prior[0]), first["observation"])

    def test_changed_bytes_with_same_metadata_block_review(self) -> None:
        first = record(self.cfg, self.item, confirmed=True)
        info = self.file.stat()
        self.file.write_bytes(self.file.read_bytes().replace(b"fictional-secret", b"fictional-tokens"))
        os.utime(self.file, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaisesRegex(AuditError, "evidence_revision_changed|file_revision_changed"):
            review(self.cfg, self.item, first["evidence_digest"], "S3", confirmed=True)
        self.assertIsNone(get_evidence(self.cfg, self.item)["review"])

    def test_rescan_and_policy_revision_hide_old_evidence(self) -> None:
        first = record(self.cfg, self.item, confirmed=True)
        new = scan(self.cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            get_evidence(self.cfg, self.item, scan_id=self.scan_id)
        self.assertEqual(get_evidence(self.cfg, self.item)["status"], "not_observed")
        record(self.cfg, self.item, confirmed=True, scan_id=new)
        raw = {"operation": "read", "kind": "extension", "pattern": ".md"}
        plan = preview(self.cfg, raw)
        approve(self.cfg, raw, plan["approval_digest"], confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            get_evidence(self.cfg, self.item)
        cfg = load_config(self.path)
        scan(cfg)
        with self.assertRaisesRegex(AuditError, "read_restricted"):
            get_evidence(cfg, self.item)
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            with self.assertRaisesRegex(AuditError, "read_restricted"):
                record(cfg, self.item, confirmed=True)
        reader.assert_not_called()

    def test_no_confirmation_or_failed_read_no_evidence(self) -> None:
        with self.assertRaisesRegex(AuditError, "explicit_evidence"):
            record(self.cfg, self.item)
        with patch("docrefactor.evidence.extract_in_snapshot", side_effect=AuditError("extraction_timeout")):
            with self.assertRaisesRegex(AuditError, "extraction_timeout"):
                record(self.cfg, self.item, confirmed=True)
        self.assertEqual(get_evidence(self.cfg, self.item)["status"], "not_observed")

    def test_v4_migration_preserves_managed_policy(self) -> None:
        raw = {"operation": "read", "kind": "extension", "pattern": ".pdf"}
        plan = preview(self.cfg, raw)
        approve(self.cfg, raw, plan["approval_digest"], confirmed=True)
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            for table in ("plan_revisions", "taxonomy_revisions", "extraction_batch_items", "extraction_batches", "scan_events", "inventory_delta_items", "inventory_deltas", "organization_revisions", "scan_efficiency", "review_revisions", "version_designations", "sensitivity_reviews", "reference_edges", "document_evidence", "evidence_sources"):
                db.execute("DROP TABLE " + table)
            db.execute("PRAGMA user_version=4")
        cfg = load_config(self.path)
        self.assertEqual(cfg.managed_revision, 1)
        scan(cfg)
        self.assertEqual(load_config(self.path).managed_revision, 1)
        self.assertTrue(record(cfg, self.item, confirmed=True)["observation"]["derived_evidence_persisted"])

    def test_orthogonal_tags_and_exact_prior_review_correction(self) -> None:
        observation = record(self.cfg, self.item, confirmed=True)
        digest = observation["evidence_digest"]
        first = review(self.cfg, self.item, digest, "S3", confirmed=True,
                       tags={"credentials": "present", "personal_data": "suspected"})
        self.assertEqual(first["review"]["tags"], {"credentials": "present", "personal_data": "suspected"})
        self.assertEqual(first["review"]["unlisted_tag_state"], "unknown")
        self.assertIsNone(first["review"]["previous_id"])
        old = first["review"]["review_id"]
        with self.assertRaisesRegex(AuditError, "stale_previous_review"):
            review(self.cfg, self.item, digest, "S4", confirmed=True, previous_review_id=old + 1)
        second = review(self.cfg, self.item, digest, "S4", confirmed=True, previous_review_id=old)
        self.assertEqual(second["review"]["tags"], first["review"]["tags"])
        self.assertEqual(second["review"]["previous_id"], old)
        new = second["review"]["review_id"]
        with self.assertRaisesRegex(AuditError, "stale_previous_review"):
            review(self.cfg, self.item, digest, "S2", confirmed=True, previous_review_id=old)
        third = review(self.cfg, self.item, digest, "S2", confirmed=True, previous_review_id=new, tags={})
        self.assertEqual(third["review"]["tags"], {})
        self.assertEqual(third["review"]["unlisted_tag_state"], "unknown")
        self.assertFalse(third["egress_authorized"])
        first_page = review_history(self.cfg, self.item, limit=1)
        self.assertEqual(first_page["items"], [first["review"]])
        self.assertEqual(first_page["next_after"], old)
        with self.assertRaisesRegex(AuditError, "invalid_review_history_page"):
            review_history(self.cfg, self.item, after=old)
        rest = review_history(self.cfg, self.item, after=old, evidence_digest=digest)
        self.assertEqual(rest["items"], [second["review"], third["review"]])
        record(self.cfg, self.item, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_evidence_digest"):
            review_history(self.cfg, self.item, evidence_digest=digest)

    def test_invalid_or_clearance_tags_rejected_before_source_read(self) -> None:
        observation = record(self.cfg, self.item, confirmed=True)
        digest = observation["evidence_digest"]
        for tags in ({"credentials": "absent"}, {"egress": "present"},
                     {"credentials": True}, {"fictional-secret": "present"}):
            with self.subTest(tags=tags), patch("docrefactor.evidence.extract_in_snapshot") as reader:
                with self.assertRaisesRegex(AuditError, "invalid_review_tags"):
                    review(self.cfg, self.item, digest, "S3", confirmed=True, tags=tags)
                reader.assert_not_called()
        self.assertIsNone(get_evidence(self.cfg, self.item)["review"])

    def test_v6_legacy_review_migrates_with_unknown_tags(self) -> None:
        observation = record(self.cfg, self.item, confirmed=True)
        evidence_id = observation["evidence_id"]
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
            db.execute("INSERT INTO sensitivity_reviews VALUES (?,?,?,?)",
                       (evidence_id, "S3", "local_operator", "2026-01-01T00:00:00+00:00"))
            db.execute("PRAGMA user_version=6")
        cfg = load_config(self.path)
        # A writer migrates without a new scan, preserving the legacy evidence.
        with self.assertRaisesRegex(AuditError, "evidence_already_reviewed"):
            review(cfg, self.item, observation["evidence_digest"], "S4", confirmed=True)
        migrated = get_evidence(cfg, self.item)["review"]
        self.assertEqual(migrated["label"], "S3")
        self.assertEqual(migrated["tags"], {})
        self.assertEqual(migrated["unlisted_tag_state"], "unknown")
        self.assertEqual(migrated["reviewed_at"], "2026-01-01T00:00:00+00:00")
        self.assertEqual(review_history(cfg, self.item)["items"], [migrated])

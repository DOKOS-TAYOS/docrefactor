"""Conservative read-only state retention assessment."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import scan
from docrefactor.jobs import start_job
from docrefactor.query import page
from docrefactor.reconcile import materialize
from docrefactor.retention import preview


class RetentionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)

    def test_latest_and_active_inventories_are_blocked(self) -> None:
        current = scan(self.cfg)["scan_id"]
        report = preview(self.cfg, current)
        self.assertIn("latest_finalized_inventory", report["blockers"])
        self.assertFalse(report["deletion_authorized"])
        self.assertEqual(report["eligible_record_ids"], [])
        self.assertIsNone(report["approval_digest"])
        job = start_job(self.cfg)
        report = preview(self.cfg, job["scan_id"])
        self.assertIn("active_job", report["blockers"])
        self.assertIn("not_completed_managed_inventory", report["blockers"])
        self.assertGreater(report["related_record_counts"]["scan_queue"], 0)

    def test_historical_evidence_and_shared_deltas_are_counted_without_paths(self) -> None:
        note = self.workspace / "copy/engineering/project-a/notes.md"
        note.write_text("[synthetic](report.txt)\npassword=fictional\n", encoding="utf-8")
        base = scan(self.cfg)["scan_id"]
        item = page(self.cfg, 0, term="notes.md")["items"][0]["item_id"]
        observed = record(self.cfg, item, confirmed=True)
        review(self.cfg, item, observed["evidence_digest"], "S3", confirmed=True)
        (self.workspace / "copy/new.txt").write_text("fictional added item")
        target = scan(self.cfg)["scan_id"]
        materialize(self.cfg, base, target, confirmed=True)
        state = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(state.read_bytes()).hexdigest()
        with patch("docrefactor.duplicates.verified_open") as reader:
            report = preview(self.cfg, base)
        reader.assert_not_called()
        self.assertEqual(before, hashlib.sha256(state.read_bytes()).hexdigest())
        self.assertFalse(report["latest_finalized"])
        self.assertIn("document_evidence_dependency", report["blockers"])
        self.assertIn("shared_delta_dependency", report["blockers"])
        counts = report["related_record_counts"]
        self.assertEqual(counts["document_evidence"], 1)
        self.assertEqual(counts["review_revisions"], 1)
        self.assertEqual(counts["reference_edges"], 1)
        self.assertEqual(counts["inventory_deltas"], 1)
        self.assertGreater(counts["inventory_delta_items"], 0)
        self.assertNotIn("engineering", json.dumps(report))
        self.assertNotIn("fictional", json.dumps(report))
        self.assertEqual(preview(self.cfg, base), report)
        self.assertFalse(report["secure_erasure_verified"])

    def test_old_scope_and_invalid_identifier_are_not_exposed(self) -> None:
        base = scan(self.cfg)["scan_id"]
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n')
        cfg = load_config(self.path)
        with self.assertRaisesRegex(AuditError, "no_scan_for_current_scope"):
            preview(cfg, base)
        with self.assertRaisesRegex(AuditError, "invalid_retention_scan_id"):
            preview(cfg, "' OR 1=1 --")

    def test_no_dependency_does_not_authorize_deletion(self) -> None:
        base = scan(self.cfg)["scan_id"]
        scan(self.cfg)
        report = preview(self.cfg, base)
        self.assertFalse(report["latest_finalized"])
        self.assertEqual(report["related_record_counts"]["document_evidence"], 0)
        self.assertIn("holds_not_evaluated", report["blockers"])
        self.assertIn("recovery_not_verified", report["blockers"])
        self.assertIn("retention_authority_unverified", report["blockers"])
        self.assertFalse(report["deletion_authorized"])

    def test_batch_dependencies_are_counted(self) -> None:
        from docrefactor import extraction_batch

        scan_id = scan(self.cfg)["scan_id"]
        item = page(self.cfg, 0, term="notes.md")["items"][0]["item_id"]
        proposal = extraction_batch.preview(self.cfg, scan_id, [item])
        batch = extraction_batch.start(self.cfg, scan_id, [item],
                                       proposal["approval_digest"], confirmed=True)
        result = preview(self.cfg, scan_id)
        self.assertIn("active_extraction_batch", result["blockers"])
        self.assertIn("extraction_batch_dependency", result["blockers"])
        self.assertEqual(result["related_record_counts"]["extraction_batches"], 1)
        self.assertEqual(result["related_record_counts"]["extraction_batch_items"], 1)
        extraction_batch.step(self.cfg, batch["batch_id"], confirmed=True)
        result = preview(self.cfg, scan_id)
        self.assertNotIn("active_extraction_batch", result["blockers"])
        self.assertIn("extraction_batch_dependency", result["blockers"])
        self.assertEqual(result["related_record_counts"]["document_evidence"], 1)
        self.assertFalse(result["deletion_authorized"])

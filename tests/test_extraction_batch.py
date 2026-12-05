"""Explicit batch approval, atomic per-item checkpoint and safe resume."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import extraction_batch as batch
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import get_evidence, record_in_snapshot
from docrefactor.inventory import scan
from docrefactor.jobs import cancel_job, start_job
from docrefactor.policy import approve, preview
from docrefactor.query import page
from docrefactor.storage import database


class ExtractionBatchTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="restricted.txt"\n',
                             encoding="utf-8")
        self.root = self.workspace / "copy"
        for name, value in (("a.md", b"[b](b.txt)\npassword=fictional"),
                            ("b.txt", b"synthetic"), ("restricted.txt", b"synthetic denied"),
                            ("legacy.doc", b"unsupported"), ("bad.txt", b"\xff")):
            (self.root / name).write_bytes(value)
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.items = {row["relative_path"]: row["item_id"] for row in page(self.cfg, 0)["items"]}

    def start(self, names: list[str]) -> dict[str, object]:
        items = [self.items[name] for name in names]
        proposal = batch.preview(self.cfg, self.scan_id, items)
        return batch.start(self.cfg, self.scan_id, items, proposal["approval_digest"], confirmed=True)

    def test_preview_confirmation_scope_and_no_read(self) -> None:
        items = [self.items["a.md"], self.items["restricted.txt"], self.items["legacy.doc"]]
        db = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        with patch("docrefactor.extraction_batch.record_in_snapshot") as reader:
            proposal = batch.preview(self.cfg, self.scan_id, items)
            self.assertEqual([x["status"] for x in proposal["items"]], ["pending", "rejected", "rejected"])
            self.assertIsNone(proposal["items"][1]["revision"])
            self.assertNotIn("restricted.txt", str(proposal))
            with self.assertRaisesRegex(AuditError, "explicit_extraction_batch_approval"):
                batch.start(self.cfg, self.scan_id, items, proposal["approval_digest"])
            with self.assertRaisesRegex(AuditError, "stale_extraction_batch_preview"):
                batch.start(self.cfg, self.scan_id, items[::-1], proposal["approval_digest"], confirmed=True)
            reader.assert_not_called()
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)

    def test_checkpoint_atomic_retry_and_partial_results(self) -> None:
        job = self.start(["a.md", "restricted.txt", "bad.txt", "b.txt"])
        key = job["batch_id"]
        self.assertEqual(job["counts"], {"pending": 3, "completed": 0, "partial": 0, "rejected": 1})
        with self.assertRaisesRegex(AuditError, "explicit_extraction_batch_step"):
            batch.step(self.cfg, key)

        def interrupt(*args, **kwargs):
            record_in_snapshot(*args, **kwargs)
            raise RuntimeError("synthetic interruption")

        with patch("docrefactor.extraction_batch.record_in_snapshot", side_effect=interrupt):
            with self.assertRaises(RuntimeError):
                batch.step(self.cfg, key, confirmed=True)
        self.assertEqual(batch.status(self.cfg, key), job)
        self.assertEqual(get_evidence(self.cfg, self.items["a.md"])["status"], "not_observed")
        current = batch.step(load_config(self.path), key, confirmed=True)
        self.assertEqual(current["counts"]["completed"], 1)
        evidence = get_evidence(self.cfg, self.items["a.md"])
        self.assertEqual(current["items"][0]["evidence_id"], evidence["evidence_id"])
        self.assertEqual(evidence["observation"]["references"][0]["status"], "observed_target")
        current = batch.step(load_config(self.path), key, confirmed=True)
        self.assertEqual(current["items"][2]["reason"], "unsupported_text_encoding")
        current = batch.step(load_config(self.path), key, confirmed=True)
        self.assertEqual(current["state"], "finished")
        self.assertEqual(current["status"], "partial")
        self.assertFalse(current["complete_inventory_coverage"])
        self.assertFalse(current["egress_authorized"])
        self.assertEqual(batch.step(self.cfg, key, confirmed=True), current)
        self.assertEqual((self.root / "a.md").read_bytes(), b"[b](b.txt)\npassword=fictional")

    def test_active_scan_stale_baseline_and_cancel(self) -> None:
        job = self.start(["a.md", "b.txt"])
        key = job["batch_id"]
        scan_job = start_job(self.cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "extraction_batch_requires_idle_scan"):
            batch.step(self.cfg, key, confirmed=True)
        cancel_job(self.cfg, scan_job)
        scan(self.cfg)
        self.assertFalse(batch.status(self.cfg, key)["resume_allowed"])
        with self.assertRaisesRegex(AuditError, "stale_extraction_batch_scan"):
            batch.step(self.cfg, key, confirmed=True)
        self.assertEqual(batch.cancel(self.cfg, key, confirmed=True)["state"], "cancelled")
        self.assertEqual(batch.step(self.cfg, key, confirmed=True)["counts"]["pending"], 2)

    def test_policy_change_invalidates_job_before_read(self) -> None:
        job = self.start(["a.md"])
        rule = {"operation": "read", "kind": "exact", "pattern": "a.md"}
        approve(self.cfg, rule, preview(self.cfg, rule)["approval_digest"], confirmed=True)
        cfg = load_config(self.path)
        with patch("docrefactor.extraction_batch.record_in_snapshot") as reader:
            with self.assertRaisesRegex(AuditError, "unknown_extraction_batch_for_current_scope"):
                batch.step(cfg, job["batch_id"], confirmed=True)
            with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
                batch.step(self.cfg, job["batch_id"], confirmed=True)
            reader.assert_not_called()

    def test_changed_leaf_abstains_and_retains_prior_evidence(self) -> None:
        job = self.start(["b.txt"])
        (self.root / "b.txt").write_bytes(b"synthetic changed length")
        result = batch.step(self.cfg, job["batch_id"], confirmed=True)
        self.assertEqual(result["state"], "finished")
        self.assertEqual(result["items"][0]["reason"], "file_revision_changed")
        self.assertEqual(result["counts"]["rejected"], 1)
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM document_evidence").fetchone()[0], 0)

    def test_discovery_and_stale_step_retry_do_not_advance(self) -> None:
        job = self.start(["a.md", "b.txt"])
        key = job["batch_id"]
        jobs = batch.list_batches(self.cfg)["batches"]
        self.assertEqual([row["batch_id"] for row in jobs], [key])
        self.assertNotIn("items", jobs[0])
        first = batch.step(self.cfg, key, confirmed=True, expected_ordinal=0)
        with patch("docrefactor.extraction_batch.record_in_snapshot") as reader:
            with self.assertRaisesRegex(AuditError, "stale_extraction_batch_checkpoint"):
                batch.step(self.cfg, key, confirmed=True, expected_ordinal=0)
            reader.assert_not_called()
        self.assertEqual(batch.status(self.cfg, key), first)
        self.assertEqual(batch.step(self.cfg, key, confirmed=True, expected_ordinal=1)["state"], "finished")
        self.assertEqual(batch.list_batches(self.cfg)["batches"][0]["state"], "finished")

    def test_graph_coverage_tracks_latest_evidence_not_absence(self) -> None:
        from docrefactor.evidence import graph_coverage, record

        initial = graph_coverage(self.cfg)
        self.assertEqual(initial["counts"]["read_denied"], 1)
        self.assertEqual(initial["counts"]["not_observed"], 4)
        self.assertTrue(initial["examined_all_observed_files"])
        job = self.start(["a.md", "b.txt"])
        batch.step(self.cfg, job["batch_id"], confirmed=True)
        batch.step(self.cfg, job["batch_id"], confirmed=True)
        record(self.cfg, self.items["a.md"], confirmed=True)
        result = graph_coverage(self.cfg)
        self.assertEqual(result["counts"], {"read_denied": 1, "not_observed": 2,
                         "reference_not_evaluated": 1, "limited_reference_observed": 1,
                         "reference_truncated": 0})
        self.assertEqual(result["edges_by_status"], {"observed_target": 1})
        self.assertFalse(result["absence_proven"])
        self.assertFalse(result["complete_graph"])
        self.assertNotIn("restricted.txt", str(result))
        limited = graph_coverage(self.cfg, limit=1)
        self.assertEqual(limited["examined_files"], 1)
        self.assertFalse(limited["examined_all_observed_files"])
        self.assertFalse(limited["complete_graph"])

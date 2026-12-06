"""Durable checkpoint, scope, cancellation and synthetic recovery tests."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import report, scan
from docrefactor.jobs import Checkpoint, cancel_job, job_status, list_jobs, start_job, step_job
from docrefactor.query import page


class JobTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def finish(self, scan_id: str) -> dict[str, object]:
        for _ in range(100):
            row = step_job(load_config(self.path), scan_id, batch_size=1)
            if row["state"] != "active":
                return row
        self.fail("job did not finish")

    def test_checkpoints_reopen_and_match_manifest(self) -> None:
        row = start_job(self.cfg)
        scan_id = row["scan_id"]
        self.assertEqual(row["pending"], 1)
        with self.assertRaises(AuditError):
            report(self.cfg)
        row = step_job(self.cfg, scan_id, batch_size=1)
        self.assertEqual(row["attempted"], 1)
        self.assertGreater(row["pending"], 0)
        self.assertEqual(job_status(load_config(self.path), scan_id), row)
        self.assertEqual(list_jobs(self.cfg)["jobs"][0]["scan_id"], scan_id)
        row = self.finish(scan_id)
        manifest = json.loads((self.workspace / "manifest.json").read_text())
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["pending"], 0)
        result = report(self.cfg, scan_id)
        self.assertEqual(result["counts"], {
            "file": len(manifest["files"]), "directory": len(manifest["directories"]),
        })
        self.assertEqual(result["logical_file_bytes"], manifest["expected_file_bytes"])
        self.assertEqual(step_job(self.cfg, scan_id), row)

    def test_transaction_rolls_back_after_fault(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        before = job_status(self.cfg, scan_id)
        original = Checkpoint.visit

        def fail_after_visit(checkpoint: Checkpoint, pending: sqlite3.Row) -> None:
            original(checkpoint, pending)
            raise RuntimeError("synthetic interruption")

        with patch.object(Checkpoint, "visit", fail_after_visit):
            with self.assertRaises(RuntimeError):
                step_job(self.cfg, scan_id)
        self.assertEqual(job_status(self.cfg, scan_id), before)
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM entries").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM scan_queue").fetchone()[0], 1)
        self.assertEqual(self.finish(scan_id)["status"], "completed")

    def test_process_exit_rolls_back_only_uncommitted_checkpoint(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        before = step_job(self.cfg, scan_id, batch_size=1)
        script = """
import os
import sys
from pathlib import Path
from docrefactor.core import load_config
from docrefactor.jobs import Checkpoint, step_job
original = Checkpoint.visit
def interrupt(self, pending):
    original(self, pending)
    os._exit(73)
Checkpoint.visit = interrupt
step_job(load_config(Path(sys.argv[1])), sys.argv[2], batch_size=1)
"""
        process = subprocess.run(
            [sys.executable, "-c", script, str(self.path), scan_id],
            timeout=30, check=False,
        )
        self.assertEqual(process.returncode, 73)
        self.assertEqual(job_status(self.cfg, scan_id), before)
        self.assertEqual(self.finish(scan_id)["status"], "completed")

    def test_active_job_never_shadows_finished_snapshot(self) -> None:
        previous = scan(self.cfg)["scan_id"]
        active = start_job(self.cfg)["scan_id"]
        step_job(self.cfg, active, batch_size=1)
        self.assertEqual(report(self.cfg)["scan_id"], previous)
        self.assertEqual(page(self.cfg, 0)["scan_id"], previous)
        with self.assertRaises(AuditError):
            page(self.cfg, 0, scan_id=active)
        with self.assertRaisesRegex(AuditError, "scan_already_active"):
            start_job(self.cfg)

    def test_cancel_does_not_publish_snapshot(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        step_job(self.cfg, scan_id, batch_size=1)
        self.assertEqual(cancel_job(self.cfg, scan_id)["state"], "cancelled")
        with self.assertRaisesRegex(AuditError, "scan_cancelled"):
            step_job(self.cfg, scan_id)
        with self.assertRaises(AuditError):
            report(self.cfg, scan_id)
        self.assertEqual(scan(self.cfg)["status"], "completed")

    def test_scope_change_blocks_resume(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        self.path.write_text(CONFIG.replace("max_entries = 100000", "max_entries = 99"))
        changed = load_config(self.path)
        with self.assertRaisesRegex(AuditError, "unknown_job_for_current_scope"):
            step_job(changed, scan_id)
        self.assertEqual(list_jobs(changed)["jobs"], [])

    def test_changed_ancestor_fails_closed(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        step_job(self.cfg, scan_id, batch_size=1)
        (self.root / "new.txt").write_text("fictional")
        # Make timestamp difference deterministic on coarse filesystems.
        import os
        info = self.root.stat()
        os.utime(self.root, ns=(info.st_atime_ns, info.st_mtime_ns + 2_000_000_000))
        row = self.finish(scan_id)
        self.assertEqual(row["status"], "partial")
        result = report(self.cfg, scan_id)
        self.assertIn("ancestor_changed", result["issues"])
        self.assertEqual(result["counts"], {"directory": 1})

    def test_v2_upgrade_preserves_completed_scan(self) -> None:
        previous = scan(self.cfg)["scan_id"]
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            for table in ("plan_revisions", "taxonomy_revisions", "extraction_batch_items", "extraction_batches", "scan_events", "inventory_delta_items", "inventory_deltas", "organization_revisions", "scan_efficiency", "review_revisions", "version_designations", "sensitivity_reviews", "reference_edges", "document_evidence", "evidence_sources",
                          "policy_revisions", "scan_queue", "scan_roots", "scan_jobs"):
                db.execute("DROP TABLE " + table)
            db.execute("PRAGMA user_version=2")
        active = start_job(self.cfg)["scan_id"]
        self.assertEqual(report(self.cfg)["scan_id"], previous)
        self.assertEqual(self.finish(active)["status"], "completed")
        self.assertEqual(report(self.cfg)["scan_id"], active)

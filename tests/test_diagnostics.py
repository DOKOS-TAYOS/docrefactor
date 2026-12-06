"""Bounded scoped events describe only committed job transitions."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.jobs import Checkpoint, cancel_job, job_events, start_job, step_job


class DiagnosticTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)

    def test_committed_lifecycle_and_no_raw_paths(self) -> None:
        job = start_job(self.cfg)
        scan_id = job["scan_id"]
        while job["state"] == "active":
            job = step_job(self.cfg, scan_id, batch_size=1)
        result = job_events(self.cfg, scan_id)
        self.assertTrue(result["history_complete"])
        self.assertEqual(result["items"][0]["event"], "started")
        self.assertEqual(result["items"][-1]["event"], "finished")
        self.assertEqual(result["items"][-1]["status"], "completed")
        self.assertEqual(result["items"][-1]["pending"], 0)
        self.assertFalse(result["includes_source_paths"])
        self.assertNotIn("engineering", json.dumps(result))
        self.assertNotIn(str(self.workspace), json.dumps(result))
        self.assertTrue(all(item["elapsed_ms"] >= 0 for item in result["items"]))
        self.assertEqual(job_events(self.cfg, scan_id, limit=1)["next_after"], result["items"][0]["id"])
        step_job(self.cfg, scan_id)
        self.assertEqual(job_events(self.cfg, scan_id), result)

    def test_rollback_and_fallback_events_are_atomic(self) -> None:
        scan_id = start_job(self.cfg)["scan_id"]
        before = job_events(self.cfg, scan_id)
        with patch.object(Checkpoint, "visit", side_effect=RuntimeError("synthetic private path")):
            with self.assertRaises(RuntimeError):
                step_job(self.cfg, scan_id)
        self.assertEqual(job_events(self.cfg, scan_id), before)
        with patch.object(Checkpoint, "revalidate", side_effect=AuditError("ancestor_changed")):
            step_job(self.cfg, scan_id, batch_size=1)
        self.assertTrue(job_events(self.cfg, scan_id)["items"][-1]["fallback"])
        cancel_job(self.cfg, scan_id)
        result = job_events(self.cfg, scan_id)
        self.assertEqual(result["items"][-1]["event"], "cancelled")
        cancel_job(self.cfg, scan_id)
        self.assertEqual(job_events(self.cfg, scan_id), result)

    def test_bounded_window_and_scope(self) -> None:
        with patch("docrefactor.jobs.MAX_JOB_EVENTS", 3):
            job = start_job(self.cfg)
            scan_id = job["scan_id"]
            for _ in range(5):
                step_job(self.cfg, scan_id, batch_size=1)
            result = job_events(self.cfg, scan_id, limit=3)
            self.assertEqual(result["retained_events"], 3)
            self.assertFalse(result["history_complete"])
            self.assertGreater(result["first_retained_checkpoint"], 0)
        self.path.write_text(CONFIG.replace("max_entries = 100000", "max_entries = 99"))
        with self.assertRaisesRegex(AuditError, "unknown_job_for_current_scope"):
            job_events(load_config(self.path), scan_id)

    def test_v10_upgrade_does_not_invent_history(self) -> None:
        job = start_job(self.cfg)
        scan_id = job["scan_id"]
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            db.execute("DROP TABLE plan_revisions")
            db.execute("DROP TABLE taxonomy_revisions")
            db.execute("DROP TABLE extraction_batch_items")
            db.execute("DROP TABLE extraction_batches")
            db.execute("DROP TABLE scan_events")
            db.execute("PRAGMA user_version=10")
        cfg = load_config(self.path)
        step_job(cfg, scan_id, batch_size=1)
        result = job_events(cfg, scan_id)
        self.assertFalse(result["history_complete"])
        self.assertEqual(result["items"][0]["event"], "checkpoint")

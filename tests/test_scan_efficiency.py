"""Checkpoint-local ancestor cache and conservative rollback regressions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import initialize
from docrefactor.inventory import report, scan
from docrefactor.jobs import Checkpoint, start_job, step_job
from docrefactor.query import page


class ScanEfficiencyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.cfg = load_config(self.workspace / "docrefactor.toml")
        self.folder = self.workspace / "copy/wide"
        self.folder.mkdir()
        for index in range(60):
            (self.folder / f"item-{index:03}.txt").write_text("synthetic")

    def test_wide_directory_cache_and_fresh_file_metadata(self) -> None:
        before = scan(self.cfg)
        self.assertEqual(before["status"], "completed")
        stats = before["metadata_efficiency"]
        self.assertGreaterEqual(stats["ancestor_cache_hits"], 50)
        self.assertLess(stats["ancestor_validations"], sum(before["counts"].values()))
        self.assertGreater(stats["ancestor_revalidations"], 0)
        self.assertEqual(stats["fallback_checkpoints"], 0)
        (self.folder / "item-001.txt").write_text("changed size")
        after = scan(self.cfg)
        self.assertEqual(after["status"], "completed")
        entries = page(self.cfg, 0, term="item-001.txt")["items"]
        self.assertEqual(entries[0]["size"], len("changed size"))
        self.assertNotEqual(before["logical_file_bytes"], after["logical_file_bytes"])

    def test_failed_end_validation_rolls_back_and_retries_once(self) -> None:
        job = start_job(self.cfg)
        with patch.object(Checkpoint, "revalidate", side_effect=AuditError("ancestor_changed")):
            finished = step_job(self.cfg, job["scan_id"], batch_size=1000)
        self.assertEqual(finished["state"], "finished")
        result = report(self.cfg, job["scan_id"])
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["metadata_efficiency"]["fallback_checkpoints"], 1)
        self.assertEqual(sum(result["counts"].values()), finished["attempted"])
        self.assertEqual(len(page(self.cfg, 0, term="item-")["items"]), 60)

    def test_real_mutation_on_cached_ancestor_never_completes(self) -> None:
        job = start_job(self.cfg)
        original = Checkpoint.revalidate
        changed = False

        def mutate(checkpoint: Checkpoint) -> None:
            nonlocal changed
            if not changed and checkpoint.cache_hits:
                (self.folder / "new-during-scan.txt").write_text("synthetic")
                changed = True
                # A rescan from the prior committed checkpoint may legitimately
                # see the new name if its directory has not yet been published.
                # Force this attempted batch to be discarded.
                original(checkpoint)
            else:
                original(checkpoint)

        # Commit directory observations before the cached visits.
        while job["state"] == "active":
            job = step_job(self.cfg, job["scan_id"], batch_size=1)
            if job["discovered"] - job["attempted"] >= 60:
                break
        with patch.object(Checkpoint, "revalidate", mutate):
            while job["state"] == "active":
                job = step_job(self.cfg, job["scan_id"], batch_size=1000)
        self.assertTrue(changed)
        result = report(self.cfg, job["scan_id"])
        self.assertEqual(result["status"], "partial")
        self.assertGreater(result["issues"].get("ancestor_changed", 0), 0)
        self.assertGreater(result["metadata_efficiency"]["fallback_checkpoints"], 0)

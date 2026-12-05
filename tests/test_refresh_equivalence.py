"""Synthetic fallback acceptance, never a trusted incremental provider."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.change_source import refresh_status
from docrefactor.changeset import inspect_changes
from docrefactor.core import AuditError, load_config
from docrefactor.demo import initialize
from docrefactor.inventory import report, scan, source_id
from docrefactor.jobs import Checkpoint, cancel_job, job_status, start_job, step_job
from docrefactor.reconcile import compare, materialize
from docrefactor.storage import database


class RefreshEquivalenceTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"
        for name, value in (("rename.txt", b"rename"), ("delete.txt", b"delete"),
                            ("changed.txt", b"old"), ("move-folder/child.txt", b"move"),
                            ("replace-folder/child.txt", b"replace"),
                            ("untouched.txt", b"untouched")):
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)

    def recorded(self, scan_id: str) -> dict[str, tuple[object, ...]]:
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            rows = db.execute(
                "SELECT relative_path,kind,size,mtime_ns,device,inode,mode,nlink "
                "FROM entries WHERE scan_id=? AND source_id=? ORDER BY relative_path",
                (scan_id, source_id(self.root)),
            )
            return {row[0]: tuple(row)[1:] for row in rows}

    def ground_truth(self) -> dict[str, tuple[object, ...]]:
        result = {}
        for path in (self.root, *self.root.rglob("*")):
            info = path.lstat()
            directory = stat.S_ISDIR(info.st_mode)
            result[path.relative_to(self.root).as_posix()] = (
                "directory" if directory else "file",
                None if directory else info.st_size, info.st_mtime_ns,
                str(info.st_dev), str(info.st_ino), stat.S_IMODE(info.st_mode), info.st_nlink,
            )
        return result

    def bytes_manifest(self) -> dict[str, str]:
        return {p.relative_to(self.root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in self.root.rglob("*") if p.is_file()}

    def finish(self, scan_id: str) -> dict[str, object]:
        for _ in range(100):
            row = step_job(load_config(self.path), scan_id, batch_size=2)
            if row["state"] != "active":
                return row
        self.fail("job did not finish")

    def test_omitted_renames_deletes_replacement_and_restart(self) -> None:
        base = scan(self.cfg)["scan_id"]
        self.assertEqual(self.recorded(base), self.ground_truth())
        (self.root / "rename.txt").rename(self.root / "renamed.txt")
        (self.root / "delete.txt").unlink()
        (self.root / "changed.txt").write_bytes(b"synthetic new length")
        (self.root / "move-folder").rename(self.root / "moved-folder")
        (self.root / "replace-folder").rename(self.workspace / "retained-old-folder")
        (self.root / "replace-folder").mkdir()
        (self.root / "replace-folder/child.txt").write_bytes(b"new child")
        (self.root / "unlisted.txt").write_bytes(b"omitted")
        expected = self.ground_truth()
        manifest = self.bytes_manifest()

        hints = inspect_changes(self.cfg, base, ["changed.txt", "replace-folder/child.txt"],
                                confirmed=True)
        self.assertEqual(hints["counts"], {"metadata_changed": 1, "unknown": 1})
        self.assertFalse(hints["change_set_complete"])
        self.assertFalse(hints["inventory_published"])
        self.assertEqual(refresh_status(self.cfg)["recommended_action"], "full_scan")
        self.assertEqual(report(self.cfg)["scan_id"], base)

        job = start_job(self.cfg)["scan_id"]
        before = step_job(self.cfg, job, batch_size=1)
        original = Checkpoint.visit

        def interrupt(checkpoint: Checkpoint, pending: sqlite3.Row) -> None:
            original(checkpoint, pending)
            raise RuntimeError("synthetic checkpoint interruption")

        with patch.object(Checkpoint, "visit", interrupt):
            with self.assertRaises(RuntimeError):
                step_job(self.cfg, job, batch_size=2)
        self.assertEqual(job_status(self.cfg, job), before)
        self.assertEqual(report(self.cfg)["scan_id"], base)
        self.assertEqual(refresh_status(self.cfg)["recommended_action"], "resume_or_cancel_active_scan")

        self.assertEqual(self.finish(job)["status"], "completed")
        self.assertEqual(self.recorded(job), expected)
        independent = scan(self.cfg)
        self.assertEqual(independent["status"], "completed")
        self.assertEqual(self.recorded(independent["scan_id"]), expected)
        self.assertEqual(self.bytes_manifest(), manifest)
        self.assertFalse(any(compare(self.cfg, job, independent["scan_id"])["counts"].values()))
        self.assertEqual(report(self.cfg, job)["logical_file_bytes"],
                         sum(row[1] for row in expected.values() if row[0] == "file"))

        delta = compare(self.cfg, base, job, limit=100)
        changes = {row["relative_path"]: row["change"] for row in delta["items"]}
        for name in ("rename.txt", "delete.txt", "move-folder", "move-folder/child.txt"):
            self.assertEqual(changes[name], "missing")
        for name in ("renamed.txt", "unlisted.txt", "moved-folder", "moved-folder/child.txt"):
            self.assertEqual(changes[name], "added")
        for name in ("changed.txt", "replace-folder", "replace-folder/child.txt"):
            self.assertEqual(changes[name], "metadata_changed")
        self.assertNotIn("untouched.txt", changes)
        self.assertFalse(delta["rename_inference"])
        self.assertFalse(delta["deletion_authorized"])
        cached = materialize(self.cfg, base, job, confirmed=True)
        self.assertEqual(cached["items"], delta["items"])
        self.assertEqual(cached["counts"], delta["counts"])

    def test_concurrent_directory_change_partial_then_independent_recovery(self) -> None:
        base = scan(self.cfg)["scan_id"]
        active = start_job(self.cfg)["scan_id"]
        step_job(self.cfg, active, batch_size=1)
        (self.root / "new.txt").write_bytes(b"new")
        info = self.root.stat()
        os.utime(self.root, ns=(info.st_atime_ns, info.st_mtime_ns + 2_000_000_000))
        self.assertEqual(report(self.cfg)["scan_id"], base)
        self.assertEqual(self.finish(active)["status"], "partial")
        partial = report(self.cfg, active)
        self.assertIn("ancestor_changed", partial["issues"])
        self.assertEqual(refresh_status(self.cfg)["recommended_action"], "full_scan")
        self.assertFalse(refresh_status(self.cfg)["operator_hints_available"])
        with self.assertRaisesRegex(AuditError, "comparison_requires_complete_scans"):
            compare(self.cfg, base, active)

        expected = self.ground_truth()
        manifest = self.bytes_manifest()
        cancelled = start_job(self.cfg)["scan_id"]
        step_job(self.cfg, cancelled, batch_size=1)
        cancel_job(self.cfg, cancelled)
        self.assertEqual(report(self.cfg)["scan_id"], active)
        with self.assertRaises(AuditError):
            report(self.cfg, cancelled)
        fresh = scan(self.cfg)
        self.assertEqual(fresh["status"], "completed")
        self.assertEqual(fresh["issues"], {})
        self.assertEqual(self.recorded(fresh["scan_id"]), expected)
        self.assertEqual(self.bytes_manifest(), manifest)

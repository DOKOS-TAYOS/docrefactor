"""Local state snapshot integrity and non-activating recovery tests."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import initialize
from docrefactor.inventory import report, scan
from docrefactor.jobs import job_status, start_job, step_job
from docrefactor.organization import revise
from docrefactor.policy import approve, preview
from docrefactor.recovery import backup, stage, verify


class RecoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.backup = self.workspace / "backup-initial"
        self.staging = self.workspace / "recovery-initial"

    def test_roundtrip_preserves_active_checkpoint_and_context(self) -> None:
        scan(self.cfg)
        revise(self.cfg, "goals", "preference", "synthetic goal", "synthetic interview",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        job = start_job(self.cfg)
        step_job(self.cfg, job["scan_id"], batch_size=1)
        before = job_status(self.cfg, job["scan_id"])
        saved = backup(self.cfg, self.backup, confirmed=True)
        checked = verify(self.cfg, self.backup)
        self.assertEqual(saved["manifest_sha256"], checked["manifest_sha256"])
        self.assertTrue(checked["current_scope_matches"])
        result = stage(self.cfg, self.backup, self.staging, saved["manifest_sha256"], confirmed=True)
        self.assertEqual(result["status"], "staged")
        self.assertFalse(result["activated"])
        self.assertEqual((self.backup / "inventory.sqlite3").read_bytes(),
                         (self.staging / "inventory.sqlite3").read_bytes())
        with closing(sqlite3.connect(self.staging / "inventory.sqlite3")) as db:
            self.assertEqual(db.execute("SELECT attempted FROM scan_jobs WHERE scan_id=?",
                                        (job["scan_id"],)).fetchone()[0], before["attempted"])
            self.assertEqual(db.execute("SELECT statement FROM organization_revisions").fetchone()[0],
                             "synthetic goal")
        self.assertEqual(job_status(self.cfg, job["scan_id"]), before)
        self.assertTrue(report(self.cfg)["counts"])

    def test_older_backup_never_activates_or_revokes_policy(self) -> None:
        scan(self.cfg)
        saved = backup(self.cfg, self.backup, confirmed=True)
        raw = {"operation": "read", "kind": "extension", "pattern": ".txt"}
        proposal = preview(self.cfg, raw)
        approve(self.cfg, raw, proposal["approval_digest"], confirmed=True)
        current = load_config(self.path)
        self.assertFalse(verify(current, self.backup)["current_policy_revision_matches"])
        result = stage(current, self.backup, self.staging, saved["manifest_sha256"], confirmed=True)
        self.assertFalse(result["activation_allowed"])
        self.assertFalse(result["policy_freshness_verified"])
        self.assertEqual(load_config(self.path).managed_revision, 1)
        self.assertFalse(load_config(self.path).allows("read", 0, "test.txt", directory=False))

    def test_corruption_and_wrong_digest_rejected(self) -> None:
        scan(self.cfg)
        saved = backup(self.cfg, self.backup, confirmed=True)
        with self.assertRaisesRegex(AuditError, "recovery_manifest_changed"):
            stage(self.cfg, self.backup, self.staging, "0" * 64, confirmed=True)
        self.assertFalse(self.staging.exists())
        with (self.backup / "inventory.sqlite3").open("ab") as stream:
            stream.write(b"synthetic corruption")
        with self.assertRaisesRegex(AuditError, "recovery_digest_mismatch"):
            verify(self.cfg, self.backup)
        with self.assertRaises(AuditError):
            stage(self.cfg, self.backup, self.staging, saved["manifest_sha256"], confirmed=True)
        self.assertFalse(self.staging.exists())

    def test_exclusive_destination_and_source_boundaries(self) -> None:
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "explicit_state_backup"):
            backup(self.cfg, self.backup)
        for path in (self.cfg.state, self.cfg.roots[0] / "backup-source", self.workspace.parent / "backup-outside"):
            with self.assertRaisesRegex(AuditError, "unsafe_recovery_directory"):
                backup(self.cfg, path, confirmed=True)
        saved = backup(self.cfg, self.backup, confirmed=True)
        with self.assertRaises(FileExistsError):
            backup(self.cfg, self.backup, confirmed=True)
        with self.assertRaisesRegex(AuditError, "explicit_state_recovery"):
            stage(self.cfg, self.backup, self.staging, saved["manifest_sha256"])
        with self.assertRaisesRegex(AuditError, "unsafe_recovery_directory"):
            stage(self.cfg, self.backup, self.cfg.state, saved["manifest_sha256"], confirmed=True)
        self.assertEqual(verify(self.cfg, self.backup)["manifest_sha256"], saved["manifest_sha256"])

    def test_size_limits_and_incomplete_outputs(self) -> None:
        scan(self.cfg)
        with patch("docrefactor.recovery.MAX_BYTES", 1):
            with self.assertRaisesRegex(AuditError, "recovery_size_limit"):
                backup(self.cfg, self.backup, confirmed=True)
        self.assertFalse(self.backup.exists())
        with patch("docrefactor.recovery._write_manifest", side_effect=OSError("synthetic interruption")):
            with self.assertRaises(OSError):
                backup(self.cfg, self.backup, confirmed=True)
        self.assertFalse((self.backup / "manifest.json").exists())
        with self.assertRaises(FileNotFoundError):
            verify(self.cfg, self.backup)

    def test_hardlinked_backup_file_rejected(self) -> None:
        scan(self.cfg)
        backup(self.cfg, self.backup, confirmed=True)
        try:
            os.link(self.backup / "inventory.sqlite3", self.workspace / "synthetic-link")
        except OSError:
            self.skipTest("hard links unavailable")
        with self.assertRaisesRegex(AuditError, "unsafe_recovery_file"):
            verify(self.cfg, self.backup)

    def test_v10_snapshot_stages_without_automatic_migration(self) -> None:
        scan(self.cfg)
        backup(self.cfg, self.backup, confirmed=True)
        target = self.backup / "inventory.sqlite3"
        with closing(sqlite3.connect(target)) as db, db:
            db.execute("DROP TABLE scan_events")
            db.execute("PRAGMA user_version=10")
        manifest = self.backup / "manifest.json"
        data = json.loads(manifest.read_text())
        data["schema_version"] = 10
        data["database_bytes"] = target.stat().st_size
        data["database_sha256"] = hashlib.sha256(target.read_bytes()).hexdigest()
        manifest.write_text(json.dumps(data), encoding="utf-8")
        checked = verify(self.cfg, self.backup)
        self.assertTrue(checked["migration_required"])
        result = stage(self.cfg, self.backup, self.staging, checked["manifest_sha256"], confirmed=True)
        self.assertTrue(result["migration_required"])
        self.assertFalse(result["activated"])
        with closing(sqlite3.connect(self.staging / "inventory.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], 10)

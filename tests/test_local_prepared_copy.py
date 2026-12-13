"""Persistent prepared-copy recovery tests; exclusively fictional data."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_prepared_copy as recovery
import prepared_copy_worker as worker
from docrefactor import local_namespace, plans
from docrefactor.core import load_config
from docrefactor.demo import initialize
from docrefactor.generated_recovery_record import digest
from docrefactor.inventory import item_id, scan, source_id


@unittest.skipUnless(sys.platform == "linux", "prepared recovery requires Linux")
class PreparedCopyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "practice"
        initialize(self.workspace)
        self.copy = self.workspace / "copy"
        (self.copy / "nested").mkdir()
        (self.copy / "empty").mkdir()
        (self.copy / "fictional.txt").write_bytes(b"independent fictional prepared copy\n")
        (self.copy / "nested" / "other.txt").write_bytes(b"another fictional document\n")
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "previous_id": None, "manual_moves": [
                    item_id(source_id(self.cfg.roots[0]), "fictional.txt") + "=nested/fictional.txt"]}
        proposal = plans.preview(self.cfg, [], **args)
        self.saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = self.saved["revision_digest"]

    def snapshot(self, root: Path) -> dict:
        return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_ino,
                p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    def test_exact_confirmation_before_native_dispatch(self) -> None:
        review = recovery.backup_review(self.path, self.revision)
        self.assertEqual(review, recovery.backup_review(self.path, self.revision))
        report = recovery.report(review)
        self.assertEqual(report["file_count"], 2)
        self.assertEqual(report["directory_count"], 3)
        self.assertFalse(report["execution_authorized"])
        before = self.snapshot(self.copy)
        with patch.object(local_namespace, "check") as witness:
            with self.assertRaisesRegex(RuntimeError, "prepared_exact_confirmation_required"):
                recovery.execute(review, "0" * 64, confirmed=True)
            with self.assertRaisesRegex(RuntimeError, "prepared_exact_confirmation_required"):
                recovery.execute(review, digest(review))
            witness.assert_not_called()
        self.assertFalse((self.workspace / worker.RECOVERY).exists())
        self.assertEqual(self.snapshot(self.copy), before)

    def test_inventory_and_existing_output_refusal(self) -> None:
        review = recovery.backup_review(self.path, self.revision)
        rows = review["rows"]
        changed = [dict(row) for row in rows]
        leaf = next(row for row in changed if row["kind"] == "file")
        leaf["nlink"] = 2
        with self.assertRaisesRegex(RuntimeError, "prepared_file_unsupported"):
            worker.inventory(changed)
        with self.assertRaisesRegex(RuntimeError, "prepared_directory_closure"):
            worker.inventory([row for row in rows if row["relative_path"] != "nested"])
        (self.workspace / worker.RECOVERY).mkdir(mode=0o700)
        with self.assertRaisesRegex(RuntimeError, "destination_exists"):
            recovery.backup_review(self.path, self.revision)

    def test_native_persistent_backup_and_offline_restore(self) -> None:
        witness = local_namespace.check()
        if not all(witness.get(key) is True for key in (
                "namespace_witness_verified", "namespace_trace_calibrated",
                "namespace_worker_trace_verified")):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        before = self.snapshot(self.copy)
        review = recovery.backup_review(self.path, self.revision)
        result = recovery.execute(review, digest(review), confirmed=True)
        self.assertEqual(result["status"], "verified_backup", result)
        self.assertTrue(result["backup_verified"])
        self.assertFalse(result["recovery_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(self.snapshot(self.copy), before)
        root = self.workspace / worker.RECOVERY
        self.assertTrue((root / worker.RECEIPT).is_file())
        # The operator, not the recovery tool, removes access to the copy.
        offline = self.workspace / "offline-copy"
        self.copy.rename(offline)
        anchor = result["backup_anchor"]
        restore = recovery.restore_review(self.workspace, anchor)
        with self.assertRaisesRegex(RuntimeError, "prepared_exact_confirmation_required"):
            recovery.execute(restore, digest(review), confirmed=True)
        restored = recovery.execute(restore, digest(restore), confirmed=True)
        self.assertEqual(restored["status"], "verified_restore", restored)
        self.assertTrue(restored["recovery_verified"])
        self.assertFalse(restored["execution_authorized"])
        self.assertFalse(self.copy.exists())
        self.assertEqual(self.snapshot(offline), before)
        for name, (raw, inode, mtime) in before.items():
            output = root / "restore" / name
            backup = root / "backup" / name
            self.assertEqual(output.read_bytes(), raw)
            self.assertEqual(output.stat().st_mtime_ns, mtime)
            self.assertNotEqual(output.stat().st_ino, inode)
            self.assertNotEqual(output.stat().st_ino, backup.stat().st_ino)
        self.assertTrue((root / "restore" / "empty").is_dir())
        with self.assertRaisesRegex(RuntimeError, "destination_exists"):
            recovery.restore_review(self.workspace, anchor)

    def test_native_backup_refuses_corruption_without_restore(self) -> None:
        witness = local_namespace.check()
        if not all(witness.get(key) is True for key in (
                "namespace_witness_verified", "namespace_trace_calibrated",
                "namespace_worker_trace_verified")):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        review = recovery.backup_review(self.path, self.revision)
        result = recovery.execute(review, digest(review), confirmed=True)
        self.assertEqual(result["status"], "verified_backup", result)
        root = self.workspace / worker.RECOVERY
        (root / "backup" / "fictional.txt").write_bytes(b"changed")
        restore = recovery.restore_review(self.workspace, result["backup_anchor"])
        before = self.snapshot(self.copy)
        with self.assertRaisesRegex(RuntimeError, "prepared_native_phase_unconfirmed"):
            recovery.execute(restore, digest(restore), confirmed=True)
        self.assertFalse((root / "restore").exists())
        self.assertEqual(self.snapshot(self.copy), before)


if __name__ == "__main__":
    unittest.main()

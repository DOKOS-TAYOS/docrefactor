"""Prepared restored-copy execution; fictional documents only."""
from __future__ import annotations

import ctypes
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_prepared_copy as recovery
import local_prepared_move as command
import prepared_move_worker as move
from docrefactor import local_namespace, plans
from docrefactor.core import load_config
from docrefactor.demo import initialize
from docrefactor.generated_recovery_record import digest
from docrefactor.inventory import item_id, scan, source_id


@unittest.skipUnless(sys.platform == "linux", "prepared move requires Linux")
class PreparedMoveTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "practice"
        initialize(self.workspace)
        self.copy = self.workspace / "copy"
        (self.copy / "nested").mkdir()
        (self.copy / "empty").mkdir()
        (self.copy / "first.txt").write_bytes(b"Fictional engineering document.\n")
        (self.copy / "second.txt").write_bytes(b"Another fictional document.\n")
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]
        key = source_id(self.cfg.roots[0])
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "previous_id": None, "manual_moves": [
                    item_id(key, "first.txt") + "=nested/renamed.txt",
                    item_id(key, "second.txt") + "=nested/second.txt"]}
        proposal = plans.preview(self.cfg, [], **args)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = saved["revision_digest"]
        self.root = self.workspace / "prepared-recovery"

    def snapshot(self, root: Path) -> dict:
        return {p.relative_to(root).as_posix(): (p.read_bytes(), p.stat().st_ino,
                p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}

    def request(self, backup: str = "a" * 64, restore: str = "b" * 64) -> dict:
        return command.forward_request(self.path, self.revision, backup, restore, standalone=True)

    def test_scope_and_confirmation_refusal_before_dispatch(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "standalone_scope_confirmation_required"):
            command.forward_request(self.path, self.revision, "a" * 64, "b" * 64)
        request = self.request()
        self.assertEqual(len(request["moves"]), 2)
        self.assertEqual(request["recovery_code_digest"], recovery._code_digest())
        self.assertNotEqual(request["code_digest"], recovery._code_digest())
        before = self.snapshot(self.copy)
        with patch.object(command, "_dispatch") as dispatch:
            with self.assertRaisesRegex(RuntimeError, "exact_confirmation_required"):
                command.run(request, "a" * 64)
            with self.assertRaisesRegex(RuntimeError, "exact_confirmation_required"):
                command.run(request, confirmed=True)
            dispatch.assert_not_called()
        self.assertEqual(self.snapshot(self.copy), before)
        self.assertFalse(self.root.exists())

    def test_dependency_syntax_and_independent_target_selection(self) -> None:
        rows = recovery.backup_review(self.path, self.revision)["rows"]
        pairs = self.request()["moves"]
        self.assertEqual(move.selection(rows, pairs), pairs)
        for bad in ([["first.txt", "second.txt"]], [["first.txt", "nested/new.txt"],
                                                    ["second.txt", "nested/NEW.txt"]],
                    [["first.txt", "missing/new.txt"]], [["first.txt", "nested/new.md"]]):
            with self.subTest(bad=bad), self.assertRaises(RuntimeError):
                move.selection(rows, bad)
        move.check_text(b"Ordinary fictional prose.\n")
        for raw in (b"See first.txt", b"../other", b"https://example.test", b"[link](x)",
                    b"C:\\documents", b"\x00", b"a" * (move.TEXT_LIMIT + 1)):
            with self.subTest(raw=raw[:64]), self.assertRaisesRegex(
                    RuntimeError, "unsupported_dependency_syntax"):
                move.check_text(raw)

    def test_kernel_write_scope(self) -> None:
        if not move.platform_supported():
            self.skipTest("Landlock profile unsupported")
        libc = ctypes.CDLL(None, use_errno=True)
        libc.syscall.restype = ctypes.c_long
        abi = libc.syscall(ctypes.c_long(444), ctypes.c_void_p(), ctypes.c_size_t(0), ctypes.c_uint(1))
        if abi < 3:
            self.skipTest("Landlock ABI 3 unavailable")
        restored = self.workspace / "restored-sentinel"
        journal = self.workspace / "journal-sentinel"
        restored.mkdir(mode=0o700)
        journal.mkdir(mode=0o700)
        (restored / "nested").mkdir()
        (restored / "file.txt").write_bytes(b"Fictional")
        outside = self.copy / "first.txt"
        before = outside.read_bytes()
        pid = os.fork()
        if pid == 0:
            try:
                if libc.prctl(38, 1, 0, 0, 0) != 0:
                    raise RuntimeError("no_new_privs unavailable")
                root = os.open(restored, os.O_RDONLY | os.O_DIRECTORY)
                log = os.open(journal, os.O_RDONLY | os.O_DIRECTORY)
                nested = os.open(restored / "nested", os.O_RDONLY | os.O_DIRECTORY)
                move.restrict_writes(root, log)
                for operation in (lambda: os.open(outside, os.O_WRONLY),
                                  lambda: os.unlink(outside),
                                  lambda: os.open(self.workspace / "forbidden", os.O_CREAT | os.O_WRONLY, 0o600),
                                  lambda: os.open(restored / "file.txt", os.O_WRONLY | os.O_TRUNC)):
                    try:
                        operation()
                    except PermissionError:
                        pass
                    else:
                        raise AssertionError("out-of-scope write permitted")
                move.moves_native._rename(root, "file.txt", nested, "file.txt")
                with (journal / "intent.json").open("xb") as stream:
                    stream.write(b"Fictional intent")
                os._exit(0)
            except BaseException:
                os._exit(1)
        _, status = os.waitpid(pid, 0)
        self.assertEqual(os.waitstatus_to_exitcode(status), 0)
        self.assertEqual(outside.read_bytes(), before)
        self.assertFalse((self.workspace / "forbidden").exists())
        self.assertEqual((restored / "nested/file.txt").read_bytes(), b"Fictional")
        self.assertEqual((journal / "intent.json").read_bytes(), b"Fictional intent")

    def prepare_native(self) -> dict:
        witness = local_namespace.check()
        if not all(witness.get(key) is True for key in (
                "namespace_witness_verified", "namespace_trace_calibrated",
                "namespace_worker_trace_verified")):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        review = recovery.backup_review(self.path, self.revision)
        backup = recovery.execute(review, digest(review), confirmed=True)
        self.assertEqual(backup["status"], "verified_backup", backup)
        restore = recovery.restore_review(self.workspace, backup["backup_anchor"])
        restored = recovery.execute(restore, digest(restore), confirmed=True)
        self.assertEqual(restored["status"], "verified_restore", restored)
        return self.request(backup["backup_anchor"], restored["restore_anchor"])

    def test_native_forward_partial_inverse_reconciliation_and_idempotence(self) -> None:
        original = self.snapshot(self.copy)
        request = self.prepare_native()
        backup = self.snapshot(self.root / "backup")
        restored = self.root / "restore"
        before = self.snapshot(restored)
        preview = command.run(request)
        self.assertEqual(preview["status"], "preview")
        self.assertFalse((self.root / move.JOURNAL).exists())
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request, "0" * 64, confirmed=True)
        self.assertFalse((self.root / move.JOURNAL).exists())
        approval = preview["approval_digest"]
        result = command.run(request, approval, confirmed=True)
        self.assertEqual(result["status"], "verified_forward", result)
        self.assertFalse(result["source_writes"])
        for old, new in request["moves"]:
            self.assertFalse((restored / old).exists())
            self.assertEqual(self.snapshot(restored)[new], before[old])
        self.assertTrue((self.root / move.JOURNAL / move.FORWARD_DONE).is_file())
        # A fresh process cannot replay forward. Simulate an inverse that
        # completed its last ordered rename but had no terminal receipt.
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request, approval, confirmed=True)
        old, new = request["moves"][-1]
        (restored / new).rename(restored / old)
        # Rollback no longer has access to input or the application database.
        offline = self.workspace / "offline-copy"
        self.copy.rename(offline)
        (self.workspace / ".docrefactor").rename(self.workspace / "offline-state")
        rollback = command.rollback_request(self.workspace, approval)
        choice = command.run(rollback)
        restored_result = command.run(rollback, choice["approval_digest"], confirmed=True)
        self.assertEqual(restored_result["status"], "verified_rollback", restored_result)
        self.assertEqual(self.snapshot(restored), before)
        self.assertEqual(self.snapshot(offline), original)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        self.assertTrue((self.root / move.JOURNAL / move.ROLLBACK_DONE).is_file())
        repeated = command.run(rollback)
        self.assertEqual(command.run(rollback, repeated["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(restored), before)

    def test_native_changed_target_blocks_before_intent(self) -> None:
        request = self.prepare_native()
        preview = command.run(request)
        restored = self.root / "restore"
        target = restored / request["moves"][0][1]
        target.write_bytes(b"Intervening fictional file")
        before = self.snapshot(restored)
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request, preview["approval_digest"], confirmed=True)
        self.assertFalse((self.root / move.JOURNAL).exists())
        self.assertEqual(self.snapshot(restored), before)


if __name__ == "__main__":
    unittest.main()

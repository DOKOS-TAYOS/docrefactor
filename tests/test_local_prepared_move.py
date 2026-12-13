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
import local_prepared_status as status
import local_mvp_report as mvp_report
import prepared_move_worker as move
import prepared_dependencies as dependencies
from docrefactor import local_namespace, plans, versions
from docrefactor.core import AuditError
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
        self.saved_id = saved["id"]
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

    def test_mvp_report_projection_requires_full_native_prefix(self) -> None:
        # Deterministic projection test only; no native evidence fabricated
        # or returned by the product from this synthetic in-memory envelope.
        review = recovery.backup_review(self.path, self.revision)
        request = self.request()
        binding = {"request": request}
        approval = digest(binding)
        files, _, _ = recovery.worker.inventory(review["rows"])
        record = {"review": review, "entries": {path: {"sha256": "a" * 64} for path in files}}
        preview = {"status": "preview", "action": "rollback",
                   "forward_approval": approval, "source_writes": False,
                   "supported_reference_preservation_verified": True,
                   "approval_digest": digest([move.PROFILE, "rollback", approval,
                                              len(request["moves"]), request["code_digest"]])}
        projected = mvp_report.project(binding, record, preview, approval)
        self.assertEqual(projected["file_count"], 2)
        self.assertEqual(projected["moved_count"], 2)
        self.assertEqual(projected["omitted_count"], 0)
        self.assertFalse(projected["execution_authorized"])
        for prefix in (0, 1):
            partial = {**preview, "approval_digest": digest([move.PROFILE, "rollback", approval,
                                                            prefix, request["code_digest"]])}
            with self.assertRaisesRegex(RuntimeError, "full_forward_state_unconfirmed"):
                mvp_report.project(binding, record, partial, approval)
        with self.assertRaisesRegex(RuntimeError, "full_forward_state_unconfirmed"):
            mvp_report.project(binding, record, preview, "0" * 64)
        with patch.object(command, "run") as run:
            with self.assertRaises(RuntimeError):
                mvp_report.inspect(self.workspace, "invalid")
            run.assert_not_called()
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
        # A forward receipt does not prove that the complete tree still exists.
        with self.assertRaisesRegex(RuntimeError, "full_forward_state_unconfirmed"):
            mvp_report.inspect(self.workspace, approval)
        # Rollback no longer has access to input or the application database.
        offline = self.workspace / "offline-copy"
        self.copy.rename(offline)
        (self.workspace / ".docrefactor").rename(self.workspace / "offline-state")
        rollback = command.rollback_request(self.workspace, approval)
        diagnostics = status.inspect_workspace(self.workspace, approval)
        self.assertEqual(diagnostics["artifact_state"], "forward_receipt_present")
        self.assertTrue(diagnostics["rollback_preview_verified"], diagnostics)
        self.assertFalse(diagnostics["execution_authorized"])
        restored_result = command.run(rollback, diagnostics["rollback_approval_digest"], confirmed=True)
        self.assertEqual(restored_result["status"], "verified_rollback", restored_result)
        self.assertEqual(self.snapshot(restored), before)
        self.assertEqual(self.snapshot(offline), original)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        self.assertTrue((self.root / move.JOURNAL / move.ROLLBACK_DONE).is_file())
        repeated = command.run(rollback)
        self.assertEqual(command.run(rollback, repeated["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(restored), before)

    def _duplicate_plan(self, *, linked: bool = False) -> dict:
        (self.copy / "second.txt").write_bytes((self.copy / "first.txt").read_bytes())
        if linked:
            (self.copy / "guide.md").write_bytes(b"[Archived](second.txt)\n")
        self.scan = scan(self.cfg)["scan_id"]
        key = source_id(self.cfg.roots[0])
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "previous_id": self.saved_id, "manual_moves": [
                    item_id(key, "second.txt") + "=nested/second.txt"],
                "duplicate_keep_item_id": item_id(key, "first.txt"),
                "confirm_duplicate_read": True}
        proposal = plans.preview(self.cfg, [], **args)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = saved["revision_digest"]
        return saved

    def test_duplicate_binding_and_exact_comparison(self) -> None:
        saved = self._duplicate_plan()
        review = recovery.backup_review(self.path, self.revision)
        binding = review["duplicate_retirement"]
        self.assertEqual(binding["comparison_digest"],
                         saved["duplicate_retirement"]["comparison_digest"])
        request = self.request()
        self.assertEqual(request["duplicate_retirement"], binding)
        members = move.duplicate_paths(review, request["moves"], ["first.txt", "second.txt"])
        self.assertEqual(members, {"first.txt", "second.txt"})
        raw = (self.copy / "first.txt").read_bytes()
        move.verify_duplicate(review, {path: raw for path in members})
        with self.assertRaisesRegex(RuntimeError, "duplicate_equality_changed"):
            move.verify_duplicate(review, {"first.txt": raw, "second.txt": b"x" * len(raw)})
        with self.assertRaisesRegex(RuntimeError, "duplicate_comparison_changed"):
            move.verify_duplicate(review, {path: b"x" * len(raw) for path in members})
        with self.assertRaisesRegex(RuntimeError, "duplicate_binding_invalid"):
            move.duplicate_paths(review, [["first.txt", "nested/first.txt"]],
                                 ["first.txt", "second.txt"])
        self.assertFalse(self.root.exists())

    def test_native_duplicate_archive_and_offline_inverse(self) -> None:
        self._duplicate_plan()
        original = self.snapshot(self.copy)
        request = self.prepare_native()
        before = self.snapshot(self.root / "restore")
        backup = self.snapshot(self.root / "backup")
        preview = command.run(request)
        self.assertTrue(preview["restored_duplicate_equality_verified"])
        approval = preview["approval_digest"]
        result = command.run(request, approval, confirmed=True)
        self.assertEqual(result["status"], "verified_forward")
        after = self.snapshot(self.root / "restore")
        self.assertEqual(after["first.txt"], before["first.txt"])
        self.assertEqual(after["nested/second.txt"], before["second.txt"])
        self.assertNotIn("second.txt", after)
        offline = self.workspace / "offline-copy"
        self.copy.rename(offline)
        (self.workspace / ".docrefactor").rename(self.workspace / "offline-state")
        rollback = command.rollback_request(self.workspace, approval)
        choice = command.run(rollback)
        self.assertEqual(command.run(rollback, choice["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(self.root / "restore"), before)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        self.assertEqual(self.snapshot(offline), original)

    def test_native_duplicate_incoming_reference_refused(self) -> None:
        self._duplicate_plan(linked=True)
        request = self.prepare_native()
        before = self.snapshot(self.root / "restore")
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request)
        self.assertEqual(self.snapshot(self.root / "restore"), before)
        self.assertFalse((self.root / move.JOURNAL).exists())

    def _version_plan(self, *, linked: bool = False) -> dict:
        names = ["design_v1.txt", "design_v2.txt", "design_v3.txt"]
        for name, raw in zip(names, (b"Earlier design.\n", b"Selected design.\n",
                                     b"Different draft.\n")):
            (self.copy / name).write_bytes(raw)
        if linked:
            (self.copy / "guide.md").write_bytes(b"[Older](design_v1.txt)\n")
        self.scan = scan(self.cfg)["scan_id"]
        key = source_id(self.cfg.roots[0])
        first, keep, third = (item_id(key, name) for name in names)
        family = versions.candidates(self.cfg, keep)
        designated = versions.designate(self.cfg, keep, keep, family["approval_digest"],
                                        confirmed=True)
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "previous_id": self.saved_id, "manual_moves": [
                    first + "=nested/design_v1.txt", third + "=empty/design_v3.txt"],
                "version_retirement": {"keep_item_id": keep,
                                       "designation_id": designated["designation"]["id"],
                                       "family_digest": designated["family_digest"]}}
        proposal = plans.preview(self.cfg, [], **args)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = saved["revision_digest"]
        return saved

    def test_version_binding_and_offline_family_reconstruction(self) -> None:
        saved = self._version_plan()
        review = recovery.backup_review(self.path, self.revision)
        binding = review["version_retirement"]
        self.assertEqual(binding["family_digest"], saved["version_retirement"]["family_digest"])
        request = self.request()
        self.assertEqual(request["version_retirement"], binding)
        move.verify_version(review, request["moves"], review["rows"])
        with self.assertRaisesRegex(RuntimeError, "version_binding_invalid"):
            move.verify_version(review, [["design_v2.txt", "empty/design_v2.txt"]], review["rows"])
        with self.assertRaisesRegex(RuntimeError, "version_binding_invalid"):
            move.verify_version(review, [["first.txt", "empty/first.txt"]], review["rows"])
        changed = {**review, "version_retirement": {**binding, "family_digest": "0" * 64}}
        with self.assertRaisesRegex(RuntimeError, "version_family_changed"):
            move.verify_version(changed, request["moves"], review["rows"])
        with self.assertRaisesRegex(RuntimeError, "version_family_changed"):
            move.verify_version(review, request["moves"], [
                {**row, "mtime_ns": row["mtime_ns"] + 1}
                if row["relative_path"] == "design_v2.txt" else row for row in review["rows"]])
        self.assertFalse(self.root.exists())

    def test_version_designation_change_blocks_before_dispatch(self) -> None:
        self._version_plan()
        request = self.request()
        key = source_id(self.cfg.roots[0])
        keep = item_id(key, "design_v2.txt")
        family = versions.candidates(self.cfg, keep)
        versions.designate(self.cfg, keep, item_id(key, "design_v1.txt"),
                           family["approval_digest"], confirmed=True)
        with patch.object(command, "_dispatch") as dispatch:
            with self.assertRaises(AuditError):
                command.run(request)
            dispatch.assert_not_called()
        self.assertFalse(self.root.exists())

    def test_native_version_archive_and_offline_inverse(self) -> None:
        self._version_plan()
        original = self.snapshot(self.copy)
        request = self.prepare_native()
        before = self.snapshot(self.root / "restore")
        backup = self.snapshot(self.root / "backup")
        preview = command.run(request)
        self.assertTrue(preview["version_archival_bound"])
        self.assertFalse(preview["version_lineage_verified"])
        approval = preview["approval_digest"]
        result = command.run(request, approval, confirmed=True)
        self.assertEqual(result["status"], "verified_forward")
        after = self.snapshot(self.root / "restore")
        self.assertEqual(after["design_v2.txt"], before["design_v2.txt"])
        for old, new in request["moves"]:
            self.assertNotIn(old, after)
            self.assertEqual(after[new], before[old])
        offline = self.workspace / "offline-copy"
        self.copy.rename(offline)
        (self.workspace / ".docrefactor").rename(self.workspace / "offline-state")
        rollback = command.rollback_request(self.workspace, approval)
        choice = command.run(rollback)
        self.assertEqual(command.run(rollback, choice["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(self.root / "restore"), before)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        self.assertEqual(self.snapshot(offline), original)

    def test_native_version_incoming_reference_refused(self) -> None:
        self._version_plan(linked=True)
        request = self.prepare_native()
        before = self.snapshot(self.root / "restore")
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request)
        self.assertEqual(self.snapshot(self.root / "restore"), before)
        self.assertFalse((self.root / move.JOURNAL).exists())

    def _markdown_plan(self, *, preserve: bool) -> None:
        (self.copy / "first.txt").write_text("Información técnica y revisión.\n", encoding="utf-8")
        (self.copy / "nested/guide.md").write_text(
            "# Guía\n\n- [Información](../first.txt)\n", encoding="utf-8")
        self.scan = scan(self.cfg)["scan_id"]
        key = source_id(self.cfg.roots[0])
        old, new = (("nested/guide.md", "empty/guide.md") if preserve
                    else ("first.txt", "nested/renamed.txt"))
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "previous_id": self.saved_id, "manual_moves": [
                    item_id(key, old) + "=" + new,
                    item_id(key, "second.txt") + "=nested/second.txt"]}
        proposal = plans.preview(self.cfg, [], **args)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = saved["revision_digest"]

    def test_native_markdown_preserves_relative_reference_and_inverse(self) -> None:
        self._markdown_plan(preserve=True)
        request = self.prepare_native()
        original = self.snapshot(self.copy)
        restored = self.root / "restore"
        before = self.snapshot(restored)
        approval = command.run(request)["approval_digest"]
        result = command.run(request, approval, confirmed=True)
        self.assertEqual(result["status"], "verified_forward")
        self.assertTrue(result["supported_reference_preservation_verified"])
        guide = restored / "empty/guide.md"
        self.assertEqual(guide.read_bytes(), before["nested/guide.md"][0])
        self.assertTrue((guide.parent / "../first.txt").samefile(restored / "first.txt"))
        rollback = command.rollback_request(self.workspace, approval)
        choice = command.run(rollback)
        self.assertEqual(command.run(rollback, choice["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(restored), before)
        self.assertEqual(self.snapshot(self.copy), original)

    def test_native_mvp_collection_report_and_inverse(self) -> None:
        # Use the same generated profile an operator can create, without
        # bypassing the manual plan, backup, restore or forward approvals.
        import json

        self.workspace = self.workspace.parent / "fictional-materialization"
        initialize(self.workspace, synthetic=True, materialization=True)
        self.copy = self.workspace / "copy"
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]
        self.root = self.workspace / "prepared-recovery"
        manifest = json.loads((self.workspace / "manifest.json").read_text(encoding="utf-8"))
        pairs = manifest["example_manual_moves"]
        key = source_id(self.cfg.roots[0])
        args = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan,
                "manual_moves": [item_id(key, old) + "=" + new for old, new in pairs]}
        proposal = plans.preview(self.cfg, [], **args)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **args)
        self.revision = saved["revision_digest"]
        original = self.snapshot(self.copy)
        request = self.prepare_native()
        backup = self.snapshot(self.root / "backup")
        before = self.snapshot(self.root / "restore")
        approval = command.run(request)["approval_digest"]
        self.assertEqual(command.run(request, approval, confirmed=True)["status"], "verified_forward")
        observed = mvp_report.inspect(self.workspace, approval)
        self.assertEqual(observed["status"], "verified_materialized_collection")
        self.assertEqual(observed["file_count"], 18)
        self.assertEqual(observed["moved_count"], 2)
        self.assertEqual(observed["unchanged_count"], 16)
        self.assertEqual(observed["omitted_count"], 0)
        self.assertEqual(observed["deleted_count"], 0)
        self.assertFalse(observed["source_reverified"])
        self.assertEqual({row["source"]: row["destination"] for row in observed["files"]},
                         {path: dict(pairs).get(path, path) for path in original})
        after = self.snapshot(self.root / "restore")
        self.assertEqual(set(after), {dict(pairs).get(path, path) for path in original})
        for row in observed["files"]:
            self.assertEqual(after[row["destination"]], before[row["source"]])
        self.assertEqual(self.snapshot(self.copy), original)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        # The authenticated receipt reader rejects a wrong anchor with
        # ValueError, which the report CLI already handles as blocked.
        with self.assertRaisesRegex(ValueError, "^backup_anchor_mismatch$"):
            mvp_report.inspect(self.workspace, "0" * 64)
        self.assertEqual(self.snapshot(self.root / "restore"), after)
        self.assertEqual(self.snapshot(self.copy), original)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        rollback = command.rollback_request(self.workspace, approval)
        choice = command.run(rollback)
        self.assertEqual(command.run(rollback, choice["approval_digest"], confirmed=True)["status"],
                         "verified_rollback")
        self.assertEqual(self.snapshot(self.root / "restore"), before)
        self.assertEqual(self.snapshot(self.copy), original)
        self.assertEqual(self.snapshot(self.root / "backup"), backup)
        with self.assertRaisesRegex(RuntimeError, "^prepared_move_forward_completion_unconfirmed$"):
            mvp_report.inspect(self.workspace, approval)

    def test_native_markdown_changed_reference_refused(self) -> None:
        self._markdown_plan(preserve=False)
        request = self.prepare_native()
        before = self.snapshot(self.root / "restore")
        with self.assertRaisesRegex(RuntimeError, "native_phase_unconfirmed"):
            command.run(request)
        self.assertFalse((self.root / move.JOURNAL).exists())
        self.assertEqual(self.snapshot(self.root / "restore"), before)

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



class DependencyGrammarTests(unittest.TestCase):
    def test_utf8_and_markdown_subset(self) -> None:
        self.assertEqual(dependencies.references("plain.txt", "Información útil. ¿Sí?\n".encode()), [])
        self.assertEqual(dependencies.references("guide.md", "# Guía\n\n- [Documento](nested/a.txt)\n".encode()),
                         ["nested/a.txt"])
        for raw in (b"![Image](a.txt)", b"[Ref][id]", b"[id]: a.txt", b"    [Code](a.txt)",
                    b"[X](https://example.test)", b"[X](a.txt#anchor)", b"[X](a%20b.txt)",
                    b"[X](a.txt \"title\")", b"\\[X](a.txt)", b"<a href='a.txt'>X</a>",
                    b"See a.txt", b"\xff", b"Text \xe2\x80\xae", b"---\n"):
            with self.subTest(raw=raw), self.assertRaisesRegex(RuntimeError, "unsupported_dependency_syntax"):
                dependencies.references("guide.md", raw)

    def test_reference_identity_at_every_prefix(self) -> None:
        files = {"a/guide.md": ["../target.txt"], "target.txt": [], "other.txt": []}
        dirs = {".", "a", "b"}
        moves = [["a/guide.md", "b/guide.md"], ["other.txt", "b/other.txt"]]
        self.assertRegex(dependencies.preservation(files, moves, dirs), r"^[0-9a-f]{64}$")
        with self.assertRaisesRegex(RuntimeError, "dependency_resolution_changed"):
            dependencies.preservation(files, [["target.txt", "b/target.txt"]], dirs)
        # Both endpoints moving could preserve the final relative link, but
        # the intermediate state would be broken and therefore is refused.
        together = {"a/guide.md": ["target.txt"], "a/target.txt": []}
        with self.assertRaisesRegex(RuntimeError, "dependency_resolution_changed"):
            dependencies.preservation(together, [["a/guide.md", "b/guide.md"],
                                                  ["a/target.txt", "b/target.txt"]], dirs)
        for link, reason in (("../../target.txt", "dependency_outside_scope"),
                             ("missing/../target.txt", "dependency_unresolved"),
                             ("../TARGET.txt", "dependency_unresolved")):
            with self.subTest(link=link), self.assertRaisesRegex(RuntimeError, reason):
                dependencies.preservation({"a/guide.md": [link], "target.txt": []}, [], dirs)


if __name__ == "__main__":
    unittest.main()

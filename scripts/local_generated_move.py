"""Fixed Linux generated restored-replica operation, never a source executor.

Only the confirmed fictional selection is supported. A private intent record
binds the restored inode, exact plan-linked backup and native observations.
Separate workers can reconcile an inverse, but never replay a forward move.
"""
from __future__ import annotations

import ctypes as c
import os
import signal
from contextlib import ExitStack
from pathlib import PurePosixPath

import generated_recovery_roundtrip as recovery
from docrefactor.generated_recovery import source_revision_digest
from docrefactor.generated_recovery_metadata import _EXTENTS, _file_flags, observe_linux_metadata
from docrefactor.generated_recovery_record import digest, encode, restore_confirmation

OLD = "fictional.txt"
NEW = "nested/fictional.txt"
INTENT = "local-move-intent.json"
MAX_INTENT = 16384


def _require(ok: bool, code: str) -> None:
    recovery.require(ok, "local_move_" + code)


def _observe(stack: ExitStack, workspace: int, anchor: str) -> tuple[dict, bool, int, int]:
    selected = recovery._LOCAL_PLAN.get()
    _require(recovery._LOCAL_MOVE.get() and selected is not None
             and selected[0]["source_path"] == OLD and selected[0]["target_path"] == NEW
             and selected[1] is not None, "profile_required")
    _require(set(os.listdir(workspace)) in (
        {"source-offline", "planning", "backup", "restore"},
        {"source-offline", "planning", "backup", "restore", INTENT},
    ), "workspace_changed")
    manifest, backups, backup_id = recovery.verified_backup(stack, workspace, anchor)
    approval = restore_confirmation(anchor, recovery.identity(workspace), backup_id, manifest.digest)
    original = recovery.private_dir(stack, workspace, "source-offline")
    restored = recovery.private_dir(stack, workspace, "restore")
    _require(recovery.identity(original) == dict(manifest.bindings)["source_root"]
             and len({recovery.identity(original), recovery.identity(restored), backup_id}) == 3,
             "root_identity_changed")
    files = recovery.fixture()
    recovery.exact_tree(stack, original, set(files))
    old_parent = restored
    new_parent = recovery.walk_parent(stack, restored, NEW)

    def exists(parent: int, name: str) -> bool:
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True

    old, new = exists(old_parent, OLD), exists(new_parent, PurePosixPath(NEW).name)
    _require(old != new, "name_conflict")
    live = set(files)
    if new:
        live.remove(OLD)
        live.add(NEW)
    recovery.exact_tree(stack, restored, live | {"restored.json"})
    record = recovery.pinned_file(stack, restored, "restored.json")
    recovery.private_file(record)
    expected_record = {"version": 2, "backup": anchor, "approval": approval,
                       "restore": recovery.identity(restored), "manifest": manifest.digest}
    _require(recovery.exact_read(record, os.fstat(record).st_size) == encode(expected_record),
             "restore_record_changed")

    directories = {str(parent) for path in files for parent in PurePosixPath(path).parents}
    directory_ids = {}
    for name in sorted(directories):
        fd = restored if name == "." else recovery.walk_parent(stack, restored, name + "/unused")
        _require(recovery.owned_private_directory(fd)
                 and not (_file_flags(fd) & ~_EXTENTS)
                 and not (os.fstatvfs(fd).f_flag & os.ST_RDONLY)
                 and os.access(".", os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True),
                 "directory_rights_unconfirmed")
        directory_ids[name] = recovery.identity(fd)
    entries = {entry.relative_path: entry for entry in manifest.entries}
    revisions = {}
    for name, (raw, metadata) in sorted(files.items()):
        source_parent = recovery.walk_parent(stack, original, name)
        source = recovery.pinned_file(stack, source_parent, PurePosixPath(name).name)
        recovery.assert_native(source, raw, metadata)
        _require(source_revision_digest(os.fstat(source)) == entries[name].source_revision,
                 "offline_source_changed")
        current_name = NEW if name == OLD and new else name
        parent = recovery.walk_parent(stack, restored, current_name)
        leaf = PurePosixPath(current_name).name
        current = recovery.pinned_file(stack, parent, leaf)
        recovery.assert_native(current, raw, metadata)
        info = os.fstat(current)
        observation = observe_linux_metadata(current)
        _require(observation.metadata == metadata and not observation.blockers
                 and os.access(leaf, os.R_OK, dir_fd=parent, effective_ids=True, follow_symlinks=False),
                 "native_metadata_or_rights_unconfirmed")
        _require(len({(os.fstat(fd).st_dev, os.fstat(fd).st_ino)
                      for fd in (source, current, backups[name][0])}) == 3,
                 "recovery_alias")
        # A rename changes ctime on the moving inode. All other file revisions
        # and the restored directory identities must remain exact.
        revisions[name] = ([info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                            info.st_uid, info.st_gid, info.st_size, info.st_mtime_ns]
                           if name == OLD else source_revision_digest(info))
    return {
        "profile": "fixed-local-restored-copy-move-v1",
        "workspace": recovery.identity(workspace), "principal": recovery.principal(),
        "manifest": manifest.digest, "backup": anchor, "restore": expected_record,
        "restore_record_revision": source_revision_digest(os.fstat(record)),
        "plan_revision": selected[1], "selection": selected[0]["selection_digest"],
        "source": OLD, "target": NEW, "directories": directory_ids, "files": revisions,
    }, new, old_parent, new_parent


def review(workspace: int, anchor: str) -> str:
    recovery.absent(workspace, INTENT)
    with ExitStack() as stack:
        binding, moved, _, _ = _observe(stack, workspace, anchor)
        _require(not moved, "initial_state_changed")
        return digest(binding)


def _intent(stack: ExitStack, workspace: int, binding: dict, approval: str, *, create: bool) -> None:
    _require(digest(binding) == approval, "approval_changed")
    raw = encode({"binding": binding, "approval": approval})
    _require(len(raw) <= MAX_INTENT, "intent_limit")
    if create:
        fd = recovery.new_file(stack, workspace, INTENT)
        recovery.write_all(fd, raw)
        os.fsync(fd)
        os.fsync(workspace)
    current = recovery.pinned_file(stack, workspace, INTENT)
    recovery.private_file(current)
    _require(recovery.exact_read(current, len(raw)) == raw, "intent_changed")


def _rename(source: int, old: str, target: int, new: str, *, interrupt: bool = False) -> None:
    # Descriptor-relative exclusive native rename, never overwrite or fallback.
    rename = getattr(c.CDLL(None, use_errno=True), "renameat2", None)
    _require(rename is not None, "exclusive_rename_unsupported")
    rename.argtypes = [c.c_int, c.c_char_p, c.c_int, c.c_char_p, c.c_uint]
    rename.restype = c.c_int
    if rename(source, old.encode("ascii"), target, new.encode("ascii"), 1):
        raise OSError(c.get_errno(), "local_move_exclusive_rename_failed")
    if interrupt:
        os.kill(os.getpid(), signal.SIGKILL)
        raise RuntimeError("local_move_interrupt_not_observed")
    os.fsync(source)
    os.fsync(target)


def check(workspace: int, anchor: str, approval: str, *, moved: bool) -> None:
    with ExitStack() as stack:
        binding, observed, _, _ = _observe(stack, workspace, anchor)
        _intent(stack, workspace, binding, approval, create=False)
        _require(observed == moved, "postcondition_changed")


def operate(workspace: int, anchor: str, approval: str, *, inverse: bool,
            interrupt: str | None = None) -> None:
    _require(interrupt is None or
             (interrupt in {"intent", "forward", "inverse"} and
              interrupt == recovery._LOCAL_INTERRUPT.get() and
              inverse == (interrupt == "inverse")), "interrupt_invalid")
    with ExitStack() as stack:
        binding, moved, _, _ = _observe(stack, workspace, anchor)
        _require(inverse or not moved, "forward_replay_refused")
        _intent(stack, workspace, binding, approval, create=not inverse)
        # Re-observe after durable intent and use the exact pinned parents.
        current, state, old_parent, new_parent = _observe(stack, workspace, anchor)
        _require(current == binding and state == moved, "precondition_changed")
        if interrupt == "intent":
            os.kill(os.getpid(), signal.SIGKILL)
            raise RuntimeError("local_move_interrupt_not_observed")
        if inverse:
            _require(interrupt is None or moved, "interrupt_state_invalid")
            if moved:
                _rename(new_parent, PurePosixPath(NEW).name, old_parent, OLD,
                        interrupt=interrupt == "inverse")
            else:
                # A prior inverse may have died before flushing either parent.
                os.fsync(old_parent)
                os.fsync(new_parent)
        else:
            _rename(old_parent, OLD, new_parent, PurePosixPath(NEW).name,
                    interrupt=interrupt == "forward")
    check(workspace, anchor, approval, moved=not inverse)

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


def _observed_prefix(moves: list[list[str]], parents: list[tuple[int, int]]) -> int:
    """Observe actual names; ambiguous or out-of-order states never admit an inverse."""
    def exists(parent: int, name: str) -> bool:
        try:
            os.stat(name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return False
        return True

    states = []
    for (old, new), (left, right) in zip(moves, parents, strict=True):
        original_exists = exists(left, PurePosixPath(old).name)
        target_exists = exists(right, PurePosixPath(new).name)
        _require(original_exists != target_exists, "name_conflict")
        states.append(target_exists)
    prefix = sum(states)
    _require(states == [True] * prefix + [False] * (len(moves) - prefix), "prefix_conflict")
    return prefix


def _observe(stack: ExitStack, workspace: int, anchor: str) -> tuple[dict, int, list[tuple[int, int]]]:
    selected = recovery._LOCAL_PLAN.get()
    _require(recovery._LOCAL_MOVE.get() and selected is not None
             and selected[1] is not None, "profile_required")
    from local_generated_plan import checked_selection

    selection = checked_selection(selected[0])
    old, new = selection["source_path"], selection["target_path"]
    moves = selection.get("moves", [[old, new]])
    if selection.get("origin_plan_digest") is not None:
        _require(len(moves) == 1 and recovery._LOCAL_INTERRUPT.get() is None, "selection_changed")
    else:
        _require(moves in ([[OLD, NEW]], [[OLD, NEW], ["empty.txt", "nested/empty.txt"]]),
                 "selection_changed")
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
    parents = [(recovery.walk_parent(stack, restored, old),
                recovery.walk_parent(stack, restored, new)) for old, new in moves]

    prefix = _observed_prefix(moves, parents)
    live = set(files)
    for old, new in moves[:prefix]:
        live.remove(old)
        live.add(new)
    relocated = dict(moves[:prefix])
    moving = dict(moves)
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
        current_name = relocated.get(name, name)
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
                           if name in moving else source_revision_digest(info))
    binding = {
        "profile": "fixed-local-restored-copy-move-v1",
        "workspace": recovery.identity(workspace), "principal": recovery.principal(),
        "manifest": manifest.digest, "backup": anchor, "restore": expected_record,
        "restore_record_revision": source_revision_digest(os.fstat(record)),
        "plan_revision": selected[1], "selection": selected[0]["selection_digest"],
        "source": selection["source_path"], "target": selection["target_path"],
        "directories": directory_ids, "files": revisions,
    }
    if len(moves) > 1:
        binding.update(profile="fixed-local-restored-copy-batch-v1", moves=moves)
    return binding, prefix, parents


def review(workspace: int, anchor: str) -> str:
    recovery.absent(workspace, INTENT)
    with ExitStack() as stack:
        binding, moved, _ = _observe(stack, workspace, anchor)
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


def check(workspace: int, anchor: str, approval: str, *, moved: bool,
          partial: bool = False) -> None:
    with ExitStack() as stack:
        binding, observed, parents = _observe(stack, workspace, anchor)
        _intent(stack, workspace, binding, approval, create=False)
        _require(not partial or (len(parents) == 2 and moved), "partial_check_invalid")
        expected = 1 if partial else len(parents) if moved else 0
        _require(observed == expected, "postcondition_changed")


def operate(workspace: int, anchor: str, approval: str, *, inverse: bool,
            interrupt: str | None = None) -> None:
    _require(interrupt is None or
             (interrupt in {"intent", "forward", "forward-last", "inverse", "inverse-last"} and
              interrupt == recovery._LOCAL_INTERRUPT.get() and
              inverse == (interrupt in {"inverse", "inverse-last"})), "interrupt_invalid")
    with ExitStack() as stack:
        binding, prefix, parents = _observe(stack, workspace, anchor)
        moves = binding.get("moves", [[binding["source"], binding["target"]]])
        _require(len(moves) == 2 or interrupt not in {"forward-last", "inverse-last"},
                 "batch_interrupt_invalid")
        _require(inverse or prefix == 0, "forward_replay_refused")
        _intent(stack, workspace, binding, approval, create=not inverse)
        if interrupt == "intent":
            current, state, _ = _observe(stack, workspace, anchor)
            _require(current == binding and state == prefix, "precondition_changed")
            os.kill(os.getpid(), signal.SIGKILL)
            raise RuntimeError("local_move_interrupt_not_observed")
        indices = range(prefix - 1, -1, -1) if inverse else range(len(moves))
        _require(interrupt not in {"inverse", "inverse-last"} or prefix == len(moves),
                 "interrupt_state_invalid")
        # A forward phase can only start from prefix zero with fresh intent.
        # Each inverse only removes the last completed operation in the prefix.
        for index in indices:
            with ExitStack() as step:
                current, state, pinned = _observe(step, workspace, anchor)
                _intent(step, workspace, current, approval, create=False)
                _require(current == binding and state == (index + 1 if inverse else index),
                         "precondition_changed")
                left, right = pinned[index]
                old, new = (PurePosixPath(p).name for p in moves[index])
                if inverse:
                    kill = ((interrupt == "inverse" and index == len(moves) - 1)
                            or (interrupt == "inverse-last" and index == 0))
                    _rename(right, new, left, old, interrupt=kill)
                else:
                    kill = ((interrupt == "forward" and index == 0)
                            or (interrupt == "forward-last" and index == len(moves) - 1))
                    _rename(left, old, right, new, interrupt=kill)
                after, state, _ = _observe(step, workspace, anchor)
                _require(after == binding and state == (index if inverse else index + 1),
                         "postcondition_changed")
        if inverse:
            # Even an already restored prefix may have lost its final flush.
            current, state, pinned = _observe(stack, workspace, anchor)
            _require(current == binding and state == 0, "postcondition_changed")
            for left, right in pinned:
                os.fsync(left)
                os.fsync(right)
    check(workspace, anchor, approval, moved=not inverse)

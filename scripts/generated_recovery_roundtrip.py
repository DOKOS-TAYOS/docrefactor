"""Bounded multi-file generated-only Linux backup/restore experiment.

CI-only fixed fixture. No configurable source, product API or recovery authority.
Separate processes carry exact preview/commit digests through the trusted runner.
"""
from __future__ import annotations

import ctypes as c
import errno
import hashlib
import os
import select
import signal
import stat
import struct
import subprocess
import sys
import time
from collections.abc import Callable
from contextlib import ExitStack
from contextvars import ContextVar
from pathlib import Path, PurePosixPath
from unittest.mock import patch

from docrefactor.core import AuditError, Config
from docrefactor.generated_recovery import (
    BINDINGS, PHASE_SECONDS, GeneratedEntry, GeneratedManifest, build_manifest,
    check_manifest_binding, directory_identity_digest, observe_source_handle,
    source_revision_digest,
)
from docrefactor.generated_recovery_metadata import (
    ACL_NAME, LinuxRecoveryMetadata, _EXTENTS, _file_flags, observe_linux_metadata,
)
from docrefactor.generated_recovery_record import (
    MAX_RECORD_BYTES, decode_verified_record, digest, encode, generated_fixture_files,
    manifest_from_payload, manifest_payload, restore_confirmation, sha,
)
from docrefactor.generated_recovery_scope import _mount_id, minimum_copy_space
from generated_recovery_probe import (
    DATA, NAME, MTIME, expected_metadata, open_dir, owned_private_directory,
    require,
)

MAX_RECORD = MAX_RECORD_BYTES
CHUNK = 64 * 1024
_LOCAL_ROOT: ContextVar[Path | None] = ContextVar("local_generated_root", default=None)
_LOCAL_PLAN: ContextVar[tuple[dict, str | None] | None] = ContextVar("local_generated_plan", default=None)
_LOCAL_MOVE: ContextVar[bool] = ContextVar("local_move_profile", default=False)
_LOCAL_INTERRUPT: ContextVar[str | None] = ContextVar("local_interrupt_point", default=None)
LOCAL_MOVE_PHASES = frozenset({"move-review", "move-forward", "move-check-forward",
                               "move-inverse", "move-check-inverse"})
LOCAL_PHASES = frozenset({"prepare", "preview", "backup", "verify-backup", "restore-preview",
                          "restore", "check-restored", "check-offline-source"})


def l3_profile() -> bool:
    selected = os.environ.get("DOCREFACTOR_L3_REPLICA", "0")
    require(_LOCAL_ROOT.get() is None or selected == "0", "local_replica_unsupported")
    require(selected in {"0", "1"}, "invalid_replica_profile")
    if selected == "1":
        require(os.environ.get("GITHUB_ACTIONS") == "true"
                and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1",
                "replica_profile_hosted_ci_only")
    return selected == "1"


def local_metadata() -> LinuxRecoveryMetadata:
    # Single-ID rootless namespaces cannot reconstruct the hosted fixture's
    # different named UID. Use a mapped named group, never cross-UID coverage.
    undefined = 0xFFFFFFFF
    acl = struct.pack("<I", 2) + b"".join(
        struct.pack("<HHI", *entry)
        for entry in ((1, 6, undefined), (4, 0, undefined), (8, 4, os.getegid()),
                      (16, 4, undefined), (32, 0, undefined))
    )
    return LinuxRecoveryMetadata(os.geteuid(), os.getegid(), 0o640, MTIME, acl)


def record_profile() -> str:
    if _LOCAL_PLAN.get() is not None:
        return "fixed-linux-local-manual-plan-generated-only"
    return ("fixed-linux-local-generated-only" if _LOCAL_ROOT.get() is not None
            else "fixed-linux-generated-only")


def binding_profile() -> str:
    return ("fixed-generated-local-linux-v1" if _LOCAL_ROOT.get() is not None
            else "fixed-generated-runner-v2")


def fixture() -> dict[str, tuple[bytes, LinuxRecoveryMetadata]]:
    named = local_metadata() if _LOCAL_ROOT.get() is not None else expected_metadata()
    plain = LinuxRecoveryMetadata(named.uid, named.gid, 0o600, named.mtime_ns + 101, None)
    if l3_profile():
        from docrefactor.demo import FIXTURE

        return {path: (value.encode("utf-8"), plain) for path, value in FIXTURE.items()}
    return {path: (data, named if path in {NAME, "nested/second.txt"} else plain)
            for path, data in generated_fixture_files(
                DATA, boundary=os.environ.get('DOCREFACTOR_L2_BOUNDARY') == '1').items()}


def set_metadata(fd: int, metadata: LinuxRecoveryMetadata) -> None:
    info = os.fstat(fd)
    if (info.st_uid, info.st_gid) != (metadata.uid, metadata.gid):
        os.fchown(fd, metadata.uid, metadata.gid)
    os.fchmod(fd, metadata.mode)
    if metadata.access_acl is None:
        require(not os.listxattr(fd), "unexpected_inherited_acl")
    else:
        os.setxattr(fd, ACL_NAME, metadata.access_acl)
    os.utime(fd, ns=(metadata.mtime_ns, metadata.mtime_ns))
    os.fsync(fd)


def assert_native(fd: int, expected: bytes, metadata: LinuxRecoveryMetadata) -> None:
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_size == len(expected), "fixture_file_changed")
    require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_mtime_ns)
            == (metadata.uid, metadata.gid, metadata.mode, metadata.mtime_ns),
            "fixture_metadata_changed")
    names = os.listxattr(fd)
    require(names == ([] if metadata.access_acl is None else [ACL_NAME]), "fixture_acl_changed")
    if metadata.access_acl is not None:
        require(os.getxattr(fd, ACL_NAME) == metadata.access_acl, "fixture_acl_changed")
    require(matches_data(fd, expected), "fixture_bytes_changed")


def matches_data(fd: int, expected: bytes) -> bool:
    if os.fstat(fd).st_size != len(expected):
        return False
    for offset in range(0, len(expected), CHUNK):
        piece = expected[offset:offset + CHUNK]
        if os.pread(fd, len(piece), offset) != piece:
            return False
    return not os.pread(fd, 1, len(expected))


def identity(fd: int) -> str:
    return directory_identity_digest(os.fstat(fd))


def absent(parent: int, name: str) -> None:
    try:
        os.stat(name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return
    raise RuntimeError("destination_exists")


def private_dir(stack: ExitStack, parent: int, name: str, *, create: bool = False) -> int:
    if create:
        os.mkdir(name, 0o700, dir_fd=parent)
    fd = open_dir(stack, name, parent)
    require(owned_private_directory(fd) and _mount_id(fd) == _mount_id(parent),
            "destination_not_private_or_disjoint")
    return fd


def pinned_file(stack: ExitStack, parent: int, name: str) -> int:
    pin = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=parent)
    stack.callback(os.close, pin)
    info = os.fstat(pin)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and _mount_id(pin) == _mount_id(parent), "file_not_single_link_regular")
    fd = os.open(f"/proc/self/fd/{pin}", os.O_RDONLY | os.O_CLOEXEC)
    stack.callback(os.close, fd)
    require(source_revision_digest(os.fstat(fd)) == source_revision_digest(info)
            and _mount_id(fd) == _mount_id(parent), "pinned_file_changed")
    return fd


def new_file(stack: ExitStack, parent: int, name: str) -> int:
    fd = os.open(name, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=parent)
    stack.callback(os.close, fd)
    private_file(fd)
    return fd


def private_file(fd: int) -> None:
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600
            and not os.listxattr(fd), "private_file_required")


def exact_read(fd: int, size: int) -> bytes:
    require(0 <= size <= MAX_RECORD and os.fstat(fd).st_size == size, "record_size_invalid")
    raw = os.pread(fd, size + 1, 0)
    require(len(raw) == size, "record_short_read")
    return raw


def write_all(fd: int, raw: bytes) -> None:
    pending = memoryview(raw)
    while pending:
        size = os.write(fd, pending)
        require(size > 0, "short_write")
        pending = pending[size:]


def metadata_record(metadata: LinuxRecoveryMetadata) -> dict[str, object]:
    return {"uid": metadata.uid, "gid": metadata.gid, "mode": metadata.mode,
            "mtime_ns": metadata.mtime_ns,
            "access_acl": None if metadata.access_acl is None else metadata.access_acl.hex()}


def metadata_from_record(record: dict[str, object],
                         expected: LinuxRecoveryMetadata) -> LinuxRecoveryMetadata:
    require(record == metadata_record(expected), "manifest_metadata_changed")
    acl = record["access_acl"]
    return LinuxRecoveryMetadata(int(record["uid"]), int(record["gid"]), int(record["mode"]),
                                 int(record["mtime_ns"]), None if acl is None else bytes.fromhex(acl))


def walk_parent(stack: ExitStack, root: int, relative: str, *, create: bool = False) -> int:
    current = root
    for part in relative.split("/")[:-1]:
        if create:
            try:
                os.mkdir(part, 0o700, dir_fd=current)
            except FileExistsError:
                pass  # Only known shared ancestors in the fresh private tree.
        child = open_dir(stack, part, current)
        require(owned_private_directory(child) and _mount_id(child) == _mount_id(root),
                "fixture_directory_unsupported")
        if create:
            os.fsync(current)
        current = child
    return current


def require_named_directory(parent: int, name: str, expected: int) -> None:
    with ExitStack() as check:
        current = private_dir(check, parent, name)
        require(identity(current) == identity(expected), "restore_namespace_changed")


def restore_parent(stack: ExitStack, workspace: int, relative: str,
                   created: dict[str, int]) -> int:
    require_named_directory(workspace, "restore", created[""])
    current = created[""]
    prefix = ""
    for part in relative.split("/")[:-1]:
        prefix = f"{prefix}/{part}" if prefix else part
        if prefix not in created:
            try:
                created[prefix] = private_dir(stack, current, part, create=True)
            except FileExistsError:
                raise RuntimeError("restore_ancestor_exists") from None
            os.fsync(current)
        else:
            require_named_directory(current, part, created[prefix])
        current = created[prefix]
    return current


def reconcile_restore_namespace(workspace: int, directories: dict[str, int],
                                revisions: dict[str, str]) -> None:
    require_named_directory(workspace, "restore", directories[""])
    for path, handle in directories.items():
        if path:
            parent, _, name = path.rpartition("/")
            require_named_directory(directories[parent], name, handle)
    with ExitStack() as check:
        for path, revision in revisions.items():
            parent, _, name = path.rpartition("/")
            fd = pinned_file(check, directories[parent], name)
            require(source_revision_digest(os.fstat(fd)) == revision,
                    "restore_namespace_changed")


def exact_tree(stack: ExitStack, root: int, relative_paths: set[str],
               *, replica_empty_target: bool = False) -> None:
    # The L3 fixture includes one fixed empty target directory, not arbitrary
    # empty-directory restoration or a changed L2 metadata profile.
    def visit(parent: int, paths: set[str]) -> None:
        children = {p.split("/")[0] for p in paths}
        if parent == root and replica_empty_target:
            require("empty" not in children, "replica_target_invalid")
            children.add("empty")
            empty = open_dir(stack, "empty", root)
            require(owned_private_directory(empty) and _mount_id(empty) == _mount_id(root)
                    and not os.listdir(empty), "replica_target_changed")
        require(set(os.listdir(parent)) == children, "fixture_selection_changed")
        for child in sorted(children):
            rest = {p.split("/", 1)[1] for p in paths if p.startswith(child + "/")}
            if rest:
                fd = open_dir(stack, child, parent)
                require(owned_private_directory(fd) and _mount_id(fd) == _mount_id(root),
                        "fixture_directory_unsupported")
                visit(fd, rest)
    visit(root, relative_paths)


def prepare(workspace: int) -> None:
    require(not os.listdir(workspace), "fixture_workspace_not_empty")
    with ExitStack() as stack:
        source = private_dir(stack, workspace, "source", create=True)
        for path, (data, metadata) in fixture().items():
            parent = walk_parent(stack, source, path, create=True)
            out = new_file(stack, parent, path.split("/")[-1])
            write_all(out, data)
            set_metadata(out, metadata)
            assert_native(out, data, metadata)
            os.fsync(parent)
        if l3_profile():
            private_dir(stack, source, "empty", create=True)
        os.fsync(source)
        os.fsync(workspace)


def principal() -> str:
    return digest([os.getuid(), os.geteuid(), os.getegid(), sorted(os.getgroups())])


def replica_config(workspace: int) -> Config:
    root = Path(os.readlink(f"/proc/self/fd/{workspace}"))
    require(root.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
            and root.name.startswith("docrefactor-l2b-l3-")
            and os.path.samestat(root.lstat(), os.fstat(workspace)),
            "replica_workspace_changed")
    with ExitStack() as stack:
        private_dir(stack, workspace, "planning")
    return Config((root / "source",), root / "planning", 8, 64)


def replica_plan(workspace: int) -> tuple[str, str, tuple[str, str]]:
    from docrefactor import local_rehearsal as rehearsal, plans
    from docrefactor.local_rehearsal import _hosted_selection

    config = replica_config(workspace)
    saved = rehearsal._selected_fixture_plan(config, _hosted_selection())
    item = plans._selected(saved)[0]
    return config.scope_digest, saved["revision_digest"], (item["source_path"], item["target_path"])


def replica_plan_binding(workspace: int) -> tuple[str, str]:
    scope, revision, _ = replica_plan(workspace)
    return scope, revision


def replica_selection(workspace: int) -> tuple[str, str]:
    return replica_plan(workspace)[2]


def prepare_replica_plan(workspace: int) -> None:
    from docrefactor.local_rehearsal import _hosted_selection, _save_selected_fixture_plan

    require(l3_profile() and set(os.listdir(workspace)) == {"source"},
            "replica_plan_not_fresh")
    with ExitStack() as stack:
        # Exercise the actual read-only native source checks before creating
        # planning state. The unbound manifest cannot reach backup dispatch.
        handles, _ = source_context(stack, workspace, bind_replica_plan=False)
        for path, (data, meta) in fixture().items():
            assert_native(handles[path], data, meta)
        private_dir(stack, workspace, "planning", create=True)
    saved = _save_selected_fixture_plan(replica_config(workspace), _hosted_selection())
    require(replica_plan_binding(workspace)[1] == saved["revision_digest"],
            "replica_plan_changed")
    print("L3 Linux blocked plan saved for exact read-only generated replica")


def local_plan_config(stack: ExitStack, workspace: int) -> Config:
    root = _LOCAL_ROOT.get()
    require(root is not None and _LOCAL_PLAN.get() is not None, "local_plan_profile_required")
    path = root / "docrefactor-l2b-local"
    require(os.path.samestat(path.lstat(), os.fstat(workspace)), "local_plan_workspace_changed")
    private_dir(stack, workspace, "planning")
    return Config((path / "source",), path / "planning", 8, 64)


def prepare_local_plan(workspace: int) -> None:
    from local_generated_plan import create_draft

    selected = _LOCAL_PLAN.get()
    require(selected is not None and selected[1] is None
            and set(os.listdir(workspace)) == {"source"}, "local_plan_not_fresh")
    with ExitStack() as stack:
        handles, _ = source_context(stack, workspace, bind_local_plan=False)
        for path, (data, meta) in fixture().items():
            assert_native(handles[path], data, meta)
        private_dir(stack, workspace, "planning", create=True)
        config = local_plan_config(stack, workspace)
        revision = create_draft(config, selected[0])
    print(revision)


def source_context(stack: ExitStack, workspace: int, *,
                   bind_replica_plan: bool = True, bind_local_plan: bool = True) -> tuple[dict[str, int], GeneratedManifest]:
    require(owned_private_directory(workspace), "workspace_not_private")
    require(os.access(".", os.W_OK | os.X_OK, dir_fd=workspace, effective_ids=True),
            "destination_create_rights_unconfirmed")
    absent(workspace, "state")
    source = open_dir(stack, "source", workspace)
    require(owned_private_directory(source) and _mount_id(source) != _mount_id(workspace)
            and bool(os.fstatvfs(source).f_flag & os.ST_RDONLY), "source_not_read_only")
    require(os.fstat(source).st_dev == os.fstat(workspace).st_dev,
            "source_device_changed")
    expected = fixture()
    exact_tree(stack, source, set(expected), replica_empty_target=l3_profile())
    handles, entries = {}, []
    for path, (data, metadata) in sorted(expected.items()):
        parent = walk_parent(stack, source, path)
        fd = pinned_file(stack, parent, path.split("/")[-1])
        observed = observe_linux_metadata(fd)
        require(observed.metadata == metadata and not observed.blockers, "source_metadata_unconfirmed")
        info = os.fstat(fd)
        entry = GeneratedEntry(path, len(data), sha(data), source_revision_digest(info))
        native = observe_source_handle(fd, entry)
        pending = {"source_path_provenance_unverified", "native_file_flags_unverified",
                   "metadata_restore_unverified", "durability_unverified"}
        require(set(native.blockers) == pending, "source_native_prerequisite_failed")
        handles[path] = fd
        entries.append(entry)
    parent = identity(workspace)
    bindings = {key: digest([binding_profile(), key]) for key in BINDINGS}
    bindings.update(
        source_root=identity(source), backup_parent=parent, restore_parent=parent,
        principal=principal(),
        scope=digest([parent, _mount_id(workspace), identity(source), _mount_id(source)]),
        metadata=digest({path: meta.digest for path, (_, meta) in expected.items()}),
    )
    if l3_profile() and bind_replica_plan:
        scope, revision = replica_plan_binding(workspace)
        bindings["scope"] = digest([bindings["scope"], scope])
        # Exact immutable blocked-plan revision is the predecessor of a
        # future separate operation approval; it is not write authority.
        bindings["predecessor"] = digest(["fixed-l3-replica-plan-v1", revision])
    manifest = build_manifest(tuple(entries), bindings)
    selected = _LOCAL_PLAN.get()
    if selected is not None and bind_local_plan:
        from local_generated_plan import bind_live

        selection, revision = selected
        require(revision is not None, "local_plan_revision_required")
        directories = {str(parent) for path in expected for parent in PurePosixPath(path).parents}
        native = {**handles, ".": source}
        for directory in sorted(directories - {"."}):
            native[directory] = walk_parent(stack, source, directory + "/unused")
        manifest = bind_live(local_plan_config(stack, workspace), manifest, selection, revision, native)
    return handles, manifest


def restore_manifest(record: dict[str, object], workspace: int) -> GeneratedManifest:
    # The externally anchored record is authoritative for the original
    # manifest. The original source need not exist or be accessible.
    manifest = manifest_from_payload(record["manifest"])
    expected = fixture()
    require([(e.relative_path, e.size, e.expected_sha256) for e in manifest.entries]
            == [(p, len(d), sha(d)) for p, (d, _) in sorted(expected.items())],
            "manifest_fixture_changed")
    bindings = dict(manifest.bindings)
    require(bindings["backup_parent"] == bindings["restore_parent"] == identity(workspace)
            and bindings["principal"] == principal()
            and bindings["metadata"] == digest({p: m.digest for p, (_, m) in expected.items()}),
            "manifest_workspace_changed")
    selected = _LOCAL_PLAN.get()
    if selected is not None:
        from local_generated_plan import recheck_offline

        selection, revision = selected
        require(revision is not None, "local_plan_revision_required")
        with ExitStack() as stack:
            recheck_offline(local_plan_config(stack, workspace), manifest, selection, revision)
    elif _LOCAL_ROOT.get() is not None:
        require(bindings["predecessor"] == digest([binding_profile(), "predecessor"]),
                "local_recovery_profile_changed")
    if l3_profile():
        _, revision = replica_plan_binding(workspace)
        require(bindings["predecessor"] == digest(["fixed-l3-replica-plan-v1", revision]),
                "replica_plan_changed")
    return manifest


def stream_copy(source: int, destination: int, expected_sha: str, size: int, deadline: float,
                *, checkpoint: Callable[[], None] | None = None) -> None:
    revision = source_revision_digest(os.fstat(source))
    if size:
        os.posix_fallocate(destination, 0, size)
    observed = hashlib.sha256()
    offset = 0
    while offset < size:
        require(time.monotonic() < deadline, "copy_deadline")
        block = os.pread(source, min(CHUNK, size - offset), offset)
        require(bool(block), "source_short_read")
        if checkpoint is not None and offset == 0:
            checkpoint()
        write_all(destination, block)
        observed.update(block)
        offset += len(block)
    require(not os.pread(source, 1, size) and observed.hexdigest() == expected_sha
            and source_revision_digest(os.fstat(source)) == revision, "source_content_changed")
    os.fsync(destination)


class InjectedStreamFailure(Exception):
    """Expected test-only fault reached through the actual copy path."""


def fault_stream(fault: str):
    original = stream_copy

    def copy(source: int, destination: int, expected_sha: str, size: int, deadline: float) -> None:
        if not size:
            original(source, destination, expected_sha, size, deadline)
            return
        if fault == "short-write":
            write = os.write
            first = True

            def partial(fd: int, data: bytes) -> int:
                nonlocal first
                require(fd == destination, "unexpected_fault_descriptor")
                if first:
                    first = False
                    return write(fd, data[:max(1, len(data) // 2)])
                return 0

            with patch.object(os, "write", side_effect=partial):
                try:
                    original(source, destination, expected_sha, size, deadline)
                except RuntimeError as exc:
                    require(str(exc) == "short_write" and not first, "unexpected_short_write_result")
                    raise InjectedStreamFailure(fault) from exc
        elif fault == "flush":
            with patch.object(os, "fsync", side_effect=OSError(errno.EIO, "injected flush")):
                try:
                    original(source, destination, expected_sha, size, deadline)
                except OSError as exc:
                    require(exc.errno == errno.EIO, "unexpected_flush_result")
                    raise InjectedStreamFailure(fault) from exc
        elif fault == "timeout":
            try:
                original(source, destination, expected_sha, size, time.monotonic() - 1)
            except RuntimeError as exc:
                require(str(exc) == "copy_deadline", "unexpected_timeout_result")
                raise InjectedStreamFailure(fault) from exc
        raise RuntimeError("expected_stream_fault_not_observed")

    return copy


def write_record(stack: ExitStack, parent: int, name: str, record: dict[str, object],
                 *, interrupt_before: bool = False) -> str:
    raw = encode(record)
    require(len(raw) <= MAX_RECORD and name in {"complete.json", "restored.json"},
            "manifest_limit")
    pending = name + ".pending"
    absent(parent, name)
    fd = new_file(stack, parent, pending)
    write_all(fd, raw)
    os.fsync(fd)
    staged = pinned_file(stack, parent, pending)
    private_file(staged)
    require(os.path.samestat(os.fstat(fd), os.fstat(staged))
            and exact_read(staged, len(raw)) == raw, "manifest_reread_failed")
    os.fsync(parent)
    if interrupt_before:
        os.kill(os.getpid(), signal.SIGKILL)
    # Native same-directory exclusive rename: never replace an intervening
    # final entry. Unsupported rename semantics block publication.
    rename = getattr(c.CDLL(None, use_errno=True), "renameat2", None)
    require(rename is not None, "exclusive_publication_unsupported")
    rename.argtypes = [c.c_int, c.c_char_p, c.c_int, c.c_char_p, c.c_uint]
    rename.restype = c.c_int
    if rename(parent, pending.encode("ascii"), parent, name.encode("ascii"), 1) != 0:
        raise OSError(c.get_errno(), "exclusive_publication_failed")
    os.fsync(parent)
    reread = pinned_file(stack, parent, name)
    private_file(reread)
    require(os.path.samestat(os.fstat(fd), os.fstat(reread))
            and exact_read(reread, len(raw)) == raw, "manifest_publication_changed")
    absent(parent, pending)
    return sha(raw)


def require_capacity(workspace: int, manifest: GeneratedManifest, *, backup_phase: bool) -> int:
    capacity = os.fstatvfs(workspace)
    reserve = minimum_copy_space(manifest.total_bytes, len(manifest.entries), capacity.f_frsize)
    # A two-copy reservation remains allocated. The actual output is
    # allocated independently; check free capacity again before restoration.
    needed = 2 * reserve if backup_phase else reserve // 2
    inodes = (2 if backup_phase else 1) * (len(manifest.entries) * 8 + 4)
    require(capacity.f_bavail * capacity.f_frsize >= needed and capacity.f_favail >= inodes,
            "destination_capacity_insufficient")
    return reserve


def preview(workspace: int) -> str:
    require(set(os.listdir(workspace)) == ({"source", "planning"} if l3_profile() or _LOCAL_PLAN.get() is not None else {"source"}),
            "workspace_not_fresh")
    with ExitStack() as stack:
        _, manifest = source_context(stack, workspace)
        return manifest.digest


def backup(workspace: int, approval: str, *, interrupt: bool = False,
           interrupt_publication: bool = False, interrupt_before: bool = False,
           stall: bool = False, source_change_test: bool = False) -> str:
    deadline = time.monotonic() + PHASE_SECONDS
    require(set(os.listdir(workspace)) == ({"source", "planning"} if l3_profile() or _LOCAL_PLAN.get() is not None else {"source"}),
            "workspace_not_fresh")
    with ExitStack() as stack:
        sources, manifest = source_context(stack, workspace)
        require(check_manifest_binding(manifest, approval), "backup_approval_changed")
        expected = fixture()
        for path, (data, meta) in expected.items():
            assert_native(sources[path], data, meta)
        reserve_size = require_capacity(workspace, manifest, backup_phase=True)
        target = private_dir(stack, workspace, "backup", create=True)
        reservation = new_file(stack, target, "reservation.bin")
        os.posix_fallocate(reservation, 0, reserve_size)
        os.fsync(reservation)
        require(os.fstat(reservation).st_blocks * 512 >= reserve_size, "reservation_allocation_unconfirmed")
        records = []
        for i, entry in enumerate(manifest.entries):
            name = f"data-{i:02d}.bin"
            data, meta = expected[entry.relative_path]
            source = sources[entry.relative_path]
            out = new_file(stack, target, name)
            if source_change_test and entry.relative_path == "fictional.txt":
                stream_copy(source, out, entry.expected_sha256, entry.size, deadline,
                            checkpoint=source_change_checkpoint)
            else:
                stream_copy(source, out, entry.expected_sha256, entry.size, deadline)
            reread = pinned_file(stack, target, name)
            private_file(reread)
            require(os.path.samestat(os.fstat(out), os.fstat(reread))
                    and matches_data(reread, data), "backup_reread_mismatch")
            assert_native(source, data, meta)
            require(source_revision_digest(os.fstat(source)) == entry.source_revision,
                    "source_revision_changed")
            records.append({"name": name, "path": entry.relative_path,
                            "revision": source_revision_digest(os.fstat(reread)),
                            "metadata": metadata_record(meta)})
            if stall and i == 0:
                os.fsync(target)
                os.fsync(workspace)
                # Deliberately block inside the worker; only the external
                # controller can terminate it. No completion or anchor.
                time.sleep(120)
                raise RuntimeError("watchdog_not_enforced")
            if interrupt and i == 0:
                os.fsync(target)
                os.fsync(workspace)
                os.kill(os.getpid(), signal.SIGKILL)
        # Recheck the whole source before publication, not just the last file.
        _, current = source_context(stack, workspace)
        require(current == manifest, "source_manifest_changed")
        record = {"version": 2, "profile": record_profile(),
                  "manifest": manifest_payload(manifest), "workspace": identity(workspace),
                  "backup": identity(target), "files": records,
                  "reservation_revision": source_revision_digest(os.fstat(reservation)),
                  "reservation_size": reserve_size}
        require(time.monotonic() < deadline, "backup_deadline")
        result = write_record(stack, target, "complete.json", record, interrupt_before=interrupt_before)
        os.fsync(workspace)
        if interrupt_publication:
            # Completion bytes are present, but the independent controller
            # never receives the trusted completion anchor from this worker.
            os.kill(os.getpid(), signal.SIGKILL)
        return result


def verified_backup(stack: ExitStack, workspace: int, anchor: str
                    ) -> tuple[GeneratedManifest, dict[str, tuple[int, LinuxRecoveryMetadata]], str]:
    require(owned_private_directory(workspace), "workspace_not_private")
    absent(workspace, "state")
    target = private_dir(stack, workspace, "backup")
    record_fd = pinned_file(stack, target, "complete.json")
    private_file(record_fd)
    raw = exact_read(record_fd, os.fstat(record_fd).st_size)
    record = decode_verified_record(raw, anchor)
    manifest = restore_manifest(record, workspace)
    require(set(os.listdir(target)) == {"complete.json", "reservation.bin",
                                       *(f"data-{i:02d}.bin" for i in range(len(manifest.entries)))},
            "backup_incomplete_or_unexpected")
    reservation = pinned_file(stack, target, "reservation.bin")
    private_file(reservation)
    reserve_size = minimum_copy_space(manifest.total_bytes, len(manifest.entries), os.fstatvfs(workspace).f_frsize)
    require(os.fstat(reservation).st_size == reserve_size
            and os.fstat(reservation).st_blocks * 512 >= reserve_size, "reservation_changed")
    expected = fixture()
    files, handles = [], {}
    for i, entry in enumerate(manifest.entries):
        name = f"data-{i:02d}.bin"
        data = pinned_file(stack, target, name)
        private_file(data)
        known, meta = expected[entry.relative_path]
        require(matches_data(data, known), "backup_integrity_failed")
        files.append({"name": name, "path": entry.relative_path,
                      "revision": source_revision_digest(os.fstat(data)),
                      "metadata": metadata_record(meta)})
        handles[entry.relative_path] = (data, metadata_from_record(record["files"][i]["metadata"], meta))
    expected_record = {"version": 2, "profile": record_profile(),
                       "manifest": manifest_payload(manifest), "workspace": identity(workspace),
                       "backup": identity(target), "files": files,
                       "reservation_revision": source_revision_digest(os.fstat(reservation)),
                       "reservation_size": reserve_size}
    require(record == expected_record, "backup_record_binding_changed")
    return manifest, handles, identity(target)


def restore_preview(workspace: int, anchor: str) -> str:
    absent(workspace, "restore")
    with ExitStack() as stack:
        manifest, _, backup_id = verified_backup(stack, workspace, anchor)
        return restore_confirmation(anchor, identity(workspace), backup_id, manifest.digest)


def restore(workspace: int, anchor: str, approval: str, *, interrupt: bool = False,
            stall: bool = False, interrupt_before: bool = False,
            interrupt_publication: bool = False, namespace_test: str | None = None) -> None:
    deadline = time.monotonic() + PHASE_SECONDS
    require(restore_preview(workspace, anchor) == approval, "restore_approval_changed")
    with ExitStack() as stack:
        manifest, files, backup_id = verified_backup(stack, workspace, anchor)
        require(restore_confirmation(anchor, identity(workspace), backup_id, manifest.digest) == approval,
                "restore_binding_changed")
        require(os.access(".", os.W_OK | os.X_OK, dir_fd=workspace, effective_ids=True),
                "destination_create_rights_unconfirmed")
        require_capacity(workspace, manifest, backup_phase=False)
        target = private_dir(stack, workspace, "restore", create=True)
        require(identity(target) != backup_id, "restore_destination_alias")
        directories = {"": target}
        revisions: dict[str, str] = {}
        if namespace_test == "collision":
            restore_namespace_checkpoint()
        expected = fixture()
        for i, entry in enumerate(manifest.entries):
            data, meta = files[entry.relative_path]
            parent = restore_parent(stack, workspace, entry.relative_path, directories)
            name = entry.relative_path.split("/")[-1]
            out = new_file(stack, parent, name)
            stream_copy(data, out, entry.expected_sha256, entry.size, deadline)
            set_metadata(out, meta)
            reread = pinned_file(stack, parent, name)
            require(os.path.samestat(os.fstat(out), os.fstat(reread)), "restore_identity_changed")
            assert_native(reread, expected[entry.relative_path][0], expected[entry.relative_path][1])
            require(observe_linux_metadata(reread).metadata == meta, "restore_metadata_mismatch")
            revisions[entry.relative_path] = source_revision_digest(os.fstat(reread))
            os.fsync(parent)
            if stall and i == 0:
                os.fsync(target)
                os.fsync(workspace)
                time.sleep(120)
                raise RuntimeError("watchdog_not_enforced")
            if interrupt and i == 0:
                os.fsync(target)
                os.fsync(workspace)
                os.kill(os.getpid(), signal.SIGKILL)
        if namespace_test == "replacement":
            restore_namespace_checkpoint()
        if l3_profile():
            directories["empty"] = private_dir(stack, target, "empty", create=True)
            os.fsync(target)
        reconcile_restore_namespace(workspace, directories, revisions)
        exact_tree(stack, target, set(expected), replica_empty_target=l3_profile())
        verified_backup(stack, workspace, anchor)
        require(time.monotonic() < deadline, "restore_deadline")
        write_record(stack, target, "restored.json",
                     {"version": 2, "backup": anchor, "approval": approval,
                      "restore": identity(target), "manifest": manifest.digest},
                     interrupt_before=interrupt_before)
        os.fsync(workspace)
        if interrupt_publication:
            os.kill(os.getpid(), signal.SIGKILL)
        reconcile_restore_namespace(workspace, directories, revisions)


def check_restored(workspace: int, anchor: str, approval: str, *, announce: bool = True) -> None:
    with ExitStack() as stack:
        manifest, files, backup_id = verified_backup(stack, workspace, anchor)
        require(restore_confirmation(anchor, identity(workspace), backup_id, manifest.digest) == approval,
                "restore_binding_changed")
        target = private_dir(stack, workspace, "restore")
        require(identity(target) != backup_id, "restore_destination_alias")
        expected = fixture()
        exact_tree(stack, target, set(expected) | {"restored.json"},
                   replica_empty_target=l3_profile())
        complete = pinned_file(stack, target, "restored.json")
        private_file(complete)
        record = {"version": 2, "backup": anchor, "approval": approval,
                  "restore": identity(target), "manifest": manifest.digest}
        require(exact_read(complete, os.fstat(complete).st_size) == encode(record),
                "independent_restore_record_mismatch")
        for path, (raw, meta) in expected.items():
            parent = walk_parent(stack, target, path)
            restored = pinned_file(stack, parent, path.split("/")[-1])
            require(not os.path.samestat(os.fstat(restored), os.fstat(files[path][0])),
                    "restore_alias")
            assert_native(restored, raw, meta)
            require(observe_linux_metadata(restored).metadata == meta, "restore_metadata_mismatch")
    if announce:
        print("L2b Linux independent restored record, exact tree and native metadata verified")


def check_replica_recovery(workspace: int, anchor: str, approval: str) -> None:
    """Prove that the actual recovery belongs to this exact selected replica."""
    require(l3_profile(), "replica_profile_required")
    with ExitStack() as stack:
        sources, current = source_context(stack, workspace)
        manifest, backups, _ = verified_backup(stack, workspace, anchor)
        require(current == manifest, "replica_recovery_binding_changed")
        check_restored(workspace, anchor, approval)
        restored_root = private_dir(stack, workspace, "restore")
        for path, (data, meta) in fixture().items():
            source = sources[path]
            restored_parent = walk_parent(stack, restored_root, path)
            restored = pinned_file(stack, restored_parent, path.split("/")[-1])
            assert_native(source, data, meta)
            require(not os.path.samestat(os.fstat(source), os.fstat(backups[path][0]))
                    and not os.path.samestat(os.fstat(source), os.fstat(restored)),
                    "replica_recovery_alias")
        _, after = source_context(stack, workspace)
        require(after == manifest, "replica_recovery_binding_changed")
    print("L3 Linux exact selected replica, immutable blocked plan, native backup and distinct restore bound")


OPERATION_JOURNAL = "replica-operation.jsonl"


def operation_binding(workspace: int, anchor: str, *, readonly: bool = False,
                      initial: bool = False) -> tuple[dict, tuple[bool, bool]]:
    """Re-observe the fixed fixture, actual recovery, identity and rights.

    The external review binds the original inode/metadata and all directories.
    Only the moving inode's ctime/link count may change after durable intent.
    No general dependency inference, writable source input or operation API.
    """
    require(l3_profile(), "replica_profile_required")
    from docrefactor import local_rehearsal as rehearsal
    from docrefactor.demo import FIXTURE

    root = Path(os.readlink(f"/proc/self/fd/{workspace}"))
    config = replica_config(workspace)
    scope, revision, (old_path, new_path) = replica_plan(workspace)
    require(set(os.listdir(workspace)) <= {"source", "planning", "backup", "restore",
                                           OPERATION_JOURNAL}, "replica_workspace_changed")
    with ExitStack() as stack:
        manifest, backups, backup_id = verified_backup(stack, workspace, anchor)
        approved_restore = restore_confirmation(anchor, identity(workspace), backup_id, manifest.digest)
        check_restored(workspace, anchor, approved_restore, announce=False)
        source = open_dir(stack, "source", workspace)
        require(owned_private_directory(source)
                and identity(source) == dict(manifest.bindings)["source_root"]
                and os.fstat(source).st_dev == os.fstat(workspace).st_dev,
                "operation_replica_identity_changed")
        require(bool(os.fstatvfs(source).f_flag & os.ST_RDONLY) == readonly
                and (_mount_id(source) != _mount_id(workspace)) == readonly,
                "operation_mount_profile_changed")
        if readonly:
            _, current = source_context(stack, workspace)
            require(current == manifest, "replica_recovery_binding_changed")
        replica = config.roots[0]
        old, new = rehearsal._exists(replica / old_path), rehearsal._exists(replica / new_path)
        require((old or new) and (not initial or (old and not new)), "operation_name_conflict")
        baseline = rehearsal._tree(replica, moved=not old, both=old and new,
                                   selection=(old_path, new_path))
        if new:
            moved = baseline.pop(new_path)
            require(not old or baseline[old_path] == moved, "operation_alias_conflict")
            baseline[old_path] = moved
        dirs = {}
        for relative in sorted(rehearsal._fixture_directories()):
            fd = source if relative == "." else walk_parent(stack, source, relative + "/_fixed_leaf")
            require(owned_private_directory(fd) and _mount_id(fd) == _mount_id(source)
                    and not (_file_flags(fd) & 0x30), "operation_directory_unsupported")
            dirs[relative] = identity(fd)
        # Exact immutable, known fixture content is the dependency closure for
        # this experiment only: no links, references or external documents
        # in these five fixed strings. It is not a general reference detector.
        entries = {entry.relative_path: entry for entry in manifest.entries}
        require(set(entries) == set(FIXTURE), "operation_fixture_selection_changed")
        restored_root = private_dir(stack, workspace, "restore")
        for path, (data, meta) in fixture().items():
            live = new_path if path == old_path and not old else path
            parent = walk_parent(stack, source, live)
            name = live.split("/")[-1]
            fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC,
                         dir_fd=parent)
            stack.callback(os.close, fd)
            info = os.fstat(fd)
            links = 2 if path == old_path and old and new else 1
            require(stat.S_ISREG(info.st_mode) and info.st_nlink == links
                    and rehearsal._identity(info) == baseline[path]
                    and _mount_id(fd) == _mount_id(source)
                    and (info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_mtime_ns)
                    == (meta.uid, meta.gid, meta.mode, meta.mtime_ns)
                    and info.st_blocks * 512 >= info.st_size
                    and not (_file_flags(fd) & ~_EXTENTS)
                    and not os.listxattr(fd) and meta.access_acl is None
                    and matches_data(fd, data), "operation_native_file_changed")
            if initial or path != old_path:
                require(source_revision_digest(info) == entries[path].source_revision,
                        "operation_source_revision_changed")
            restored = pinned_file(stack, walk_parent(stack, restored_root, path), path.split("/")[-1])
            require(len({(os.fstat(handle).st_dev, os.fstat(handle).st_ino)
                         for handle in (fd, backups[path][0], restored)}) == 3,
                    "operation_recovery_alias")
            require(rehearsal._identity(os.fstat(fd)) == baseline[path],
                    "operation_native_file_changed")
        for path in (old_path, new_path):
            parent = walk_parent(stack, source, path)
            # Effective create/remove/traverse observations for both directions;
            # private owned directories, no sticky/ACL/immutable/append flags.
            if not readonly:
                require(os.access(".", os.W_OK | os.X_OK, dir_fd=parent, effective_ids=True),
                        "operation_parent_rights_unconfirmed")
            if (path == old_path and old) or (path == new_path and new):
                require(os.access(path.split("/")[-1], os.R_OK, dir_fd=parent,
                                  effective_ids=True, follow_symlinks=False),
                        "operation_read_rights_unconfirmed")
        security = rehearsal._security_state(replica / old_path, replica / new_path)
        require(rehearsal._tree(replica, moved=not old, both=old and new,
                                   selection=(old_path, new_path))
                == ({**baseline, new_path: baseline[old_path]} if old and new else
                    ({p: value for p, value in {**baseline, new_path: baseline[old_path]}.items()
                      if p != old_path} if new else baseline)), "operation_tree_changed")
        return {
            "version": 1, "profile": "fixed-linux-replica-move-inverse",
            "workspace": identity(workspace), "principal": principal(),
            "scope": scope, "plan_revision": revision, "manifest": manifest.digest,
            "backup_anchor": anchor, "restore_approval": approved_restore,
            "source": old_path, "target": new_path, "fixture": digest(FIXTURE),
            "baseline": {path: list(value) for path, value in baseline.items()},
            "directories": dirs, "security": security,
        }, (old, new)


def operation_review(workspace: int, anchor: str) -> str:
    absent(workspace, OPERATION_JOURNAL)
    binding, _ = operation_binding(workspace, anchor, readonly=True, initial=True)
    return digest(binding)


def require_operation_state(workspace: int, anchor: str, approval: str,
                            expected: tuple[bool, bool] | None = None,
                            *, initial: bool = False) -> tuple[dict, tuple[bool, bool]]:
    binding, state = operation_binding(workspace, anchor, initial=initial)
    require(digest(binding) == approval, "operation_approval_changed")
    require(expected is None or state == expected, "operation_name_conflict")
    return binding, state


def replica_operation(workspace: int, anchor: str, approval: str, *,
                      recover: bool = False, interrupt: str | None = None) -> None:
    """One exact synthetic move/inverse; restart can only perform the inverse."""
    from docrefactor import local_rehearsal as rehearsal
    from docrefactor.demo import FIXTURE

    require(interrupt in {None, "source-removed", "inverse-linked"}
            and (interrupt != "inverse-linked" or recover), "operation_interrupt_invalid")
    root = Path(os.readlink(f"/proc/self/fd/{workspace}"))
    journal_path = root / OPERATION_JOURNAL
    old_path, new_path = replica_selection(workspace)
    data = FIXTURE[old_path].encode("utf-8")
    original, target = root / "source" / old_path, root / "source" / new_path

    def stop_after_link(phase: str) -> None:
        if interrupt == "inverse-linked" and phase == "rollback_linked_unrecorded":
            os.kill(os.getpid(), signal.SIGKILL)

    if not recover:
        require_operation_state(workspace, anchor, approval, (True, False), initial=True)
    with rehearsal._journal(journal_path, create=not recover) as journal:
        if recover:
            events, phases = rehearsal._read_events(journal)
            binding, state = require_operation_state(workspace, anchor, approval)
            require(events[0] == {"phase": "intent", "binding": binding,
                                  "intent_digest": approval}, "operation_intent_changed")
            if phases[-1] == "restored":
                require(state == (True, False) and interrupt is None, "operation_name_conflict")
                print("L3 Linux completed inverse reverified without journal mutation")
                return
            require(interrupt != "inverse-linked" or state == (False, True),
                    "operation_interrupt_invalid")
            require(os.fstat(journal.fileno()).st_size <= rehearsal.MAX_JOURNAL_BYTES - 4096,
                    "operation_journal_limit")
            rehearsal._event(journal, "restart_recovery_started")
        else:
            binding, _ = require_operation_state(workspace, anchor, approval, (True, False), initial=True)
            rehearsal._event(journal, "intent", binding=binding, intent_digest=approval)
            os.fsync(workspace)
        inode = tuple(binding["baseline"][old_path])
        security = binding["security"]
        if not recover:
            require_operation_state(workspace, anchor, approval, (True, False), initial=True)
            rehearsal._link(original, target, inode, original=original, target=target, security=security, data=data)
            require_operation_state(workspace, anchor, approval, (True, True))
            rehearsal._event(journal, "destination_linked")
            rehearsal._remove_alias(original, target, inode, original=original, target=target, security=security, data=data)
            if interrupt == "source-removed":
                os.kill(os.getpid(), signal.SIGKILL)
            require_operation_state(workspace, anchor, approval, (False, True))
            rehearsal._event(journal, "source_removed")
            rehearsal._event(journal, "move_verified")
            print("L3 Linux exact same-volume move and postconditions verified")
        require_operation_state(workspace, anchor, approval)
        # Reuse the existing inverse and journal checkpoints. A conflict or
        # abrupt exit retains both the recovery copy and journal; no forward replay.
        with patch.object(rehearsal, "_checkpoint", side_effect=stop_after_link):
            rehearsal._restore(original, target, inode, journal, security, data=data)
        require_operation_state(workspace, anchor, approval, (True, False))
        rehearsal._event(journal, "restored", interrupted=recover, move_verified=not recover)
    print("L3 Linux exact replica inverse and native recovery independently reverified")


def check_offline_source(workspace: int) -> None:
    # Independent test controller has moved the generated source aside;
    # neither backup verification nor restoration uses it.
    with ExitStack() as stack:
        source = open_dir(stack, "source-offline", workspace)
        expected = fixture()
        exact_tree(stack, source, set(expected))
        for path, (data, meta) in expected.items():
            parent = walk_parent(stack, source, path)
            assert_native(pinned_file(stack, parent, path.split("/")[-1]), data, meta)


def source_change_checkpoint() -> None:
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "source_change_test_ci_only")
    # The worker has read from its pinned read-only handle. It can only wait
    # for the independent controller, never receive a writable descriptor.
    print("source-change-read", flush=True)
    require(sys.stdin.buffer.read(1) == b"\n", "source_change_checkpoint_failed")


def prove_source_change(workspace: Path, fd: int, approval: str) -> None:
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "source_change_test_ci_only")
    require(os.listdir(fd) == ["source"], "fixture_workspace_not_empty")
    # The CI fixture controller alone inherits FD 8, opened before the
    # read-only bind. Prove it denotes the exact fixed fictional file.
    writer = 8
    data, meta = fixture()["fictional.txt"]
    with ExitStack() as stack:
        sources, manifest = source_context(stack, fd)
        source = sources["fictional.txt"]
        require(check_manifest_binding(manifest, approval) and bool(data),
                "source_change_fixture_binding_failed")
        require(os.path.samestat(os.fstat(writer), os.fstat(source))
                and not (os.fstatvfs(writer).f_flag & os.ST_RDONLY),
                "source_change_controller_identity_unconfirmed")
        assert_native(writer, data, meta)
        prior = source_revision_digest(os.fstat(source))
        with subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "source-change-backup",
             str(workspace), approval], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, close_fds=True,
        ) as child:
            try:
                require(child.stdout is not None and child.stdin is not None,
                        "source_change_channel_unavailable")
                readable, _, _ = select.select([child.stdout], [], [], 10)
                require(bool(readable) and os.read(child.stdout.fileno(), 128) == b"source-change-read\n",
                        "source_change_checkpoint_unconfirmed")
                # Only this independent controller changes one known fixture
                # byte; never restore it or treat this negative case as valid.
                changed = bytes([data[0] ^ 1])
                require(os.pwrite(writer, changed, 0) == 1, "source_change_write_failed")
                os.fsync(writer)
                require(os.pread(source, 1, 0) == changed
                        and source_revision_digest(os.fstat(source)) != prior,
                        "source_change_not_observed")
                try:
                    out, err = child.communicate(input=b"\n", timeout=10)
                except subprocess.TimeoutExpired:
                    raise RuntimeError("source_change_worker_timeout") from None
                require(child.returncode == 1 and not out
                        and err.strip() == b"L2b fixed recovery refused: source_content_changed",
                        "source_change_refusal_unconfirmed")
            finally:
                if child.poll() is None:
                    child.kill()
                    try:
                        child.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        raise RuntimeError("source_change_worker_reap_failed") from None
        require(not (workspace / "backup" / "complete.json").exists()
                and not (workspace / "backup" / "complete.json.pending").exists()
                and (workspace / "backup").is_dir()
                and not (workspace / "restore").exists(),
                "changed_source_published_completion")
        require(os.pread(writer, 1, 0) == changed, "negative_fixture_not_retained")
    print("L2b Linux independent controller changed source during stream; no completion published")


def restore_namespace_checkpoint() -> None:
    print("restore-namespace-ready", flush=True)
    require(sys.stdin.buffer.read(1) == b"\n", "restore_namespace_checkpoint_failed")


def prove_restore_namespace(workspace: Path, fd: int, anchor: str, approval: str,
                            case: str) -> None:
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "namespace_test_ci_only")
    require(set(os.listdir(fd)) == {"backup", "source-offline"},
            "namespace_fixture_not_fresh")
    require(restore_preview(fd, anchor) == approval, "restore_approval_changed")
    target = workspace / "restore"
    nested = target / "nested"
    displaced = workspace / "fixture-displaced"
    marker = nested / "fixture-marker.txt"
    expected_marker = b"fictional competing directory"
    with subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), "namespace-restore-" + case,
         str(workspace), anchor, approval], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, close_fds=True,
    ) as child:
        try:
            require(child.stdout is not None and child.stdin is not None,
                    "namespace_channel_unavailable")
            readable, _, _ = select.select([child.stdout], [], [], 10)
            require(bool(readable) and os.read(child.stdout.fileno(), 128) == b"restore-namespace-ready\n",
                    "namespace_checkpoint_unconfirmed")
            require(target.is_dir() and not displaced.exists(), "namespace_fixture_changed")
            if case == "replacement":
                require(nested.is_dir(), "namespace_fixture_changed")
                nested.rename(displaced)
            nested.mkdir(mode=0o700)
            with marker.open("xb") as output:
                output.write(expected_marker)
            try:
                out, err = child.communicate(input=b"\n", timeout=10)
            except subprocess.TimeoutExpired:
                raise RuntimeError("namespace_worker_timeout") from None
            code = "restore_ancestor_exists" if case == "collision" else "restore_namespace_changed"
            require(child.returncode == 1 and not out
                    and err.strip() == ("L2b fixed recovery refused: " + code).encode("ascii"),
                    "namespace_refusal_unconfirmed")
        finally:
            if child.poll() is None:
                child.kill()
                try:
                    child.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    raise RuntimeError("namespace_worker_reap_failed") from None
    require(marker.read_bytes() == expected_marker and set(nested.iterdir()) == {marker}
            and not (target / "restored.json").exists()
            and not (target / "restored.json.pending").exists(),
            "namespace_conflict_modified")
    if case == "replacement":
        require((displaced / "second.txt").read_bytes() == fixture()["nested/second.txt"][0],
                "displaced_fixture_changed")
    check_offline_source(fd)
    with ExitStack() as check:
        verified_backup(check, fd, anchor)
    print("L2b Linux independent restore namespace " + case + " refused; competing entry retained")


def prove_watchdog(command: str, workspace: Path, args: list[str]) -> None:
    require(command in {"watchdog-backup", "watchdog-restore"}, "invalid_watchdog")
    mode = "stall-" + command.split("-", 1)[1]
    require(len(args) == (1 if mode == "stall-backup" else 2), "invalid_watchdog")
    child = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), mode,
                              str(workspace), *args], stdin=subprocess.DEVNULL)
    try:
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            require(child.wait(timeout=10) == -signal.SIGKILL, "worker_reap_failed")
        else:
            raise RuntimeError("watchdog_not_reached")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=10)
    print("L2b Linux external watchdog killed and reaped " + mode)


def local_main(binding: dict) -> int:
    """Internal entry used only by the generated local controller.

    Explicitly separate local L2 from hosted L3. A binding is not authority
    for arbitrary paths: main still validates the fixed workspace and fixture.
    """
    try:
        require(sys.platform == "linux" and os.getuid() == os.geteuid() != 0,
                "non_elevated_linux_required")
        base = {"root", "identity", "namespaces", "uid", "gid"}
        keys = set(binding)
        move = binding.get("move_profile", False)
        require("move_profile" not in binding or (move is True and "plan_selection" in binding),
                "local_move_profile_invalid")
        if move:
            keys = keys - {"move_profile"}
        interrupt = binding.get("interrupt_at")
        require("interrupt_at" not in binding or
                (move and interrupt in {"intent", "forward", "forward-last", "inverse", "inverse-last"}),
                "local_interrupt_selection_invalid")
        if interrupt is not None:
            keys = keys - {"interrupt_at"}
        require(keys in (base, base | {"plan_selection"}, base | {"plan_selection", "plan_revision"}),
                "local_controller_binding_invalid")
        selected = None
        if "plan_selection" in binding:
            from local_generated_plan import checked_selection

            selection = checked_selection(binding["plan_selection"])
            revision = binding.get("plan_revision")
            require((revision is None and "plan_revision" not in binding)
                    or (type(revision) is str and len(revision) == 64
                        and all(ch in "0123456789abcdef" for ch in revision)),
                    "local_plan_revision_invalid")
            require((revision is None) == (sys.argv[1] in {"prepare", "prepare-plan"}),
                    "local_plan_phase_revision_mismatch")
            selected = (selection, revision)
            require("moves" not in selection or move, "local_batch_selection_invalid")
            require("moves" in selection or interrupt not in {"forward-last", "inverse-last"},
                    "local_batch_selection_invalid")
            origin = selection.get("origin_plan_digest")
            require(origin is None or (move and "moves" not in selection and interrupt is None),
                    "local_origin_plan_invalid")
            require(not move or origin is not None or (selection["source_path"], selection["target_path"]) ==
                    ("fictional.txt", "nested/fictional.txt"), "local_move_selection_invalid")
        root = Path(binding["root"])
        info = root.lstat()
        require(root.parent == Path("/tmp") and root.name.startswith("docrefactor-local-recovery-")
                and stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
                and stat.S_IMODE(info.st_mode) == 0o700
                and [info.st_dev, info.st_ino] == binding["identity"]
                and binding["uid"] == os.getuid() and binding["gid"] == os.getgid() == os.getegid(),
                "local_controller_binding_invalid")
        require(Path(__file__).resolve() == root / "code/scripts/generated_recovery_roundtrip.py"
                and bool(os.statvfs(root / "code").f_flag & os.ST_RDONLY),
                "local_worker_code_capsule_required")
        require(set(binding["namespaces"]) == {"user", "mnt", "net"}
                and all(os.stat("/proc/self/ns/" + key).st_ino != prior
                        for key, prior in binding["namespaces"].items()),
                "local_controller_namespace_unconfirmed")
        with open("/proc/self/status", encoding="ascii") as stream:
            fields = dict(line.split(":", 1) for line in stream if ":" in line)
        require(fields["NoNewPrivs"].strip() == "1"
                and all(int(fields[key], 16) == 0 for key in
                        ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb")),
                "local_worker_privileges_unconfirmed")
        require(not any(name.startswith(("DOCREFACTOR_L", "GITHUB_", "RUNNER_"))
                        for name in os.environ), "local_hosted_profile_refused")
        token = _LOCAL_ROOT.set(root)
        plan_token = _LOCAL_PLAN.set(selected)
        move_token = _LOCAL_MOVE.set(move)
        interrupt_token = _LOCAL_INTERRUPT.set(interrupt)
        try:
            return main()
        finally:
            _LOCAL_INTERRUPT.reset(interrupt_token)
            _LOCAL_MOVE.reset(move_token)
            _LOCAL_PLAN.reset(plan_token)
            _LOCAL_ROOT.reset(token)
    except (OSError, ValueError, RuntimeError, AuditError, TypeError, KeyError, AttributeError, IndexError):
        print("Local generated recovery binding refused", file=sys.stderr)
        return 1


def main() -> int:
    try:
        require(sys.platform == "linux" and os.getuid() == os.geteuid() != 0,
                "non_elevated_linux_required")
        with open("/proc/self/status", encoding="ascii") as status:
            caps = dict(line.strip().split(":", 1) for line in status
                        if line.startswith(("CapEff:", "CapPrm:")))
        require(set(caps) == {"CapEff", "CapPrm"} and all(int(v, 16) == 0 for v in caps.values()),
                "non_elevated_capabilities_required")
        require(3 <= len(sys.argv) <= 5, "invalid_invocation")
        command, path, *args = sys.argv[1:]
        workspace = Path(path)
        local_root = _LOCAL_ROOT.get()
        root = local_root if local_root is not None else Path(os.environ["RUNNER_TEMP"]).resolve()
        if local_root is not None:
            phases = LOCAL_PHASES | ({"prepare-plan"} if _LOCAL_PLAN.get() is not None else set())
            if _LOCAL_MOVE.get():
                phases = phases | LOCAL_MOVE_PHASES
                if _LOCAL_INTERRUPT.get() is not None:
                    phases = phases | {"move-interrupt-" + _LOCAL_INTERRUPT.get()}
                if _LOCAL_PLAN.get() is not None and "moves" in _LOCAL_PLAN.get()[0]:
                    phases = phases | {"move-check-prefix"}
            require(workspace == root / "docrefactor-l2b-local" and command in phases,
                    "local_recovery_phase_unsupported")
        require(workspace.parent == root and workspace.name.startswith("docrefactor-l2b-")
                and workspace.name.startswith("docrefactor-l2b-l3-") == l3_profile(),
                "generated_runner_workspace_required")
        if l3_profile():
            require(command in {"prepare", "replica-plan", "preview", "backup", "verify-backup",
                                "restore-preview", "restore", "check-restored", "replica-check",
                                "operation-review", "replica-move", "replica-recover",
                                "replica-interrupt-move", "replica-interrupt-inverse"},
                    "replica_command_unsupported")
        require(all(len(arg) == 64 and all(c in "0123456789abcdef" for c in arg) for arg in args),
                "invalid_approval_digest")
        with ExitStack() as stack:
            fd = open_dir(stack, workspace)
            require(owned_private_directory(fd), "workspace_not_private")
            if command == "prepare" and not args:
                prepare(fd)
            elif command == "prepare-plan" and not args and _LOCAL_PLAN.get() is not None:
                prepare_local_plan(fd)
            elif (command in LOCAL_MOVE_PHASES or command == "move-check-prefix"
                  or command.startswith("move-interrupt-")) and _LOCAL_MOVE.get():
                import local_generated_move as move

                if command == "move-review" and len(args) == 1:
                    print(move.review(fd, args[0]))
                elif command in {"move-forward", "move-inverse"} and len(args) == 2:
                    move.operate(fd, *args, inverse=command == "move-inverse")
                elif (len(args) == 2 and _LOCAL_INTERRUPT.get() is not None
                      and command == "move-interrupt-" + _LOCAL_INTERRUPT.get()):
                    move.operate(fd, *args, inverse=_LOCAL_INTERRUPT.get() in {"inverse", "inverse-last"},
                                 interrupt=_LOCAL_INTERRUPT.get())
                elif command in {"move-check-forward", "move-check-inverse", "move-check-prefix"} and len(args) == 2:
                    move.check(fd, *args, moved=command != "move-check-inverse",
                               partial=command == "move-check-prefix")
                else:
                    raise RuntimeError("local_move_invocation_invalid")
            elif command == "replica-plan" and not args:
                prepare_replica_plan(fd)
            elif command == "replica-check" and len(args) == 2:
                check_replica_recovery(fd, *args)
            elif command == "operation-review" and len(args) == 1:
                print(operation_review(fd, args[0]))
            elif command in {"replica-move", "replica-recover", "replica-interrupt-move",
                             "replica-interrupt-inverse"} and len(args) == 2:
                replica_operation(fd, *args, recover=command in {"replica-recover", "replica-interrupt-inverse"},
                                  interrupt={"replica-interrupt-move": "source-removed",
                                             "replica-interrupt-inverse": "inverse-linked"}.get(command))
            elif command == "check-offline-source" and not args:
                check_offline_source(fd)
            elif command == "preview" and not args:
                print(preview(fd))
            elif command == "prove-source-change" and len(args) == 1:
                prove_source_change(workspace, fd, args[0])
            elif command == "source-change-backup" and len(args) == 1:
                require(os.environ.get("GITHUB_ACTIONS") == "true"
                        and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "source_change_test_ci_only")
                print(backup(fd, args[0], source_change_test=True))
            elif command in ("backup", "interrupt-backup", "interrupt-publication",
                             "interrupt-before-publication", "stall-backup") and len(args) == 1:
                print(backup(fd, args[0], interrupt=command == "interrupt-backup",
                             interrupt_publication=command == "interrupt-publication",
                             interrupt_before=command == "interrupt-before-publication",
                             stall=command == "stall-backup"))
            elif command in ("prove-namespace-collision", "prove-namespace-replacement") and len(args) == 2:
                prove_restore_namespace(workspace, fd, *args, command.rsplit("-", 1)[1])
            elif command in ("namespace-restore-collision", "namespace-restore-replacement") and len(args) == 2:
                require(os.environ.get("GITHUB_ACTIONS") == "true"
                        and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "namespace_test_ci_only")
                restore(fd, *args, namespace_test=command.rsplit("-", 1)[1])
                raise RuntimeError("expected_namespace_refusal_not_observed")
            elif command == "restore-preview" and len(args) == 1:
                print(restore_preview(fd, args[0]))
            elif command in ("restore", "interrupt-restore", "stall-restore",
                             "interrupt-restore-before-publication",
                             "interrupt-restore-after-publication") and len(args) == 2:
                restore(fd, *args, interrupt=command == "interrupt-restore",
                        stall=command == "stall-restore",
                        interrupt_before=command == "interrupt-restore-before-publication",
                        interrupt_publication=command == "interrupt-restore-after-publication")
                print("L2b Linux multi-file fixture restored: independent bytes and native metadata matched")
            elif command in ("watchdog-backup", "watchdog-restore"):
                prove_watchdog(command, workspace, args)
            elif command == "fault-restore-metadata" and len(args) == 2:
                with patch.object(os, "utime", side_effect=OSError(errno.EPERM, "injected metadata denial")) as fault:
                    try:
                        restore(fd, *args)
                    except OSError as exc:
                        require(exc.errno == errno.EPERM and fault.call_count == 1, "unexpected_metadata_fault")
                        raise InjectedStreamFailure("metadata") from exc
                raise RuntimeError("expected_metadata_fault_not_observed")
            elif command.startswith(("fault-backup-", "fault-restore-")):
                _, phase, fault = command.split("-", 2)
                require(fault in {"short-write", "flush", "timeout"}, "invalid_fault")
                with patch.object(sys.modules[__name__], "stream_copy", side_effect=fault_stream(fault)):
                    if phase == "backup" and len(args) == 1:
                        backup(fd, args[0])
                    elif phase == "restore" and len(args) == 2:
                        restore(fd, *args)
                    else:
                        raise RuntimeError("invalid_invocation")
                raise RuntimeError("expected_stream_fault_not_observed")
            elif command == "check-restored" and len(args) == 2:
                check_restored(fd, *args)
            elif command == "verify-backup" and len(args) == 1:
                verified_backup(stack, fd, args[0])
                print("L2b Linux multi-file backup verified")
            else:
                raise RuntimeError("invalid_invocation")
        return 0
    except InjectedStreamFailure as exc:
        print("L2b Linux injected stream fault observed: " + str(exc), file=sys.stderr)
        return 76
    except (OSError, ValueError, RuntimeError, AuditError, KeyError, TypeError, IndexError) as exc:
        # Fixed RuntimeError categories originate exclusively in this script.
        # Other exceptions may contain private native paths/IDs; never print them.
        print("L2b fixed recovery refused: " + (str(exc) if type(exc) is RuntimeError else type(exc).__name__),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

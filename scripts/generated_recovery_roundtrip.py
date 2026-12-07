"""First actual generated-only Linux backup/restore vertical slice.

CI-only fixed fixture. No configurable source, product API or recovery authority.
Separate processes carry exact preview/commit digests through the trusted runner.
"""
from __future__ import annotations

import hashlib
import json
import os
import signal
import stat
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from docrefactor.generated_recovery import (
    BINDINGS, PHASE_SECONDS, GeneratedEntry, GeneratedManifest, build_manifest,
    check_manifest_binding, directory_identity_digest, observe_source_handle,
    source_revision_digest,
)
from docrefactor.generated_recovery_metadata import LinuxRecoveryMetadata, observe_linux_metadata
from docrefactor.generated_recovery_scope import _mount_id, minimum_copy_space
from generated_recovery_probe import (
    DATA, NAME, assert_native, expected_metadata, open_dir, owned_private_directory,
    require, set_metadata,
)

MAX_RECORD = 8192
CHUNK = 16  # Exercise multiple actual reads/writes even for the small fixed fixture.


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def digest(value: object) -> str:
    return sha(encode(value))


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


def metadata_from_record(record: dict[str, object]) -> LinuxRecoveryMetadata:
    require(record == metadata_record(expected_metadata()), "manifest_metadata_changed")
    acl = record["access_acl"]
    require(isinstance(acl, str), "fixture_acl_missing")
    return LinuxRecoveryMetadata(int(record["uid"]), int(record["gid"]), int(record["mode"]),
                                 int(record["mtime_ns"]), bytes.fromhex(acl))


def source_context(stack: ExitStack, workspace: int) -> tuple[int, GeneratedManifest]:
    require(owned_private_directory(workspace), "workspace_not_private")
    require(os.access(".", os.W_OK | os.X_OK, dir_fd=workspace, effective_ids=True),
            "destination_create_rights_unconfirmed")
    absent(workspace, "state")
    source = open_dir(stack, "source", workspace)
    require(owned_private_directory(source) and _mount_id(source) != _mount_id(workspace)
            and bool(os.fstatvfs(source).f_flag & os.ST_RDONLY), "source_not_read_only")
    require(os.listdir(source) == [NAME], "fixture_selection_changed")
    fd = pinned_file(stack, source, NAME)
    expected = expected_metadata()
    observed = observe_linux_metadata(fd)
    require(observed.metadata == expected and not observed.blockers, "source_metadata_unconfirmed")
    info = os.fstat(fd)
    entry = GeneratedEntry(NAME, len(DATA), sha(DATA), source_revision_digest(info))
    native = observe_source_handle(fd, entry)
    # This fixed external runner establishes provenance and reads only this
    # fixture. Do not ignore new native blockers or claim general admission.
    pending = {"source_path_provenance_unverified", "native_file_flags_unverified",
               "metadata_restore_unverified", "durability_unverified"}
    require(set(native.blockers) == pending, "source_native_prerequisite_failed")
    parent = identity(workspace)
    bindings = {key: digest(["fixed-generated-runner-v1", key]) for key in BINDINGS}
    bindings.update(
        source_root=identity(source), backup_parent=parent, restore_parent=parent,
        principal=digest([os.getuid(), os.geteuid(), os.getegid(), sorted(os.getgroups())]),
        scope=digest([parent, _mount_id(workspace), identity(source), _mount_id(source)]),
        metadata=expected.digest,
    )
    return fd, build_manifest((entry,), bindings)


def stream_copy(source: int, destination: int, expected_sha: str, size: int) -> None:
    deadline = time.monotonic() + PHASE_SECONDS
    revision = source_revision_digest(os.fstat(source))
    os.posix_fallocate(destination, 0, size)
    observed = hashlib.sha256()
    offset = 0
    while offset < size:
        require(time.monotonic() < deadline, "copy_deadline")
        block = os.pread(source, min(CHUNK, size - offset), offset)
        require(bool(block), "source_short_read")
        write_all(destination, block)
        observed.update(block)
        offset += len(block)
    require(not os.pread(source, 1, size) and observed.hexdigest() == expected_sha
            and source_revision_digest(os.fstat(source)) == revision, "source_content_changed")
    os.fsync(destination)


def write_record(stack: ExitStack, parent: int, name: str, record: dict[str, object]) -> str:
    raw = encode(record)
    require(len(raw) <= MAX_RECORD, "manifest_limit")
    fd = new_file(stack, parent, name)
    write_all(fd, raw)
    os.fsync(fd)
    os.fsync(parent)
    reread = pinned_file(stack, parent, name)
    private_file(reread)
    require(os.path.samestat(os.fstat(fd), os.fstat(reread))
            and exact_read(reread, len(raw)) == raw, "manifest_reread_failed")
    return sha(raw)


def preview(workspace: int) -> str:
    require(os.listdir(workspace) == ["source"], "workspace_not_fresh")
    with ExitStack() as stack:
        _, manifest = source_context(stack, workspace)
        return manifest.digest


def backup(workspace: int, approval: str, *, interrupt: bool = False) -> str:
    require(os.listdir(workspace) == ["source"], "workspace_not_fresh")
    with ExitStack() as stack:
        source, manifest = source_context(stack, workspace)
        require(check_manifest_binding(manifest, approval), "backup_approval_changed")
        assert_native(source, expected_metadata())
        entry = manifest.entries[0]
        capacity = os.fstatvfs(workspace)
        reserve_size = minimum_copy_space(entry.size, 1, capacity.f_frsize)
        require(capacity.f_bavail * capacity.f_frsize >= reserve_size + 2 * capacity.f_frsize
                and capacity.f_favail >= 20, "destination_capacity_insufficient")
        target = private_dir(stack, workspace, "backup", create=True)
        reservation = new_file(stack, target, "reservation.bin")
        # Keep the actual reservation until the disposable environment is
        # disposed. The output files additionally allocate their own blocks.
        os.posix_fallocate(reservation, 0, reserve_size)
        os.fsync(reservation)
        data = new_file(stack, target, "data.bin")
        stream_copy(source, data, entry.expected_sha256, entry.size)
        reread = pinned_file(stack, target, "data.bin")
        private_file(reread)
        require(os.path.samestat(os.fstat(data), os.fstat(reread))
                and exact_read(reread, entry.size) == DATA, "backup_reread_mismatch")
        assert_native(source, expected_metadata())
        require(source_revision_digest(os.fstat(source)) == entry.source_revision,
                "source_revision_changed")
        if interrupt:
            os.fsync(target)
            os.fsync(workspace)
            os.kill(os.getpid(), signal.SIGKILL)
        # Publication follows successful reread and unchanged-source check.
        record = {"version": 1, "profile": "fixed-linux-generated-only",
                  "approval": approval, "workspace": identity(workspace),
                  "backup": identity(target), "source_revision": entry.source_revision,
                  "bytes": entry.size, "sha256": entry.expected_sha256,
                  "data_revision": source_revision_digest(os.fstat(reread)),
                  "reservation_revision": source_revision_digest(os.fstat(reservation)),
                  "reservation_size": reserve_size, "metadata": metadata_record(expected_metadata())}
        result = write_record(stack, target, "complete.json", record)
        os.fsync(workspace)
        return result


def verified_backup(stack: ExitStack, workspace: int, anchor: str
                    ) -> tuple[int, LinuxRecoveryMetadata, str]:
    _, manifest = source_context(stack, workspace)
    target = private_dir(stack, workspace, "backup")
    require(set(os.listdir(target)) == {"data.bin", "complete.json", "reservation.bin"},
            "backup_incomplete_or_unexpected")
    record_fd = pinned_file(stack, target, "complete.json")
    private_file(record_fd)
    raw = exact_read(record_fd, os.fstat(record_fd).st_size)
    require(sha(raw) == anchor, "backup_anchor_mismatch")
    record = json.loads(raw)
    require(type(record) is dict and encode(record) == raw, "backup_record_invalid")
    data = pinned_file(stack, target, "data.bin")
    reservation = pinned_file(stack, target, "reservation.bin")
    private_file(data)
    private_file(reservation)
    entry = manifest.entries[0]
    expected_record = {"version": 1, "profile": "fixed-linux-generated-only",
                       "approval": manifest.digest, "workspace": identity(workspace),
                       "backup": identity(target), "source_revision": entry.source_revision,
                       "bytes": entry.size, "sha256": entry.expected_sha256,
                       "data_revision": source_revision_digest(os.fstat(data)),
                       "reservation_revision": source_revision_digest(os.fstat(reservation)),
                       "reservation_size": minimum_copy_space(entry.size, 1, os.fstatvfs(workspace).f_frsize),
                       "metadata": metadata_record(expected_metadata())}
    require(record == expected_record, "backup_record_binding_changed")
    require(exact_read(data, entry.size) == DATA and sha(DATA) == entry.expected_sha256
            and os.fstat(reservation).st_size == record["reservation_size"], "backup_integrity_failed")
    return data, metadata_from_record(record["metadata"]), identity(target)


def restore_preview(workspace: int, anchor: str) -> str:
    absent(workspace, "restore")
    with ExitStack() as stack:
        _, _, backup_id = verified_backup(stack, workspace, anchor)
        return digest(["restore", identity(workspace), backup_id, anchor])


def restore(workspace: int, anchor: str, approval: str) -> None:
    require(restore_preview(workspace, anchor) == approval, "restore_approval_changed")
    with ExitStack() as stack:
        data, metadata, backup_id = verified_backup(stack, workspace, anchor)
        require(digest(["restore", identity(workspace), backup_id, anchor]) == approval,
                "restore_binding_changed")
        target = private_dir(stack, workspace, "restore", create=True)
        require(identity(target) != backup_id, "restore_destination_alias")
        out = new_file(stack, target, NAME)
        stream_copy(data, out, sha(DATA), len(DATA))
        set_metadata(out, metadata)
        reread = pinned_file(stack, target, NAME)
        require(os.path.samestat(os.fstat(out), os.fstat(reread)), "restore_identity_changed")
        assert_native(reread, expected_metadata())
        require(observe_linux_metadata(reread).metadata == metadata, "restore_metadata_mismatch")
        # Revalidate the unchanged backup and independent original source.
        verified_backup(stack, workspace, anchor)
        source, _ = source_context(stack, workspace)
        assert_native(source, expected_metadata())
        write_record(stack, target, "restored.json",
                     {"version": 1, "backup": anchor, "approval": approval,
                      "restore": identity(target), "bytes": len(DATA), "sha256": sha(DATA),
                      "metadata": metadata.digest})
        os.fsync(workspace)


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
        root = Path(os.environ["RUNNER_TEMP"]).resolve()
        require(workspace.parent == root and workspace.name.startswith("docrefactor-l2b-"),
                "generated_runner_workspace_required")
        require(all(len(arg) == 64 and all(c in "0123456789abcdef" for c in arg) for arg in args),
                "invalid_approval_digest")
        with ExitStack() as stack:
            fd = open_dir(stack, workspace)
            require(owned_private_directory(fd), "workspace_not_private")
            if command == "preview" and not args:
                print(preview(fd))
            elif command in ("backup", "interrupt-backup") and len(args) == 1:
                print(backup(fd, args[0], interrupt=command == "interrupt-backup"))
            elif command == "restore-preview" and len(args) == 1:
                print(restore_preview(fd, args[0]))
            elif command == "restore" and len(args) == 2:
                restore(fd, *args)
                print("L2b Linux fixed fixture restored: independent bytes and native metadata matched")
            elif command == "verify-backup" and len(args) == 1:
                verified_backup(stack, fd, args[0])
                print("L2b Linux fixed backup verified")
            else:
                raise RuntimeError("invalid_invocation")
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        # Fixed RuntimeError categories originate exclusively in this script.
        # Other exceptions may contain private native paths/IDs; never print them.
        print("L2b fixed recovery refused: " + (str(exc) if type(exc) is RuntimeError else type(exc).__name__),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

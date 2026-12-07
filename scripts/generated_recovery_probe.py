"""CI-only native feasibility witness. No product backup/restore API.

The external fixture setup owns the disposable directory and read-only mount.
Only fixed fictional bytes and exact independently specified metadata are used.
"""
from __future__ import annotations

import errno
import os
import stat
import struct
import sys
from contextlib import ExitStack
from pathlib import Path

from docrefactor.generated_recovery import source_revision_digest
from docrefactor.generated_recovery_metadata import ACL_NAME, LinuxRecoveryMetadata, observe_linux_metadata
from docrefactor.generated_recovery_scope import _mount_id

DATA = b"DocRefactor generated-only recovery witness\n"
NAME = "fictional.txt"
MTIME = 1234567890123456789
MODE = 0o640


def require(condition: bool, code: str) -> None:
    if not condition:
        raise RuntimeError(code)


def expected_metadata() -> LinuxRecoveryMetadata:
    undefined = 0xFFFFFFFF
    uid = os.geteuid()
    acl = struct.pack("<I", 2) + b"".join(
        struct.pack("<HHI", *entry)
        for entry in ((1, 6, undefined), (2, 4, uid + 1), (4, 0, undefined),
                      (16, 4, undefined), (32, 0, undefined))
    )
    return LinuxRecoveryMetadata(uid, os.getegid(), MODE, MTIME, acl)


def owned_private_directory(fd: int) -> bool:
    info = os.fstat(fd)
    return (stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700 and not os.listxattr(fd))


def open_dir(stack: ExitStack, name: str | Path, parent: int | None = None) -> int:
    fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                 dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def open_file(stack: ExitStack, parent: int, flags: int) -> int:
    fd = os.open(NAME, flags | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                 0o600, dir_fd=parent)
    stack.callback(os.close, fd)
    return fd


def assert_native(fd: int, expected: LinuxRecoveryMetadata) -> None:
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "witness_not_regular")
    require(info.st_size == len(DATA) and os.pread(fd, len(DATA) + 1, 0) == DATA,
            "witness_bytes_mismatch")
    require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), info.st_mtime_ns)
            == (expected.uid, expected.gid, expected.mode, expected.mtime_ns),
            "witness_native_metadata_mismatch")
    require(os.listxattr(fd) == [ACL_NAME] and os.getxattr(fd, ACL_NAME) == expected.access_acl,
            "witness_native_acl_mismatch")


def set_metadata(fd: int, metadata: LinuxRecoveryMetadata) -> None:
    require(metadata.access_acl is not None, "witness_acl_missing")
    info = os.fstat(fd)
    if (info.st_uid, info.st_gid) != (metadata.uid, metadata.gid):
        os.fchown(fd, metadata.uid, metadata.gid)
    os.fchmod(fd, metadata.mode)
    os.setxattr(fd, ACL_NAME, metadata.access_acl)
    os.utime(fd, ns=(MTIME, metadata.mtime_ns))
    os.fsync(fd)


def prepare(workspace: int) -> None:
    require(not os.listdir(workspace), "fixture_workspace_not_empty")
    expected = expected_metadata()
    with ExitStack() as stack:
        os.mkdir("source", 0o700, dir_fd=workspace)
        source = open_dir(stack, "source", workspace)
        require(owned_private_directory(source), "fixture_source_not_private")
        fd = open_file(stack, source, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        require(os.write(fd, DATA) == len(DATA), "fixture_short_write")
        set_metadata(fd, expected)
        assert_native(fd, expected)
        os.fsync(source)
        os.fsync(workspace)


def probe(workspace: int) -> None:
    require(os.listdir(workspace) == ["source"], "fixture_workspace_changed")
    expected = expected_metadata()
    with ExitStack() as stack:
        source = open_dir(stack, "source", workspace)
        require(owned_private_directory(source), "fixture_source_not_private")
        require(_mount_id(source) != _mount_id(workspace)
                and bool(os.fstatvfs(source).f_flag & os.ST_RDONLY),
                "fixture_read_only_mount_required")
        require(os.listdir(source) == [NAME], "fixture_selection_changed")
        fd = open_file(stack, source, os.O_RDONLY)
        require(_mount_id(fd) == _mount_id(source), "fixture_nested_mount")
        assert_native(fd, expected)
        revision = source_revision_digest(os.fstat(fd))
        observed = observe_linux_metadata(fd)
        require(observed.metadata == expected and not observed.blockers,
                "fixture_metadata_observation_failed")
        # Do not truncate or write: native denial must occur at open itself.
        try:
            denied = os.open(NAME, os.O_WRONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                             dir_fd=source)
        except OSError as exc:
            require(exc.errno == errno.EROFS, "fixture_write_denial_not_read_only")
        else:
            os.close(denied)
            raise RuntimeError("fixture_write_open_unexpectedly_allowed")
        # This is a single generated witness, not a backup or restore record.
        # Its data comes from the fixed constant, not an arbitrary source.
        os.mkdir("metadata-witness", 0o700, dir_fd=workspace)
        witness = open_dir(stack, "metadata-witness", workspace)
        require(owned_private_directory(witness) and _mount_id(witness) == _mount_id(workspace),
                "fixture_witness_not_private")
        out = open_file(stack, witness, os.O_RDWR | os.O_CREAT | os.O_EXCL)
        os.posix_fallocate(out, 0, len(DATA))
        require(os.write(out, DATA) == len(DATA), "witness_short_write")
        set_metadata(out, observed.metadata)
        os.fsync(witness)
        os.fsync(workspace)
        # Reopen by name and compare actual bytes and reconstructable metadata
        # with independent fixture expectations, not only the observed digest.
        reread = open_file(stack, witness, os.O_RDONLY)
        require(os.path.samestat(os.fstat(out), os.fstat(reread)), "witness_identity_changed")
        assert_native(reread, expected)
        require(observe_linux_metadata(reread).metadata == expected, "witness_observation_mismatch")
        assert_native(fd, expected)
        require(source_revision_digest(os.fstat(fd)) == revision, "fixture_source_revision_changed")


def main() -> int:
    try:
        require(sys.platform == "linux" and os.getuid() == os.geteuid() != 0,
                "non_elevated_linux_required")
        with open("/proc/self/status", encoding="ascii") as status:
            caps = dict(line.strip().split(":", 1) for line in status if line.startswith(("CapEff:", "CapPrm:")))
        require(set(caps) == {"CapEff", "CapPrm"} and all(int(value, 16) == 0 for value in caps.values()),
                "non_elevated_capabilities_required")
        require(len(sys.argv) == 3 and sys.argv[1] in ("prepare", "probe"), "invalid_probe_invocation")
        workspace = Path(sys.argv[2])
        root = Path(os.environ["RUNNER_TEMP"]).resolve()
        require(workspace.parent == root and workspace.name.startswith("docrefactor-l2b-"),
                "generated_runner_workspace_required")
        with ExitStack() as stack:
            fd = open_dir(stack, workspace)
            require(owned_private_directory(fd), "fixture_workspace_not_private")
            if sys.argv[1] == "prepare":
                prepare(fd)
                print("L2b generated fixture prepared")
            else:
                probe(fd)
                print("L2b native feasibility witness: read-only denial, exact bytes and metadata, allocation and fsync observed")
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        # Fixed category only; never emit file paths, ACLs or principal IDs.
        print("L2b native feasibility witness unavailable: " + type(exc).__name__, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

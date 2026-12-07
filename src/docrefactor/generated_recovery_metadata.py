"""Private Linux metadata representation for generated-only L2b.

Observations are not restoration authority. No writes or source byte reads.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import stat
import struct
import sys
from dataclasses import dataclass

from .generated_recovery import source_revision_digest

ACL_NAME = "system.posix_acl_access"
MAX_ACL_BYTES = 4096
_UNDEFINED_ID = 0xFFFFFFFF
# EXTENTS describes allocation representation, not a restorable semantic flag.
_EXTENTS = 0x00080000


def validate_access_acl(raw: bytes, mode: int) -> None:
    """Reject malformed or noncanonical Linux POSIX access ACL xattr data."""
    if (type(raw) is not bytes or not 28 <= len(raw) <= MAX_ACL_BYTES
            or (len(raw) - 4) % 8 or raw[:4] != b"\x02\x00\x00\x00"):
        raise ValueError("unsupported_access_acl")
    entries = list(struct.iter_unpack("<HHI", raw[4:]))
    tags = [tag for tag, _, _ in entries]
    if tags != sorted(tags) or any(tag not in (1, 2, 4, 8, 16, 32) for tag in tags):
        raise ValueError("unsupported_access_acl")
    if any(tags.count(tag) != 1 for tag in (1, 4, 32)) or tags.count(16) > 1:
        raise ValueError("unsupported_access_acl")
    if (2 in tags or 8 in tags) and 16 not in tags:
        raise ValueError("unsupported_access_acl")
    for tag in (2, 8):
        ids = [ident for item, _, ident in entries if item == tag]
        if ids != sorted(set(ids)):
            raise ValueError("unsupported_access_acl")
    if any(perm > 7 or (ident == _UNDEFINED_ID) != (tag not in (2, 8))
           for tag, perm, ident in entries):
        raise ValueError("unsupported_access_acl")
    perms = {tag: perm for tag, perm, _ in entries if tag not in (2, 8)}
    if (perms[1] != (mode >> 6) & 7 or perms.get(16, perms[4]) != (mode >> 3) & 7
            or perms[32] != mode & 7):
        raise ValueError("access_acl_mode_mismatch")


@dataclass(frozen=True, repr=False)
class LinuxRecoveryMetadata:
    uid: int
    gid: int
    mode: int
    mtime_ns: int
    # None explicitly represents observed absence, never unknown.
    access_acl: bytes | None

    def __post_init__(self) -> None:
        if (type(self.uid) is not int or not 0 <= self.uid < _UNDEFINED_ID
                or type(self.gid) is not int or not 0 <= self.gid < _UNDEFINED_ID
                or type(self.mode) is not int or not 0 <= self.mode <= 0o777
                or type(self.mtime_ns) is not int or not 0 <= self.mtime_ns < 2**63):
            raise ValueError("unsupported_linux_metadata")
        if self.access_acl is not None:
            validate_access_acl(self.access_acl, self.mode)

    @property
    def digest(self) -> str:
        # Exact reconstructable bytes are kept only in the private object.
        fields = [self.uid, self.gid, self.mode, self.mtime_ns,
                  None if self.access_acl is None else self.access_acl.hex()]
        raw = json.dumps(fields, separators=(",", ":")).encode("ascii")
        return hashlib.sha256(b"generated-linux-metadata-v1\x00" + raw).hexdigest()


@dataclass(frozen=True, repr=False)
class LinuxMetadataObservation:
    metadata: LinuxRecoveryMetadata | None
    blockers: tuple[str, ...]


def _file_flags(fd: int) -> int:
    import fcntl

    # Restrict the ioctl encoding to architectures using asm-generic _IOC.
    if platform.machine().lower() not in ("x86_64", "amd64", "aarch64", "arm64"):
        raise ValueError("native_flags_unsupported")
    size = struct.calcsize("@l")
    request = 0x80000000 | (size << 16) | (ord("f") << 8) | 1
    buffer = bytearray(size)
    fcntl.ioctl(fd, request, buffer, True)
    return int.from_bytes(buffer[:4], sys.byteorder)


def _read_access_acl(fd: int) -> bytes | None:
    names = os.listxattr(fd)
    if any(name != ACL_NAME for name in names):
        raise ValueError("additional_xattrs_unsupported")
    if ACL_NAME not in names:
        return None
    raw = os.getxattr(fd, ACL_NAME)
    if len(raw) > MAX_ACL_BYTES:
        raise ValueError("access_acl_limit")
    return raw


def observe_linux_metadata(fd: int) -> LinuxMetadataObservation:
    """Collect stable reconstructable metadata from a pinned regular file.

    A successful observation does not prove that destination reconstruction,
    timestamp resolution, ownership or durability will succeed.
    """
    if sys.platform != "linux":
        return LinuxMetadataObservation(None, ("native_linux_metadata_unsupported",))
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            return LinuxMetadataObservation(None, ("metadata_not_single_link_regular",))
        if before.st_blocks * 512 < before.st_size:
            return LinuxMetadataObservation(None, ("metadata_sparse_layout_unsupported",))
        flags = _file_flags(fd)
        if flags & ~_EXTENTS:
            return LinuxMetadataObservation(None, ("metadata_file_flags_unsupported",))
        acl = _read_access_acl(fd)
        metadata = LinuxRecoveryMetadata(before.st_uid, before.st_gid,
                                         stat.S_IMODE(before.st_mode), before.st_mtime_ns, acl)
        if (_read_access_acl(fd) != acl or _file_flags(fd) != flags
                or source_revision_digest(os.fstat(fd)) != source_revision_digest(before)):
            return LinuxMetadataObservation(None, ("native_metadata_changed",))
        blockers = []
        if os.geteuid() == 0:
            blockers.append("privileged_principal")
        if metadata.uid != os.geteuid() or metadata.gid not in {os.getegid(), *os.getgroups()}:
            blockers.append("metadata_ownership_reconstruction_unconfirmed")
        return LinuxMetadataObservation(metadata, tuple(blockers))
    except (OSError, ValueError, OverflowError, NotImplementedError):
        return LinuxMetadataObservation(None, ("native_linux_metadata_unavailable_or_unsupported",))

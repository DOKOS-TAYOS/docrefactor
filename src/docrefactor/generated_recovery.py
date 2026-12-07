"""Internal generated-only L2b manifest and native prerequisite observations.

No source byte reads, destination creation, recovery approval or public entry
point. Descriptor observations cannot establish path provenance or isolation.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import sys
from collections.abc import Mapping
from dataclasses import dataclass

MAX_FILES = 32
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_TOTAL_BYTES = 64 * 1024 * 1024
MAX_COMPONENTS = 8
PHASE_SECONDS = 60
WATCHDOG_SECONDS = 120
PROFILE = "generated-local-v1"
BINDINGS = frozenset({
    "source_root", "scope", "scan", "policy", "principal",
    "backup_parent", "restore_parent", "metadata", "retention", "predecessor",
})
_DIGEST = re.compile(r"[0-9a-f]{64}")
_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,119}")
_RESERVED = frozenset({"CON", "PRN", "AUX", "NUL"} |
                      {f"{prefix}{i}" for prefix in ("COM", "LPT") for i in range(1, 10)})


def _digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=True, sort_keys=True,
                                     separators=(",", ":")).encode("ascii")).hexdigest()


def _is_digest(value: object) -> bool:
    return type(value) is str and _DIGEST.fullmatch(value) is not None


@dataclass(frozen=True, repr=False)
class GeneratedEntry:
    relative_path: str
    size: int
    expected_sha256: str
    source_revision: str


@dataclass(frozen=True, repr=False)
class GeneratedManifest:
    entries: tuple[GeneratedEntry, ...]
    bindings: tuple[tuple[str, str], ...]
    total_bytes: int
    digest: str


def _validate_entry(entry: GeneratedEntry) -> tuple[str, ...]:
    if type(entry) is not GeneratedEntry or type(entry.relative_path) is not str:
        raise ValueError("invalid_generated_entry")
    if len(entry.relative_path) > MAX_COMPONENTS * 121:
        raise ValueError("invalid_generated_path")
    parts = entry.relative_path.split("/")
    if not 1 <= len(parts) <= MAX_COMPONENTS or any(
        not _COMPONENT.fullmatch(part) or part.endswith(".")
        or part.split(".", 1)[0].upper() in _RESERVED for part in parts
    ):
        raise ValueError("invalid_generated_path")
    if type(entry.size) is not int or not 0 <= entry.size <= MAX_FILE_BYTES:
        raise ValueError("generated_file_limit")
    if not _is_digest(entry.expected_sha256) or not _is_digest(entry.source_revision):
        raise ValueError("invalid_generated_digest")
    return tuple(part.lower() for part in parts)


def build_manifest(entries: tuple[GeneratedEntry, ...],
                   bindings: Mapping[str, str]) -> GeneratedManifest:
    """Bind independent fixture expectations to exact opaque reviewed inputs.

    Digests are not signatures or evidence of actual authority, identity,
    isolation or fixture origin. The caller must establish those independently.
    """
    if type(entries) is not tuple or not 1 <= len(entries) <= MAX_FILES:
        raise ValueError("generated_count_limit")
    if set(bindings) != BINDINGS or not all(_is_digest(v) for v in bindings.values()):
        raise ValueError("invalid_generated_binding")
    # Parent identities may coincide; final destinations are distinct fixed
    # children. A separate native overlap check is still mandatory.
    aliases: set[tuple[str, ...]] = set()
    directory_spellings: dict[tuple[str, ...], tuple[str, ...]] = {}
    total = 0
    for entry in entries:
        key = _validate_entry(entry)
        if any(key[:len(old)] == old or old[:len(key)] == key for old in aliases):
            raise ValueError("ambiguous_generated_path")
        aliases.add(key)
        original = tuple(entry.relative_path.split("/"))
        for depth in range(1, len(key)):
            prefix = key[:depth]
            spelling = original[:depth]
            if directory_spellings.setdefault(prefix, spelling) != spelling:
                raise ValueError("ambiguous_generated_path")
        total += entry.size
    if total > MAX_TOTAL_BYTES:
        raise ValueError("generated_total_limit")
    ordered = tuple(sorted(entries, key=lambda item: item.relative_path))
    bound = tuple(sorted(bindings.items()))
    digest = _digest({
        "profile": PROFILE,
        "purpose": "generated_only_recovery",
        "limits": [MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES, MAX_COMPONENTS,
                   PHASE_SECONDS, WATCHDOG_SECONDS],
        "destinations": ["backup", "restore"],
        "bindings": bound,
        "entries": [(e.relative_path, e.size, e.expected_sha256, e.source_revision)
                    for e in ordered],
    })
    return GeneratedManifest(ordered, bound, total, digest)


def check_manifest_binding(manifest: GeneratedManifest, reviewed_digest: str) -> bool:
    """Check integrity and exact reviewed digest, not a grant to write."""
    if type(manifest) is not GeneratedManifest or not _is_digest(reviewed_digest):
        return False
    try:
        if type(manifest.bindings) is not tuple or type(manifest.total_bytes) is not int:
            return False
        rebuilt = build_manifest(manifest.entries, dict(manifest.bindings))
        return rebuilt == manifest and rebuilt.digest == reviewed_digest
    except (ValueError, TypeError):
        return False


def source_revision_digest(info: os.stat_result) -> str:
    """Linux observation binding, not a reproducible restoration timestamp."""
    return _digest([info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
                    info.st_uid, info.st_gid, info.st_size,
                    info.st_mtime_ns, info.st_ctime_ns])


def directory_identity_digest(info: os.stat_result) -> str:
    return _digest([info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode])


@dataclass(frozen=True)
class NativeObservation:
    blockers: tuple[str, ...]

    @property
    def executable(self) -> bool:
        return False


def _linux_mount_read_only(fd: int) -> bool:
    return bool(os.fstatvfs(fd).f_flag & os.ST_RDONLY)


def observe_source_handle(fd: int, expected: GeneratedEntry) -> NativeObservation:
    """Inspect an already opened descriptor; never read source content."""
    _validate_entry(expected)
    if sys.platform != "linux":
        return NativeObservation(("native_source_profile_unsupported",))
    import fcntl

    blockers = ["source_path_provenance_unverified", "native_file_flags_unverified",
                "metadata_restore_unverified", "durability_unverified"]
    if os.geteuid() == 0:
        blockers.append("privileged_principal")
    try:
        before = os.fstat(fd)
        flags = fcntl.fcntl(fd, fcntl.F_GETFL)
        if flags & os.O_ACCMODE != os.O_RDONLY or flags & getattr(os, "O_PATH", 0):
            blockers.append("source_handle_not_read_only")
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            blockers.append("source_not_single_link_regular")
        if before.st_size != expected.size or source_revision_digest(before) != expected.source_revision:
            blockers.append("source_revision_changed")
        if not _linux_mount_read_only(fd):
            blockers.append("source_mount_not_read_only")
        if before.st_blocks * 512 < before.st_size:
            blockers.append("source_sparse_or_unsupported_layout")
        # A name alone is not recoverable ACL metadata. Do not fetch or expose
        # attribute values until the reconstruction contract is implemented.
        if any(name != "system.posix_acl_access" for name in os.listxattr(fd)):
            blockers.append("source_additional_xattrs")
        if source_revision_digest(os.fstat(fd)) != source_revision_digest(before):
            blockers.append("source_revision_changed_during_observation")
    except (OSError, ValueError, OverflowError):
        blockers.append("native_source_observation_unavailable")
    return NativeObservation(tuple(blockers))


def observe_destination_parent(fd: int, expected_identity: str,
                               child: str) -> NativeObservation:
    """Check a pre-opened Linux private parent and a fixed absent child name.

    This does not create anything or prove source/state disjointness.
    """
    if not _is_digest(expected_identity) or child not in ("backup", "restore"):
        raise ValueError("invalid_generated_destination")
    if sys.platform != "linux":
        return NativeObservation(("native_destination_profile_unsupported",))
    blockers = ["destination_overlap_unverified", "destination_path_provenance_unverified",
                "destination_capacity_unverified", "durability_unverified"]
    if os.geteuid() == 0:
        blockers.append("privileged_principal")
    try:
        before = os.fstat(fd)
        if not stat.S_ISDIR(before.st_mode) or directory_identity_digest(before) != expected_identity:
            blockers.append("destination_identity_changed")
        if before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o700:
            blockers.append("destination_parent_not_private")
        if _linux_mount_read_only(fd) or not os.access(
            ".", os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True
        ):
            blockers.append("destination_create_rights_unconfirmed")
        if os.listxattr(fd):
            blockers.append("destination_parent_xattrs_unsupported")
        try:
            os.stat(child, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            blockers.append("destination_already_exists")
        if directory_identity_digest(os.fstat(fd)) != directory_identity_digest(before):
            blockers.append("destination_identity_changed_during_observation")
    except (OSError, ValueError, OverflowError, NotImplementedError):
        blockers.append("native_destination_observation_unavailable")
    return NativeObservation(tuple(blockers))

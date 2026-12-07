"""Read-only, descriptor-relative scope observations for the L2b experiment.

The caller supplies a trusted, freshly generated workspace descriptor, never
a product configuration. Fixed children are source, backup and restore.
These observations do not authenticate the caller or grant persistence.
"""
from __future__ import annotations

import os
import stat
import sys
import time

from .generated_recovery import (
    MAX_TOTAL_BYTES, MAX_FILES, MAX_COMPONENTS, PHASE_SECONDS,
    GeneratedManifest, NativeObservation, check_manifest_binding,
    directory_identity_digest, observe_destination_parent, observe_source_handle,
    source_revision_digest,
)

from .generated_recovery_metadata import observe_linux_metadata

# Conservative preliminary allocation allowance, not a reservation or a
# guarantee of available space in the presence of quotas or other processes.
METADATA_ALLOWANCE = 1024 * 1024


def minimum_copy_space(total: int, count: int, block_size: int) -> int:
    """Upper bound for rounding data blocks plus a bounded metadata allowance."""
    if (type(total) is not int or not 0 <= total <= MAX_TOTAL_BYTES
            or type(count) is not int or not 1 <= count <= MAX_FILES
            or type(block_size) is not int or not 1 <= block_size <= 1024 * 1024):
        raise ValueError("invalid_generated_capacity")
    return 2 * (total + count * (block_size - 1) + METADATA_ALLOWANCE)


def _mount_id(fd: int) -> int:
    # Linux procfs descriptor information distinguishes bind mounts even
    # when st_dev and st_ino happen to match. Never log the native identifier.
    with open(f"/proc/self/fdinfo/{fd}", "rb") as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise ValueError("mount_identity_unavailable")
    lines = [line.split()[1:] for line in raw.splitlines() if line.startswith(b"mnt_id:")]
    if len(lines) != 1 or len(lines[0]) != 1 or not lines[0][0].isdigit():
        raise ValueError("mount_identity_unavailable")
    return int(lines[0][0])


def _open_directory(parent: int, name: str) -> int:
    return os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC,
                   dir_fd=parent)


def _same_mount(fd: int, root_stat: os.stat_result, mount: int) -> bool:
    return os.fstat(fd).st_dev == root_stat.st_dev and _mount_id(fd) == mount


def _observe_entry(source: int, mount: int, entry: object) -> tuple[str, ...]:
    # The caller validated the immutable manifest, including every component.
    from .generated_recovery import GeneratedEntry
    if not isinstance(entry, GeneratedEntry):
        return ("invalid_generated_entry",)
    parts = entry.relative_path.split("/")
    opened: list[int] = []
    root_stat = os.fstat(source)
    try:
        current = source
        for part in parts[:-1]:
            current = _open_directory(current, part)
            opened.append(current)
            if not _same_mount(current, root_stat, mount):
                return ("source_nested_mount",)
        # O_PATH does not open a device for I/O and does not follow a link.
        leaf = os.open(parts[-1], os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC,
                       dir_fd=current)
        opened.append(leaf)
        info = os.fstat(leaf)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return ("source_not_single_link_regular",)
        if not _same_mount(leaf, root_stat, mount):
            return ("source_nested_mount",)
        if source_revision_digest(info) != entry.source_revision or info.st_size != entry.size:
            return ("source_revision_changed",)
        # Reopen the pinned regular file, not its mutable relative path.
        read_fd = os.open(f"/proc/self/fd/{leaf}", os.O_RDONLY | os.O_CLOEXEC)
        opened.append(read_fd)
        if (not _same_mount(read_fd, root_stat, mount)
                or source_revision_digest(os.fstat(read_fd)) != source_revision_digest(info)):
            return ("source_handle_identity_changed",)
        blockers = observe_source_handle(read_fd, entry).blockers
        metadata = observe_linux_metadata(read_fd)
        return blockers + metadata.blockers
    except (OSError, ValueError, OverflowError):
        return ("source_scoped_open_unavailable",)
    finally:
        for fd in reversed(opened):
            os.close(fd)


def observe_generated_workspace(workspace: int, manifest: GeneratedManifest,
                                reviewed_digest: str) -> NativeObservation:
    """Check exact bindings and relative file handles without reading bytes.

    Capacity is a preliminary observation; native ACL reconstruction, scope
    provenance, mount setup and durability remain independent acceptance gates.
    """
    if not check_manifest_binding(manifest, reviewed_digest):
        return NativeObservation(("generated_manifest_binding_invalid",))
    if sys.platform != "linux":
        return NativeObservation(("native_workspace_profile_unsupported",))
    blockers = {"generated_fixture_provenance_unverified",
                "external_mount_aliases_unverified", "capacity_reservation_unverified",
                "native_metadata_reconstruction_unverified", "durability_unverified"}
    bound = dict(manifest.bindings)
    deadline = time.monotonic() + PHASE_SECONDS
    source = None
    try:
        parent_info = os.fstat(workspace)
        identity = directory_identity_digest(parent_info)
        if (not stat.S_ISDIR(parent_info.st_mode)
                or identity != bound["backup_parent"] or identity != bound["restore_parent"]):
            return NativeObservation(("generated_workspace_binding_changed",))
        for child in ("backup", "restore"):
            blockers.update(observe_destination_parent(workspace, identity, child).blockers)
        # Never inspect application state. Its presence in this fixed
        # disposable workspace is outside the experiment profile.
        try:
            os.stat("state", dir_fd=workspace, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            return NativeObservation(("generated_workspace_state_present",))
        source = _open_directory(workspace, "source")
        root_info = os.fstat(source)
        if directory_identity_digest(root_info) != bound["source_root"]:
            return NativeObservation(("generated_source_binding_changed",))
        if root_info.st_dev != parent_info.st_dev:
            return NativeObservation(("generated_source_device_changed",))
        mount = _mount_id(source)
        if mount == _mount_id(workspace):
            blockers.add("source_not_separate_mount")
        if not os.fstatvfs(source).f_flag & os.ST_RDONLY:
            blockers.add("source_mount_not_read_only")
        capacity = os.fstatvfs(workspace)
        required = minimum_copy_space(manifest.total_bytes, len(manifest.entries), capacity.f_frsize)
        if capacity.f_bavail < 0 or capacity.f_bavail * capacity.f_frsize < required:
            blockers.add("destination_space_insufficient")
        # Count also the possible directory entries and manifests; this is
        # conservative and is not a native allocation/reservation.
        if capacity.f_favail < 2 * (len(manifest.entries) * MAX_COMPONENTS + 2):
            blockers.add("destination_inode_capacity_insufficient_or_unknown")
        if not blockers.intersection({"destination_already_exists", "destination_identity_changed",
                                      "destination_parent_not_private"}):
            for entry in manifest.entries:
                if time.monotonic() >= deadline:
                    blockers.add("generated_observation_deadline")
                    break
                blockers.update(_observe_entry(source, mount, entry))
        if (directory_identity_digest(os.fstat(workspace)) != identity
                or directory_identity_digest(os.fstat(source)) != bound["source_root"]
                or _mount_id(source) != mount):
            blockers.add("generated_workspace_changed_during_observation")
    except (OSError, ValueError, OverflowError, NotImplementedError):
        blockers.add("native_workspace_observation_unavailable")
    finally:
        if source is not None:
            os.close(source)
    return NativeObservation(tuple(sorted(blockers)))

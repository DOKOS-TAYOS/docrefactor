"""Private native recovery worker for a bounded, explicitly designated copy.

Not a source executor. The controller binds the copy read-only and independently
traces each phase. All persistent outputs are exclusive children of the private
workspace. No general backup API, automatic cleanup or overwrite.
"""
from __future__ import annotations

import os
import stat
from contextlib import ExitStack
from pathlib import PurePosixPath

import generated_recovery_roundtrip as native
from docrefactor.generated_recovery import (
    MAX_COMPONENTS, MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES,
    GeneratedEntry, _validate_entry, source_revision_digest,
)
from docrefactor.generated_recovery_metadata import (
    LinuxRecoveryMetadata, _EXTENTS, _file_flags, observe_linux_metadata,
)
from docrefactor.generated_recovery_record import decode_verified_record, digest, encode, sha
from docrefactor.generated_recovery_scope import _mount_id, minimum_copy_space
from docrefactor.permissions import matches_entry

MAX_ENTRIES = 1 + MAX_FILES * MAX_COMPONENTS
PROFILE = "prepared-copy-linux-v3"
RECOVERY = "prepared-recovery"
RECORD = "record.json"
RECEIPT = "verified.json"


def require(ok: bool, code: str) -> None:
    native.require(ok, "prepared_" + code)


def inventory(rows: list[dict]) -> tuple[list[str], list[str], int]:
    """Validate bounded complete portable namespace before any file open."""
    require(type(rows) is list and 2 <= len(rows) <= MAX_ENTRIES, "inventory_limit")
    names = {}
    folded = set()
    total = 0
    files, dirs = [], []
    for row in rows:
        require(type(row) is dict and set(row) == {
            "relative_path", "kind", "size", "mtime_ns", "device", "inode", "mode", "nlink"
        }, "inventory_invalid")
        path, kind = row["relative_path"], row["kind"]
        require(type(path) is str and kind in {"file", "directory"}, "entry_unsupported")
        if path != ".":
            _validate_entry(GeneratedEntry(path, 0, "0" * 64, "0" * 64))
        require(path.casefold() not in folded, "ambiguous_name")
        folded.add(path.casefold())
        names[path] = kind
        if kind == "file":
            size = row["size"]
            require(path != "." and type(size) is int and 0 <= size <= MAX_FILE_BYTES
                    and row["nlink"] == 1, "file_unsupported")
            files.append(path)
            total += size
        else:
            dirs.append(path)
    require(names.get(".") == "directory" and 1 <= len(files) <= MAX_FILES
            and total <= MAX_TOTAL_BYTES, "inventory_limit")
    require(all(names.get(str(PurePosixPath(path).parent)) == "directory"
                for path in names if path != "."), "directory_closure")
    return sorted(files), sorted(dirs), total


def _names(fd: int, expected: set[str]) -> None:
    found = set()
    with os.scandir(fd) as entries:
        for entry in entries:
            require(entry.name in expected, "tree_changed")
            found.add(entry.name)
    require(found == expected, "tree_changed")


def _directory(stack: ExitStack, parent: int, name: str, *, source: bool,
               readonly: bool = True) -> int:
    fd = native.open_dir(stack, name, parent)
    info = os.fstat(fd)
    require(_mount_id(fd) == _mount_id(parent), "nested_mount")
    if source:
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o7022
                and not os.listxattr(fd) and not (_file_flags(fd) & ~_EXTENTS)
                and (not readonly or bool(os.fstatvfs(fd).f_flag & os.ST_RDONLY)),
                "source_directory_unsupported")
    else:
        require(native.owned_private_directory(fd) and not (_file_flags(fd) & ~_EXTENTS),
                "output_directory_unsupported")
    return fd


def _tree(stack: ExitStack, root: int, rows: list[dict], *, source: bool,
          readonly: bool = True) -> dict[str, int]:
    files, dirs, _ = inventory(rows)
    by_path = {row["relative_path"]: row for row in rows}
    handles = {".": root}
    for path in sorted(dirs, key=lambda p: (len(PurePosixPath(p).parts), p)):
        if path != ".":
            item = PurePosixPath(path)
            handles[path] = _directory(stack, handles[str(item.parent)], item.name,
                                       source=source, readonly=readonly)
        expected = {PurePosixPath(p).name for p in by_path if p != "."
                    and str(PurePosixPath(p).parent) == path}
        _names(handles[path], expected)
        if source:
            require(matches_entry(os.fstat(handles[path]), by_path[path]), "historical_directory_changed")
    for path in files:
        item = PurePosixPath(path)
        fd = native.pinned_file(stack, handles[str(item.parent)], item.name)
        if source:
            require(matches_entry(os.fstat(fd), by_path[path])
                    and (not readonly or bool(os.fstatvfs(fd).f_flag & os.ST_RDONLY)),
                    "historical_file_changed")
        handles[path] = fd
    return handles


def _read(fd: int, size: int) -> bytes:
    require(0 <= size <= MAX_FILE_BYTES and os.fstat(fd).st_size == size, "file_size_changed")
    parts = []
    for offset in range(0, size, native.CHUNK):
        length = min(native.CHUNK, size - offset)
        part = os.pread(fd, length, offset)
        require(len(part) == length, "short_read")
        parts.append(part)
    require(not os.pread(fd, 1, size), "file_size_changed")
    return b"".join(parts)


def _observe(fd: int, size: int) -> tuple[bytes, LinuxRecoveryMetadata, str]:
    revision = source_revision_digest(os.fstat(fd))
    before = observe_linux_metadata(fd)
    require(before.metadata is not None and not before.blockers, "metadata_unsupported")
    raw = _read(fd, size)
    after = observe_linux_metadata(fd)
    require(before == after and revision == source_revision_digest(os.fstat(fd)),
            "file_changed_during_read")
    return raw, before.metadata, revision


def _metadata(value: dict) -> LinuxRecoveryMetadata:
    require(type(value) is dict and set(value) == {"uid", "gid", "mode", "mtime_ns", "access_acl"},
            "record_metadata_invalid")
    acl = value["access_acl"]
    result = LinuxRecoveryMetadata(value["uid"], value["gid"], value["mode"], value["mtime_ns"],
                                   None if acl is None else bytes.fromhex(acl))
    require(native.metadata_record(result) == value, "record_metadata_invalid")
    return result


def _read_record(stack: ExitStack, parent: int, name: str, anchor: str) -> dict:
    fd = native.pinned_file(stack, parent, name)
    native.private_file(fd)
    revision = source_revision_digest(os.fstat(fd))
    raw = native.exact_read(fd, os.fstat(fd).st_size)
    require(source_revision_digest(os.fstat(fd)) == revision, "record_changed")
    return decode_verified_record(raw, anchor)


def _write_record(stack: ExitStack, parent: int, name: str, value: dict) -> str:
    raw = encode(value)
    fd = native.new_file(stack, parent, name)
    native.write_all(fd, raw)
    os.fsync(fd)
    os.fsync(parent)
    require(native.exact_read(fd, len(raw)) == raw, "record_write_changed")
    return sha(raw)


def _source(stack: ExitStack, workspace: int, review: dict) -> dict[str, int]:
    rows = review["rows"]
    source = native.open_dir(stack, "copy", workspace)
    info = os.fstat(source)
    require(native.identity(source) == review["source_root"]
            and info.st_dev == os.fstat(workspace).st_dev and _mount_id(source) != _mount_id(workspace)
            and info.st_uid == os.geteuid() and not info.st_mode & 0o7022
            and not os.listxattr(source) and not (_file_flags(source) & ~_EXTENTS)
            and bool(os.fstatvfs(source).f_flag & os.ST_RDONLY), "source_readonly_unconfirmed")
    handles = _tree(stack, source, rows, source=True)
    require({name: source_revision_digest(os.fstat(fd)) for name, fd in handles.items()}
            == review["native_revisions"], "approved_source_revision_changed")
    return handles


def _copy_tree(stack: ExitStack, parent: int, child: str, rows: list[dict],
               inputs: dict[str, int], *, expected: dict | None = None) -> tuple[dict, str]:
    files, dirs, total = inventory(rows)
    fs = os.fstatvfs(parent)
    require(fs.f_bavail * fs.f_frsize >= minimum_copy_space(total, len(files), fs.f_frsize)
            and fs.f_favail >= 2 * len(rows), "capacity_insufficient")
    root = native.private_dir(stack, parent, child, create=True)
    outputs = {".": root}
    for path in sorted(dirs, key=lambda p: (len(PurePosixPath(p).parts), p)):
        if path != ".":
            item = PurePosixPath(path)
            base = outputs[str(item.parent)]
            outputs[path] = native.private_dir(stack, base, item.name, create=True)
            os.fsync(base)
    sizes = {row["relative_path"]: row["size"] for row in rows}
    entries = {}
    for path in files:
        raw, meta, revision = _observe(inputs[path], sizes[path])
        if expected is not None:
            entry = expected[path]
            require(sha(raw) == entry["sha256"] and native.metadata_record(meta) == entry["metadata"],
                    "backup_changed")
        item = PurePosixPath(path)
        base = outputs[str(item.parent)]
        fd = native.new_file(stack, base, item.name)
        native.write_all(fd, raw)
        native.set_metadata(fd, meta)
        os.fsync(base)
        native.assert_native(fd, raw, meta)
        entries[path] = {"sha256": sha(raw), "metadata": native.metadata_record(meta),
                         "source_revision": revision,
                         "output_revision": source_revision_digest(os.fstat(fd))}
    for fd in outputs.values():
        os.fsync(fd)
    os.fsync(parent)
    return entries, native.identity(root)


def backup(workspace: int, review: dict) -> str:
    rows = review["rows"]
    with ExitStack() as stack:
        source = _source(stack, workspace, review)
        revisions = {name: source_revision_digest(os.fstat(fd)) for name, fd in source.items()}
        recovery = native.private_dir(stack, workspace, RECOVERY, create=True)
        os.fsync(workspace)
        entries, identity = _copy_tree(stack, recovery, "backup", rows, source)
        require(all(source_revision_digest(os.fstat(fd)) == revisions[name]
                    for name, fd in source.items()), "source_changed")
        record = {"profile": PROFILE, "review": review, "review_digest": digest(review),
                  "workspace": native.identity(workspace), "recovery": native.identity(recovery),
                  "backup": identity, "entries": entries, "source_revisions": revisions}
        return _write_record(stack, recovery, RECORD, record)


def _verified(stack: ExitStack, workspace: int, anchor: str, code_digest: str,
              *, receipt: bool) -> tuple[dict, dict[str, int], int]:
    recovery = native.private_dir(stack, workspace, RECOVERY)
    record = _read_record(stack, recovery, RECORD, anchor)
    require(set(record) == {"profile", "review", "review_digest", "workspace", "recovery",
                            "backup", "entries", "source_revisions"}
            and record["profile"] == PROFILE and record["workspace"] == native.identity(workspace)
            and record["recovery"] == native.identity(recovery)
            and record["review_digest"] == digest(record["review"])
            and record["review"]["code_digest"] == code_digest, "backup_binding_changed")
    rows = record["review"]["rows"]
    files, _, _ = inventory(rows)
    require(set(record["entries"]) == set(files)
            and set(record["source_revisions"]) == {row["relative_path"] for row in rows},
            "record_entries_changed")
    if receipt:
        value = {"profile": PROFILE, "anchor": anchor, "review_digest": record["review_digest"],
                 "workspace": native.identity(workspace)}
        require(_read_record(stack, recovery, RECEIPT, digest(value)) == value,
                "verification_receipt_changed")
    backup_root = native.private_dir(stack, recovery, "backup")
    require(native.identity(backup_root) == record["backup"], "backup_identity_changed")
    handles = _tree(stack, backup_root, rows, source=False)
    sizes = {row["relative_path"]: row["size"] for row in rows}
    for path in files:
        entry = record["entries"][path]
        require(set(entry) == {"sha256", "metadata", "source_revision", "output_revision"}
                and entry["source_revision"] == record["source_revisions"][path],
                "record_entry_invalid")
        raw, meta, revision = _observe(handles[path], sizes[path])
        require(sha(raw) == entry["sha256"] and meta == _metadata(entry["metadata"])
                and revision == entry["output_revision"], "backup_changed")
    return record, handles, recovery


def verify(workspace: int, anchor: str, review: dict, *, source: bool) -> str:
    with ExitStack() as stack:
        record, backup_handles, _ = _verified(stack, workspace, anchor, review["code_digest"],
                                               receipt=not source)
        if source:
            recovery = native.private_dir(stack, workspace, RECOVERY)
            _names(recovery, {"backup", RECORD})
            require(record["review"] == review, "review_changed")
            rows = review["rows"]
            original = _source(stack, workspace, review)
            sizes = {row["relative_path"]: row["size"] for row in rows}
            for path, entry in record["entries"].items():
                raw, meta, revision = _observe(original[path], sizes[path])
                require(sha(raw) == entry["sha256"] and meta == _metadata(entry["metadata"])
                        and revision == entry["source_revision"]
                        and not os.path.samestat(os.fstat(original[path]), os.fstat(backup_handles[path])),
                        "independent_source_comparison_failed")
            require(all(source_revision_digest(os.fstat(fd)) == record["source_revisions"][path]
                        for path, fd in original.items()), "source_changed")
    return anchor


def restore(workspace: int, anchor: str, review: dict) -> str:
    with ExitStack() as stack:
        record, handles, recovery = _verified(stack, workspace, anchor, review["code_digest"],
                                               receipt=True)
        _names(recovery, {"backup", RECORD, RECEIPT})
        rows = record["review"]["rows"]
        entries, identity = _copy_tree(stack, recovery, "restore", rows, handles,
                                       expected=record["entries"])
        result = {"profile": PROFILE, "anchor": anchor, "restore": identity, "entries": entries}
        return _write_record(stack, recovery, "restored.json", result)


def verify_restore(workspace: int, anchor: str, restore_anchor: str, review: dict) -> str:
    with ExitStack() as stack:
        record, backup_handles, recovery = _verified(stack, workspace, anchor, review["code_digest"],
                                                       receipt=True)
        _names(recovery, {"backup", RECORD, RECEIPT, "restore", "restored.json"})
        result = _read_record(stack, recovery, "restored.json", restore_anchor)
        require(result.get("profile") == PROFILE and result.get("anchor") == anchor
                and set(result.get("entries", {})) == set(record["entries"]), "restore_record_changed")
        root = native.private_dir(stack, recovery, "restore")
        require(native.identity(root) == result.get("restore") and native.identity(root) != record["backup"],
                "restore_identity_changed")
        rows = record["review"]["rows"]
        handles = _tree(stack, root, rows, source=False)
        sizes = {row["relative_path"]: row["size"] for row in rows}
        for path, entry in record["entries"].items():
            raw, meta, revision = _observe(handles[path], sizes[path])
            require(sha(raw) == entry["sha256"] and meta == _metadata(entry["metadata"])
                    and revision == result["entries"][path]["output_revision"]
                    and not os.path.samestat(os.fstat(handles[path]), os.fstat(backup_handles[path])),
                    "restore_changed")
    return restore_anchor

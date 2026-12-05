"""Explicit, bounded, read-only sibling byte-equality analysis.

This is evidence of equality, not permission to remove anything. The source must
be an operator-controlled static copy with OS-level read-only access.
"""

from __future__ import annotations

import hashlib
import os
import sqlite3
import stat
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Iterator

from .core import AuditError, Config, is_link, plain_directory
from .inventory import select_scan, source_id
from .storage import database

CHUNK = 1024 * 1024
MAX_SIBLINGS = 128
WINDOWS = os.name == "nt"


@dataclass
class Budget:
    limit: int
    reserved: int = 0

    def reserve(self, size: int) -> None:
        if size > self.limit - self.reserved:
            raise AuditError("read_budget_exhausted")
        self.reserved += size


def fingerprint(info: os.stat_result) -> tuple[int, ...]:
    """Compare successive observations from the same API."""
    return (
        info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
        info.st_ctime_ns, info.st_mode, info.st_nlink,
        getattr(info, "st_birthtime_ns", -1),
    )


def cross_fingerprint(info: os.stat_result) -> tuple[int, ...]:
    """Compare path and handle identity with platform-consistent timestamps.

    CPython 3.12 deprecated Windows st_ctime; path and handle APIs can report
    creation versus change timestamps (cpython issue 157671). Where available,
    compare the explicit birth time across APIs. Retain ctime in same-API
    before/after comparisons; older Windows versions retain the original check.
    """
    birth = getattr(info, "st_birthtime_ns", None)
    if WINDOWS and birth is not None:
        return (
            info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
            birth, info.st_mode, info.st_nlink,
        )
    return fingerprint(info)


def matches(info: os.stat_result, row: sqlite3.Row) -> bool:
    return (
        not is_link(info) and stat.S_ISREG(info.st_mode)
        and info.st_nlink == row["nlink"] == 1
        and info.st_ino != 0
        and str(info.st_dev) == row["device"]
        and str(info.st_ino) == row["inode"]
        and info.st_size == row["size"]
        and info.st_mtime_ns == row["mtime_ns"]
        and stat.S_IMODE(info.st_mode) == row["mode"]
    )


def verified_path(
    db: sqlite3.Connection, scan_id: str, root: Path, source: str, relative: str,
    *, leaf_device: str | None = None,
) -> Path:
    parts = relative.split("/")
    if any(not p or p in {".", ".."} or "\\" in p or "\x00" in p
           or (os.name == "nt" and ":" in p) for p in parts):
        raise AuditError("unsupported_path")
    # Verify every directory against the observed snapshot. No symlink/reparse
    # traversal is permitted. This does not close all concurrent rename races.
    plain_directory(root)
    root_device: str | None = None
    for index in range(len(parts)):
        parent = root.joinpath(*parts[:index])
        rel = "/".join(parts[:index]) or "."
        observed = db.execute(
            "SELECT kind,device,inode FROM entries "
            "WHERE scan_id=? AND source_id=? AND relative_path=?",
            (scan_id, source, rel),
        ).fetchone()
        info = parent.lstat()
        if (
            observed is None or observed["kind"] != "directory"
            or is_link(info) or not stat.S_ISDIR(info.st_mode)
            or not info.st_ino or str(info.st_ino) != observed["inode"]
            or str(info.st_dev) != observed["device"]
        ):
            raise AuditError("directory_revision_changed")
        device = str(info.st_dev)
        if index == 0:
            root_device = device
            if leaf_device is not None and leaf_device != root_device:
                raise AuditError("mount_boundary")
        elif device != root_device:
            raise AuditError("mount_boundary")
    path = root.joinpath(*parts)
    if root not in path.parents:
        raise AuditError("unsupported_path")
    return path


@contextmanager
def verified_open(
    db: sqlite3.Connection, scan_id: str, root: Path, source: str, row: sqlite3.Row,
) -> Iterator[BinaryIO]:
    path = verified_path(db, scan_id, root, source, row["relative_path"],
                         leaf_device=row["device"])
    before = path.lstat()
    if not matches(before, row):
        raise AuditError("file_revision_changed")
    flags = (
        os.O_RDONLY | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    )
    fd = os.open(path, flags)
    try:
        # fdopen owns the descriptor only after success.
        stream = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        opened = os.fstat(stream.fileno())
        if not matches(opened, row):
            raise AuditError("file_handle_snapshot_mismatch")
        if cross_fingerprint(opened) != cross_fingerprint(before):
            raise AuditError("file_handle_path_mismatch")
        yield stream
        after = os.fstat(stream.fileno())
        verified_path(db, scan_id, root, source, row["relative_path"],
                      leaf_device=row["device"])
        current = path.lstat()
        if fingerprint(after) != fingerprint(opened):
            raise AuditError("file_handle_changed_during_read")
        if (
            not matches(current, row)
            or fingerprint(current) != fingerprint(before)
            or cross_fingerprint(current) != cross_fingerprint(opened)
        ):
            raise AuditError("file_path_changed_during_read")


def read_exact(stream: BinaryIO, length: int) -> bytes:
    data = stream.read(length)
    if len(data) != length:
        raise AuditError("file_revision_changed")
    return data


def digest(
    db: sqlite3.Connection, scan_id: str, root: Path, source: str,
    row: sqlite3.Row, budget: Budget,
) -> str:
    budget.reserve(row["size"])
    sha = hashlib.sha256()
    remaining = row["size"]
    with verified_open(db, scan_id, root, source, row) as stream:
        while remaining:
            length = min(CHUNK, remaining)
            sha.update(read_exact(stream, length))
            remaining -= length
    return sha.hexdigest()


def equal(
    db: sqlite3.Connection, scan_id: str, root: Path, source: str,
    left: sqlite3.Row, right: sqlite3.Row, budget: Budget,
) -> bool:
    if left["size"] != right["size"]:
        return False
    budget.reserve(left["size"] + right["size"])
    remaining = left["size"]
    with (
        verified_open(db, scan_id, root, source, left) as first,
        verified_open(db, scan_id, root, source, right) as second,
    ):
        while remaining:
            length = min(CHUNK, remaining)
            if read_exact(first, length) != read_exact(second, length):
                return False
            remaining -= length
    return True


def duplicates(
    config: Config, *, confirm_read: bool = False, max_file_bytes: int = 64 * CHUNK,
    max_read_bytes: int = 256 * CHUNK, max_groups: int = 1000,
) -> dict[str, object]:
    if not confirm_read:
        raise AuditError("explicit_content_read_required")
    if not (
        0 <= max_file_bytes <= 1024 * CHUNK
        and 0 <= max_read_bytes <= 16 * 1024 * CHUNK
        and 1 <= max_groups <= 10000
    ):
        raise AuditError("invalid_duplicate_limits")
    budget = Budget(max_read_bytes)
    issues: Counter[str] = Counter()
    groups: list[dict[str, object]] = []
    examined = 0
    stopped = False
    with database(config.state, create=False, config=config) as db:
        scan = select_scan(db, config)
        scan_id = scan["id"]
        for index, root in enumerate(config.roots):
            if stopped:
                break
            source = source_id(root)
            candidates = db.execute(
                "SELECT parent_path,size,COUNT(*) AS total FROM entries "
                "WHERE scan_id=? AND source_id=? AND kind='file' "
                "GROUP BY parent_path,size HAVING COUNT(*)>1 "
                "ORDER BY parent_path,size", (scan_id, source),
            )
            for candidate in candidates:
                if examined >= max_groups:
                    issues["group_limit"] += 1
                    stopped = True
                    break
                examined += 1
                size = candidate["size"]
                if size > max_file_bytes:
                    issues["file_size_limit"] += candidate["total"]
                    continue
                if candidate["total"] > MAX_SIBLINGS:
                    issues["sibling_group_limit"] += candidate["total"]
                    continue
                rows = db.execute(
                    "SELECT * FROM entries WHERE scan_id=? AND source_id=? "
                    "AND kind='file' AND parent_path=? AND size=? ORDER BY relative_path",
                    (scan_id, source, candidate["parent_path"], size),
                ).fetchall()
                buckets: dict[str, list[sqlite3.Row]] = {}
                try:
                    for row in rows:
                        if not config.allows("read", index, row["relative_path"], directory=False,
                                             size=row["size"]):
                            issues["read_restricted"] += 1
                            continue
                        if row["nlink"] != 1:
                            issues["hardlink_not_evaluated"] += 1
                            continue
                        try:
                            value = digest(db, scan_id, root, source, row, budget)
                        except AuditError as exc:
                            if str(exc) == "read_budget_exhausted":
                                raise
                            issues[str(exc)] += 1
                        except OSError:
                            issues["file_read_unavailable"] += 1
                        else:
                            buckets.setdefault(value, []).append(row)
                    for bucket in buckets.values():
                        partitions: list[list[sqlite3.Row]] = []
                        for row in bucket:
                            try:
                                for partition in partitions:
                                    if equal(
                                        db, scan_id, root, source, partition[0], row, budget,
                                    ):
                                        partition.append(row)
                                        break
                                else:
                                    partitions.append([row])
                            except AuditError as exc:
                                if str(exc) == "read_budget_exhausted":
                                    raise
                                issues[str(exc)] += 1
                                # A changed representative could invalidate its
                                # whole group. Discard this hash bucket.
                                partitions = []
                                break
                            except OSError:
                                issues["file_read_unavailable"] += 1
                                partitions = []
                                break
                        for partition in partitions:
                            if len(partition) < 2:
                                continue
                            groups.append({
                                "root_index": index, "parent": candidate["parent_path"],
                                "size": size,
                                "items": [
                                    {"item_id": row["item_id"], "path": row["relative_path"]}
                                    for row in partition
                                ],
                                "evidence": "size_sha256_byte_equality",
                                "eligible_for_removal": False,
                                "acl_and_references": "not_evaluated",
                            })
                except AuditError as exc:
                    if str(exc) != "read_budget_exhausted":
                        raise
                    issues[str(exc)] += 1
                    stopped = True
                    break
        return {
            "scan_id": scan_id, "inventory_status": scan["status"],
            "status": "partial" if issues or scan["status"] != "completed" else "completed",
            "groups": groups, "issues": dict(issues), "examined_size_groups": examined,
            "reserved_read_bytes": budget.reserved, "read_budget_bytes": budget.limit,
        }

"""Bounded metadata-only observations of explicitly selected source trees."""

from __future__ import annotations

import os
import sqlite3
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .core import AuditError, Config, is_link
from .storage import database

NAMESPACE = uuid.UUID("cc5f1fc4-5b13-4bdd-938a-ea12de2abb5c")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def source_id(root: Path) -> str:
    return str(uuid.uuid5(NAMESPACE, os.path.normcase(str(root))))


def item_id(source: str, relative: str) -> str:
    return str(uuid.uuid5(uuid.UUID(source), relative))


def _kind(info: os.stat_result) -> str:
    if is_link(info):
        return "link"
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    if stat.S_ISREG(info.st_mode):
        return "file"
    return "unsupported"


class Scanner:
    def __init__(
        self, connection: sqlite3.Connection, scan_id: str, config: Config,
    ) -> None:
        self.db = connection
        self.scan_id = scan_id
        self.config = config
        self.count = 0
        self.issue_count = 0

    def issue(self, source: str, relative: str, category: str) -> None:
        self.db.execute(
            "INSERT INTO issues VALUES (?,?,?,?)",
            (self.scan_id, source, relative, category),
        )
        self.issue_count += 1

    def visit(
        self, path: Path, source: str, relative: str, parent: str | None,
        depth: int, root_device: int, ancestry: frozenset[tuple[int, int]],
    ) -> bool:
        if self.count >= self.config.max_entries:
            self.issue(source, relative, "entry_limit")
            return False
        self.count += 1
        try:
            info = path.lstat()
        except OSError:
            self.issue(source, relative, "metadata_unavailable")
            return True
        kind = _kind(info)
        if relative != "." and any(
            restriction.matches(relative, directory=kind == "directory")
            for restriction in self.config.restrictions
        ):
            self.issue(source, relative, "restricted")
            return True
        self.db.execute(
            "INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                self.scan_id, source, item_id(source, relative), relative, parent,
                kind, info.st_size if kind == "file" else None, info.st_mtime_ns,
                str(info.st_dev), str(info.st_ino), stat.S_IMODE(info.st_mode),
                info.st_nlink,
            ),
        )
        if kind != "directory":
            if kind in {"link", "unsupported"}:
                self.issue(source, relative, "not_followed_" + kind)
            return True
        if depth >= self.config.max_depth:
            self.issue(source, relative, "depth_limit")
            return True
        key = (info.st_dev, info.st_ino)
        if info.st_dev != root_device or (info.st_ino and key in ancestry):
            self.issue(source, relative, "mount_or_cycle")
            return True
        try:
            # Do not follow known symlinks, junctions or mount boundaries.
            # A trusted static copy is required: path checks cannot defeat
            # every concurrent rename/reparse race on all platforms.
            current = path.lstat()
            if _kind(current) != "directory" or (
                current.st_dev, current.st_ino
            ) != key:
                self.issue(source, relative, "directory_changed")
                return True
            with os.scandir(path) as children:
                for child in children:
                    child_relative = (
                        child.name if relative == "." else relative + "/" + child.name
                    )
                    # SQLite TEXT cannot represent surrogate-escaped filenames.
                    try:
                        child_relative.encode("utf-8")
                    except UnicodeError:
                        self.issue(source, relative, "unsupported_filename_encoding")
                        continue
                    if not self.visit(
                        Path(child.path), source, child_relative, relative,
                        depth + 1, root_device, ancestry | {key},
                    ):
                        return False
        except OSError:
            self.issue(source, relative, "directory_unavailable")
        return True

    def run(self) -> None:
        for root in self.config.roots:
            source = source_id(root)
            try:
                info = root.lstat()
            except OSError:
                self.issue(source, ".", "root_unavailable")
                continue
            if _kind(info) != "directory":
                self.issue(source, ".", "root_changed")
                continue
            if not self.visit(root, source, ".", None, 0, info.st_dev, frozenset()):
                break


def scan(config: Config) -> dict[str, object]:
    scan_id = str(uuid.uuid4())
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "INSERT INTO scans VALUES (?,?,?,?,?,?)",
            (scan_id, now(), None, "running", len(config.roots), config.scope_digest),
        )
        scanner = Scanner(db, scan_id, config)
        scanner.run()
        status = "partial" if scanner.issue_count else "completed"
        db.execute(
            "UPDATE scans SET status=?, finished_at=? WHERE id=?",
            (status, now(), scan_id),
        )
    return report(config, scan_id)


def select_scan(
    db: sqlite3.Connection, config: Config, scan_id: str | None = None,
) -> sqlite3.Row:
    if scan_id is None:
        row = db.execute(
            "SELECT * FROM scans WHERE scope_digest=? "
            "ORDER BY started_at DESC, id DESC LIMIT 1", (config.scope_digest,),
        ).fetchone()
    else:
        row = db.execute(
            "SELECT * FROM scans WHERE id=? AND scope_digest=?",
            (scan_id, config.scope_digest),
        ).fetchone()
    if row is None:
        raise AuditError("no_scan_for_current_scope")
    return row


def report(config: Config, scan_id: str | None = None) -> dict[str, object]:
    with database(config.state, create=False) as db:
        row = select_scan(db, config, scan_id)
        counts = {
            entry["kind"]: entry["total"]
            for entry in db.execute(
                "SELECT kind, COUNT(*) AS total FROM entries "
                "WHERE scan_id=? GROUP BY kind", (row["id"],),
            )
        }
        issues = {
            entry["category"]: entry["total"]
            for entry in db.execute(
                "SELECT category, COUNT(*) AS total FROM issues "
                "WHERE scan_id=? GROUP BY category", (row["id"],),
            )
        }
        total_bytes = db.execute(
            "SELECT COALESCE(SUM(size),0) FROM entries WHERE scan_id=?", (row["id"],),
        ).fetchone()[0]
        return {
            "scan_id": row["id"], "status": row["status"],
            "started_at": row["started_at"], "finished_at": row["finished_at"],
            "configured_roots": row["root_count"], "counts": counts,
            "logical_file_bytes": total_bytes, "issues": issues,
            "content_coverage": "not_scanned", "acl_coverage": "not_scanned",
        }

"""Persistent metadata inventory jobs.

Queue expansion for one directory is atomic; work and its checkpoint commit
together. Explicitly selected, trusted static copies remain a prerequisite.
"""

from __future__ import annotations

import os
import sqlite3
import stat
import time
import uuid
from pathlib import Path

from .core import AuditError, Config, plain_directory
from .inventory import _kind, item_id, now, source_id
from .storage import assert_policy_current, database

DEFAULT_BATCH = 100
MAX_BATCH = 1000
MAX_JOB_EVENTS = 128


def _job(db: sqlite3.Connection, config: Config, scan_id: str) -> sqlite3.Row:
    row = db.execute(
        "SELECT j.*,s.status,s.started_at,s.finished_at "
        "FROM scan_jobs j JOIN scans s ON s.id=j.scan_id "
        "WHERE j.scan_id=? AND s.scope_digest=?",
        (scan_id, config.scope_digest),
    ).fetchone()
    if row is None:
        raise AuditError("unknown_job_for_current_scope")
    return row


def _summary(row: sqlite3.Row) -> dict[str, object]:
    result = dict(row)
    result["pending"] = (
        row["discovered"] - row["attempted"] if row["state"] == "active" else 0
    )
    result["limit_hit"] = bool(row["limit_hit"])
    if row["state"] == "cancelled":
        result["status"] = "cancelled"
    return result


def _event(db: sqlite3.Connection, row: sqlite3.Row, event: str,
           started: float, *, fallback: bool = False) -> None:
    summary = _summary(row)
    db.execute(
        "INSERT INTO scan_events(scan_id,event,recorded_at,checkpoint,discovered,attempted,pending,"
        "elapsed_ms,fallback,status) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (row["scan_id"], event, now(), row["checkpoints"], row["discovered"],
         row["attempted"], summary["pending"], max(0, int((time.monotonic() - started) * 1000)),
         int(fallback), summary["status"]),
    )
    # Diagnostic retention only; never prune inventory or approvals.
    db.execute(
        "DELETE FROM scan_events WHERE scan_id=? AND id IN ("
        "SELECT id FROM scan_events WHERE scan_id=? ORDER BY id DESC LIMIT -1 OFFSET ?)",
        (row["scan_id"], row["scan_id"], MAX_JOB_EVENTS),
    )


def job_events(config: Config, scan_id: str, *, after: int = 0,
               limit: int = 50) -> dict[str, object]:
    if (type(after) is not int or not 0 <= after <= 2**63 - 1
            or type(limit) is not int or not 1 <= limit <= MAX_JOB_EVENTS):
        raise AuditError("invalid_diagnostic_page")
    with database(config.state, create=False, config=config) as db:
        job = _job(db, config, scan_id)
        rows = db.execute(
            "SELECT id,event,recorded_at,checkpoint,discovered,attempted,pending,elapsed_ms,"
            "fallback,status FROM scan_events WHERE scan_id=? AND id>? ORDER BY id LIMIT ?",
            (scan_id, after, limit + 1),
        ).fetchall()
        first = db.execute(
            "SELECT MIN(id) AS first_id,MIN(checkpoint) AS first_checkpoint,COUNT(*) AS total "
            "FROM scan_events WHERE scan_id=?", (scan_id,),
        ).fetchone()
        started = db.execute(
            "SELECT 1 FROM scan_events WHERE scan_id=? AND event='started'", (scan_id,),
        ).fetchone()
        items = [dict(row) for row in rows[:limit]]
        for item in items:
            item["fallback"] = bool(item["fallback"])
        return {
            "scan_id": scan_id, "scope_digest": config.scope_digest,
            "state": job["state"], "items": items, "retained_events": first["total"],
            "first_retained_id": first["first_id"],
            "first_retained_checkpoint": first["first_checkpoint"],
            "history_complete": started is not None,
            "next_after": rows[limit - 1]["id"] if len(rows) > limit else None,
            "coverage": "committed_job_events_only",
            "includes_source_paths": False, "includes_raw_errors": False,
        }


def job_status(config: Config, scan_id: str) -> dict[str, object]:
    with database(config.state, create=False, config=config) as db:
        return _summary(_job(db, config, scan_id))


def list_jobs(config: Config) -> dict[str, object]:
    try:
        config.state.lstat()
    except FileNotFoundError:
        if config.managed_revision:
            raise AuditError("stale_policy_revision")
        return {"jobs": []}
    plain_directory(config.state)
    try:
        (config.state / "inventory.sqlite3").lstat()
    except FileNotFoundError:
        if config.managed_revision:
            raise AuditError("stale_policy_revision")
        return {"jobs": []}
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT j.*,s.status,s.started_at,s.finished_at "
            "FROM scan_jobs j JOIN scans s ON s.id=j.scan_id WHERE s.scope_digest=? "
            "ORDER BY (j.state='active') DESC,s.started_at DESC,j.scan_id LIMIT 100",
            (config.scope_digest,),
        ).fetchall()
        return {"jobs": [_summary(row) for row in rows]}


def start_job(config: Config) -> dict[str, object]:
    started = time.monotonic()
    scan_id = str(uuid.uuid4())
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        active = db.execute(
            "SELECT 1 FROM scan_jobs j JOIN scans s ON s.id=j.scan_id "
            "WHERE s.scope_digest=? AND j.state='active'",
            (config.scope_digest,),
        ).fetchone()
        if active:
            raise AuditError("scan_already_active")
        timestamp = now()
        db.execute(
            "INSERT INTO scans VALUES (?,?,?,?,?,?)",
            (scan_id, timestamp, None, "running", len(config.roots), config.scope_digest),
        )
        db.execute(
            "INSERT INTO scan_jobs(scan_id,state,discovered,attempted,updated_at) "
            "VALUES (?,'active',0,0,?)", (scan_id, timestamp),
        )
        discovered = 0
        limit_hit = False
        for index, root in enumerate(config.roots):
            plain_directory(root)
            info = root.lstat()
            if _kind(info) != "directory":
                raise AuditError("root_changed")
            db.execute(
                "INSERT INTO scan_roots VALUES (?,?,?,?)",
                (scan_id, index, str(info.st_dev), str(info.st_ino)),
            )
            if discovered >= config.max_entries:
                if not limit_hit:
                    db.execute(
                        "INSERT INTO issues VALUES (?,?,?,?)",
                        (scan_id, source_id(root), ".", "entry_limit"),
                    )
                    limit_hit = True
                continue
            db.execute(
                "INSERT INTO scan_queue(scan_id,root_index,relative_path) VALUES (?,?,'.')",
                (scan_id, index),
            )
            discovered += 1
        db.execute(
            "UPDATE scan_jobs SET discovered=?,limit_hit=? WHERE scan_id=?",
            (discovered, int(limit_hit), scan_id),
        )
        row = _job(db, config, scan_id)
        _event(db, row, "started", started)
        return _summary(row)


class Checkpoint:
    def __init__(
        self, db: sqlite3.Connection, config: Config, row: sqlite3.Row,
        *, cache_ancestors: bool = True,
    ) -> None:
        self.db = db
        self.config = config
        self.scan_id = row["scan_id"]
        self.discovered = row["discovered"]
        self.attempted = row["attempted"]
        self.limit_hit = bool(row["limit_hit"])
        self.cache_ancestors = cache_ancestors
        self.ancestor_cache: dict[tuple[int, str], tuple[Path, str, list[str], sqlite3.Row, frozenset[tuple[int, int]]]] = {}
        self.validations = 0
        self.cache_hits = 0
        self.revalidations = 0

    def issue(self, source: str, relative: str, category: str) -> None:
        self.db.execute(
            "INSERT INTO issues VALUES (?,?,?,?)",
            (self.scan_id, source, relative, category),
        )

    def hit_limit(self, source: str, relative: str) -> None:
        if not self.limit_hit:
            self.issue(source, relative, "entry_limit")
        self.limit_hit = True

    def verify_ancestors(
        self, root: Path, source: str, parts: list[str], expected: sqlite3.Row,
    ) -> frozenset[tuple[int, int]]:
        self.validations += 1
        # Check the external path to the configured root, then each observed
        # directory in order. Never intentionally traverse an observed link.
        plain_directory(root.parent)
        root_info = root.lstat()
        if (
            _kind(root_info) != "directory"
            or str(root_info.st_dev) != expected["device"]
            or str(root_info.st_ino) != expected["inode"]
        ):
            raise AuditError("root_changed")
        keys: set[tuple[int, int]] = set()
        for index in range(len(parts)):
            path = root.joinpath(*parts[:index])
            relative = "/".join(parts[:index]) or "."
            info = path.lstat()
            row = self.db.execute(
                "SELECT kind,device,inode,mtime_ns FROM entries "
                "WHERE scan_id=? AND source_id=? AND relative_path=?",
                (self.scan_id, source, relative),
            ).fetchone()
            if (
                row is None or row["kind"] != "directory" or _kind(info) != "directory"
                or str(info.st_dev) != expected["device"]
                or str(info.st_dev) != row["device"]
                or str(info.st_ino) != row["inode"]
                or info.st_mtime_ns != row["mtime_ns"]
            ):
                raise AuditError("ancestor_changed")
            keys.add((info.st_dev, info.st_ino))
        return frozenset(keys)

    def ancestors(self, root_index: int, root: Path, source: str, parts: list[str],
                  expected: sqlite3.Row) -> frozenset[tuple[int, int]]:
        if not self.cache_ancestors or not parts:
            return self.verify_ancestors(root, source, parts, expected)
        key = (root_index, "/".join(parts[:-1]))
        cached = self.ancestor_cache.get(key)
        if cached is not None:
            self.cache_hits += 1
            return cached[-1]
        ancestry = self.verify_ancestors(root, source, parts, expected)
        self.ancestor_cache[key] = (root, source, parts, expected, ancestry)
        return ancestry

    def revalidate(self) -> None:
        # Validate all reused ancestor observations before publishing anything.
        # The savepoint caller discards the entire speculative batch on failure.
        for root, source, parts, expected, original in self.ancestor_cache.values():
            self.revalidations += 1
            if self.verify_ancestors(root, source, parts, expected) != original:
                raise AuditError("ancestor_changed")

    def record_efficiency(self, *, fallback: bool = False) -> None:
        self.db.execute(
            "INSERT INTO scan_efficiency VALUES (?,?,?,?,?) ON CONFLICT(scan_id) DO UPDATE SET "
            "ancestor_validations=ancestor_validations+excluded.ancestor_validations,"
            "ancestor_cache_hits=ancestor_cache_hits+excluded.ancestor_cache_hits,"
            "ancestor_revalidations=ancestor_revalidations+excluded.ancestor_revalidations,"
            "fallback_checkpoints=fallback_checkpoints+excluded.fallback_checkpoints",
            (self.scan_id, self.validations, self.cache_hits, self.revalidations, int(fallback)),
        )

    def visit(self, pending: sqlite3.Row) -> None:
        root_index = pending["root_index"]
        root = self.config.roots[root_index]
        source = source_id(root)
        relative = pending["relative_path"]
        parts = [] if relative == "." else relative.split("/")
        parent = None if not parts else "/".join(parts[:-1]) or "."
        depth = len(parts)
        expected = self.db.execute(
            "SELECT device,inode FROM scan_roots WHERE scan_id=? AND root_index=?",
            (self.scan_id, root_index),
        ).fetchone()
        self.attempted += 1
        try:
            ancestry = self.ancestors(root_index, root, source, parts, expected)
            path = root.joinpath(*parts)
            info = path.lstat()
        except AuditError as exc:
            self.issue(source, relative, str(exc))
            return
        except OSError:
            self.issue(source, relative, "metadata_unavailable")
            return
        kind = _kind(info)
        if not parts and (
            kind != "directory" or str(info.st_dev) != expected["device"]
            or str(info.st_ino) != expected["inode"]
        ):
            self.issue(source, relative, "root_changed")
            return
        if not self.config.allows(
            "scan", root_index, relative, directory=kind == "directory",
            size=info.st_size if kind == "file" else None,
        ):
            self.issue(source, relative, "restricted")
            return
        self.db.execute(
            "INSERT INTO entries VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                self.scan_id, source, item_id(source, relative), relative, parent,
                kind, info.st_size if kind == "file" else None, info.st_mtime_ns,
                str(info.st_dev), str(info.st_ino), stat.S_IMODE(info.st_mode), info.st_nlink,
            ),
        )
        if kind != "directory":
            if kind in {"link", "unsupported"}:
                self.issue(source, relative, "not_followed_" + kind)
            elif str(info.st_dev) != expected["device"]:
                self.issue(source, relative, "mount_boundary")
            return
        if depth >= self.config.max_depth:
            self.issue(source, relative, "depth_limit")
            return
        key = (info.st_dev, info.st_ino)
        if str(info.st_dev) != expected["device"] or (info.st_ino and key in ancestry):
            self.issue(source, relative, "mount_or_cycle")
            return
        try:
            current = path.lstat()
            if (
                _kind(current) != "directory" or (current.st_dev, current.st_ino) != key
                or current.st_mtime_ns != info.st_mtime_ns
            ):
                self.issue(source, relative, "directory_changed")
                return
            with os.scandir(path) as children:
                for child in children:
                    if self.discovered >= self.config.max_entries:
                        self.hit_limit(source, relative)
                        break
                    child_relative = child.name if not parts else relative + "/" + child.name
                    self.discovered += 1
                    try:
                        child_relative.encode("utf-8")
                    except UnicodeError:
                        self.attempted += 1
                        self.issue(source, relative, "unsupported_filename_encoding")
                        continue
                    self.db.execute(
                        "INSERT INTO scan_queue(scan_id,root_index,relative_path) VALUES (?,?,?)",
                        (self.scan_id, root_index, child_relative),
                    )
            current = path.lstat()
            if (
                _kind(current) != "directory" or (current.st_dev, current.st_ino) != key
                or current.st_mtime_ns != info.st_mtime_ns
            ):
                self.issue(source, relative, "directory_changed")
        except OSError:
            self.issue(source, relative, "directory_unavailable")

    def run(self, batch_size: int) -> None:
        for _ in range(batch_size):
            pending = self.db.execute(
                "SELECT * FROM scan_queue WHERE scan_id=? ORDER BY id LIMIT 1",
                (self.scan_id,),
            ).fetchone()
            if pending is None:
                break
            self.visit(pending)
            self.db.execute("DELETE FROM scan_queue WHERE id=?", (pending["id"],))
        if self.cache_ancestors:
            self.revalidate()
        timestamp = now()
        self.db.execute(
            "UPDATE scan_jobs SET discovered=?,attempted=?,limit_hit=?,"
            "checkpoints=checkpoints+1,updated_at=? WHERE scan_id=?",
            (self.discovered, self.attempted, int(self.limit_hit), timestamp, self.scan_id),
        )
        if self.discovered != self.attempted:
            return
        issue = self.db.execute(
            "SELECT 1 FROM issues WHERE scan_id=? LIMIT 1", (self.scan_id,),
        ).fetchone()
        self.db.execute(
            "UPDATE scans SET status=?,finished_at=? WHERE id=?",
            ("partial" if issue else "completed", timestamp, self.scan_id),
        )
        self.db.execute(
            "UPDATE scan_jobs SET state='finished' WHERE scan_id=?", (self.scan_id,),
        )


def step_job(
    config: Config, scan_id: str, *, batch_size: int = DEFAULT_BATCH,
) -> dict[str, object]:
    if type(batch_size) is not int or not 1 <= batch_size <= MAX_BATCH:
        raise AuditError("invalid_batch_size")
    started = time.monotonic()
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        row = _job(db, config, scan_id)
        if row["state"] == "cancelled":
            raise AuditError("scan_cancelled")
        if row["state"] == "active":
            fallback = False
            checkpoint = Checkpoint(db, config, row)
            db.execute("SAVEPOINT cached_checkpoint")
            try:
                checkpoint.run(batch_size)
            except (AuditError, OSError):
                db.execute("ROLLBACK TO cached_checkpoint")
                db.execute("RELEASE cached_checkpoint")
                conservative = Checkpoint(db, config, row, cache_ancestors=False)
                conservative.run(batch_size)
                # Account for the discarded speculative work too.
                conservative.validations += checkpoint.validations
                conservative.cache_hits += checkpoint.cache_hits
                conservative.revalidations += checkpoint.revalidations
                conservative.record_efficiency(fallback=True)
                fallback = True
            else:
                db.execute("RELEASE cached_checkpoint")
                checkpoint.record_efficiency()
            row = _job(db, config, scan_id)
            _event(db, row, "finished" if row["state"] == "finished" else "checkpoint",
                   started, fallback=fallback)
        return _summary(row)


def cancel_job(config: Config, scan_id: str) -> dict[str, object]:
    """Cancel permanently at a committed checkpoint; never publish its entries."""
    started = time.monotonic()
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        row = _job(db, config, scan_id)
        if row["state"] == "finished":
            raise AuditError("scan_already_finished")
        if row["state"] == "active":
            timestamp = now()
            db.execute("DELETE FROM scan_queue WHERE scan_id=?", (scan_id,))
            db.execute(
                "UPDATE scan_jobs SET state='cancelled',updated_at=? WHERE scan_id=?",
                (timestamp, scan_id),
            )
            db.execute("UPDATE scans SET finished_at=? WHERE id=?", (timestamp, scan_id))
            row = _job(db, config, scan_id)
            _event(db, row, "cancelled", started)
        return _summary(row)

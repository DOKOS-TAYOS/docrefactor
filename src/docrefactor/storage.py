"""Versioned SQLite storage on a trusted local workspace."""

from __future__ import annotations

import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .core import AuditError, is_link, plain_directory

SCHEMA_VERSION = 3
SCHEMA = """
CREATE TABLE scans (
    id TEXT PRIMARY KEY, started_at TEXT NOT NULL, finished_at TEXT,
    status TEXT NOT NULL CHECK(status IN ('running','completed','partial')),
    root_count INTEGER NOT NULL, scope_digest TEXT
);
CREATE TABLE entries (
    scan_id TEXT NOT NULL REFERENCES scans(id),
    source_id TEXT NOT NULL, item_id TEXT NOT NULL, relative_path TEXT NOT NULL,
    parent_path TEXT, kind TEXT NOT NULL, size INTEGER, mtime_ns INTEGER,
    device TEXT, inode TEXT, mode INTEGER, nlink INTEGER,
    PRIMARY KEY (scan_id, source_id, relative_path)
);
CREATE INDEX scans_scope ON scans(scope_digest, started_at);
CREATE INDEX entries_parent ON entries(scan_id, source_id, parent_path);
CREATE INDEX entries_identity ON entries(source_id, item_id);
CREATE TABLE issues (
    scan_id TEXT NOT NULL REFERENCES scans(id), source_id TEXT NOT NULL,
    relative_path TEXT NOT NULL, category TEXT NOT NULL
);
CREATE INDEX issues_scan ON issues(scan_id);
"""

JOB_SCHEMA = """
CREATE TABLE scan_jobs (
    scan_id TEXT PRIMARY KEY REFERENCES scans(id),
    state TEXT NOT NULL CHECK(state IN ('active','finished','cancelled')),
    discovered INTEGER NOT NULL, attempted INTEGER NOT NULL,
    limit_hit INTEGER NOT NULL DEFAULT 0,
    checkpoints INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL
);
CREATE TABLE scan_roots (
    scan_id TEXT NOT NULL REFERENCES scan_jobs(scan_id),
    root_index INTEGER NOT NULL,
    device TEXT NOT NULL, inode TEXT NOT NULL,
    PRIMARY KEY (scan_id, root_index)
);
CREATE TABLE scan_queue (
    id INTEGER PRIMARY KEY,
    scan_id TEXT NOT NULL REFERENCES scan_jobs(scan_id),
    root_index INTEGER NOT NULL, relative_path TEXT NOT NULL,
    UNIQUE (scan_id, root_index, relative_path)
);
CREATE INDEX scan_queue_next ON scan_queue(scan_id, id);
"""


def _apply_schema(connection: sqlite3.Connection, script: str) -> None:
    for statement in script.split(";"):
        if statement.strip():
            connection.execute(statement)


def _migrate(connection: sqlite3.Connection) -> None:
    # Lock before reading the version so concurrent writers cannot both migrate.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            _apply_schema(connection, SCHEMA)
            version = 2
        if version == 1:
            connection.execute("ALTER TABLE scans ADD COLUMN scope_digest TEXT")
            connection.execute("CREATE INDEX scans_scope ON scans(scope_digest, started_at)")
            version = 2
        if version == 2:
            _apply_schema(connection, JOB_SCHEMA)
            version = 3
        if version != SCHEMA_VERSION:
            raise AuditError("unsupported_db_version")
        connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def _validate_db_file(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise AuditError("unsafe_state_file")


@contextmanager
def database(state: Path, *, create: bool) -> Iterator[sqlite3.Connection]:
    if create:
        state.mkdir(mode=0o700, exist_ok=True)
    plain_directory(state)
    path = state / "inventory.sqlite3"
    for suffix in ("", "-journal", "-wal", "-shm"):
        _validate_db_file(state / (path.name + suffix))
    if create:
        connection = sqlite3.connect(path, timeout=5)
    else:
        connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        if create:
            _migrate(connection)
        elif connection.execute("PRAGMA user_version").fetchone()[0] != SCHEMA_VERSION:
            raise AuditError("unsupported_db_version")
        yield connection
    finally:
        connection.close()

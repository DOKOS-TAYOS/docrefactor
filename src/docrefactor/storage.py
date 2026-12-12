"""Versioned SQLite storage on a trusted local workspace."""

from __future__ import annotations

import json
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .core import AuditError, Config, PolicyRule, is_link, parse_policies, plain_directory

SCHEMA_VERSION = 15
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


POLICY_SCHEMA = """
CREATE TABLE policy_revisions (
    id INTEGER PRIMARY KEY,
    root_binding TEXT NOT NULL,
    rule_json TEXT NOT NULL,
    approved_at TEXT NOT NULL,
    actor TEXT NOT NULL,
    prior_scope_digest TEXT NOT NULL,
    approval_digest TEXT NOT NULL UNIQUE,
    scan_id TEXT NOT NULL REFERENCES scans(id)
);
"""


EVIDENCE_SCHEMA = """
CREATE TABLE document_evidence (
    id INTEGER PRIMARY KEY,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    source_id TEXT NOT NULL,
    item_id TEXT NOT NULL,
    digest TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL,
    FOREIGN KEY(scan_id,source_id) REFERENCES evidence_sources(scan_id,source_id)
);
CREATE TABLE evidence_sources (
    scan_id TEXT NOT NULL REFERENCES scans(id),
    source_id TEXT NOT NULL,
    PRIMARY KEY(scan_id,source_id)
);
CREATE INDEX evidence_item ON document_evidence(scan_id,source_id,item_id,id);
CREATE TABLE reference_edges (
    evidence_id INTEGER NOT NULL REFERENCES document_evidence(id),
    ordinal INTEGER NOT NULL,
    line INTEGER NOT NULL,
    status TEXT NOT NULL,
    target_item_id TEXT,
    fragment_unverified INTEGER NOT NULL,
    PRIMARY KEY(evidence_id,ordinal)
);
CREATE INDEX reference_target ON reference_edges(target_item_id,evidence_id,ordinal);
CREATE TABLE sensitivity_reviews (
    evidence_id INTEGER PRIMARY KEY REFERENCES document_evidence(id),
    label TEXT NOT NULL CHECK(label IN ('S2','S3','S4')),
    actor TEXT NOT NULL,
    reviewed_at TEXT NOT NULL
);
"""


VERSION_SCHEMA = """
CREATE TABLE version_designations (
    id INTEGER PRIMARY KEY,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    source_id TEXT NOT NULL,
    family_key TEXT NOT NULL,
    family_digest TEXT NOT NULL,
    approval_digest TEXT NOT NULL UNIQUE,
    selected_item_id TEXT NOT NULL,
    members_json TEXT NOT NULL,
    actor TEXT NOT NULL,
    designated_at TEXT NOT NULL
);
CREATE INDEX version_family ON version_designations(scan_id,source_id,family_key,id);
"""


REVIEW_SCHEMA = """
CREATE TABLE review_revisions (
    id INTEGER PRIMARY KEY,
    evidence_id INTEGER NOT NULL REFERENCES document_evidence(id),
    label TEXT NOT NULL CHECK(label IN ('S2','S3','S4')),
    tags_json TEXT NOT NULL,
    actor TEXT NOT NULL,
    reviewed_at TEXT NOT NULL,
    previous_id INTEGER REFERENCES review_revisions(id)
);
CREATE INDEX review_evidence ON review_revisions(evidence_id,id);
INSERT INTO review_revisions(evidence_id,label,tags_json,actor,reviewed_at,previous_id)
    SELECT evidence_id,label,'{}',actor,reviewed_at,NULL FROM sensitivity_reviews;
"""


EFFICIENCY_SCHEMA = """
CREATE TABLE scan_efficiency (
    scan_id TEXT PRIMARY KEY REFERENCES scan_jobs(scan_id),
    ancestor_validations INTEGER NOT NULL,
    ancestor_cache_hits INTEGER NOT NULL,
    ancestor_revalidations INTEGER NOT NULL,
    fallback_checkpoints INTEGER NOT NULL
);
"""


CONTEXT_SCHEMA = """
CREATE TABLE organization_revisions (
    id INTEGER PRIMARY KEY,
    scope_digest TEXT NOT NULL,
    source_id TEXT NOT NULL,
    entry_key TEXT NOT NULL,
    category TEXT NOT NULL CHECK(category IN ('fact','preference','policy_note','hypothesis')),
    statement TEXT NOT NULL,
    provenance TEXT NOT NULL,
    previous_id INTEGER REFERENCES organization_revisions(id),
    actor TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    withdrawn INTEGER NOT NULL CHECK(withdrawn IN (0,1))
);
CREATE INDEX organization_key ON organization_revisions(scope_digest,source_id,entry_key,id);
"""


DELTA_SCHEMA = """
CREATE TABLE inventory_deltas (
    id INTEGER PRIMARY KEY,
    base_id TEXT NOT NULL REFERENCES scans(id),
    target_id TEXT NOT NULL REFERENCES scans(id),
    source_id TEXT NOT NULL,
    scope_digest TEXT NOT NULL,
    created_at TEXT NOT NULL,
    UNIQUE(base_id,target_id,source_id,scope_digest)
);
CREATE TABLE inventory_delta_items (
    delta_id INTEGER NOT NULL REFERENCES inventory_deltas(id),
    relative_path TEXT NOT NULL,
    change TEXT NOT NULL CHECK(change IN ('added','missing','metadata_changed')),
    old_kind TEXT,
    new_kind TEXT,
    old_size INTEGER,
    new_size INTEGER,
    PRIMARY KEY(delta_id,relative_path)
);
CREATE INDEX delta_counts ON inventory_delta_items(delta_id,change);
"""


DIAGNOSTIC_SCHEMA = """
CREATE TABLE scan_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scan_id TEXT NOT NULL REFERENCES scan_jobs(scan_id),
    event TEXT NOT NULL CHECK(event IN ('started','checkpoint','finished','cancelled')),
    recorded_at TEXT NOT NULL,
    checkpoint INTEGER NOT NULL,
    discovered INTEGER NOT NULL,
    attempted INTEGER NOT NULL,
    pending INTEGER NOT NULL,
    elapsed_ms INTEGER NOT NULL,
    fallback INTEGER NOT NULL CHECK(fallback IN (0,1)),
    status TEXT NOT NULL CHECK(status IN ('running','completed','partial','cancelled'))
);
CREATE INDEX scan_events_job ON scan_events(scan_id,id);
"""


EXTRACTION_BATCH_SCHEMA = """
CREATE TABLE extraction_batches (
    id TEXT PRIMARY KEY,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    scope_digest TEXT NOT NULL,
    root_index INTEGER NOT NULL,
    approval_digest TEXT NOT NULL,
    contract_version INTEGER NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('active','finished','cancelled')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX extraction_batch_scope ON extraction_batches(scope_digest,state);
CREATE INDEX extraction_batch_scan ON extraction_batches(scan_id);
CREATE TABLE extraction_batch_items (
    batch_id TEXT NOT NULL REFERENCES extraction_batches(id),
    ordinal INTEGER NOT NULL,
    item_id TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','completed','partial','rejected')),
    reason TEXT,
    evidence_id INTEGER REFERENCES document_evidence(id),
    PRIMARY KEY(batch_id,ordinal),
    UNIQUE(batch_id,item_id),
    CHECK((status IN ('completed','partial') AND evidence_id IS NOT NULL AND reason IS NULL)
       OR (status='pending' AND evidence_id IS NULL AND reason IS NULL)
       OR (status='rejected' AND evidence_id IS NULL AND reason IS NOT NULL))
);
"""


TAXONOMY_SCHEMA = """
CREATE TABLE taxonomy_revisions (
    id INTEGER PRIMARY KEY,
    scope_digest TEXT NOT NULL,
    source_id TEXT NOT NULL,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    previous_id INTEGER REFERENCES taxonomy_revisions(id),
    contract_version INTEGER NOT NULL CHECK(contract_version=1),
    rules_json TEXT NOT NULL,
    naming_json TEXT NOT NULL,
    report_digest TEXT,
    approval_digest TEXT NOT NULL UNIQUE,
    actor TEXT NOT NULL,
    recorded_at TEXT NOT NULL,
    withdrawn INTEGER NOT NULL CHECK(withdrawn IN (0,1)),
    CHECK((withdrawn=1 AND report_digest IS NULL)
       OR (withdrawn=0 AND report_digest IS NOT NULL))
);
CREATE INDEX taxonomy_scope ON taxonomy_revisions(scope_digest,source_id,id);
CREATE INDEX taxonomy_scan ON taxonomy_revisions(scan_id);
"""


PLAN_SCHEMA = """
CREATE TABLE plan_revisions (
    id INTEGER PRIMARY KEY,
    scope_digest TEXT NOT NULL,
    source_id TEXT NOT NULL,
    scan_id TEXT NOT NULL REFERENCES scans(id),
    taxonomy_revision_id INTEGER NOT NULL REFERENCES taxonomy_revisions(id),
    previous_id INTEGER REFERENCES plan_revisions(id),
    contract_version INTEGER NOT NULL CHECK(contract_version=1),
    context_digest TEXT NOT NULL,
    managed_revision INTEGER NOT NULL,
    preview_digest TEXT NOT NULL,
    revision_digest TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL,
    actor TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE INDEX plan_scope ON plan_revisions(scope_digest,source_id,id);
CREATE INDEX plan_scan ON plan_revisions(scan_id);
"""


def _migrate_manual_plans(connection: sqlite3.Connection) -> None:
    # Preserve the exact v14 columns, row IDs, predecessor chain and digests.
    # Only the taxonomy foreign key becomes nullable for explicit manual drafts.
    table, _, indexes = PLAN_SCHEMA.partition(";")
    new_table = table.replace("plan_revisions", "plan_revisions_new").replace(
        "taxonomy_revision_id INTEGER NOT NULL", "taxonomy_revision_id INTEGER")
    connection.execute(new_table)
    connection.execute("INSERT INTO plan_revisions_new SELECT * FROM plan_revisions")
    connection.execute("DROP TABLE plan_revisions")
    connection.execute("ALTER TABLE plan_revisions_new RENAME TO plan_revisions")
    _apply_schema(connection, indexes)


def _apply_schema(connection: sqlite3.Connection, script: str) -> None:
    for statement in script.split(";"):
        if statement.strip():
            connection.execute(statement)


def _migrate(connection: sqlite3.Connection) -> None:
    # Lock before reading the version so concurrent writers cannot both migrate.
    with connection:
        connection.execute("BEGIN IMMEDIATE")
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        original_version = version
        if version == 0:
            if connection.execute(
                "SELECT 1 FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%' LIMIT 1"
            ).fetchone() is not None:
                raise AuditError("unversioned_state_not_empty")
            _apply_schema(connection, SCHEMA)
            version = 2
        if version == 1:
            connection.execute("ALTER TABLE scans ADD COLUMN scope_digest TEXT")
            connection.execute("CREATE INDEX scans_scope ON scans(scope_digest, started_at)")
            version = 2
        if version == 2:
            _apply_schema(connection, JOB_SCHEMA)
            version = 3
        if version == 3:
            _apply_schema(connection, POLICY_SCHEMA)
            version = 4
        if version == 4:
            _apply_schema(connection, EVIDENCE_SCHEMA)
            version = 5
        if version == 5:
            _apply_schema(connection, VERSION_SCHEMA)
            version = 6
        if version == 6:
            _apply_schema(connection, REVIEW_SCHEMA)
            version = 7
        if version == 7:
            _apply_schema(connection, EFFICIENCY_SCHEMA)
            version = 8
        if version == 8:
            _apply_schema(connection, CONTEXT_SCHEMA)
            version = 9
        if version == 9:
            _apply_schema(connection, DELTA_SCHEMA)
            version = 10
        if version == 10:
            _apply_schema(connection, DIAGNOSTIC_SCHEMA)
            version = 11
        if version == 11:
            _apply_schema(connection, EXTRACTION_BATCH_SCHEMA)
            version = 12
        if version == 12:
            _apply_schema(connection, TAXONOMY_SCHEMA)
            version = 13
        if version == 13:
            _apply_schema(connection, PLAN_SCHEMA)
            version = 14
        if version == 14:
            _migrate_manual_plans(connection)
            version = 15
        if version != SCHEMA_VERSION:
            raise AuditError("unsupported_db_version")
        if original_version != SCHEMA_VERSION:
            # Do not publish a schema version with broken legacy references.
            # The migration transaction rolls back every DDL/DML step on error.
            if connection.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise AuditError("migration_foreign_key_failed")
            connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")


def _validate_db_file(path: Path) -> None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise AuditError("unsafe_state_file")


def _guard_existing(state: Path) -> Path:
    plain_directory(state)
    path = state / "inventory.sqlite3"
    for suffix in ("", "-journal", "-wal", "-shm"):
        _validate_db_file(state / (path.name + suffix))
    return path


def read_managed_policies(config: Config) -> tuple[int, tuple[PolicyRule, ...]]:
    # No state is created by loading configuration. Older database versions
    # do not have managed rules and are migrated by a subsequent writer.
    try:
        config.state.lstat()
    except FileNotFoundError:
        return 0, ()
    path = _guard_existing(config.state)
    try:
        path.lstat()
    except FileNotFoundError:
        return 0, ()
    db = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=5)
    try:
        db.execute("BEGIN")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version in {0, 1, 2, 3}:
            return 0, ()
        if version not in {4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, SCHEMA_VERSION}:
            raise AuditError("unsupported_db_version")
        rows = db.execute(
            "SELECT id,root_binding,rule_json FROM policy_revisions ORDER BY id LIMIT 257"
        ).fetchall()
        if any(binding != config.root_binding for _, binding, _ in rows):
            raise AuditError("managed_policy_roots_changed")
        if not rows:
            return 0, ()
        try:
            rules = parse_policies([json.loads(raw) for _, _, raw in rows], len(config.roots))
        except (ValueError, TypeError) as exc:
            raise AuditError("invalid_managed_policy") from exc
        return rows[-1][0], rules
    finally:
        db.close()


def assert_policy_current(db: sqlite3.Connection, config: Config) -> None:
    revision = db.execute("SELECT COALESCE(MAX(id),0) FROM policy_revisions").fetchone()[0]
    if revision != config.managed_revision:
        raise AuditError("stale_policy_revision")


@contextmanager
def database(
    state: Path, *, create: bool, config: Config | None = None,
) -> Iterator[sqlite3.Connection]:
    if create:
        state.mkdir(mode=0o700, exist_ok=True)
    path = _guard_existing(state)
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
        if config is not None and not create:
            # Hold the same read snapshot for the revision check and all data
            # access. An approved policy update cannot commit mid-read.
            connection.execute("BEGIN")
            assert_policy_current(connection, config)
        yield connection
    finally:
        connection.close()

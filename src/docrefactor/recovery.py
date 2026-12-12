"""Private local state snapshots and non-activating recovery staging.

Trusted local directories only; integrity is not authenticity. A state
snapshot is never a backup of source documents or their native permissions.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import stat
import time
from contextlib import closing
from pathlib import Path
from typing import BinaryIO

from .core import AuditError, Config, is_link, overlaps, plain_directory
from .inventory import now
from .storage import SCHEMA_VERSION, _migrate, assert_policy_current, database

DB_NAME = "inventory.sqlite3"
MANIFEST = "manifest.json"
READABLE_BACKUP_SCHEMAS = frozenset({10, 11, 12, 13, 14, SCHEMA_VERSION})
MAX_BYTES = 512 * 1024**2
MAX_MANIFEST = 8192
MAX_SECONDS = 60
CHUNK = 1024**2
NAME = re.compile(r"(?:backup|recovery)-[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", re.ASCII)
DIGEST = re.compile(r"[0-9a-f]{64}", re.ASCII)


def _directory(config: Config, path: Path, *, existing: bool) -> Path:
    # Restrict to direct children of the already trusted workspace, and never
    # permit a path inside or above a source or state directory.
    if ".." in path.parts:
        raise AuditError("unsafe_recovery_directory")
    path = path.absolute()
    parent = config.state.parent
    if (path.parent != parent or NAME.fullmatch(path.name) is None
            or overlaps(path, config.state) or any(overlaps(path, r) for r in config.roots)):
        raise AuditError("unsafe_recovery_directory")
    plain_directory(parent)
    if existing:
        plain_directory(path)
        if os.name == "posix" and path.stat().st_mode & 0o077:
            raise AuditError("recovery_directory_not_private")
    return path


def _regular(path: Path) -> os.stat_result:
    info = path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise AuditError("unsafe_recovery_file")
    return info


def _revision(info: os.stat_result) -> tuple[int, ...]:
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def _read(path: Path, maximum: int) -> bytes:
    before = _regular(path)
    if before.st_size > maximum:
        raise AuditError("recovery_size_limit")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        # Windows path/handle ctime may differ; compare stable identity and
        # size/mtime across APIs, and full revisions within each API.
        if _revision(opened)[:-1] != _revision(before)[:-1]:
            raise AuditError("recovery_file_changed")
        data = stream.read(maximum + 1)
        if (_revision(os.fstat(stream.fileno())) != _revision(opened)
                or _revision(_regular(path)) != _revision(before)
                or len(data) != before.st_size):
            raise AuditError("recovery_file_changed")
    if len(data) > maximum:
        raise AuditError("recovery_size_limit")
    return data


def _copy_digest(path: Path, output: BinaryIO | None = None) -> tuple[str, int]:
    before = _regular(path)
    if not 0 < before.st_size <= MAX_BYTES:
        raise AuditError("recovery_size_limit")
    digest = hashlib.sha256()
    total = 0
    deadline = time.monotonic() + MAX_SECONDS
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if _revision(opened)[:-1] != _revision(before)[:-1]:
            raise AuditError("recovery_file_changed")
        while block := stream.read(CHUNK):
            total += len(block)
            if total > MAX_BYTES or time.monotonic() > deadline:
                raise AuditError("recovery_resource_limit")
            digest.update(block)
            if output is not None:
                output.write(block)
        if (_revision(os.fstat(stream.fileno())) != _revision(opened)
                or _revision(_regular(path)) != _revision(before)
                or total != before.st_size):
            raise AuditError("recovery_file_changed")
    return digest.hexdigest(), total


def _check(db: sqlite3.Connection) -> tuple[int, int]:
    deadline = time.monotonic() + MAX_SECONDS
    db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    try:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in READABLE_BACKUP_SCHEMAS:
            raise AuditError("unsupported_db_version")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise AuditError("recovery_integrity_failed")
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise AuditError("recovery_foreign_key_failed")
        revision = db.execute("SELECT COALESCE(MAX(id),0) FROM policy_revisions").fetchone()[0]
        return version, revision
    finally:
        db.set_progress_handler(None, 0)


def _inspect(path: Path) -> tuple[int, int]:
    _regular(path)
    for suffix in ("-journal", "-wal", "-shm"):
        if os.path.lexists(path.with_name(path.name + suffix)):
            raise AuditError("unexpected_recovery_sidecar")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True, timeout=5)) as db:
        return _check(db)


def _write_manifest(directory: Path, data: dict[str, object]) -> str:
    raw = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    # Manifest is the last completion marker. Interrupted outputs without a
    # complete valid manifest are never treated as usable backups.
    with (directory / MANIFEST).open("xb") as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    return hashlib.sha256(raw).hexdigest()


def _sync(path: Path) -> None:
    with path.open("r+b") as stream:
        stream.flush()
        os.fsync(stream.fileno())


def backup(config: Config, destination: Path, *, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_state_backup_required")
    destination = _directory(config, destination, existing=False)
    if not destination.name.startswith("backup-"):
        raise AuditError("unsafe_recovery_directory")
    with database(config.state, create=False, config=config) as source:
        # State snapshot must include the same approved policy revision.
        assert_policy_current(source, config)
        size = source.execute("PRAGMA page_count").fetchone()[0] * source.execute("PRAGMA page_size").fetchone()[0]
        if not 0 < size <= MAX_BYTES:
            raise AuditError("recovery_size_limit")
        destination.mkdir(mode=0o700, exist_ok=False)
        target = destination / DB_NAME
        # Reserve exclusively before SQLite opens it.
        with target.open("xb"):
            pass
        if os.name == "posix":
            target.chmod(0o600)
        deadline = time.monotonic() + MAX_SECONDS

        def progress(status: int, remaining: int, total: int) -> None:
            if time.monotonic() > deadline or total * page_size > MAX_BYTES:
                raise AuditError("recovery_resource_limit")

        page_size = source.execute("PRAGMA page_size").fetchone()[0]
        with closing(sqlite3.connect(target, timeout=5)) as copy:
            source.backup(copy, pages=128, progress=progress, sleep=0.01)
            # Require a self-contained DB, not a copied WAL/shm dependency.
            mode = copy.execute("PRAGMA journal_mode=DELETE").fetchone()[0]
            if mode != "delete":
                raise AuditError("recovery_journal_mode")
    _sync(target)
    version, revision = _inspect(target)
    if revision != config.managed_revision:
        raise AuditError("stale_policy_revision")
    digest, size = _copy_digest(target)
    data = {"format": 1, "kind": "state_backup", "created_at": now(),
            "schema_version": version, "root_binding": config.root_binding,
            "scope_digest": config.scope_digest, "managed_revision": revision,
            "database_sha256": digest, "database_bytes": size}
    manifest_digest = _write_manifest(destination, data)
    return {**data, "manifest_sha256": manifest_digest, "status": "verified",
            "source_bytes_backed_up": False, "activated": False}


def verify(config: Config, directory: Path) -> dict[str, object]:
    directory = _directory(config, directory, existing=True)
    if not directory.name.startswith("backup-"):
        raise AuditError("unsafe_recovery_directory")
    raw = _read(directory / MANIFEST, MAX_MANIFEST)
    try:
        data = json.loads(raw)
    except (ValueError, UnicodeError) as exc:
        raise AuditError("invalid_recovery_manifest") from exc
    keys = {"format", "kind", "created_at", "schema_version", "root_binding", "scope_digest",
            "managed_revision", "database_sha256", "database_bytes"}
    if (not isinstance(data, dict) or set(data) != keys or type(data["format"]) is not int
            or data["format"] != 1 or data["kind"] != "state_backup"
            or type(data["schema_version"]) is not int or data["schema_version"] not in READABLE_BACKUP_SCHEMAS
            or type(data["managed_revision"]) is not int or data["managed_revision"] < 0
            or type(data["database_bytes"]) is not int or not 0 < data["database_bytes"] <= MAX_BYTES
            or any(not isinstance(data[k], str) or not DIGEST.fullmatch(data[k])
                   for k in ("root_binding", "scope_digest", "database_sha256"))
            or not isinstance(data["created_at"], str) or len(data["created_at"]) > 64):
        raise AuditError("invalid_recovery_manifest")
    if data["root_binding"] != config.root_binding:
        raise AuditError("recovery_root_binding_mismatch")
    target = directory / DB_NAME
    digest, size = _copy_digest(target)
    if digest != data["database_sha256"] or size != data["database_bytes"]:
        raise AuditError("recovery_digest_mismatch")
    version, revision = _inspect(target)
    if version != data["schema_version"] or revision != data["managed_revision"]:
        raise AuditError("recovery_state_mismatch")
    return {**data, "manifest_sha256": hashlib.sha256(raw).hexdigest(),
            "status": "verified", "migration_required": version != SCHEMA_VERSION,
            "current_scope_matches": data["scope_digest"] == config.scope_digest,
            "current_policy_revision_matches": revision == config.managed_revision,
            "policy_freshness_verified": False, "source_bytes_backed_up": False, "activated": False}


def stage(config: Config, directory: Path, destination: Path, manifest_sha256: str, *,
          confirmed: bool = False) -> dict[str, object]:
    """Recover verified bytes to a NEW directory; never activate old policy."""
    if confirmed is not True:
        raise AuditError("explicit_state_recovery_required")
    if not isinstance(manifest_sha256, str) or not DIGEST.fullmatch(manifest_sha256):
        raise AuditError("invalid_recovery_digest")
    destination = _directory(config, destination, existing=False)
    if not destination.name.startswith("recovery-"):
        raise AuditError("unsafe_recovery_directory")
    verified = verify(config, directory)
    if verified["manifest_sha256"] != manifest_sha256:
        raise AuditError("recovery_manifest_changed")
    target = _copy_verified(directory, destination, verified)
    version, revision = _inspect(target)
    data = {"format": 1, "kind": "recovery_staging", "created_at": now(),
            "backup_manifest_sha256": manifest_sha256, "database_sha256": verified["database_sha256"],
            "database_bytes": verified["database_bytes"], "schema_version": version, "managed_revision": revision,
            "root_binding": config.root_binding, "activation_allowed": False}
    digest = _write_manifest(destination, data)
    return {**data, "manifest_sha256": digest, "status": "staged",
            "activated": False, "source_bytes_restored": False, "migration_required": version != SCHEMA_VERSION,
            "policy_freshness_verified": False}


def _copy_verified(directory: Path, destination: Path, verified: dict[str, object]) -> Path:
    destination.mkdir(mode=0o700, exist_ok=False)
    target = destination / DB_NAME
    with target.open("xb") as stream:
        if os.name == "posix":
            target.chmod(0o600)
        digest, size = _copy_digest(directory.absolute() / DB_NAME, stream)
        stream.flush()
        os.fsync(stream.fileno())
    if digest != verified["database_sha256"] or size != verified["database_bytes"]:
        raise AuditError("recovery_digest_mismatch")
    version, revision = _inspect(target)
    if version != verified["schema_version"] or revision != verified["managed_revision"]:
        raise AuditError("recovery_state_mismatch")
    return target


# This is an intentionally narrow rehearsal contract for the supported
# backup schemas, not a general-purpose SQLite migration or SQL executor.
V10_TABLES = frozenset({
    "scans", "entries", "issues", "scan_jobs", "scan_roots", "scan_queue",
    "policy_revisions", "document_evidence", "evidence_sources", "reference_edges",
    "sensitivity_reviews", "version_designations", "review_revisions",
    "scan_efficiency", "organization_revisions", "inventory_deltas", "inventory_delta_items",
})


def _logical_snapshot(db: sqlite3.Connection, version: int) -> dict[str, tuple[int, str]]:
    expected = V10_TABLES | ({"scan_events"} if version >= 11 else set())
    if version >= 12:
        expected = expected | {"extraction_batches", "extraction_batch_items"}
    if version >= 13:
        expected = expected | {"taxonomy_revisions"}
    if version >= 14:
        expected = expected | {"plan_revisions"}
    objects = db.execute(
        "SELECT type,name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'"
    ).fetchall()
    if ({name for kind, name in objects if kind == "table"} != expected
            or any(kind not in {"table", "index"} for kind, _ in objects)):
        raise AuditError("unexpected_recovery_schema")
    deadline = time.monotonic() + MAX_SECONDS
    db.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
    try:
        snapshot = {}
        for table in sorted(expected):
            # Table names come only from the fixed schema allowlist. Ordinal
            # ordering gives a deterministic digest of the complete row multiset.
            columns = db.execute(f'PRAGMA table_info("{table}")').fetchall()
            # v15 intentionally relaxes exactly one column constraint. Check
            # that version-specific shape before normalizing for row comparison.
            if table == "plan_revisions":
                matching = [i for i, column in enumerate(columns)
                            if column[1] == "taxonomy_revision_id"]
                if len(matching) != 1:
                    raise AuditError("unexpected_recovery_schema")
                index = matching[0]
                column = columns[index]
                if column[3] != int(version == 14):
                    raise AuditError("unexpected_recovery_schema")
                columns[index] = (*column[:3], 1, *column[4:])
            digest = hashlib.sha256()
            digest.update(json.dumps(columns, ensure_ascii=True, separators=(",", ":")).encode())
            order = ",".join(str(i + 1) for i in range(len(columns)))
            count = 0
            for row in db.execute(f'SELECT * FROM "{table}" ORDER BY {order}'):
                if time.monotonic() > deadline:
                    raise AuditError("recovery_resource_limit")
                if any(type(value) not in {str, int, type(None)} for value in row):
                    raise AuditError("unexpected_recovery_value")
                raw = json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("ascii")
                digest.update(raw + b"\n")
                count += 1
            snapshot[table] = (count, digest.hexdigest())
        return snapshot
    finally:
        db.set_progress_handler(None, 0)


def rehearse(config: Config, directory: Path, destination: Path, manifest_sha256: str, *,
             confirmed: bool = False) -> dict[str, object]:
    """Migrate an isolated backup copy and compare every preexisting row.

    No active-state activation or policy freshness assertion. Failed or
    interrupted rehearsals lack the final completion manifest.
    """
    if confirmed is not True:
        raise AuditError("explicit_migration_rehearsal_required")
    if not isinstance(manifest_sha256, str) or not DIGEST.fullmatch(manifest_sha256):
        raise AuditError("invalid_recovery_digest")
    destination = _directory(config, destination, existing=False)
    if not destination.name.startswith("recovery-"):
        raise AuditError("unsafe_recovery_directory")
    verified = verify(config, directory)
    if verified["manifest_sha256"] != manifest_sha256:
        raise AuditError("recovery_manifest_changed")
    target = _copy_verified(directory, destination, verified)
    original_version = int(verified["schema_version"])
    with closing(sqlite3.connect(target, timeout=5)) as db:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA trusted_schema=OFF")
        before = _logical_snapshot(db, original_version)
        # Compare full logical rows, not just counts, including the complete
        # managed-policy history, queue, evidence payloads and review history.
        _migrate(db)
        version, revision = _check(db)
        after = _logical_snapshot(db, version)
        if any(after.get(name) != item for name, item in before.items()):
            raise AuditError("migration_preservation_failed")
        if original_version == 10 and after["scan_events"][0] != 0:
            raise AuditError("migration_invented_diagnostics")
        if original_version < 12 and any(after[name][0] != 0 for name in
                                         ("extraction_batches", "extraction_batch_items")):
            raise AuditError("migration_invented_extraction_batches")
        if original_version < 13 and after["taxonomy_revisions"][0] != 0:
            raise AuditError("migration_invented_taxonomy_revisions")
        if original_version < 14 and after["plan_revisions"][0] != 0:
            raise AuditError("migration_invented_plan_revisions")
        if version != SCHEMA_VERSION or revision != verified["managed_revision"]:
            raise AuditError("migration_preservation_failed")
    _sync(target)
    _inspect(target)
    digest, size = _copy_digest(target)
    # Verify the original backup again, including its exact manifest.
    if verify(config, directory)["manifest_sha256"] != manifest_sha256:
        raise AuditError("recovery_manifest_changed")
    data = {
        "format": 1, "kind": "migration_rehearsal", "created_at": now(),
        "backup_manifest_sha256": manifest_sha256,
        "original_database_sha256": verified["database_sha256"],
        "database_sha256": digest, "database_bytes": size,
        "from_schema": original_version, "schema_version": version,
        "managed_revision": revision, "root_binding": config.root_binding,
        "preserved_table_counts": {name: item[0] for name, item in before.items()},
        "preserved_table_digests": {name: item[1] for name, item in before.items()},
        "new_tables": sorted(after.keys() - before.keys()),
        "activation_allowed": False,
    }
    manifest_digest = _write_manifest(destination, data)
    return {**data, "manifest_sha256": manifest_digest, "status": "rehearsed",
            "original_rows_preserved": True, "activated": False,
            "policy_freshness_verified": False, "source_bytes_restored": False,
            "checkpoint_resume_authorized": False, "live_evidence_verified": False}

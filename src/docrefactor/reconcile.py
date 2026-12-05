"""Compare finalized metadata inventories, without inferring content equality.

Only complete observations of the identical configuration scope are comparable.
A missing observed path is not a deletion instruction or proof of a physical
file's disappearance. IDs are still path based.
"""

from __future__ import annotations

import sqlite3

from .core import AuditError, Config
from .inventory import now, select_scan, source_id
from .storage import assert_policy_current, database
from .sources import observed_root

MAX_DELTA_ITEMS = 100_000
MAX_DELTAS = 32
MAX_DELTA_PATH_BYTES = 32 * 1024**2

CHANGES = """
WITH old AS (
    SELECT * FROM entries WHERE scan_id=? AND source_id=?
), new AS (
    SELECT * FROM entries WHERE scan_id=? AND source_id=?
), changes AS (
    SELECT n.relative_path, 'added' AS change, NULL AS old_kind,
           n.kind AS new_kind, NULL AS old_size, n.size AS new_size
    FROM new n LEFT JOIN old o ON o.relative_path=n.relative_path
    WHERE o.relative_path IS NULL
    UNION ALL
    SELECT o.relative_path, 'missing' AS change, o.kind AS old_kind,
           NULL AS new_kind, o.size AS old_size, NULL AS new_size
    FROM old o LEFT JOIN new n ON n.relative_path=o.relative_path
    WHERE n.relative_path IS NULL
    UNION ALL
    SELECT n.relative_path, 'metadata_changed' AS change, o.kind AS old_kind,
           n.kind AS new_kind, o.size AS old_size, n.size AS new_size
    FROM new n JOIN old o ON o.relative_path=n.relative_path
    WHERE o.kind IS NOT n.kind OR o.size IS NOT n.size
       OR o.mtime_ns IS NOT n.mtime_ns OR o.device IS NOT n.device
       OR o.inode IS NOT n.inode OR o.mode IS NOT n.mode OR o.nlink IS NOT n.nlink
)
"""


def history(config: Config, *, limit: int = 100) -> dict[str, object]:
    if not 1 <= limit <= 1000:
        raise AuditError("invalid_history_limit")
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT id AS scan_id,started_at,finished_at,status,root_count "
            "FROM scans WHERE scope_digest=? AND status != 'running' "
            "ORDER BY started_at DESC,id DESC LIMIT ?",
            (config.scope_digest, limit),
        ).fetchall()
    return {"scans": [dict(row) for row in rows]}


def _validate_pair(db: sqlite3.Connection, config: Config, base_id: str,
                   target_id: str, root_index: int) -> str:
    if base_id == target_id:
        raise AuditError("distinct_scans_required")
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_page")
    base = select_scan(db, config, base_id)
    target = select_scan(db, config, target_id)
    if base["status"] != "completed" or target["status"] != "completed":
        raise AuditError("comparison_requires_complete_scans")
    base_root = observed_root(db, base_id, root_index)
    target_root = observed_root(db, target_id, root_index)
    if base_root is None or target_root is None:
        raise AuditError("comparison_root_identity_unknown")
    if base_root != target_root:
        raise AuditError("comparison_root_identity_changed")
    return source_id(config.roots[root_index])


def _find_delta(db: sqlite3.Connection, config: Config, base_id: str,
                target_id: str, source: str) -> sqlite3.Row | None:
    return db.execute(
        "SELECT id,created_at FROM inventory_deltas WHERE base_id=? AND target_id=? "
        "AND source_id=? AND scope_digest=?",
        (base_id, target_id, source, config.scope_digest),
    ).fetchone()


def materialize(config: Config, base_id: str, target_id: str, *, root_index: int = 0,
                confirmed: bool = False) -> dict[str, object]:
    """Persist an exact metadata delta, atomically and with bounded storage."""
    if confirmed is not True:
        raise AuditError("explicit_delta_confirmation_required")
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        source = _validate_pair(db, config, base_id, target_id, root_index)
        existing = _find_delta(db, config, base_id, target_id, source)
        if existing:
            return _compare_in_snapshot(db, config, base_id, target_id, root_index, "", 100)
        if db.execute("SELECT COUNT(*) FROM inventory_deltas").fetchone()[0] >= MAX_DELTAS:
            raise AuditError("delta_cache_limit")
        args = (base_id, source, target_id, source)
        # Bound both count and UTF-8 path storage before inserting any rows.
        # The limit applies across all materialized pairs in this workspace.
        used = db.execute(
            "SELECT COUNT(*),COALESCE(SUM(length(CAST(relative_path AS BLOB))),0) FROM inventory_delta_items"
        ).fetchone()
        count, path_bytes = db.execute(
            CHANGES + "SELECT COUNT(*),COALESCE(SUM(length(CAST(relative_path AS BLOB))),0) FROM changes",
            args,
        ).fetchone()
        if used[0] + count > MAX_DELTA_ITEMS or used[1] + path_bytes > MAX_DELTA_PATH_BYTES:
            raise AuditError("delta_cache_limit")
        cursor = db.execute(
            "INSERT INTO inventory_deltas(base_id,target_id,source_id,scope_digest,created_at) VALUES (?,?,?,?,?)",
            (base_id, target_id, source, config.scope_digest, now()),
        )
        db.execute(
            CHANGES + "INSERT INTO inventory_delta_items(delta_id,relative_path,change,old_kind,new_kind,old_size,new_size) "
            "SELECT ?,relative_path,change,old_kind,new_kind,old_size,new_size FROM changes",
            (*args, cursor.lastrowid),
        )
        return _compare_in_snapshot(db, config, base_id, target_id, root_index, "", 100)


def _compare_in_snapshot(db: sqlite3.Connection, config: Config, base_id: str, target_id: str,
                         root_index: int, after: str, limit: int) -> dict[str, object]:
    source = _validate_pair(db, config, base_id, target_id, root_index)
    existing = _find_delta(db, config, base_id, target_id, source)
    counts = {"added": 0, "missing": 0, "metadata_changed": 0}
    columns = "relative_path,change,old_kind,new_kind,old_size,new_size"
    if existing:
        args = (existing["id"],)
        count_sql = "SELECT change,COUNT(*) AS total FROM inventory_delta_items WHERE delta_id=? GROUP BY change"
        page_sql = ("SELECT " + columns + " FROM inventory_delta_items WHERE delta_id=? AND relative_path>? "
                    "ORDER BY relative_path LIMIT ?")
    else:
        args = (base_id, source, target_id, source)
        count_sql = CHANGES + "SELECT change, COUNT(*) AS total FROM changes GROUP BY change"
        page_sql = CHANGES + "SELECT * FROM changes WHERE relative_path>? ORDER BY relative_path LIMIT ?"
    for row in db.execute(count_sql, args):
        counts[row["change"]] = row["total"]
    rows = db.execute(page_sql, (*args, after, limit + 1)).fetchall()
    return {
        "base_scan_id": base_id, "target_scan_id": target_id,
        "root_index": root_index, "counts": counts,
        "items": [dict(row) for row in rows[:limit]],
        "next_after": rows[limit - 1]["relative_path"] if len(rows) > limit else None,
        "comparison_kind": "observed_metadata_only",
        "root_identity_evidence": "matching_recorded_device_inode",
        "identity_continuity_proven": False,
        "delta_materialized": existing is not None,
        "delta_created_at": existing["created_at"] if existing else None,
        "rename_inference": False, "deletion_authorized": False,
    }


def compare(
    config: Config, base_id: str, target_id: str, *, root_index: int = 0,
    after: str = "", limit: int = 100,
) -> dict[str, object]:
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise AuditError("invalid_page")
    if not isinstance(after, str) or len(after) > 32768 or "\x00" in after:
        raise AuditError("invalid_cursor")
    with database(config.state, create=False, config=config) as db:
        return _compare_in_snapshot(db, config, base_id, target_id, root_index, after, limit)

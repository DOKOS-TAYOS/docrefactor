"""Compare finalized metadata inventories, without inferring content equality.

Only complete observations of the identical configuration scope are comparable.
A missing observed path is not a deletion instruction or proof of a physical
file's disappearance. IDs are still path based.
"""

from __future__ import annotations

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .storage import database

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
    with database(config.state, create=False) as db:
        rows = db.execute(
            "SELECT id AS scan_id,started_at,finished_at,status,root_count "
            "FROM scans WHERE scope_digest=? AND status != 'running' "
            "ORDER BY started_at DESC,id DESC LIMIT ?",
            (config.scope_digest, limit),
        ).fetchall()
    return {"scans": [dict(row) for row in rows]}


def compare(
    config: Config, base_id: str, target_id: str, *, root_index: int = 0,
    after: str = "", limit: int = 100,
) -> dict[str, object]:
    if base_id == target_id:
        raise AuditError("distinct_scans_required")
    if not 0 <= root_index < len(config.roots) or not 1 <= limit <= 1000:
        raise AuditError("invalid_page")
    # Cursor is a lexical value bound to SQL, never used as a filesystem path.
    if len(after) > 32768 or "\x00" in after:
        raise AuditError("invalid_cursor")
    with database(config.state, create=False) as db, db:
        # Keep a read transaction for a consistent summary and page.
        db.execute("BEGIN")
        base = select_scan(db, config, base_id)
        target = select_scan(db, config, target_id)
        if base["status"] != "completed" or target["status"] != "completed":
            raise AuditError("comparison_requires_complete_scans")
        source = source_id(config.roots[root_index])
        args = (base_id, source, target_id, source)
        counts = {"added": 0, "missing": 0, "metadata_changed": 0}
        for row in db.execute(
            CHANGES + "SELECT change, COUNT(*) AS total FROM changes GROUP BY change",
            args,
        ):
            counts[row["change"]] = row["total"]
        rows = db.execute(
            CHANGES + "SELECT * FROM changes WHERE relative_path>? "
            "ORDER BY relative_path LIMIT ?",
            (*args, after, limit + 1),
        ).fetchall()
        return {
            "base_scan_id": base_id, "target_scan_id": target_id,
            "root_index": root_index, "counts": counts,
            "items": [dict(row) for row in rows[:limit]],
            "next_after": rows[limit - 1]["relative_path"] if len(rows) > limit else None,
            "comparison_kind": "observed_metadata_only",
            "rename_inference": False, "deletion_authorized": False,
        }

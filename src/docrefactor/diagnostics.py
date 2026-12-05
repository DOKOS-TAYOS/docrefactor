"""Bounded read-only issue views for a finalized inventory.

Issue paths can describe items deliberately omitted by scan policy. Never
publish these paths in a diagnostic view, even if they are stored locally.
"""

from __future__ import annotations

import sqlite3

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .query import _validate_relative
from .storage import database

MAX_PAGE = 100
MAX_CURSOR = 2**53 - 1


def _visible(config: Config, root_index: int, relative: str) -> bool:
    return all(config.allows("scan", root_index, relative, directory=kind)
               for kind in (True, False))


def _check_parent(db: sqlite3.Connection, config: Config, scan_id: str,
                  source: str, root_index: int, parent: str) -> None:
    if parent == ".":
        return
    # Arbitrary prefix queries could reveal whether omitted paths exist.
    observed = db.execute(
        "SELECT 1 FROM entries WHERE scan_id=? AND source_id=? "
        "AND relative_path=? AND kind='directory'", (scan_id, source, parent),
    ).fetchone()
    if observed is None or not config.allows("scan", root_index, parent, directory=True):
        raise AuditError("unknown_issue_directory")


def _subtree(parent: str) -> tuple[str, tuple[object, ...]]:
    # Literal comparisons, not LIKE: %, _ and Unicode names are not wildcards.
    prefix = parent + "/"
    return "(?='.' OR relative_path=? OR substr(relative_path,1,?)=?)", (
        parent, parent, len(prefix), prefix,
    )


def scoped_report(config: Config, root_index: int = 0, *, scan_id: str | None = None,
                  parent: str = ".") -> dict[str, object]:
    if type(root_index) is not int or not 0 <= root_index < len(config.roots):
        raise AuditError("invalid_report_root")
    _validate_relative(parent)
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config, scan_id)
        scan_id = snapshot["id"]
        source = source_id(config.roots[root_index])
        _check_parent(db, config, scan_id, source, root_index, parent)
        clause, args = _subtree(parent)
        counts: dict[str, int] = {}
        logical_bytes = 0
        # Accumulate in Python to avoid SQLite SUM overflow across large files.
        for row in db.execute(
            "SELECT kind,size FROM entries WHERE scan_id=? AND source_id=? AND " + clause,
            (scan_id, source, *args),
        ):
            counts[row["kind"]] = counts.get(row["kind"], 0) + 1
            if row["kind"] == "file":
                logical_bytes += row["size"]
        categories = {
            row["category"]: row["total"] for row in db.execute(
                "SELECT category,COUNT(*) AS total FROM issues WHERE scan_id=? "
                "AND source_id=? AND " + clause + " GROUP BY category",
                (scan_id, source, *args),
            )
        }
        return {"scan_id": scan_id, "scope_digest": config.scope_digest,
                "root_index": root_index, "parent": parent,
                "status": snapshot["status"], "inventory_status": snapshot["status"],
                "counts": counts, "logical_file_bytes": logical_bytes, "issues": categories,
                "coverage": "recorded_subtree_metadata_only",
                "includes_selected_directory": True, "live_filesystem_checked": False,
                "acl_coverage": "not_scanned", "content_coverage": "not_scanned"}


def issues(config: Config, root_index: int = 0, *, scan_id: str | None = None,
           parent: str = ".", after: int = 0, limit: int = 50,
           category: str | None = None) -> dict[str, object]:
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or type(after) is not int or not 0 <= after <= MAX_CURSOR
            or type(limit) is not int or not 1 <= limit <= MAX_PAGE):
        raise AuditError("invalid_issue_page")
    if after and scan_id is None:
        raise AuditError("issue_cursor_requires_scan")
    if category is not None and (
            not isinstance(category, str) or not 1 <= len(category) <= 64
            or any(char not in "abcdefghijklmnopqrstuvwxyz_" for char in category)):
        raise AuditError("invalid_issue_category")
    _validate_relative(parent)
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config, scan_id)
        scan_id = snapshot["id"]
        source = source_id(config.roots[root_index])
        _check_parent(db, config, scan_id, source, root_index, parent)
        clause, args = _subtree(parent)
        rows = db.execute(
            "SELECT rowid,relative_path,category FROM issues WHERE scan_id=? AND source_id=? "
            "AND rowid>? AND " + clause + " AND (? IS NULL OR category=?) "
            "ORDER BY rowid LIMIT ?",
            (scan_id, source, after, *args, category, category, limit + 1),
        ).fetchall()
        items = []
        for row in rows[:limit]:
            visible = row["category"] != "restricted" and _visible(config, root_index, row["relative_path"])
            items.append({"relative_path": row["relative_path"] if visible else None,
                          "category": row["category"], "path_redacted": not visible})
        next_after = rows[limit - 1]["rowid"] if len(rows) > limit else None
        if next_after is not None and not 0 < next_after <= MAX_CURSOR:
            raise AuditError("issue_cursor_unavailable")
        return {"scan_id": scan_id, "scope_digest": config.scope_digest,
                "root_index": root_index, "parent": parent, "category": category,
                "inventory_status": snapshot["status"], "items": items,
                "next_after": next_after, "coverage": "recorded_inventory_issues_only",
                "restricted_paths_redacted": True, "live_filesystem_checked": False}

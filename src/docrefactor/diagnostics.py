"""Bounded read-only issue views for a finalized inventory.

Issue paths can describe items deliberately omitted by scan policy. Never
publish these paths in a diagnostic view, even if they are stored locally.
"""

from __future__ import annotations

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .query import _validate_relative
from .storage import database

MAX_PAGE = 100
MAX_CURSOR = 2**53 - 1


def _visible(config: Config, root_index: int, relative: str) -> bool:
    return all(config.allows("scan", root_index, relative, directory=kind)
               for kind in (True, False))


def issues(config: Config, root_index: int = 0, *, scan_id: str | None = None,
           parent: str = ".", after: int = 0, limit: int = 50) -> dict[str, object]:
    if (type(root_index) is not int or not 0 <= root_index < len(config.roots)
            or type(after) is not int or not 0 <= after <= MAX_CURSOR
            or type(limit) is not int or not 1 <= limit <= MAX_PAGE):
        raise AuditError("invalid_issue_page")
    if after and scan_id is None:
        raise AuditError("issue_cursor_requires_scan")
    _validate_relative(parent)
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config, scan_id)
        scan_id = snapshot["id"]
        source = source_id(config.roots[root_index])
        if parent != ".":
            # Arbitrary prefix queries could reveal whether omitted paths exist.
            # Only an observed, visible directory can be a drill-down parent.
            observed = db.execute(
                "SELECT 1 FROM entries WHERE scan_id=? AND source_id=? "
                "AND relative_path=? AND kind='directory'", (scan_id, source, parent),
            ).fetchone()
            if observed is None or not config.allows("scan", root_index, parent, directory=True):
                raise AuditError("unknown_issue_directory")
        prefix = parent + "/"
        rows = db.execute(
            "SELECT rowid,relative_path,category FROM issues WHERE scan_id=? AND source_id=? "
            "AND rowid>? AND (?='.' OR relative_path=? OR substr(relative_path,1,?)=?) "
            "ORDER BY rowid LIMIT ?",
            (scan_id, source, after, parent, parent, len(prefix), prefix, limit + 1),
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
                "root_index": root_index, "parent": parent,
                "inventory_status": snapshot["status"], "items": items,
                "next_after": next_after, "coverage": "recorded_inventory_issues_only",
                "restricted_paths_redacted": True, "live_filesystem_checked": False}

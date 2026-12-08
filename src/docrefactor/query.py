"""Read-only scoped, bounded inventory queries. No arbitrary SQL."""

from __future__ import annotations

import sqlite3

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .storage import database


def _validate_relative(value: str) -> None:
    if (
        len(value) > 32768 or value.startswith("/") or "\\" in value
        or "\x00" in value or ".." in value.split("/")
    ):
        raise AuditError("invalid_relative_path")


# Bound work even for overlapping search results and exceptionally large trees.
SUMMARY_PAGE_BUDGET = 50_000
SUMMARY_DIRECTORY_BUDGET = 10_000


def _summarize(db: sqlite3.Connection, scan_id: str, source: str,
               items: list[dict]) -> None:
    """Recorded descendant totals, never filesystem traversal or policy bypass."""
    remaining = SUMMARY_PAGE_BUDGET
    for item in items:
        if item["kind"] == "file":
            item["logical_bytes"] = None if item["size"] is None else str(item["size"])
        if item["kind"] != "directory":
            continue
        item["descendant_summary"] = None
        if remaining <= 0:
            continue
        path = item["relative_path"]
        budget = min(remaining, SUMMARY_DIRECTORY_BUDGET)
        files = directories = logical_bytes = depth = 0
        size_known = True
        complete = True
        # Slash and zero are consecutive ASCII code points. A binary range
        # includes only the literal path prefix, including % and _ names.
        for index, row in enumerate(db.execute(
            "SELECT relative_path,kind,size FROM entries WHERE scan_id=? AND source_id=? "
            "AND relative_path>=? AND relative_path<? ORDER BY relative_path LIMIT ?",
            (scan_id, source, path + "/", path + "0", budget + 1),
        )):
            if index == budget:
                complete = False
                break
            remaining -= 1
            depth = max(depth, row["relative_path"].count("/") - path.count("/"))
            if row["kind"] == "directory":
                directories += 1
            elif row["kind"] == "file":
                files += 1
                if row["size"] is None:
                    size_known = False
                else:
                    logical_bytes += row["size"]
        item["descendant_summary"] = {
            "files": files, "directories": directories, "logical_bytes": str(logical_bytes),
            "max_depth": depth, "complete": complete, "bytes_complete": complete and size_known,
        }


def page(
    config: Config, root_index: int, *, parent: str = ".", term: str | None = None,
    after: str = "", limit: int = 100, scan_id: str | None = None,
    summaries: bool = False,
) -> dict[str, object]:
    if not 0 <= root_index < len(config.roots) or not 1 <= limit <= 1000:
        raise AuditError("invalid_page")
    _validate_relative(parent)
    _validate_relative(after)
    if term is not None and not 1 <= len(term) <= 256:
        raise AuditError("invalid_search")
    with database(config.state, create=False, config=config) as db:
        row = select_scan(db, config, scan_id)
        source = source_id(config.roots[root_index])
        columns = (
            "SELECT item_id,relative_path,parent_path,kind,size,mtime_ns,nlink "
            "FROM entries WHERE scan_id=? AND source_id=? AND relative_path>? "
        )
        args = (row["id"], source, after)
        if term is None:
            rows = db.execute(
                columns + "AND parent_path=? ORDER BY relative_path LIMIT ?",
                (*args, parent, limit + 1),
            ).fetchall()
        else:
            rows = db.execute(
                columns + "AND instr(lower(relative_path),lower(?))>0 "
                "ORDER BY relative_path LIMIT ?",
                (*args, term, limit + 1),
            ).fetchall()
        items = [dict(item) for item in rows[:limit]]
        if summaries:
            _summarize(db, row["id"], source, items)
        return {
            "scan_id": row["id"], "status": row["status"],
            "root_index": root_index,
            "items": items,
            "next_after": rows[limit - 1]["relative_path"] if len(rows) > limit else None,
        }

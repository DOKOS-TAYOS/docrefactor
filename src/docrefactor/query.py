"""Read-only scoped, bounded inventory queries. No arbitrary SQL."""

from __future__ import annotations

from .core import AuditError, Config
from .inventory import select_scan, source_id
from .storage import database


def _validate_relative(value: str) -> None:
    if (
        len(value) > 32768 or value.startswith("/") or "\\" in value
        or "\x00" in value or ".." in value.split("/")
    ):
        raise AuditError("invalid_relative_path")


def page(
    config: Config, root_index: int, *, parent: str = ".", term: str | None = None,
    after: str = "", limit: int = 100, scan_id: str | None = None,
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
        return {
            "scan_id": row["id"], "status": row["status"],
            "root_index": root_index,
            "items": [dict(item) for item in rows[:limit]],
            "next_after": rows[limit - 1]["relative_path"] if len(rows) > limit else None,
        }

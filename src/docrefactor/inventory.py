"""Bounded metadata-only observations of explicitly selected source trees."""

from __future__ import annotations

import os
import sqlite3
import stat
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .core import AuditError, Config, is_link
from .storage import database

NAMESPACE = uuid.UUID("cc5f1fc4-5b13-4bdd-938a-ea12de2abb5c")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def source_id(root: Path) -> str:
    return str(uuid.uuid5(NAMESPACE, os.path.normcase(str(root))))


def item_id(source: str, relative: str) -> str:
    return str(uuid.uuid5(uuid.UUID(source), relative))


def _kind(info: os.stat_result) -> str:
    if is_link(info):
        return "link"
    if stat.S_ISDIR(info.st_mode):
        return "directory"
    if stat.S_ISREG(info.st_mode):
        return "file"
    return "unsupported"


def scan(config: Config) -> dict[str, object]:
    """Synchronous convenience wrapper over durable, bounded checkpoints."""
    from .jobs import start_job, step_job

    job = start_job(config)
    scan_id = str(job["scan_id"])
    while job["state"] == "active":
        job = step_job(config, scan_id)
    if job["state"] != "finished":
        raise AuditError("scan_cancelled")
    return report(config, scan_id)


def select_scan(
    db: sqlite3.Connection, config: Config, scan_id: str | None = None,
) -> sqlite3.Row:
    if scan_id is None:
        row = db.execute(
            "SELECT * FROM scans WHERE scope_digest=? AND status != 'running' "
            "ORDER BY started_at DESC, id DESC LIMIT 1", (config.scope_digest,),
        ).fetchone()
    else:
        row = db.execute(
            "SELECT * FROM scans WHERE id=? AND scope_digest=? AND status != 'running'",
            (scan_id, config.scope_digest),
        ).fetchone()
    if row is None:
        raise AuditError("no_scan_for_current_scope")
    return row


def report(config: Config, scan_id: str | None = None) -> dict[str, object]:
    with database(config.state, create=False, config=config) as db:
        row = select_scan(db, config, scan_id)
        counts = {
            entry["kind"]: entry["total"]
            for entry in db.execute(
                "SELECT kind, COUNT(*) AS total FROM entries "
                "WHERE scan_id=? GROUP BY kind", (row["id"],),
            )
        }
        issues = {
            entry["category"]: entry["total"]
            for entry in db.execute(
                "SELECT category, COUNT(*) AS total FROM issues "
                "WHERE scan_id=? GROUP BY category", (row["id"],),
            )
        }
        total_bytes = db.execute(
            "SELECT COALESCE(SUM(size),0) FROM entries WHERE scan_id=?", (row["id"],),
        ).fetchone()[0]
        efficiency = db.execute("SELECT * FROM scan_efficiency WHERE scan_id=?", (row["id"],)).fetchone()
        return {
            "scan_id": row["id"], "status": row["status"], "scope_digest": row["scope_digest"],
            "started_at": row["started_at"], "finished_at": row["finished_at"],
            "configured_roots": row["root_count"], "counts": counts,
            "logical_file_bytes": total_bytes, "issues": issues,
            "content_coverage": "not_scanned", "acl_coverage": "not_scanned",
            "metadata_efficiency": ({k: efficiency[k] for k in efficiency.keys() if k != "scan_id"}
                                    if efficiency else None),
            "metadata_strategy": "fresh_item_metadata_with_checkpoint_ancestor_cache" if efficiency else "legacy",
        }

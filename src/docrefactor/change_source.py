"""Read-only change-source capability and refresh strategy.

No native journal adapter is enabled. Never accept caller-supplied tokens
as proof of coverage or promote targeted observations into an inventory.
"""

from __future__ import annotations

import os
import sqlite3
from dataclasses import asdict, dataclass
from enum import Enum

from .core import AuditError, Config, plain_directory
from .inventory import select_scan, source_id
from .sources import observed_root
from .storage import database


class ChangeSource(str, Enum):
    FULL_SCAN = "full_scan"
    OPERATOR_HINTS = "operator_hints"
    NATIVE_JOURNAL = "native_journal"


@dataclass(frozen=True)
class Capability:
    source: ChangeSource
    available: bool
    coverage: str
    trusted_token: bool
    can_publish_inventory: bool


CAPABILITIES = (
    Capability(ChangeSource.FULL_SCAN, True, "observed_metadata_with_explicit_issues", False, True),
    Capability(ChangeSource.OPERATOR_HINTS, True, "selected_paths_only", False, False),
    Capability(ChangeSource.NATIVE_JOURNAL, False, "unsupported", False, False),
)


def capabilities() -> list[dict[str, object]]:
    return [{**asdict(value), "source": value.source.value} for value in CAPABILITIES]


def active_scan(db: sqlite3.Connection, config: Config) -> bool:
    """Check for a running job under the same policy-bound read snapshot."""
    return db.execute(
        "SELECT 1 FROM scan_jobs j JOIN scans s ON s.id=j.scan_id "
        "WHERE s.scope_digest=? AND j.state='active' LIMIT 1",
        (config.scope_digest,),
    ).fetchone() is not None


def refresh_status(config: Config) -> dict[str, object]:
    """Report a safe next action without starting a scan or modifying state.

    A matching device/inode is an observation, not proof of continuity.
    Read the baseline, job and root records in one scoped DB snapshot.
    """
    baseline: str | None = None
    baseline_status: str | None = None
    active = False
    identities: dict[int, tuple[str, str] | None] = {}
    # Do not treat a disappeared managed-policy DB as a fresh workspace.
    # Validate state ancestors before inspecting its database path.
    try:
        config.state.lstat()
    except FileNotFoundError:
        exists = False
    else:
        plain_directory(config.state)
        try:
            (config.state / "inventory.sqlite3").lstat()
        except FileNotFoundError:
            exists = False
        else:
            exists = True
    if not exists and config.managed_revision:
        raise AuditError("stale_policy_revision")
    if exists:
        with database(config.state, create=False, config=config) as db:
            active = active_scan(db, config)
            try:
                row = select_scan(db, config)
            except AuditError as exc:
                if str(exc) != "no_scan_for_current_scope":
                    raise
            else:
                baseline = row["id"]
                baseline_status = row["status"]
                identities = {i: observed_root(db, baseline, i) for i in range(len(config.roots))}
    reasons = ["trusted_change_source_unavailable"]
    if baseline is None:
        reasons.append("no_current_scope_baseline")
    elif baseline_status != "completed":
        reasons.append("incomplete_baseline")
    roots = []
    for index, root in enumerate(config.roots):
        prior = identities.get(index)
        state = "identity_unavailable"
        try:
            plain_directory(root)
            info = root.lstat()
            if info.st_ino:
                current = (str(info.st_dev), str(info.st_ino))
                if prior is None:
                    state = "no_baseline_identity"
                else:
                    state = "matches_observation" if current == prior else "identity_changed"
        except (AuditError, OSError):
            state = "root_unavailable"
        roots.append({"root_index": index, "source_id": source_id(root), "identity_status": state})
        if state != "matches_observation" and state not in reasons:
            reasons.append(state)
    if active:
        reasons.append("active_scan")
    hints_available = (
        baseline_status == "completed" and not active
        and all(root["identity_status"] == "matches_observation" for root in roots)
    )
    return {
        "status": "partial", "scope_digest": config.scope_digest,
        "baseline_scan_id": baseline, "baseline_status": baseline_status,
        "roots": roots, "capabilities": capabilities(), "reasons": reasons,
        "recommended_action": "resume_or_cancel_active_scan" if active else "full_scan",
        "operator_hints_available": hints_available,
        "trusted_change_token_available": False,
        "incremental_inventory_supported": False,
        "full_scan_required_for_complete_inventory": True,
        "identity_continuity_proven": False, "inventory_published": False,
        "state_modified": False, "source_contents_read": False, "source_modified": False,
    }

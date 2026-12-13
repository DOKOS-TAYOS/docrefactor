"""Read-only operator diagnostics for the experimental prepared-copy workflow.

Only fixed private artifact names and metadata are observed. Presence is not
authentication or recovery verification. Optional rollback preview delegates to
the unchanged isolated executor, never its confirmation path.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
from contextlib import ExitStack
from pathlib import Path

sys.dont_write_bytecode = True
import local_prepared_copy as recovery
import local_prepared_move as movement
import generated_recovery_roundtrip as native
from docrefactor.core import AuditError

BACKUP = frozenset({"backup", "record.json", "verified.json"})
RESTORE = BACKUP | {"restore", "restored.json"}
RECOVERY_NAMES = RESTORE | {"move-journal"}
JOURNAL_NAMES = frozenset({"intent.json", "forward-verified.json", "rollback-verified.json"})
DIRECTORIES = frozenset({"backup", "restore", "move-journal"})


def _markers(stack: ExitStack, parent: int, allowed: frozenset[str]) -> set[str]:
    """Bound enumeration and check only the known private artifact types."""
    found: set[str] = set()
    with os.scandir(parent) as entries:
        for entry in entries:
            if entry.name not in allowed or entry.name in found:
                raise RuntimeError("unexpected_recovery_artifact")
            found.add(entry.name)
            if entry.name in DIRECTORIES:
                native.private_dir(stack, parent, entry.name)
            else:
                fd = native.pinned_file(stack, parent, entry.name)
                native.private_file(fd)
                if not 0 < os.fstat(fd).st_size <= native.MAX_RECORD:
                    raise RuntimeError("incomplete_recovery_record")
    return found


def _report(state: str, next_step: str, markers: set[str] | None = None,
            journal: set[str] | None = None, *, blocked: bool = False) -> dict:
    return {"status": "blocked" if blocked else "observed_unverified",
            "artifact_state": state, "next_step": next_step,
            "recovery_markers": sorted(markers or set()),
            "journal_markers": sorted(journal or set()),
            "recovery_verified": False, "rollback_preview_verified": False,
            "execution_authorized": False, "source_writes": False,
            "persistent_writes": False, "egress_authorized": False,
            "retain_existing_outputs": True}


def inspect_workspace(workspace: Path, forward_approval: str | None = None) -> dict:
    """Observe layout; optionally obtain a fresh, separately bound inverse preview."""
    if sys.platform != "linux":
        return _report("platform_unsupported", "native_windows_recovery_unavailable",
                       blocked=True)
    try:
        workspace = recovery._workspace(workspace)
        with ExitStack() as stack:
            root = native.open_dir(stack, workspace)
            if not native.owned_private_directory(root):
                raise RuntimeError("workspace_not_private")
            try:
                os.stat("prepared-recovery", dir_fd=root, follow_symlinks=False)
            except FileNotFoundError:
                if forward_approval is not None:
                    return _report("no_recovery_outputs", "retain_and_inspect", blocked=True)
                return _report("no_recovery_outputs", "review_current_manual_plan_if_eligible")
            recovery._reject_nested_mounts(workspace / "prepared-recovery")
            parent = native.private_dir(stack, root, "prepared-recovery")
            markers = _markers(stack, parent, RECOVERY_NAMES)
            journal: set[str] = set()
            if "move-journal" in markers:
                handle = native.private_dir(stack, parent, "move-journal")
                journal = _markers(stack, handle, JOURNAL_NAMES)
            if markers == BACKUP and forward_approval is None:
                return _report("backup_artifacts_present", "preview_restore_with_external_backup_anchor",
                               markers)
            if markers == RESTORE and forward_approval is None:
                return _report("restore_artifacts_present", "preview_forward_with_external_anchors",
                               markers)
            if markers != RECOVERY_NAMES:
                return _report("incomplete_or_unexpected_artifacts", "retain_and_inspect",
                               markers, journal, blocked=True)
            if "intent.json" not in journal:
                state = "journal_without_intent" if not journal else "incomplete_or_unexpected_artifacts"
                return _report(state, "retain_and_inspect", markers, journal, blocked=True)
            state = ("rollback_receipt_present" if "rollback-verified.json" in journal
                     else "forward_receipt_present" if "forward-verified.json" in journal
                     else "intent_without_outcome")
            result = _report(state, "preview_rollback_with_external_forward_approval", markers, journal)
            if forward_approval is None:
                return result
            # Reuse the exact existing request and unconfirmed native preview.
            # No record-derived anchor, replay, confirmation or fallback.
            try:
                request = movement.rollback_request(workspace, forward_approval)
                preview = movement.run(request)
                if (preview.get("status") != "preview" or preview.get("action") != "rollback"
                        or not movement._digest_valid(preview.get("approval_digest"))):
                    raise RuntimeError("rollback_preview_unconfirmed")
            except (AuditError, OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error):
                return {**result, "status": "blocked", "next_step": "retain_and_inspect",
                        "rollback_preview_refused": True}
            return {**result, "next_step": "review_fresh_rollback_preview",
                    "rollback_preview_verified": True,
                    "rollback_approval_digest": preview["approval_digest"]}
    except (AuditError, OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        return _report("unconfirmed_layout", "retain_and_inspect", blocked=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--forward-approval")
    args = parser.parse_args()
    result = inspect_workspace(args.workspace, args.forward_approval)
    print(json.dumps(result, sort_keys=True))
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Private local report of a completed, currently verified restored derivative.

Read-only consumer of the existing v3/v4 native contracts. No new executor,
approval, record schema, persistent report, source read or recovery action.
The independently retained forward approval is mandatory.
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
import prepared_move_worker as move
import generated_recovery_roundtrip as native
from docrefactor.core import AuditError
from docrefactor.generated_recovery_record import digest


def _binding(workspace: Path, approval: str) -> tuple[dict, dict]:
    """Read only fixed private records, authenticated by the external approval."""
    with ExitStack() as stack:
        root = native.open_dir(stack, workspace)
        parent = native.private_dir(stack, root, recovery.worker.RECOVERY)
        journal = native.private_dir(stack, parent, move.JOURNAL)
        move.require(set(os.listdir(journal)) == {move.INTENT, move.FORWARD_DONE},
                     "forward_completion_unconfirmed")
        binding = move._intent(stack, parent, approval)
        request = binding["request"]
        move.require(request["action"] == "forward" and request["profile"] == move.PROFILE
                     and request["workspace_path"] == str(workspace)
                     and request["workspace"] == native.identity(root)
                     and request["code_digest"] == movement._code_digest(),
                     "report_binding_changed")
        record = recovery.worker._read_record(stack, parent, recovery.worker.RECORD,
                                               request["backup_anchor"])
        review = record["review"]
        move.require(record["profile"] == recovery.worker.PROFILE
                     and record["review_digest"] == digest(review) == request["backup_review_digest"]
                     and review["revision"] == request["revision"],
                     "report_backup_binding_changed")
        return binding, record


def project(binding: dict, record: dict, preview: dict, approval: str) -> dict:
    """Bind the full mapping to a fresh native inverse preview at full prefix."""
    request = binding["request"]
    rows = record["review"]["rows"]
    files, directories, total = recovery.worker.inventory(rows)
    pairs = move.selection(rows, request["moves"])
    expected = digest([move.PROFILE, "rollback", approval, len(pairs), request["code_digest"]])
    move.require(digest(binding) == approval
                 and preview.get("status") == "preview"
                 and preview.get("action") == "rollback"
                 and preview.get("forward_approval") == approval
                 and preview.get("approval_digest") == expected
                 and preview.get("supported_reference_preservation_verified") is True
                 and preview.get("source_writes") is False,
                 "full_forward_state_unconfirmed")
    mapping = dict(pairs)
    entries = record["entries"]
    move.require(set(entries) == set(files)
                 and all(movement._digest_valid(entry["sha256"]) for entry in entries.values()),
                 "report_entries_changed")
    return {
        "status": "verified_materialized_collection",
        "profile": move.PROFILE,
        "plan_revision": request["revision"],
        "destination": "prepared-recovery/restore",
        "file_count": len(files), "directory_count": len(directories),
        "logical_bytes": total,
        "moved_count": len(mapping), "unchanged_count": len(files) - len(mapping),
        "omitted_count": 0, "deleted_count": 0,
        "files": [{"source": path, "destination": mapping.get(path, path),
                   "status": "relocated" if path in mapping else "unchanged",
                   "sha256": entries[path]["sha256"]} for path in files],
        "directories": directories,
        "supported_file_metadata_verified": True,
        "supported_reference_preservation_verified": True,
        "backup_and_restored_copy_verified": True,
        "source_reverified": False,
        "general_dependencies_verified": False,
        "execution_authorized": False, "source_writes": False,
        "egress_authorized": False,
        "next_step": "retain_external_anchors_and_use_separate_rollback_preview_if_needed",
    }


def inspect(workspace: Path, approval: str) -> dict:
    move.require(movement._digest_valid(approval), "approval_invalid")
    workspace = recovery._workspace(workspace)
    recovery._reject_nested_mounts(workspace / recovery.worker.RECOVERY)
    binding, record = _binding(workspace, approval)
    # The existing isolated read-only preview independently checks the
    # backup, full restored tree, metadata, references and observed prefix.
    preview = movement.run(movement.rollback_request(workspace, approval))
    move.require(_binding(workspace, approval) == (binding, record), "report_records_changed")
    return project(binding, record, preview, approval)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--forward-approval", required=True)
    args = parser.parse_args()
    try:
        result = inspect(args.workspace, args.forward_approval)
    except (AuditError, OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        result = {"status": "blocked", "category": "materialization_report_unconfirmed",
                  "retain_existing_outputs": True, "execution_authorized": False}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified_materialized_collection" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Rehearse a user-saved manual plan on a separately generated Linux fixture.

Only historical metadata from the user's workspace is read. The native worker
receives a confirmed fictional selection and an origin-plan binding digest,
never the config path, database, source root, or original file bytes.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

# Use the same trusted checkout as the controller; never a config import path.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import local_generated_recovery as controller
from docrefactor import generated_plan_binding as bridge
from docrefactor.core import AuditError, load_config
from docrefactor.demo import initialize
from docrefactor.generated_recovery_record import digest


def prepare_workspace(path: Path) -> dict:
    """Create only a new fictional practice workspace for the ordinary editor."""
    initialize(path)
    for name, raw in bridge._fixture().items():
        target = path.absolute() / "copy" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as stream:
            stream.write(raw)
    return {"status": "created", "synthetic_only": True, "source_writes": False,
            "execution_authorized": False}


def _arguments(selection: dict) -> dict:
    return {"source": selection["source_path"], "target": selection["target_path"],
            "move": True, "origin_plan_digest": selection["origin_plan_digest"]}


def preview(config_path: Path, revision_digest: str) -> dict:
    """Bind the saved, current immutable draft and exact generated scenario."""
    selection = bridge.saved_plan_selection(load_config(config_path), revision_digest)
    scenario = controller.preview(**_arguments(selection))
    if scenario["selection"] != selection:
        raise AuditError("saved_plan_scenario_changed")
    value = {"profile": "saved-generated-plan-rehearsal-v1",
             "revision_digest": revision_digest,
             "scenario": scenario, "synthetic_only": True,
             "original_source_content_read": False, "original_source_identity_verified": False,
             "source_writes": False, "execution_authorized": False, "egress_authorized": False,
             "plan_approved": False, "saved_plan_rehearsed": False}
    return {**value, "approval_digest": digest(value), "status": "preview"}


def execute(config_path: Path, revision_digest: str, expected_digest: str | None, *,
            confirmed: bool = False) -> dict:
    before = preview(config_path, revision_digest)
    if confirmed is not True or before["approval_digest"] != expected_digest:
        raise AuditError("saved_plan_rehearsal_confirmation_required")
    scenario = before["scenario"]
    result = controller.execute(scenario["scenario_digest"], confirmed=True,
                                **_arguments(scenario["selection"]))
    # The original workspace is not an execution operand. Reconstruct the
    # historical draft again before attributing the result to that revision.
    if preview(config_path, revision_digest) != before:
        raise AuditError("saved_plan_rehearsal_changed")
    verified = (
        result.get("status") == "verified_generated_move_inverse"
        and result.get("scenario_digest") == scenario["scenario_digest"]
        and result.get("code_digest") == scenario["code_digest"]
        and result.get("selection") == scenario["selection"]
        and all(result.get(key) is True for key in
                ("plan_bound", "recovery_verified", "move_verified", "inverse_verified",
                 "independent_recovery_worker_observation_verified",
                 "source_offline_restoration_verified", "synthetic_only"))
        and all(result.get(key) is False for key in
                ("execution_authorized", "source_writes", "egress_authorized",
                 "existing_source_accepted"))
    )
    return {**before, "status": "verified_saved_plan_rehearsal" if verified else "blocked",
            "saved_plan_rehearsed": verified, "native_result": result,
            "blockers": ["local_general_execution_unverified"] if verified
            else result.get("blockers", ["local_saved_plan_rehearsal_unconfirmed"])}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prepare", type=Path, help="New fictional practice workspace only")
    mode.add_argument("--config", type=Path, help="Read current saved historical draft")
    parser.add_argument("--revision-digest")
    parser.add_argument("--approval-digest")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.prepare is not None:
            if args.revision_digest is not None or args.approval_digest is not None or args.confirm:
                raise AuditError("saved_plan_rehearsal_arguments_invalid")
            result = prepare_workspace(args.prepare)
        else:
            if args.revision_digest is None:
                raise AuditError("saved_plan_revision_required")
            if args.confirm or args.approval_digest is not None:
                result = execute(args.config, args.revision_digest, args.approval_digest,
                                 confirmed=args.confirm)
            else:
                result = preview(args.config, args.revision_digest)
        print(json.dumps(result, sort_keys=True))
        return 1 if result["status"] == "blocked" else 0
    except (AuditError, OSError, ValueError, RuntimeError, sqlite3.Error):
        print(json.dumps({"status": "blocked", "category": "saved_plan_rehearsal_refused"}),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

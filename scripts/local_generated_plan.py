"""Internal generated-only plan profile for the independently traced L2 worker.

The trusted controller confirms a fictional selection and exact code capsule.
A saved draft remains blocked: only recovery of the fixed fixture is tested.
No arbitrary source input or operation dispatch is provided by this module.
"""
from __future__ import annotations

import os

from docrefactor import generated_plan_binding as bridge, plans
from docrefactor.core import AuditError, Config
from docrefactor.generated_recovery import (
    GeneratedManifest, build_manifest, directory_identity_digest, source_revision_digest,
)
from docrefactor.inventory import item_id, scan, source_id
from docrefactor.permissions import matches_entry
from docrefactor.storage import database


def checked_selection(selection: dict) -> dict:
    if type(selection) is not dict:
        raise AuditError("local_plan_selection_changed")
    result = bridge.selection_preview(selection.get("source_path"), selection.get("target_path"),
                                      batch=selection.get("profile") == bridge.BATCH_PROFILE,
                                      origin_plan_digest=selection.get("origin_plan_digest"))
    if result != selection:
        raise AuditError("local_plan_selection_changed")
    return result


def create_draft(config: Config, selection: dict) -> str:
    selection = checked_selection(selection)
    report = scan(config)
    if report["status"] != "completed" or report["issues"]:
        raise AuditError("local_plan_scan_incomplete")
    source = source_id(config.roots[0])
    inputs = {
        "expected_scope": config.scope_digest,
        "scan_id": report["scan_id"],
        "manual_moves": [item_id(source, old) + "=" + new for old, new in
                         selection.get("moves", [[selection["source_path"], selection["target_path"]]])],
    }
    preview = plans.preview(config, [], **inputs)
    saved = plans.save(config, [], preview["revision_digest"], confirmed=True, **inputs)
    return saved["revision_digest"]


def _link(config: Config, manifest: GeneratedManifest, selection: dict,
          revision: str) -> bridge.PlanRecoveryBinding:
    selection = checked_selection(selection)
    return bridge.bind_current_manual_plan(
        config, manifest, source=selection["source_path"], target=selection["target_path"],
        selection_digest=selection["selection_digest"], revision_digest=revision,
        manifest_digest=manifest.digest, batch=selection.get("profile") == bridge.BATCH_PROFILE,
        origin_plan_digest=selection.get("origin_plan_digest"),
    )


def bind_live(config: Config, manifest: GeneratedManifest, selection: dict,
              revision: str, handles: dict[str, int]) -> GeneratedManifest:
    """Match the historical draft and every inventoried object to pinned native handles."""
    binding = _link(config, manifest, selection, revision)
    source = source_id(config.roots[0])
    with database(config.state, create=False, config=config) as db:
        rows = db.execute(
            "SELECT * FROM entries WHERE scan_id=? AND source_id=? ORDER BY relative_path LIMIT 65",
            (binding.scan_id, source),
        ).fetchall()
        if len(rows) != len(handles) or {row["relative_path"] for row in rows} != handles.keys():
            raise AuditError("local_plan_native_inventory_changed")
        observed = {path: os.fstat(fd) for path, fd in handles.items()}
        if not all(matches_entry(observed[row["relative_path"]], row) for row in rows):
            raise AuditError("local_plan_native_inventory_changed")
        # A self-consistent manifest digest is not evidence that the manifest
        # describes these pinned objects. Bind the independent observation,
        # including the native revision fields absent from historical rows.
        if (directory_identity_digest(observed["."]) != dict(manifest.bindings)["source_root"]
                or any(source_revision_digest(observed[entry.relative_path]) != entry.source_revision
                       for entry in manifest.entries)):
            raise AuditError("local_plan_native_manifest_changed")
    if not bridge.recheck_binding(config, binding, source=selection["source_path"],
                                  target=selection["target_path"],
                                  batch=selection.get("profile") == bridge.BATCH_PROFILE):
        raise AuditError("local_plan_revision_changed")
    if any(source_revision_digest(os.fstat(handles[path])) != source_revision_digest(info)
           for path, info in observed.items()):
        raise AuditError("local_plan_native_observation_changed")
    return binding.manifest


def recheck_offline(config: Config, manifest: GeneratedManifest, selection: dict,
                    revision: str) -> None:
    """Reconstruct the original manifest and exact plan without touching source."""
    original = build_manifest(manifest.entries, {
        **dict(manifest.bindings), "predecessor": bridge.BASE_PREDECESSOR,
    })
    if _link(config, original, selection, revision).manifest != manifest:
        raise AuditError("local_plan_manifest_changed")

"""Internal bridge from one immutable manual draft to a generated manifest.

Only the fixed local L2 fictional fixture is supported. This module reads
historical planning state, not source files. It cannot establish native
identity, isolation, recovery success, operation rights or execution authority.
Only the separate developer-only local generated recovery profile consumes
this bridge; no product CLI/API dispatch or move authority.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import PurePosixPath

from . import placement, plans
from .core import AuditError, Config
from .generated_recovery import (
    GeneratedEntry, GeneratedManifest, _validate_entry, build_manifest,
    check_manifest_binding,
)
from .generated_recovery_record import digest, generated_fixture_files
from .inventory import item_id, scan, source_id
from .storage import database

PROFILE = "local-generated-manual-plan-v1"
BASE_PROFILE = "fixed-generated-local-linux-v1"
BASE_PREDECESSOR = digest([BASE_PROFILE, "predecessor"])
DATA = b"DocRefactor generated-only recovery witness\n"


def _fixture() -> dict[str, bytes]:
    return generated_fixture_files(DATA)


def _directories(files: dict[str, bytes]) -> set[str]:
    return {str(parent) for path in files for parent in PurePosixPath(path).parents}


def _require(condition: bool, code: str) -> None:
    if not condition:
        raise AuditError(code)


def selection_preview(source: str, target: str) -> dict:
    """Pure fixed-fixture selection; neither a saved draft nor an approval."""
    files = _fixture()
    directories = _directories(files) - {"."}
    _require(type(source) is str and source in files and type(target) is str,
             "invalid_local_generated_selection")
    try:
        # Use the stricter recovery path grammar, not only placement grammar.
        _validate_entry(GeneratedEntry(target, 0, "0" * 64, "0" * 64))
    except ValueError as exc:
        raise AuditError("invalid_local_generated_selection") from exc
    _require(str(PurePosixPath(target).parent) in directories
             and PurePosixPath(source).suffix == PurePosixPath(target).suffix
             and target.casefold() not in {path.casefold() for path in (*files, *directories)},
             "invalid_local_generated_selection")
    value = {"profile": PROFILE, "source_path": source, "target_path": target,
             "fixture_digest": digest({path: hashlib.sha256(raw).hexdigest()
                                       for path, raw in files.items()}),
             "synthetic_only": True, "plan_approved": False, "execution_authorized": False,
             "source_writes": False, "native_identity_verified": False}
    return {**value, "selection_digest": digest(value)}


def prepare_manual_plan(config: Config, *, source: str, target: str,
                        selection_digest: str) -> str:
    """Save one explicitly selected blocked draft in fresh planning state.

    The caller owns a private generated fixture and must separately establish
    its origin, isolation and read-only mount. No source mutation occurs.
    """
    choice = selection_preview(source, target)
    _require(choice["selection_digest"] == selection_digest, "local_selection_changed")
    _require(len(config.roots) == 1 and config.state.is_dir()
             and not any(config.state.iterdir()), "local_plan_state_not_fresh")
    snapshot = scan(config)
    _require(snapshot["status"] == "completed", "local_plan_scan_incomplete")
    inputs = {"expected_scope": config.scope_digest, "scan_id": snapshot["scan_id"],
              "manual_moves": [item_id(source_id(config.roots[0]), source) + "=" + target]}
    proposal = plans.preview(config, [], **inputs)
    saved = plans.save(config, [], proposal["revision_digest"], confirmed=True, **inputs)
    _require(plans.current(config)["revision"] == saved, "local_plan_revision_changed")
    return saved["revision_digest"]


@dataclass(frozen=True, repr=False)
class PlanRecoveryBinding:
    selection_digest: str
    scope_digest: str
    scan_id: str
    revision_digest: str
    item_id: str
    historical_revision_digest: str
    original_manifest_digest: str
    manifest: GeneratedManifest
    binding_digest: str


def bind_current_manual_plan(config: Config, manifest: GeneratedManifest, *,
                             source: str, target: str, selection_digest: str,
                             revision_digest: str, manifest_digest: str) -> PlanRecoveryBinding:
    """Reconstruct one exact current saved draft and link the recovery manifest.

    The native manifest is an input to this integrity bridge, not evidence that
    its source identity was actually observed. A subsequent controller must
    independently verify the native source, backup, restore and operation.
    """
    selection = selection_preview(source, target)
    _require(selection_digest == selection["selection_digest"], "local_selection_changed")
    _require(check_manifest_binding(manifest, manifest_digest), "local_manifest_changed")
    bindings = dict(manifest.bindings)
    _require(all(bindings[key] == digest([BASE_PROFILE, key])
                 for key in ("predecessor", "scan", "policy", "retention")),
             "local_manifest_profile_changed")
    files = _fixture()
    _require([(e.relative_path, e.size, e.expected_sha256) for e in manifest.entries]
             == [(path, len(raw), hashlib.sha256(raw).hexdigest())
                 for path, raw in sorted(files.items())], "local_manifest_fixture_changed")
    _require(len(config.roots) == 1, "local_plan_scope_changed")
    source_key = source_id(config.roots[0])
    with database(config.state, create=False, config=config) as db:
        saved = plans._require_current(db, config, source_key, 0, revision_digest)
        data = saved["placement"]
        selected = plans._selected(saved)
        _require(saved["scope_digest"] == config.scope_digest
                 and saved["root_index"] == 0 and saved["taxonomy_revision_id"] is None
                 and saved["plan_persisted"] is True
                 and all(saved[key] is False for key in
                         ("plan_approved", "execution_authorized", "source_writes", "egress_authorized"))
                 and saved["model_calls"] == 0 and data["planning_mode"] == "manual"
                 and not saved["excluded_item_ids"]
                 and "duplicate_retirement" not in saved and "version_retirement" not in saved
                 and saved["validation"]["actionable_count"] == 0
                 and len(selected) == 1 and len(data["candidates"]) == 1,
                 "local_manual_plan_required")
        candidate = selected[0]
        _require((candidate["source_path"], candidate["target_path"]) == (source, target)
                 and candidate["status"] == "blocked"
                 and set(candidate["blockers"]) == set(placement.BASE_BLOCKERS)
                 and candidate["size_bytes"] == str(len(files[source])),
                 "local_plan_selection_changed")
        # Confirm the complete historical file inventory of the fixed fixture
        # in the same DB snapshot. No live filesystem or byte reads here.
        directories = _directories(files)
        rows = db.execute(
            "SELECT relative_path,size,kind,nlink FROM entries WHERE scan_id=? AND source_id=? "
            "ORDER BY relative_path LIMIT ?",
            (saved["scan_id"], source_key, len(files) + len(directories) + 1),
        ).fetchall()
        _require({row["relative_path"] for row in rows if row["kind"] == "directory"}
                 == directories and
                 [(row["relative_path"], row["size"], row["kind"], row["nlink"])
                  for row in rows if row["kind"] != "directory"]
                 == [(path, len(raw), "file", 1) for path, raw in sorted(files.items())],
                 "local_plan_fixture_changed")
        fields = {"profile": PROFILE, "selection_digest": selection_digest,
                  "scope_digest": saved["scope_digest"], "scan_id": saved["scan_id"],
                  "revision_digest": revision_digest, "item_id": candidate["item_id"],
                  "historical_revision_digest": candidate["observed_revision_digest"],
                  "context_digest": saved["context_digest"],
                  "original_manifest_digest": manifest_digest}
        link = digest(fields)
        bound = build_manifest(manifest.entries, {**bindings, "predecessor": link})
        return PlanRecoveryBinding(selection_digest, saved["scope_digest"], saved["scan_id"],
                                   revision_digest, candidate["item_id"],
                                   candidate["observed_revision_digest"], manifest_digest, bound, link)


def recheck_bound_manifest(config: Config, manifest: GeneratedManifest, *,
                           source: str, target: str, selection_digest: str,
                           revision_digest: str) -> bool:
    """Check a linked manifest against the same historical draft offline.

    The backup record's completion anchor is independently verified by the
    caller; this function is not a replacement for that anchor.
    """
    if not check_manifest_binding(manifest, getattr(manifest, "digest", None)):
        return False
    try:
        original = build_manifest(manifest.entries,
                                  {**dict(manifest.bindings), "predecessor": BASE_PREDECESSOR})
        rebuilt = bind_current_manual_plan(
            config, original, source=source, target=target,
            selection_digest=selection_digest, revision_digest=revision_digest,
            manifest_digest=original.digest)
        return rebuilt.manifest == manifest
    except (AuditError, ValueError, TypeError, AttributeError):
        return False


def recheck_binding(config: Config, binding: PlanRecoveryBinding, *,
                    source: str, target: str) -> bool:
    """Reconstruct from the exact current draft; never replay a stale link."""
    if type(binding) is not PlanRecoveryBinding:
        return False
    try:
        if not check_manifest_binding(binding.manifest, binding.manifest.digest):
            return False
        original = build_manifest(binding.manifest.entries,
                                  {**dict(binding.manifest.bindings),
                                   "predecessor": BASE_PREDECESSOR})
        rebuilt = bind_current_manual_plan(
            config, original, source=source, target=target,
            selection_digest=binding.selection_digest, revision_digest=binding.revision_digest,
            manifest_digest=binding.original_manifest_digest)
        return rebuilt == binding
    except (AuditError, ValueError, TypeError, AttributeError):
        return False

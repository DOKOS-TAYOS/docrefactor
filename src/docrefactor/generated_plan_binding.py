"""Internal bridge from one immutable manual draft to a generated manifest.

Only the fixed local L2 fictional fixture is supported. This module reads
historical planning state, not source files. It cannot establish native
identity, isolation, recovery success, operation rights or execution authority.
The distinct generated-only developer recovery worker consumes the link; no product CLI/API dispatch.
"""
from __future__ import annotations

import hashlib
import re
import sqlite3
from dataclasses import dataclass
from pathlib import PurePosixPath

from . import placement, plans
from .core import AuditError, Config
from .generated_recovery import (
    GeneratedEntry, GeneratedManifest, _validate_entry, build_manifest,
    check_manifest_binding,
)
from .generated_recovery_record import digest, generated_fixture_files
from .inventory import source_id
from .storage import database

PROFILE = "local-generated-manual-plan-v1"
BATCH_PROFILE = "local-generated-two-move-plan-v1"
BATCH_MOVES = (("fictional.txt", "nested/fictional.txt"),
               ("empty.txt", "nested/empty.txt"))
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


def selection_preview(source: str, target: str, *, batch: bool = False,
                      origin_plan_digest: str | None = None) -> dict:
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
    _require(type(batch) is bool and (not batch or (source, target) == BATCH_MOVES[0]),
             "invalid_local_generated_selection")
    value = {"profile": BATCH_PROFILE if batch else PROFILE, "source_path": source, "target_path": target,
             "fixture_digest": digest({path: hashlib.sha256(raw).hexdigest()
                                       for path, raw in files.items()}),
             "synthetic_only": True, "plan_approved": False, "execution_authorized": False,
             "source_writes": False, "native_identity_verified": False}
    if batch:
        value["moves"] = [list(pair) for pair in BATCH_MOVES]
    if origin_plan_digest is not None:
        _require(not batch and type(origin_plan_digest) is str
                 and re.fullmatch(r"[0-9a-f]{64}", origin_plan_digest) is not None,
                 "invalid_origin_plan_digest")
        # The recovery profile restores exactly the original directory closure;
        # moving the last file out of a directory is not admitted in this slice.
        projected = {path: raw for path, raw in files.items() if path != source}
        projected[target] = files[source]
        _require(_directories(projected) == _directories(files),
                 "local_generated_directory_closure_changed")
        value["origin_plan_digest"] = origin_plan_digest
    return {**value, "selection_digest": digest(value)}


def _require_fixture_inventory(db: sqlite3.Connection, saved: dict, source_key: str, files: dict[str, bytes]) -> None:
    directories = _directories(files)
    rows = db.execute(
        "SELECT relative_path,size,kind,nlink FROM entries WHERE scan_id=? AND source_id=? "
        "ORDER BY relative_path LIMIT ?",
        (saved["scan_id"], source_key, len(files) + len(directories) + 1),
    ).fetchall()
    _require({row["relative_path"] for row in rows if row["kind"] == "directory"} == directories
             and [(row["relative_path"], row["size"], row["kind"], row["nlink"])
                  for row in rows if row["kind"] != "directory"]
             == [(path, len(raw), "file", 1) for path, raw in sorted(files.items())],
             "local_plan_fixture_changed")


def saved_plan_selection(config: Config, revision_digest: str) -> dict:
    """Read an actual user-saved draft for a fictional rehearsal, not its bytes.

    The native controller never receives this config, database, or source root.
    A matching historical tree is not evidence that the actual source is fictional.
    """
    _require(len(config.roots) == 1, "local_plan_scope_changed")
    files = _fixture()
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
                 and len(selected) == len(data["candidates"]) == 1, "local_manual_plan_required")
        candidate = selected[0]
        old, new = candidate["source_path"], candidate["target_path"]
        selection_preview(old, new)
        _require(candidate["status"] == "blocked"
                 and set(candidate["blockers"]) == set(placement.BASE_BLOCKERS)
                 and candidate["size_bytes"] == str(len(files[old])), "local_plan_selection_changed")
        _require_fixture_inventory(db, saved, source_key, files)
        origin = digest({"profile": "saved-generated-plan-rehearsal-v1",
                         "scope": saved["scope_digest"], "scan": saved["scan_id"],
                         "revision": revision_digest, "context": saved["context_digest"],
                         "item": candidate["item_id"], "observed_revision": candidate["observed_revision_digest"]})
        return selection_preview(old, new, origin_plan_digest=origin)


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
    origin_plan_digest: str | None = None


def bind_current_manual_plan(config: Config, manifest: GeneratedManifest, *,
                             source: str, target: str, selection_digest: str,
                             revision_digest: str, manifest_digest: str,
                             batch: bool = False, origin_plan_digest: str | None = None) -> PlanRecoveryBinding:
    """Reconstruct one exact current saved draft and link the recovery manifest.

    The native manifest is an input to this integrity bridge, not evidence that
    its source identity was actually observed. A subsequent controller must
    independently verify the native source, backup, restore and operation.
    """
    selection = selection_preview(source, target, batch=batch, origin_plan_digest=origin_plan_digest)
    moves = BATCH_MOVES if batch else ((source, target),)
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
                 and len(selected) == len(moves) and len(data["candidates"]) == len(moves),
                 "local_manual_plan_required")
        by_path = {(c["source_path"], c["target_path"]): c for c in selected}
        _require(set(by_path) == set(moves), "local_plan_selection_changed")
        for old, new in moves:
            candidate = by_path[old, new]
            _require(candidate["status"] == "blocked"
                     and set(candidate["blockers"]) == set(placement.BASE_BLOCKERS)
                     and candidate["size_bytes"] == str(len(files[old])),
                     "local_plan_selection_changed")
        candidate = by_path[source, target]
        # Reuse the exact bounded historical inventory check.
        _require_fixture_inventory(db, saved, source_key, files)
        fields = {"profile": PROFILE, "selection_digest": selection_digest,
                  "scope_digest": saved["scope_digest"], "scan_id": saved["scan_id"],
                  "revision_digest": revision_digest, "item_id": candidate["item_id"],
                  "historical_revision_digest": candidate["observed_revision_digest"],
                  "context_digest": saved["context_digest"],
                  "original_manifest_digest": manifest_digest}
        if batch:
            fields["profile"] = BATCH_PROFILE
            fields["ordered_candidates"] = [
                [old, new, by_path[old, new]["item_id"], by_path[old, new]["observed_revision_digest"]]
                for old, new in moves
            ]
        link = digest(fields)
        bound = build_manifest(manifest.entries, {**bindings, "predecessor": link})
        return PlanRecoveryBinding(selection_digest, saved["scope_digest"], saved["scan_id"],
                                   revision_digest, candidate["item_id"],
                                   candidate["observed_revision_digest"], manifest_digest, bound, link,
                                   origin_plan_digest)


def recheck_binding(config: Config, binding: PlanRecoveryBinding, *,
                    source: str, target: str, batch: bool = False) -> bool:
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
            manifest_digest=binding.original_manifest_digest, batch=batch,
            origin_plan_digest=binding.origin_plan_digest)
        return rebuilt == binding
    except (AuditError, ValueError, TypeError, AttributeError):
        return False

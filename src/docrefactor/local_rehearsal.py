"""One reversible, generated-fixture move; never accepts a source or saved plan.

The public entry point only creates a new workspace. The audited fixture
remains unchanged; mutations are confined to its separately generated replica.
This is not a production executor or a crash-resume interface.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
from pathlib import Path
from typing import TextIO

from . import plans, taxonomy
from .core import AuditError, is_link, load_config, plain_directory
from .demo import FIXTURE, initialize
from .inventory import scan
from .placement import _digest

OLD = "engineering/project-a/notes.md"
NEW = "empty/notes.md"
DATA = FIXTURE[OLD].encode("utf-8")
EXPECTED_SHA = hashlib.sha256(DATA).hexdigest()


def preview(workspace: Path) -> dict:
    """A fixed synthetic scenario; no file reads or directory creation."""
    value = {
        "scenario_version": 1, "workspace": str(workspace.absolute()),
        "synthetic_only": True, "source_path": OLD, "target_path": NEW,
        "file_sha256": EXPECTED_SHA,
        "fixture_digest": _digest(FIXTURE),
        "rollback_included": True, "existing_source_accepted": False,
        "source_writes": False, "execution_authorized": False,
        "egress_authorized": False, "model_calls": 0,
    }
    return {**value, "scenario_digest": _digest(value), "status": "preview"}


def _checkpoint(phase: str) -> None:
    """Test seam for a single injected interruption after a journal record."""


def _event(journal: TextIO, phase: str, **fields: object) -> None:
    journal.write(json.dumps({"phase": phase, **fields}, sort_keys=True, ensure_ascii=True) + "\n")
    journal.flush()
    os.fsync(journal.fileno())


def _identity(info: os.stat_result) -> tuple:
    return info.st_dev, info.st_ino, stat.S_IMODE(info.st_mode), info.st_size, info.st_mtime_ns


def _file(path: Path, expected: bytes, identity: tuple | None = None,
          *, links: int | None = 1) -> os.stat_result:
    plain_directory(path.parent)
    info = path.lstat()
    if (is_link(info) or not stat.S_ISREG(info.st_mode) or not info.st_ino
            or info.st_size != len(expected) or (links is not None and info.st_nlink != links)
            or (identity is not None and _identity(info) != identity)):
        raise AuditError("rehearsal_identity_conflict")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if _identity(opened) != _identity(info) or opened.st_nlink != info.st_nlink:
            raise AuditError("rehearsal_identity_conflict")
        data = stream.read(len(expected) + 1)
        after = os.fstat(stream.fileno())
    final = path.lstat()
    if (data != expected or is_link(final) or _identity(after) != _identity(info)
            or _identity(final) != _identity(info) or final.st_nlink != info.st_nlink):
        raise AuditError("rehearsal_content_conflict")
    return info


def _exists(path: Path) -> bool:
    plain_directory(path.parent)
    try:
        path.lstat()
        return True
    except FileNotFoundError:
        return False


def _tree(root: Path, *, moved: bool = False) -> dict[str, tuple]:
    """Verify exact generated tree, including absence of extra entries."""
    files = {path: value.encode("utf-8") for path, value in FIXTURE.items()}
    if moved:
        files[NEW] = files.pop(OLD)
    directories = {".", "empty"}
    for path in FIXTURE:
        directories.update(str(parent.as_posix()) for parent in Path(path).parents)
    for directory in directories:
        parent = root / directory
        plain_directory(parent)
        children = {Path(path).name for path in {*files, *directories} - {"."}
                    if Path(path).parent.as_posix() == directory}
        if {child.name for child in parent.iterdir()} != children:
            raise AuditError("rehearsal_tree_conflict")
    return {path: _identity(_file(root / path, data)) for path, data in files.items()}


def _link(source: Path, destination: Path, identity: tuple) -> None:
    _file(source, DATA, identity)
    if _exists(destination):
        raise AuditError("rehearsal_target_exists")
    # Same-volume hard link creates a name without replacing an existing
    # destination. The source name is removed only after both are verified.
    os.link(source, destination, follow_symlinks=False)
    _file(source, DATA, identity, links=2)
    _file(destination, DATA, identity, links=2)


def _remove_alias(removed: Path, retained: Path, identity: tuple) -> None:
    _file(removed, DATA, identity, links=2)
    _file(retained, DATA, identity, links=2)
    removed.unlink()
    _file(retained, DATA, identity)
    if _exists(removed):
        raise AuditError("rehearsal_name_conflict")


def _restore(original: Path, target: Path, identity: tuple, journal: TextIO) -> None:
    # Reconcile the actual pair before retrying. Unknown or changed files
    # are never overwritten, deleted, or replaced from backup.
    old, new = _exists(original), _exists(target)
    count = int(old) + int(new)
    if not count:
        raise AuditError("rehearsal_recovery_conflict")
    if old:
        _file(original, DATA, identity, links=count)
    if new:
        _file(target, DATA, identity, links=count)
    _event(journal, "rollback_intent", original_exists=old, target_exists=new)
    _checkpoint("rollback_intent")
    if not old:
        _link(target, original, identity)
        _event(journal, "rollback_linked")
        _checkpoint("rollback_linked")
    if new:
        _remove_alias(target, original, identity)
        _event(journal, "rollback_target_removed")
        _checkpoint("rollback_target_removed")
    _file(original, DATA, identity)
    if _exists(target):
        raise AuditError("rehearsal_recovery_conflict")


def run(workspace: Path, scenario_digest: str, *, confirmed: bool = False) -> dict:
    """Execute and roll back exactly one fictional move in a new directory."""
    if confirmed is not True:
        raise AuditError("explicit_rehearsal_confirmation_required")
    scenario = preview(workspace)
    if type(scenario_digest) is not str or scenario_digest != scenario["scenario_digest"]:
        raise AuditError("stale_rehearsal_scenario")
    workspace = workspace.absolute()
    # Existing paths, including an existing empty workspace, are rejected by
    # initialize's exclusive mkdir. No config, source path or operation input.
    initialize(workspace, synthetic=True)
    config = load_config(workspace / "docrefactor.toml")
    scan_id = scan(config)["scan_id"]
    tax = taxonomy.preview_revision(config, [".md=notes"], [])
    approved = taxonomy.approve_revision(config, [".md=notes"], [],
                                         tax["approval_digest"], confirmed=True)["revision"]
    targets = ["notes=empty"]
    proposal = plans.preview(config, targets, expected_scope=config.scope_digest,
                             scan_id=scan_id, revision_id=approved["id"])
    saved = plans.save(config, targets, proposal["revision_digest"], expected_scope=config.scope_digest,
                       scan_id=scan_id, revision_id=approved["id"], confirmed=True)
    candidates = saved["placement"]["candidates"]
    if (len(candidates) != 1 or candidates[0]["source_path"] != OLD
            or candidates[0]["target_path"] != NEW or saved["execution_authorized"] is not False
            or saved["validation"]["actionable_count"] != 0
            or plans.current(config)["revision"] != saved):
        raise AuditError("unexpected_rehearsal_plan")
    source = workspace / "copy"
    baseline_source = _tree(source)
    # Generate another independent tree. No source bytes are copied from any
    # supplied workspace; both trees consist entirely of the fixed fixture.
    sandbox = workspace / "rehearsal"
    initialize(sandbox, synthetic=True)
    replica = sandbox / "copy"
    baseline = _tree(replica)
    original, target = replica / OLD, replica / NEW
    identity = baseline[OLD]
    if _exists(target) or identity[:2] == baseline_source[OLD][:2]:
        raise AuditError("rehearsal_copy_not_independent")
    backup = workspace / "rehearsal-backup.bin"
    with backup.open("xb") as stream:
        stream.write(DATA)
        stream.flush()
        os.fsync(stream.fileno())
    backup_identity = _identity(_file(backup, DATA))
    interrupted = False
    move_verified = False
    journal_path = workspace / "rehearsal-journal.jsonl"
    with journal_path.open("x", encoding="utf-8") as journal:
        _event(journal, "intent", scenario_digest=scenario_digest,
               plan_revision_digest=saved["revision_digest"], source=OLD, target=NEW,
               sha256=EXPECTED_SHA, original_identity=list(identity),
               backup_identity=list(backup_identity))
        try:
            _checkpoint("intent")
            _file(backup, DATA, backup_identity)
            _link(original, target, identity)
            _event(journal, "destination_linked")
            _checkpoint("destination_linked")
            _remove_alias(original, target, identity)
            _event(journal, "source_removed")
            _checkpoint("source_removed")
            expected = {**baseline, NEW: baseline[OLD]}
            del expected[OLD]
            if _tree(replica, moved=True) != expected or _tree(source) != baseline_source:
                raise AuditError("rehearsal_postcondition_failed")
            move_verified = True
            _event(journal, "move_verified")
            _checkpoint("move_verified")
            _restore(original, target, identity, journal)
        except (OSError, AuditError):
            interrupted = True
            _event(journal, "recovery_started")
            try:
                _file(backup, DATA, backup_identity)
                _restore(original, target, identity, journal)
            except (OSError, AuditError) as error:
                _event(journal, "recovery_conflict")
                raise AuditError("rehearsal_recovery_conflict") from error
        if _tree(replica) != baseline or _tree(source) != baseline_source:
            _event(journal, "recovery_conflict")
            raise AuditError("rehearsal_postcondition_failed")
        _file(backup, DATA, backup_identity)
        _event(journal, "restored", interrupted=interrupted, move_verified=move_verified)
    return {
        **scenario, "status": "partial" if interrupted else "completed",
        "plan_revision_digest": saved["revision_digest"], "plan_persisted": True,
        "plan_approved": False, "move_verified": move_verified,
        "rollback_verified": True, "original_tree_unchanged": True,
        "backup_verified": True, "synthetic_copy_writes": True,
        "interrupted": interrupted, "journal": journal_path.name, "backup": backup.name,
        "restart_recovery_supported": False, "production_executor": False,
    }

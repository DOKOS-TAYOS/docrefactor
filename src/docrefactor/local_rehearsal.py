"""One reversible generated-fixture move, with explicit restart rollback.

Only the program-generated fixture and its independent replica are admitted.
Never accept a source/config path, arbitrary operation or production plan.
Trusted static local workspace; not a hostile-filesystem or power-loss guarantee.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, TextIO

from . import plans, taxonomy
from .core import AuditError, Config, is_link, load_config, plain_directory
from .demo import CONFIG, FIXTURE, initialize
from .duplicates import fingerprint
from .permissions import native_observation
from .inventory import scan
from .placement import BASE_BLOCKERS, _digest, _key, _portable

OLD = "engineering/project-a/notes.md"
NEW = "empty/notes.md"
DATA = FIXTURE[OLD].encode("utf-8")
EXPECTED_SHA = hashlib.sha256(DATA).hexdigest()
MAX_JOURNAL_BYTES = 64 * 1024
JOURNAL = "rehearsal-journal.jsonl"
BACKUP = "rehearsal-backup.bin"
PHASES = frozenset({
    "intent", "destination_linked", "source_removed", "move_verified",
    "rollback_intent", "rollback_linked", "rollback_target_removed",
    "recovery_started", "restart_recovery_started", "recovery_conflict", "restored",
})


def preview(workspace: Path) -> dict:
    """A fixed synthetic scenario; no file reads or directory creation."""
    if ".." in workspace.parts:
        raise AuditError("unsafe_rehearsal_workspace")
    value = {
        "scenario_version": 2, "workspace": str(workspace.absolute()),
        "synthetic_only": True, "source_path": OLD, "target_path": NEW,
        "file_sha256": EXPECTED_SHA,
        "fixture_digest": _digest(FIXTURE),
        "rollback_included": True, "existing_source_accepted": False,
        "native_security_observation_required": True,
        "source_writes": False, "execution_authorized": False,
        "egress_authorized": False, "model_calls": 0,
    }
    return {**value, "scenario_digest": _digest(value), "status": "preview"}


def _checkpoint(phase: str) -> None:
    """Test seam for a single injected interruption after a journal record."""


@contextmanager
def _journal(path: Path, *, create: bool = False) -> Iterator[TextIO]:
    """Lock the same journal handle in both run and restart recovery."""
    plain_directory(path.parent)
    if not create:
        before = path.lstat()
        if is_link(before) or not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise AuditError("unsafe_rehearsal_journal")
    flags = os.O_RDWR | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    if create:
        flags |= os.O_CREAT | os.O_EXCL
    fd = os.open(path, flags, 0o600)
    try:
        stream = os.fdopen(fd, "r+", encoding="utf-8", newline="\n")
    except BaseException:
        os.close(fd)
        raise
    with stream:
        opened, observed = os.fstat(stream.fileno()), path.lstat()
        if (is_link(observed) or not stat.S_ISREG(opened.st_mode)
                or opened.st_nlink != 1 or observed.st_nlink != 1
                or not opened.st_ino or _identity(opened) != _identity(observed)):
            raise AuditError("unsafe_rehearsal_journal")
        try:
            if os.name == "nt":
                import msvcrt

                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            elif os.name == "posix":
                import fcntl

                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            else:
                raise AuditError("rehearsal_lock_unsupported")
        except OSError as exc:
            raise AuditError("rehearsal_busy") from exc
        # Closing the descriptor releases the native lock, including on exit.
        yield stream


def _event(journal: TextIO, phase: str, **fields: object) -> None:
    line = json.dumps({"phase": phase, **fields}, sort_keys=True, ensure_ascii=True) + "\n"
    if phase not in PHASES or os.fstat(journal.fileno()).st_size + len(line) > MAX_JOURNAL_BYTES:
        raise AuditError("rehearsal_journal_limit")
    journal.seek(0, os.SEEK_END)
    journal.write(line)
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
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
    fd = os.open(path, flags)
    try:
        stream = os.fdopen(fd, "rb")
    except BaseException:
        os.close(fd)
        raise
    with stream:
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


def _fixture_directories() -> set[str]:
    directories = {".", "empty"}
    for path in FIXTURE:
        directories.update(parent.as_posix() for parent in Path(path).parents)
    return directories


def _directory_identity(path: Path) -> tuple:
    plain_directory(path)
    info = path.lstat()
    if not info.st_ino:
        raise AuditError("rehearsal_directory_identity_unavailable")
    return info.st_dev, info.st_ino, stat.S_IMODE(info.st_mode)


def _directory_identities(root: Path) -> dict[str, tuple]:
    return {path: _directory_identity(root / path) for path in _fixture_directories()}


def _tree(root: Path, *, moved: bool = False, both: bool = False,
          selection: tuple[str, str] = (OLD, NEW)) -> dict[str, tuple]:
    """Verify exact generated tree, including the transitional two-name state."""
    old_path, new_path = _validate_fixture_selection(selection)
    files = {path: value.encode("utf-8") for path, value in FIXTURE.items()}
    if both:
        files[new_path] = files[old_path]
    elif moved:
        files[new_path] = files.pop(old_path)
    directories = _fixture_directories()
    for directory in directories:
        parent = root / directory
        plain_directory(parent)
        children = {Path(path).name for path in {*files, *directories} - {"."}
                    if Path(path).parent.as_posix() == directory}
        if {child.name for child in parent.iterdir()} != children:
            raise AuditError("rehearsal_tree_conflict")
    return {path: _identity(_file(root / path, data, links=2 if both and path in {old_path, new_path} else 1))
            for path, data in files.items()}


def _security_digest(path: Path) -> str:
    """Compare native owner/group/ACL observations without storing descriptors."""
    plain_directory(path.parent)
    before = path.lstat()
    if is_link(before) or not before.st_ino or not (
            stat.S_ISREG(before.st_mode) or stat.S_ISDIR(before.st_mode)):
        raise AuditError("rehearsal_security_unavailable")
    first = native_observation(path, before)
    middle = path.lstat()
    if fingerprint(before) != fingerprint(middle) or is_link(middle):
        raise AuditError("rehearsal_security_conflict")
    second = native_observation(path, middle)
    after = path.lstat()
    if first != second or fingerprint(middle) != fingerprint(after) or is_link(after):
        raise AuditError("rehearsal_security_conflict")
    if first.get("status") != "observed":
        raise AuditError("rehearsal_security_unavailable")
    return _digest(first)


def _security_state(original: Path, target: Path) -> dict[str, str]:
    """Security evidence of the fixed moving file and both parent directories."""
    old, new = _exists(original), _exists(target)
    if not (old or new):
        raise AuditError("rehearsal_security_conflict")
    digest = _security_digest(original if old else target)
    if old and new and _security_digest(target) != digest:
        raise AuditError("rehearsal_security_conflict")
    return {"file": digest, "source_parent": _security_digest(original.parent),
            "target_parent": _security_digest(target.parent)}


def _require_security(original: Path, target: Path, expected: dict[str, str]) -> None:
    if _security_state(original, target) != expected:
        raise AuditError("rehearsal_security_conflict")


def _link(source: Path, destination: Path, identity: tuple, *,
          original: Path, target: Path, security: dict[str, str], data: bytes = DATA) -> None:
    _require_security(original, target, security)
    _file(source, data, identity)
    if _exists(destination):
        raise AuditError("rehearsal_target_exists")
    # Same-volume hard link creates a name without replacing an existing
    # destination. The source name is removed only after both are verified.
    os.link(source, destination, follow_symlinks=False)
    _file(source, data, identity, links=2)
    _file(destination, data, identity, links=2)
    _require_security(original, target, security)


def _remove_alias(removed: Path, retained: Path, identity: tuple, *,
                  original: Path, target: Path, security: dict[str, str], data: bytes = DATA) -> None:
    _require_security(original, target, security)
    _file(removed, data, identity, links=2)
    _file(retained, data, identity, links=2)
    removed.unlink()
    _file(retained, data, identity)
    if _exists(removed):
        raise AuditError("rehearsal_name_conflict")
    _require_security(original, target, security)


def _restore(original: Path, target: Path, identity: tuple, journal: TextIO,
             security: dict[str, str], data: bytes = DATA) -> None:
    # Reconcile the actual pair before retrying. Unknown or changed files
    # are never overwritten, deleted, or replaced from backup.
    old, new = _exists(original), _exists(target)
    count = int(old) + int(new)
    if not count:
        raise AuditError("rehearsal_recovery_conflict")
    if old:
        _file(original, data, identity, links=count)
    if new:
        _file(target, data, identity, links=count)
    _require_security(original, target, security)
    _event(journal, "rollback_intent", original_exists=old, target_exists=new)
    _checkpoint("rollback_intent")
    if not old:
        _link(target, original, identity, original=original, target=target, security=security, data=data)
        _checkpoint("rollback_linked_unrecorded")
        _event(journal, "rollback_linked")
        _checkpoint("rollback_linked")
    if new:
        _remove_alias(target, original, identity, original=original, target=target, security=security, data=data)
        _checkpoint("rollback_target_removed_unrecorded")
        _event(journal, "rollback_target_removed")
        _checkpoint("rollback_target_removed")
    _file(original, data, identity)
    if _exists(target):
        raise AuditError("rehearsal_recovery_conflict")
    _require_security(original, target, security)


def _validate_fixture_selection(selection: tuple[str, str]) -> tuple[str, str]:
    """Only exact generated files and existing, non-root fixture directories."""
    if type(selection) is not tuple or len(selection) != 2:
        raise AuditError("invalid_generated_selection")
    source, target = selection
    if (type(source) is not str or source not in FIXTURE
            or type(target) is not str or not _portable(target, 8)
            or Path(target).parent.as_posix() not in _fixture_directories() - {"."}
            or Path(source).suffix != Path(target).suffix
            or _key(target) in {_key(path) for path in (*FIXTURE, *_fixture_directories())}):
        raise AuditError("invalid_generated_selection")
    return source, target


def preview_selection(source: str, target: str) -> dict:
    """Pure preview of a generated-only choice, not a plan or execution grant."""
    source, target = _validate_fixture_selection((source, target))
    proposal = {
        "selection_version": 1, "profile": "hosted-generated-move-inverse",
        "source_path": source, "target_path": target,
        "fixture_digest": _digest(FIXTURE),
        "file_sha256": hashlib.sha256(FIXTURE[source].encode("utf-8")).hexdigest(),
        "synthetic_only": True, "rollback_included": True,
        "execution_authorized": False, "source_writes": False,
        "existing_source_accepted": False,
    }
    return {**proposal, "selection_digest": _digest(proposal), "status": "preview"}


def _hosted_selection() -> tuple[str, str]:
    """Controller-only test choice; workers additionally bind the saved plan."""
    profile = os.environ.get("DOCREFACTOR_L3_SELECTION", "fixed")
    if profile == "fixed":
        return OLD, NEW
    if profile == "alternate":
        return "engineering/project-a/report-copy.txt", "administration/reviewed-copy.txt"
    if profile == "operator":
        if (os.environ.get("GITHUB_ACTIONS") != "true"
                or os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted"
                or os.environ.get("DOCREFACTOR_L3_REPLICA") != "1"):
            raise AuditError("generated_selection_hosted_only")
        source = os.environ.get("DOCREFACTOR_L3_OPERATOR_SOURCE", "")
        target = os.environ.get("DOCREFACTOR_L3_OPERATOR_TARGET", "")
        proposal = preview_selection(source, target)
        if os.environ.get("DOCREFACTOR_L3_OPERATOR_DIGEST") != proposal["selection_digest"]:
            raise AuditError("stale_generated_selection")
        return source, target
    raise AuditError("invalid_generated_selection_profile")


def _selected_fixture_plan(config: Config, expected: tuple[str, str]) -> dict:
    """Reconstruct the current immutable draft; never trust caller/journal paths."""
    source, target = _validate_fixture_selection(expected)
    current = plans.current(config)
    saved = current.get("revision")
    if (current.get("status") != "current_blocked" or type(saved) is not dict
            or saved.get("execution_authorized") is not False
            or saved.get("plan_approved") is not False
            or saved.get("source_writes") is not False
            or saved["validation"]["actionable_count"] != 0
            or saved["validation"]["selected_count"] != 1):
        raise AuditError("replica_plan_changed")
    selected = plans._selected(saved)
    if (len(selected) != 1
            or (selected[0]["source_path"], selected[0]["target_path"]) != (source, target)
            or selected[0]["status"] != "blocked"
            or set(selected[0]["blockers"]) != set(BASE_BLOCKERS)):
        raise AuditError("replica_plan_changed")
    return saved


def _save_selected_fixture_plan(config: Config, selection: tuple[str, str]) -> dict:
    """Build and save the exact one-file draft on a freshly generated replica."""
    source, target = _validate_fixture_selection(selection)
    if selection == (OLD, NEW):
        return _save_fixed_plan(config)
    scan_id = scan(config)["scan_id"]
    rules = [Path(source).suffix.casefold() + "=notes"]
    tax = taxonomy.preview_revision(config, rules, [])
    approved = taxonomy.approve_revision(config, rules, [], tax["approval_digest"],
                                         confirmed=True)["revision"]
    # Use a category staging directory distinct from both selected parents.
    # This avoids artificial candidate collisions with excluded same-name
    # files at the operator's destination; no collision blocker is waived.
    folder, name = Path(target).parent.as_posix(), Path(target).name
    staging = next(path for path in ("empty", "engineering", "administration")
                   if path not in {Path(source).parent.as_posix(), folder})
    targets = ["notes=" + staging]
    binding = {"expected_scope": config.scope_digest, "scan_id": scan_id,
               "revision_id": approved["id"]}
    initial = plans.preview(config, targets, **binding)
    candidates = initial["placement"]["candidates"]
    selected = [item for item in candidates if item["source_path"] == source]
    if len(selected) != 1:
        raise AuditError("replica_plan_changed")
    item = selected[0]["item_id"]
    excluded = [candidate["item_id"] for candidate in candidates if candidate["item_id"] != item]
    edits = {"excluded_item_ids": excluded,
             "destinations": [item + "=" + folder],
             "renames": [item + "=" + name] if name != Path(source).name else []}
    proposal = plans.preview(config, targets, **binding, **edits)
    saved = plans.save(config, targets, proposal["revision_digest"], confirmed=True,
                       **binding, **edits)
    if _selected_fixture_plan(config, selection) != saved:
        raise AuditError("replica_plan_changed")
    return saved


def _save_fixed_plan(config: Config) -> dict:
    """Reuse the fixed fictional plan; saving it never grants execution."""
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
    return saved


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
    saved = _save_fixed_plan(config)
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
    source_security = _security_state(source / OLD, source / NEW)
    replica_security = _security_state(original, target)
    backup = workspace / BACKUP
    with backup.open("xb") as stream:
        stream.write(DATA)
        stream.flush()
        os.fsync(stream.fileno())
    backup_identity = _identity(_file(backup, DATA))
    interrupted = False
    move_verified = False
    journal_path = workspace / JOURNAL
    intent = {
        "intent_version": 3, "scenario_digest": scenario_digest,
        "plan_revision_digest": saved["revision_digest"], "scope_digest": config.scope_digest,
        "source": OLD, "target": NEW, "sha256": EXPECTED_SHA,
        "original_identity": list(identity), "backup_identity": list(backup_identity),
        "workspace_identity": _directory_identity(workspace),
        "sandbox_identity": _directory_identity(sandbox),
        "source_baseline": baseline_source, "replica_baseline": baseline,
        "source_directories": _directory_identities(source),
        "replica_directories": _directory_identities(replica),
        "source_security": source_security, "replica_security": replica_security,
    }
    with _journal(journal_path, create=True) as journal:
        _event(journal, "intent", **intent, intent_digest=_digest(intent))
        try:
            _checkpoint("intent")
            _file(backup, DATA, backup_identity)
            _require_security(source / OLD, source / NEW, source_security)
            _link(original, target, identity, original=original, target=target, security=replica_security)
            _checkpoint("destination_linked_unrecorded")
            _event(journal, "destination_linked")
            _checkpoint("destination_linked")
            _remove_alias(original, target, identity, original=original, target=target, security=replica_security)
            _checkpoint("source_removed_unrecorded")
            _event(journal, "source_removed")
            _checkpoint("source_removed")
            expected = {**baseline, NEW: baseline[OLD]}
            del expected[OLD]
            if _tree(replica, moved=True) != expected or _tree(source) != baseline_source:
                raise AuditError("rehearsal_postcondition_failed")
            _require_security(source / OLD, source / NEW, source_security)
            _require_security(original, target, replica_security)
            move_verified = True
            _event(journal, "move_verified")
            _checkpoint("move_verified")
            _restore(original, target, identity, journal, replica_security)
        except (OSError, AuditError):
            interrupted = True
            _event(journal, "recovery_started")
            try:
                _file(backup, DATA, backup_identity)
                _require_security(source / OLD, source / NEW, source_security)
                _restore(original, target, identity, journal, replica_security)
            except (OSError, AuditError) as error:
                _event(journal, "recovery_conflict")
                raise AuditError("rehearsal_recovery_conflict") from error
        if _tree(replica) != baseline or _tree(source) != baseline_source:
            _event(journal, "recovery_conflict")
            raise AuditError("rehearsal_postcondition_failed")
        _file(backup, DATA, backup_identity)
        _require_security(source / OLD, source / NEW, source_security)
        _require_security(original, target, replica_security)
        _event(journal, "restored", interrupted=interrupted, move_verified=move_verified)
    return {
        **scenario, "status": "partial" if interrupted else "completed",
        "plan_revision_digest": saved["revision_digest"], "plan_persisted": True,
        "plan_approved": False, "move_verified": move_verified,
        "rollback_verified": True, "original_tree_unchanged": True,
        "backup_verified": True, "native_security_observations_preserved": True,
        "native_security_restoration_verified": False, "synthetic_copy_writes": True,
        "interrupted": interrupted, "journal": journal_path.name, "backup": backup.name,
        "restart_recovery_supported": True, "production_executor": False,
    }


def _read_events(journal: TextIO) -> tuple[list[dict], list[str]]:
    size = os.fstat(journal.fileno()).st_size
    if not 0 < size <= MAX_JOURNAL_BYTES:
        raise AuditError("invalid_rehearsal_journal")
    journal.seek(0)
    try:
        raw = journal.read(MAX_JOURNAL_BYTES + 1)
        if not raw.endswith("\n") or len(raw) > MAX_JOURNAL_BYTES:
            raise ValueError
        events = [json.loads(line) for line in raw.splitlines()]
        phases = [event["phase"] for event in events]
        if (not events or phases[0] != "intent" or phases.count("intent") != 1
                or any(phase not in PHASES for phase in phases)
                or "restored" in phases[:-1]):
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise AuditError("invalid_rehearsal_journal") from exc
    return events, phases


def _read_intent(journal: TextIO, scenario_digest: str) -> tuple[dict, list[str]]:
    events, phases = _read_events(journal)
    try:
        fields = dict(events[0])
        fields.pop("phase")
        intent_digest = fields.pop("intent_digest")
        if (fields["intent_version"] != 3 or fields["scenario_digest"] != scenario_digest
                or fields["source"] != OLD or fields["target"] != NEW
                or fields["sha256"] != EXPECTED_SHA or _digest(fields) != intent_digest):
            raise ValueError
        expected_fields = {
            "intent_version", "scenario_digest", "plan_revision_digest", "scope_digest",
            "source", "target", "sha256", "original_identity", "backup_identity",
            "workspace_identity", "sandbox_identity", "source_baseline", "replica_baseline",
            "source_directories", "replica_directories", "source_security", "replica_security",
        }
        if set(fields) != expected_fields:
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeError) as exc:
        raise AuditError("invalid_rehearsal_journal") from exc
    return fields, phases


def _recorded_map(value: object, paths: set[str], length: int) -> dict[str, tuple]:
    if (type(value) is not dict or set(value) != paths
            or any(type(identity) is not list or len(identity) != length
                   or any(type(part) is not int for part in identity) or identity[1] == 0
                   for identity in value.values())):
        raise AuditError("invalid_rehearsal_journal")
    return {path: tuple(identity) for path, identity in value.items()}


def _recorded_security(value: object) -> dict[str, str]:
    if (type(value) is not dict or set(value) != {"file", "source_parent", "target_parent"}
            or any(type(digest) is not str or len(digest) != 64
                   or any(ch not in "0123456789abcdef" for ch in digest)
                   for digest in value.values())):
        raise AuditError("invalid_rehearsal_journal")
    return value


def recover(workspace: Path, scenario_digest: str, *, confirmed: bool = False) -> dict:
    """Roll back an interrupted generated scenario using actual observed state.

    The journal never supplies filesystem paths. All names are fixed in code.
    No forward replay, overwrite, reconstruction from ambiguous state, or
    mutation of the audited source; the backup is retained for manual recovery.
    """
    if confirmed is not True:
        raise AuditError("explicit_rehearsal_confirmation_required")
    scenario = preview(workspace)
    if type(scenario_digest) is not str or scenario_digest != scenario["scenario_digest"]:
        raise AuditError("stale_rehearsal_scenario")
    workspace = workspace.absolute()
    source, sandbox = workspace / "copy", workspace / "rehearsal"
    replica = sandbox / "copy"
    original, target = replica / OLD, replica / NEW
    backup = workspace / BACKUP
    plain_directory(workspace)
    with _journal(workspace / JOURNAL) as journal:
        intent, phases = _read_intent(journal, scenario_digest)
        baseline_source = _recorded_map(intent["source_baseline"], set(FIXTURE), 5)
        baseline = _recorded_map(intent["replica_baseline"], set(FIXTURE), 5)
        source_dirs = _recorded_map(intent["source_directories"], _fixture_directories(), 3)
        replica_dirs = _recorded_map(intent["replica_directories"], _fixture_directories(), 3)
        source_security = _recorded_security(intent["source_security"])
        replica_security = _recorded_security(intent["replica_security"])
        identity = baseline[OLD]
        if (list(identity) != intent["original_identity"]
                or not isinstance(intent["backup_identity"], list)
                or len(intent["backup_identity"]) != 5
                or any(type(part) is not int for part in intent["backup_identity"])
                or list(_directory_identity(workspace)) != intent["workspace_identity"]
                or list(_directory_identity(sandbox)) != intent["sandbox_identity"]
                or _directory_identities(source) != source_dirs
                or _directory_identities(replica) != replica_dirs
                or _tree(source) != baseline_source
                or {value[:2] for value in baseline_source.values()} & {value[:2] for value in baseline.values()}):
            raise AuditError("rehearsal_recovery_conflict")
        backup_identity = tuple(intent["backup_identity"])
        if backup_identity[:2] in {value[:2] for value in (*baseline_source.values(), *baseline.values())}:
            raise AuditError("rehearsal_recovery_conflict")
        _file(backup, DATA, backup_identity)
        # Verify the generated configuration before loading it. Never follow
        # a journal-supplied path or altered configuration to another root.
        _file(workspace / "docrefactor.toml", CONFIG.replace("\n", os.linesep).encode("utf-8"))
        config = load_config(workspace / "docrefactor.toml")
        if config.scope_digest != intent["scope_digest"]:
            raise AuditError("stale_rehearsal_plan")
        saved = plans.current(config)["revision"]
        if (saved is None or saved["revision_digest"] != intent["plan_revision_digest"]
                or saved["execution_authorized"] is not False
                or saved["validation"]["actionable_count"] != 0
                or saved["excluded_item_ids"] or len(saved["placement"]["candidates"]) != 1
                or saved["placement"]["candidates"][0]["source_path"] != OLD
                or saved["placement"]["candidates"][0]["target_path"] != NEW):
            raise AuditError("stale_rehearsal_plan")
        old, new = _exists(original), _exists(target)
        if not (old or new):
            raise AuditError("rehearsal_recovery_conflict")
        expected = dict(baseline)
        if new:
            expected[NEW] = identity
        if not old:
            del expected[OLD]
        # Verify every fictional file, directory and recorded identity before
        # touching the pair. Any extra or changed file stops recovery.
        if _tree(replica, moved=not old, both=old and new) != expected:
            raise AuditError("rehearsal_recovery_conflict")
        _require_security(source / OLD, source / NEW, source_security)
        _require_security(original, target, replica_security)
        already_restored = phases[-1] == "restored"
        if already_restored and (not old or new):
            raise AuditError("rehearsal_recovery_conflict")
        if not already_restored:
            if os.fstat(journal.fileno()).st_size > MAX_JOURNAL_BYTES - 4096:
                raise AuditError("rehearsal_journal_limit")
            _event(journal, "restart_recovery_started")
            try:
                _restore(original, target, identity, journal, replica_security)
                if (_tree(replica) != baseline or _tree(source) != baseline_source
                        or _directory_identities(replica) != replica_dirs
                        or _directory_identities(source) != source_dirs):
                    raise AuditError("rehearsal_postcondition_failed")
                _file(backup, DATA, backup_identity)
                _require_security(source / OLD, source / NEW, source_security)
                _require_security(original, target, replica_security)
                _event(journal, "restored", interrupted=True, move_verified="move_verified" in phases)
            except (OSError, AuditError) as exc:
                _event(journal, "recovery_conflict")
                raise AuditError("rehearsal_recovery_conflict") from exc
    return {
        **scenario, "status": "completed", "plan_revision_digest": saved["revision_digest"],
        "plan_persisted": True, "plan_approved": False, "move_verified": "move_verified" in phases,
        "rollback_verified": True, "original_tree_unchanged": True, "backup_verified": True,
        "native_security_observations_preserved": True, "native_security_restoration_verified": False,
        "synthetic_copy_writes": not already_restored and new, "restart_recovered": not already_restored,
        "already_restored": already_restored, "restart_recovery_supported": True,
        "production_executor": False, "journal": JOURNAL, "backup": BACKUP,
    }

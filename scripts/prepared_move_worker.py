"""Bounded reversible operation on an already verified standalone restored copy.

The existing recovery format and exact recovery-code closure are unchanged.
Only independently selected regular-file renames, on the restored tree, are
supported. No general executor or original-source mutation.
"""
from __future__ import annotations

import ctypes
import os
from contextlib import ExitStack
from pathlib import PurePosixPath

import generated_recovery_roundtrip as native
import local_generated_move as moves_native
import prepared_copy_worker as recovery
import prepared_dependencies as dependencies
from docrefactor.generated_recovery import GeneratedEntry, _validate_entry, source_revision_digest
from docrefactor.generated_recovery_record import decode_verified_record, digest, sha
from docrefactor.linux_text_isolation import platform_supported
from docrefactor.inventory import item_id
from docrefactor import versions

PROFILE = "prepared-standalone-text-move-v4"
JOURNAL = "move-journal"
INTENT = "intent.json"
FORWARD_DONE = "forward-verified.json"
ROLLBACK_DONE = "rollback-verified.json"
BASE_NAMES = {"backup", recovery.RECORD, recovery.RECEIPT, "restore", "restored.json"}
TEXT_LIMIT = dependencies.TEXT_LIMIT


def require(ok: bool, code: str) -> None:
    native.require(ok, "prepared_move_" + code)


def selection(rows: list[dict], pairs: list[list[str]]) -> list[list[str]]:
    files, dirs, _ = recovery.inventory(rows)
    require(type(pairs) is list and 1 <= len(pairs) <= 2, "selection_invalid")
    sources, targets = set(), set()
    occupied = {name.casefold() for name in files + dirs}
    for pair in pairs:
        require(type(pair) is list and len(pair) == 2 and all(type(p) is str for p in pair),
                "selection_invalid")
        old, new = pair
        _validate_entry(GeneratedEntry(new, 0, "0" * 64, "0" * 64))
        require(old in files and old not in sources and new.casefold() not in occupied
                and new.casefold() not in targets and str(PurePosixPath(new).parent) in dirs
                and PurePosixPath(old).suffix == PurePosixPath(new).suffix
                and PurePosixPath(old).suffix in dependencies.EXTENSIONS,
                "selection_invalid")
        sources.add(old)
        targets.add(new.casefold())
    require(all(PurePosixPath(path).suffix in dependencies.EXTENSIONS for path in files),
            "unsupported_dependency_format")
    return pairs


def check_text(raw: bytes) -> None:
    dependencies.references("document.txt", raw)


class Ruleset(ctypes.Structure):
    _fields_ = [("handled_access_fs", ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed_access", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


def restrict_writes(restore: int | None, journal: int | None) -> None:
    """Landlock ABI >= 3, x86-64 only; no fallback to ordinary permissions.

    Only exclusive rename's remove/make/refer rights in the restored tree,
    plus regular-file creation/write in the private journal for forward intent.
    Other filesystem write/create/remove/truncate rights are denied globally.
    Trusted worker code never changes metadata or opens existing files writable.
    """
    require(platform_supported(), "landlock_platform_unsupported")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.syscall.restype = ctypes.c_long
    abi = libc.syscall(ctypes.c_long(444), ctypes.c_void_p(), ctypes.c_size_t(0), ctypes.c_uint(1))
    require(abi >= 3, "landlock_unavailable")
    # WRITE_FILE, REMOVE_DIR/FILE, MAKE_* (bits 6..12), REFER, TRUNCATE.
    handled = (1 << 1) | sum(1 << bit for bit in range(4, 15))
    ruleset = Ruleset(handled)
    fd = libc.syscall(ctypes.c_long(444), ctypes.byref(ruleset),
                      ctypes.c_size_t(ctypes.sizeof(ruleset)), ctypes.c_uint(0))
    require(fd >= 0, "landlock_setup_failed")
    try:
        for directory, rights in ((restore, (1 << 5) | (1 << 8) | (1 << 13)),
                                  (journal, (1 << 1) | (1 << 8))):
            if directory is not None:
                rule = PathRule(rights, directory)
                require(libc.syscall(ctypes.c_long(445), ctypes.c_int(fd), ctypes.c_int(1),
                                     ctypes.byref(rule), ctypes.c_uint(0)) == 0,
                        "landlock_rule_failed")
        require(libc.syscall(ctypes.c_long(446), ctypes.c_int(fd), ctypes.c_uint(0)) == 0,
                "landlock_restrict_failed")
    finally:
        os.close(fd)


def _stable(fd: int) -> list[int]:
    info = os.fstat(fd)
    return [info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_uid,
            info.st_gid, info.st_size, info.st_mtime_ns]


def duplicate_paths(review: dict, pairs: list[list[str]], files: list[str]) -> set[str]:
    """Bind the kept identity and exact selected sibling archival paths."""
    retirement = review.get("duplicate_retirement")
    if retirement is None:
        return set()
    require(type(retirement) is dict and set(retirement) == {
        "keep_item_id", "keep_path", "comparison_digest", "compared_item_ids",
        "comparison_bytes", "evidence", "live_equality_verified",
        "archive_authorized", "eligible_for_removal", "source_id",
    }, "duplicate_binding_invalid")
    keep = retirement["keep_path"]
    sources = [old for old, _ in pairs]
    require(type(keep) is str and keep in files and keep not in sources
            and all(PurePosixPath(old).parent == PurePosixPath(keep).parent
                    and PurePosixPath(new).parent != PurePosixPath(keep).parent
                    for old, new in pairs)
            and retirement["evidence"] == "historical_selected_byte_equality"
            and all(retirement[key] is False for key in
                    ("live_equality_verified", "archive_authorized", "eligible_for_removal")),
            "duplicate_binding_invalid")
    key = retirement["source_id"]
    keep_id = item_id(key, keep)
    ids = [keep_id, *sorted(item_id(key, path) for path in sources)]
    require(retirement["keep_item_id"] == keep_id
            and retirement["compared_item_ids"] == ids,
            "duplicate_binding_invalid")
    return {keep, *sources}


def verify_duplicate(review: dict, raw_by_path: dict[str, bytes]) -> None:
    """Compare actual bytes, then reconstruct the original scoped comparison."""
    retirement = review["duplicate_retirement"]
    retained = raw_by_path[retirement["keep_path"]]
    require(all(raw == retained for raw in raw_by_path.values())
            and retirement["comparison_bytes"] == sum(map(len, raw_by_path.values())),
            "duplicate_equality_changed")
    expected = digest(["duplicate-retirement-v1", review["scope"], review["scan"],
                       retirement["source_id"], retirement["compared_item_ids"], sha(retained)])
    require(expected == retirement["comparison_digest"], "duplicate_comparison_changed")


def verify_version(review: dict, pairs: list[list[str]], rows: list[dict]) -> None:
    """Rebuild the historical family from the anchored complete inventory.

    The current designation was checked by the parent when reconstructing
    the saved plan. This offline check binds its exact family and selected
    paths; it neither infers lineage nor consults mutable planning state.
    """
    binding = review.get("version_retirement")
    if binding is None:
        return
    require(review.get("duplicate_retirement") is None
            and type(binding) is dict and set(binding) == {
                "keep_item_id", "designation_id", "family_digest", "keep_path",
                "lineage_verified", "content_verified", "archive_authorized", "source_id",
            } and type(binding["designation_id"]) is int
            and 1 <= binding["designation_id"] <= 2**53 - 1
            and all(binding[key] is False for key in
                    ("lineage_verified", "content_verified", "archive_authorized")),
            "version_binding_invalid")
    keep = binding["keep_path"]
    require(type(keep) is str, "version_binding_invalid")
    key = binding["source_id"]
    parent = PurePosixPath(keep).parent
    stem, suffix, _ = versions.name_key(keep)
    members = []
    for row in sorted(rows, key=lambda row: row["relative_path"]):
        path = row["relative_path"]
        if row["kind"] != "file" or PurePosixPath(path).parent != parent:
            continue
        name, ext, marked = versions.name_key(path)
        if suffix and name == stem and ext == suffix:
            members.append(versions._member({**row, "item_id": item_id(key, path)}, marked))
    paths = {member["path"] for member in members}
    require(2 <= len(members) <= versions.MAX_MEMBERS
            and any(member["version_marker"] for member in members)
            and keep in paths and binding["keep_item_id"] == item_id(key, keep)
            and all(old in paths and old != keep and PurePosixPath(new).parent != parent
                    for old, new in pairs),
            "version_binding_invalid")
    family = {
        "scan_id": review["scan"], "scope_digest": review["scope"], "root_index": 0,
        "family_key": versions._hash([key, str(parent), stem, suffix]),
        "members": members, "status": "completed", "candidate_found": True,
        "method": "explicit_filename_suffix_v1",
        "lineage_verified": False, "content_verified": False, "automatic_current": False,
        "eligible_for_removal": False, "archive_authorized": False,
    }
    require(versions._hash(family) == binding["family_digest"], "version_family_changed")


def observe(stack: ExitStack, workspace: int, request: dict, *, initial: bool,
            journal: bool) -> tuple[dict, int, list[tuple[int, int]], int]:
    record, backups, parent = recovery._verified(
        stack, workspace, request["backup_anchor"], request["recovery_code_digest"], receipt=True)
    require(record["review_digest"] == request["backup_review_digest"]
            and record["review"]["revision"] == request["revision"]
            and record["review"].get("duplicate_retirement") == request.get("duplicate_retirement")
            and record["review"].get("version_retirement") == request.get("version_retirement"),
            "plan_binding_changed")
    recovery._names(parent, BASE_NAMES | ({JOURNAL} if journal else set()))
    restored_record = recovery._read_record(stack, parent, "restored.json", request["restore_anchor"])
    require(set(restored_record) == {"profile", "anchor", "restore", "entries"}
            and restored_record["profile"] == recovery.PROFILE
            and restored_record["anchor"] == request["backup_anchor"]
            and set(restored_record["entries"]) == set(record["entries"]),
            "restore_binding_changed")
    root = native.private_dir(stack, parent, "restore")
    require(native.identity(root) == restored_record["restore"] != record["backup"],
            "restore_identity_changed")
    rows = record["review"]["rows"]
    files, dirs, _ = recovery.inventory(rows)
    pairs = selection(rows, request["moves"])
    verify_version(record["review"], pairs, rows)
    duplicate_members = duplicate_paths(record["review"], pairs, files)
    duplicate_bytes: dict[str, bytes] = {}
    handles = {".": root}
    for path in sorted(dirs, key=lambda p: (len(PurePosixPath(p).parts), p)):
        if path != ".":
            item = PurePosixPath(path)
            handles[path] = recovery._directory(stack, handles[str(item.parent)], item.name,
                                                source=False)
        fd = handles[path]
        require(native.owned_private_directory(fd)
                and not (recovery._file_flags(fd) & ~recovery._EXTENTS)
                and not (os.fstatvfs(fd).f_flag & os.ST_RDONLY)
                and os.access(".", os.W_OK | os.X_OK, dir_fd=fd, effective_ids=True),
                "directory_rights_unconfirmed")
    parents = [(handles[str(PurePosixPath(old).parent)], handles[str(PurePosixPath(new).parent)])
               for old, new in pairs]
    prefix = moves_native._observed_prefix(pairs, parents)
    require(not initial or prefix == 0, "initial_state_changed")
    projected = dict(pairs[:prefix])
    moving = dict(pairs)
    live_rows = [{**row, "relative_path": projected.get(row["relative_path"], row["relative_path"])}
                 for row in rows]
    current = recovery._tree(stack, root, live_rows, source=False)
    sizes = {row["relative_path"]: row["size"] for row in rows}
    identities = {}
    references = {}
    for path in files:
        fd = current[projected.get(path, path)]
        entry = record["entries"][path]
        restored = restored_record["entries"][path]
        raw, meta, revision = recovery._observe(fd, sizes[path])
        require(sha(raw) == entry["sha256"] == restored["sha256"]
                and native.metadata_record(meta) == entry["metadata"] == restored["metadata"]
                and restored["source_revision"] == entry["output_revision"]
                and not os.path.samestat(os.fstat(fd), os.fstat(backups[path])),
                "restored_file_changed")
        require(not (initial or path not in moving) or revision == restored["output_revision"],
                "restored_revision_changed")
        references[path] = dependencies.references(path, raw)
        if path in duplicate_members:
            duplicate_bytes[path] = raw
        identities[path] = _stable(fd) if path in moving else revision
    if duplicate_members:
        require(set(duplicate_bytes) == duplicate_members, "duplicate_binding_invalid")
        verify_duplicate(record["review"], duplicate_bytes)
    binding = {"profile": PROFILE, "request": request, "principal": native.principal(),
               "directories": {name: native.identity(fd) for name, fd in handles.items()},
               "files": identities,
               "dependency_digest": dependencies.preservation(references, pairs, set(dirs))}
    return binding, prefix, parents, parent


def _intent(stack: ExitStack, parent: int, approval: str) -> dict:
    journal = native.private_dir(stack, parent, JOURNAL)
    names = set(os.listdir(journal))
    require(INTENT in names and names <= {INTENT, FORWARD_DONE, ROLLBACK_DONE},
            "journal_changed")
    for marker in names - {INTENT}:
        value = {"profile": PROFILE, "approval": approval, "outcome": marker}
        require(recovery._read_record(stack, journal, marker, digest(value)) == value,
                "outcome_changed")
    fd = native.pinned_file(stack, journal, INTENT)
    native.private_file(fd)
    revision = source_revision_digest(os.fstat(fd))
    raw = native.exact_read(fd, os.fstat(fd).st_size)
    require(source_revision_digest(os.fstat(fd)) == revision, "intent_changed")
    value = decode_verified_record(raw, sha(raw))
    require(set(value) == {"binding", "approval"} and value["approval"] == approval
            and digest(value["binding"]) == approval, "intent_changed")
    return value["binding"]


def preview(workspace: int, request: dict) -> str:
    restrict_writes(None, None)
    with ExitStack() as stack:
        binding, _, _, _ = observe(stack, workspace, request, initial=True, journal=False)
        return digest(binding)


def forward(workspace: int, request: dict, approval: str) -> str:
    with ExitStack() as stack:
        parent = native.private_dir(stack, workspace, recovery.RECOVERY)
        root = native.private_dir(stack, parent, "restore")
        journal = native.private_dir(stack, parent, JOURNAL)
        recovery._names(journal, set())
        restrict_writes(root, journal)
        binding, prefix, _, _ = observe(stack, workspace, request, initial=True, journal=True)
        require(prefix == 0 and digest(binding) == approval, "approval_changed")
        recovery._write_record(stack, journal, INTENT, {"binding": binding, "approval": approval})
        return _operate(workspace, request, approval, inverse=False)


def _operate(workspace: int, request: dict, approval: str, *, inverse: bool) -> str:
    with ExitStack() as stack:
        binding, prefix, _, parent = observe(stack, workspace, request, initial=False, journal=True)
        require(_intent(stack, parent, approval) == binding, "intent_binding_changed")
        pairs = request["moves"]
        require(inverse or prefix == 0, "forward_replay_refused")
        indices = range(prefix - 1, -1, -1) if inverse else range(len(pairs))
        for index in indices:
            with ExitStack() as step:
                current, state, parents, parent = observe(step, workspace, request,
                                                           initial=False, journal=True)
                require(current == binding and _intent(step, parent, approval) == binding
                        and state == (index + 1 if inverse else index), "precondition_changed")
                left, right = parents[index]
                old, new = (PurePosixPath(path).name for path in pairs[index])
                if inverse:
                    moves_native._rename(right, new, left, old)
                else:
                    moves_native._rename(left, old, right, new)
        current, state, parents, parent = observe(stack, workspace, request, initial=False, journal=True)
        require(current == binding and _intent(stack, parent, approval) == binding
                and state == (0 if inverse else len(pairs)), "postcondition_changed")
        for left, right in parents:
            os.fsync(left)
            os.fsync(right)
    return approval


def rollback_preview(workspace: int, approval: str, code_digest: str, *, execute: bool = False,
                     expected: str | None = None) -> str:
    with ExitStack() as stack:
        parent = native.private_dir(stack, workspace, recovery.RECOVERY)
        root = native.private_dir(stack, parent, "restore")
        restrict_writes(root if execute else None, None)
        binding = _intent(stack, parent, approval)
        request = binding["request"]
        require(request["code_digest"] == code_digest, "code_changed")
        current, prefix, _, _ = observe(stack, workspace, request, initial=False, journal=True)
        require(current == binding, "intent_binding_changed")
        journal = native.private_dir(stack, parent, JOURNAL)
        require(ROLLBACK_DONE not in os.listdir(journal) or prefix == 0,
                "rolled_back_state_changed")
        confirmation = digest([PROFILE, "rollback", approval, prefix, code_digest])
        if execute:
            require(confirmation == expected, "rollback_confirmation_changed")
            return _operate(workspace, request, approval, inverse=True)
        return confirmation


def verify(workspace: int, approval: str, code_digest: str, *, inverse: bool) -> str:
    restrict_writes(None, None)
    with ExitStack() as stack:
        parent = native.private_dir(stack, workspace, recovery.RECOVERY)
        binding = _intent(stack, parent, approval)
        request = binding["request"]
        require(request["code_digest"] == code_digest, "code_changed")
        current, prefix, _, _ = observe(stack, workspace, request, initial=False, journal=True)
        require(current == binding and prefix == (0 if inverse else len(request["moves"])),
                "postcondition_changed")
    return approval


def record_outcome(parent: int, approval: str, *, inverse: bool) -> None:
    """Controller-only receipt, after separately traced postcondition checks."""
    with ExitStack() as stack:
        _intent(stack, parent, approval)
        journal = native.private_dir(stack, parent, JOURNAL)
        name = ROLLBACK_DONE if inverse else FORWARD_DONE
        value = {"profile": PROFILE, "approval": approval, "outcome": name}
        if name in os.listdir(journal):
            require(recovery._read_record(stack, journal, name, digest(value)) == value,
                    "outcome_changed")
        else:
            recovery._write_record(stack, journal, name, value)

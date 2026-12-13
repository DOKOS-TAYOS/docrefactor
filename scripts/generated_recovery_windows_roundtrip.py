"""Multi-file Windows generated-only recovery, never a product writer.

External controller creates known fictional data and holds source locks.
The non-elevated worker writes only new private destinations in L2. L3 adds
one separately approved generated-only move and inverse. The independent
completion anchor and persisted manifest suffice after the source disappears.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import hashlib
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from collections.abc import Callable, Iterator, Mapping
from unittest.mock import patch

from docrefactor import local_rehearsal as rehearsal, placement, plans
from docrefactor.core import AuditError, Config
from docrefactor.demo import FIXTURE
from docrefactor.local_rehearsal import _hosted_selection, _save_selected_fixture_plan
from docrefactor.generated_recovery import (
    BINDINGS, PHASE_SECONDS, GeneratedEntry, GeneratedManifest, build_manifest,
    check_manifest_binding,
)
from docrefactor.generated_recovery_record import (
    MAX_RECORD_BYTES, decode_verified_record, digest, encode, generated_fixture_files,
    manifest_from_payload, manifest_payload, restore_confirmation, sha,
)
from docrefactor.generated_recovery_scope import minimum_copy_space
from docrefactor.inventory import item_id, scan, source_id
from docrefactor.permissions import matches_entry
from docrefactor.storage import database
from generated_recovery_windows_probe import (
    DATA, CREATED, MODIFIED, READ, WRITE, WRITE_DAC, READ_CONTROL,
    SHARE_READ, SHARE_ALL, OPEN_EXISTING, OPEN_REPARSE, BACKUP_SEMANTICS,
    CREATE_NEW, INVALID, Native, bind, fixed_workspace, ft, require, ticks,
)

SCRIPT = Path(__file__).resolve()
CHUNK = 64 * 1024
PREPARED_SEED = "DOCREFACTOR_L2_PREPARED_SEED"
_PREPARED_CONTROLLER: tuple[Path, tuple[int, ...]] | None = None


class StandardInfo(c.Structure):
    _fields_ = [("allocation", c.c_longlong), ("length", c.c_longlong),
                ("links", w.DWORD), ("delete_pending", c.c_ubyte),
                ("directory", c.c_ubyte)]


def l3_profile() -> bool:
    selected = os.environ.get("DOCREFACTOR_L3_REPLICA", "0")
    require(selected in {"0", "1"}, "invalid_replica_profile")
    if selected == "1":
        require(os.environ.get("GITHUB_ACTIONS") == "true"
                and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1"
                and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1",
                "replica_profile_hosted_ci_only")
    return selected == "1"


def prepared_seed() -> str | None:
    """Only the disposable hosted controller selects this generated profile."""
    seed = os.environ.get(PREPARED_SEED)
    if seed is not None:
        require(re.fullmatch(r"[0-9a-f]{12}", seed) is not None
                and os.environ.get("GITHUB_ACTIONS") == "true"
                and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1"
                and os.environ.get("DOCREFACTOR_L2_BOUNDARY") == "0"
                and os.environ.get("DOCREFACTOR_L3_REPLICA") == "0",
                "prepared_fixture_profile_invalid")
    return seed


def prepared_selection(seed: str) -> list[tuple[str, str]]:
    require(re.fullmatch(r"[0-9a-f]{12}", seed) is not None, "prepared_fixture_seed_invalid")
    return [(f"notes-{seed}.txt", f"nested/notes-{seed}.txt"),
            (f"nested/context-{seed}.txt", f"nested/section/context-{seed}.txt")]


def fixture() -> dict[str, tuple[bytes, int, int]]:
    seed = prepared_seed()
    if seed is not None:
        selection = prepared_selection(seed)
        files = {selection[0][0]: ("Fictional prepared notes " + seed + "\n").encode("ascii"),
                 selection[1][0]: ("Fictional context " + seed + "\n").encode("ascii"),
                 f"nested/section/other-{seed}.md": b"# Fictional document\n"}
    else:
        files = ({path: value.encode("utf-8") for path, value in FIXTURE.items()}
                 if l3_profile() else generated_fixture_files(
                     DATA, boundary=os.environ.get("DOCREFACTOR_L2_BOUNDARY") == "1"))
    return {path: (data, CREATED, MODIFIED + i)
            for i, (path, data) in enumerate(sorted(files.items()))}


def identity(native: Native, handle: int) -> list[int]:
    value = native.stat(handle)
    result = [value.volume, value.id_high, value.id_low]
    require(bool(value.id_high or value.id_low), "file_identity_unavailable")
    return result


class Luid(c.Structure):
    _fields_ = [("low", w.DWORD), ("high", w.LONG)]


class SinglePrivilege(c.Structure):
    _fields_ = [("count", w.DWORD), ("luid", Luid), ("attributes", w.DWORD)]


@contextmanager
def controller_security_privilege(native: Native) -> Iterator[None]:
    """Temporarily enable only existing SeSecurityPrivilege in the controller.

    Callers are limited to opening a known fixture security handle or the
    separately approved single negative audit-SACL fixture setup. Never
    launch a worker or write file content in this scope. Restore exact prior
    token state even when the native operation fails.
    """
    advapi = c.WinDLL("advapi32", use_last_error=True)
    lookup = bind(advapi, "LookupPrivilegeValueW", [w.LPCWSTR, w.LPCWSTR, c.POINTER(Luid)])
    adjust = bind(advapi, "AdjustTokenPrivileges",
                  [w.HANDLE, w.BOOL, c.c_void_p, w.DWORD, c.c_void_p, c.POINTER(w.DWORD)])
    with ExitStack() as stack:
        token = native.token(stack, 0x28)  # TOKEN_QUERY | TOKEN_ADJUST_PRIVILEGES
        luid = Luid()
        require(bool(lookup(None, "SeSecurityPrivilege", c.byref(luid))),
                "sacl_verifier_privilege_unavailable")
        before = native.token_data(token, 3)
        count = int.from_bytes(before.raw[:4], "little")
        require(4 + count * 12 <= len(before), "sacl_verifier_token_layout")
        matches = [int.from_bytes(before.raw[i + 8:i + 12], "little")
                   for i in range(4, 4 + count * 12, 12)
                   if before.raw[i:i + 8] == bytes(luid)]
        require(len(matches) == 1, "sacl_verifier_privilege_unavailable")
        require(not matches[0] & 2, "sacl_verifier_privilege_already_enabled")
        requested, previous, length = SinglePrivilege(1, luid, 2), SinglePrivilege(), w.DWORD()
        c.set_last_error(0)
        changed = adjust(token, False, c.byref(requested), c.sizeof(previous),
                         c.byref(previous), c.byref(length))
        error = c.get_last_error()
        try:
            require(bool(changed) and error == 0 and previous.count == 1
                    and (previous.attributes & 0x7fffffff) == (matches[0] & 0x7fffffff),
                    "sacl_verifier_privilege_unavailable")
            yield
        finally:
            if changed and previous.count:
                c.set_last_error(0)
                require(bool(adjust(token, False, c.byref(previous), 0, None, None))
                        and c.get_last_error() == 0, "sacl_verifier_privilege_restore_failed")
            after = native.token_data(token, 3)
            # Ignore USED_FOR_ACCESS (0x80000000), an observation bit, not
            # an enabled privilege. Require all privilege identities and
            # enabled/default attributes to return to their prior state.
            require(len(after) == len(before)
                    and after.raw[:4] == before.raw[:4]
                    and all(after.raw[i:i + 8] == before.raw[i:i + 8]
                            and (int.from_bytes(after.raw[i + 8:i + 12], "little") & 0x7fffffff)
                            == (int.from_bytes(before.raw[i + 8:i + 12], "little") & 0x7fffffff)
                            for i in range(4, 4 + count * 12, 12)),
                    "sacl_verifier_privilege_restore_failed")


def empty_sacl_observation(native: Native, handle: int) -> tuple[str, int, bool]:
    """Read the unfiltered descriptor and reject every nonempty SACL.

    No SACL contents are logged, persisted or reconstructed. Distinguish
    absent, null and empty ACLs, including relevant control flags.
    """
    advapi = c.WinDLL("advapi32", use_last_error=True)
    query = bind(advapi, "GetKernelObjectSecurity",
                 [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD, c.POINTER(w.DWORD)])
    valid = bind(advapi, "IsValidSecurityDescriptor", [c.c_void_p])
    descriptor_length = bind(advapi, "GetSecurityDescriptorLength", [c.c_void_p], w.DWORD)
    control_info = bind(advapi, "GetSecurityDescriptorControl",
                        [c.c_void_p, c.POINTER(w.WORD), c.POINTER(w.DWORD)])
    # Keep BACKUP_SECURITY_INFORMATION (all descriptor components). Do not
    # fall back to a filtered SACL query. Query the kernel file handle
    # directly: GetSecurityInfo's object-type dispatch rejected this flag.
    raw, needed = c.create_string_buffer(65536), w.DWORD()
    c.set_last_error(0)
    ok = query(handle, 0x10000, raw, len(raw), c.byref(needed))
    error = c.get_last_error()
    require(bool(ok), "full_security_descriptor_query_error_" + str(error))
    require(20 <= needed.value <= len(raw) and bool(valid(raw))
            and 20 <= descriptor_length(raw) <= needed.value,
            "full_security_descriptor_invalid")
    acl = c.c_void_p()
    present, defaulted = w.BOOL(), w.BOOL()
    control, revision = w.WORD(), w.DWORD()
    require(bool(control_info(raw, c.byref(control), c.byref(revision)))
            and revision.value == 1 and control.value & 0x8000,
            "full_security_descriptor_invalid")
    require(bool(native.get_sacl(raw, c.byref(present), c.byref(acl),
                                c.byref(defaulted))), "full_sacl_unavailable")
    require(bool(control.value & 0x10) == bool(present.value), "full_sacl_presence_inconsistent")
    flags = control.value & 0x2a30
    if not present.value:
        require(not acl.value, "full_sacl_presence_inconsistent")
        return ("absent", flags, bool(defaulted.value))
    if not acl.value:
        return ("null", flags, bool(defaulted.value))
    offset = acl.value - c.addressof(raw)
    require(20 <= offset <= needed.value - 8, "full_sacl_invalid")
    header = c.string_at(acl, 8)
    size = int.from_bytes(header[2:4], "little")
    count = int.from_bytes(header[4:6], "little")
    require(8 <= size <= needed.value - offset and bool(native.valid_acl(acl)),
            "full_sacl_invalid")
    require(count == 0, "nonempty_sacl_unsupported")
    return ("empty", flags, bool(defaulted.value))


def observe_fixture_sacl(native: Native, workspace: Path, tree: str, relative: str,
                         ordinary: int) -> tuple[str, int, bool]:
    """Independent controller only: exact regular files in its generated fixture."""
    fixed_workspace(workspace)
    prepared = prepared_seed() is not None
    if prepared:
        require(_PREPARED_CONTROLLER is not None and _PREPARED_CONTROLLER[0] == workspace,
                "prepared_sacl_controller_scope_invalid")
    operation_name = l3_profile() and tree == "source" and relative in _hosted_selection()
    require(tree in {"source", "source-offline", "restore"}
            and (relative in fixture() or operation_name),
            "sacl_verifier_scope_invalid")
    path = workspace / tree / relative
    expected_identity = identity(native, ordinary)
    require(native.label(ordinary) == "no-explicit-label", "explicit_integrity_label_unsupported")
    with ExitStack() as stack:
        if prepared:
            # The privileged path is never supplied by a caller or the worker.
            # Check the controller-created workspace and pin every ancestor
            # and the exact ordinary file against deletion during the open.
            root = native.handle(stack, workspace, READ_CONTROL, SHARE_NO_DELETE, directory=True)
            require(tuple(identity(native, root)) == _PREPARED_CONTROLLER[1],
                    "prepared_sacl_controller_scope_invalid")
            current = workspace / tree
            for component in ("", *relative.split("/")[:-1]):
                if component:
                    current /= component
                parent = native.handle(stack, current, READ_CONTROL, SHARE_NO_DELETE, directory=True)
                require(identity(native, parent)[0] == expected_identity[0],
                        "prepared_sacl_controller_scope_invalid")
            pinned = native.handle(stack, path, READ, SHARE_READ)
            require(identity(native, pinned) == expected_identity, "sacl_verifier_identity_changed")
        # Open the minimum security handle while privileged; drop the
        # privilege before querying or any subsequent worker launch.
        with controller_security_privilege(native):
            handle = native.handle(stack, path, READ_CONTROL | 0x01000000, SHARE_READ)
        require(identity(native, handle) == expected_identity, "sacl_verifier_identity_changed")
        result = empty_sacl_observation(native, handle)
        require(identity(native, handle) == expected_identity
                and native.label(ordinary) == "no-explicit-label", "sacl_verifier_identity_changed")
        return result


def observe_source_sacls(native: Native, workspace: Path,
                         sources: dict[str, int]) -> dict[str, tuple[str, int, bool]]:
    require(set(sources) == set(fixture()), "full_sacl_observation_incomplete")
    return {path: observe_fixture_sacl(native, workspace, "source", path, handle)
            for path, handle in sources.items()}


def install_negative_fixture_sacl(native: Native, workspace: Path,
                                  ordinary: int) -> None:
    """Trusted CI controller only; one new fixed fictional file, no path input.

    The maintainer approved exactly this audit-only negative fixture. No
    access grant, integrity label, product source mutation or worker SACL
    operation. Leave the fixture intact for disposable-environment disposal.
    """
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("DOCREFACTOR_L2_BOUNDARY") == "0",
            "negative_sacl_ci_only")
    fixed_workspace(workspace)
    require({p.name for p in workspace.iterdir()} == {"source"},
            "negative_sacl_fixture_not_fresh")
    path = workspace / "source" / "fictional.txt"
    expected_id = identity(native, ordinary)
    observe_fixture_sacl(native, workspace, "source", "fictional.txt", ordinary)
    value, acl, present, defaulted = c.c_void_p(), c.c_void_p(), w.BOOL(), w.BOOL()
    # One successful-read audit ACE, not a DACL access grant. Non-inheriting.
    require(bool(native.from_sddl("S:P(AU;SA;0x1;;;WD)", 1, c.byref(value), None)),
            "negative_sacl_descriptor_invalid")
    try:
        require(bool(native.get_sacl(value, c.byref(present), c.byref(acl),
                                     c.byref(defaulted)))
                and present.value and acl.value and bool(native.valid_acl(acl))
                and int.from_bytes(c.string_at(acl, 8)[4:6], "little") == 1,
                "negative_sacl_descriptor_invalid")
        with ExitStack() as stack:
            with controller_security_privilege(native):
                handle = native.handle(stack, path, READ_CONTROL | 0x01000000, SHARE_READ)
                require(identity(native, handle) == expected_id,
                        "negative_sacl_fixture_identity_changed")
                # SACL_SECURITY_INFORMATION | PROTECTED_SACL_SECURITY_INFORMATION.
                require(native.set_security(handle, 1, 0x40000008, None, None, None, acl) == 0,
                        "negative_sacl_fixture_set_failed")
            require(identity(native, handle) == expected_id,
                    "negative_sacl_fixture_identity_changed")
    finally:
        native.local_free(value)


def metadata(native: Native, handle: int) -> dict[str, object]:
    info = native.stat(handle)
    return {"created": ticks(info.creation), "modified": ticks(info.write),
            "attributes": info.attributes, "descriptor": native.descriptor(handle),
            "integrity_label": native.label(handle)}


def revision(native: Native, handle: int) -> str:
    info = native.stat(handle)
    return digest([identity(native, handle), info.size_high, info.size_low, metadata(native, handle)])


def read_bytes(native: Native, handle: int, maximum: int) -> bytes:
    require(0 <= maximum <= MAX_RECORD_BYTES, "read_limit")
    buf, count = c.create_string_buffer(maximum + 1), w.DWORD()
    require(bool(native.read(handle, buf, maximum + 1, c.byref(count), None))
            and count.value <= maximum, "read_failed_or_over_limit")
    return buf.raw[:count.value]


def matches_data(native: Native, handle: int, expected: bytes) -> bool:
    for offset in range(0, len(expected), CHUNK):
        piece = expected[offset:offset + CHUNK]
        raw, count = c.create_string_buffer(len(piece)), w.DWORD()
        if (not native.read(handle, raw, len(piece), c.byref(count), None)
                or count.value != len(piece) or raw.raw != piece):
            return False
    return not read_bytes(native, handle, 0)


def write_bytes(native: Native, handle: int, raw: bytes) -> None:
    for offset in range(0, len(raw), CHUNK):
        piece = raw[offset:offset + CHUNK]
        count = w.DWORD()
        require(bool(native.write(handle, piece, len(piece), c.byref(count), None))
                and count.value == len(piece), "short_write")


def stream(native: Native, source: int, out: int, size: int, expected: str,
           deadline: float) -> None:
    seen = hashlib.sha256()
    remaining = size
    while remaining:
        require(time.monotonic() < deadline, "copy_deadline")
        count_bytes = min(remaining, CHUNK)
        buf, count = c.create_string_buffer(count_bytes), w.DWORD()
        require(bool(native.read(source, buf, count_bytes, c.byref(count), None))
                and count.value == count_bytes, "short_source_read")
        write_bytes(native, out, buf.raw[:count_bytes])
        seen.update(buf.raw[:count_bytes])
        remaining -= count_bytes
    require(not read_bytes(native, source, 0) and seen.hexdigest() == expected,
            "source_bytes_changed")
    require(bool(native.flush(out)), "flush_failed")


class InjectedStreamFailure(Exception):
    """Expected test-only fault reached through the actual copy path."""


def fault_stream(fault: str):
    original = stream

    def copy(native: Native, source: int, out: int, size: int, expected: str,
             deadline: float) -> None:
        if not size:
            original(native, source, out, size, expected, deadline)
            return
        if fault == "short-write":
            write = native.write
            observed = False

            def partial(handle, raw, count, written, overlapped):
                nonlocal observed
                require(handle == out and count > 1, "unexpected_fault_descriptor")
                observed = True
                return write(handle, raw, count // 2, written, overlapped)

            with patch.object(native, "write", side_effect=partial):
                try:
                    original(native, source, out, size, expected, deadline)
                except RuntimeError as exc:
                    require(str(exc) == "short_write" and observed, "unexpected_short_write_result")
                    raise InjectedStreamFailure(fault) from exc
        elif fault == "flush":
            with patch.object(native, "flush", return_value=False):
                try:
                    original(native, source, out, size, expected, deadline)
                except RuntimeError as exc:
                    require(str(exc) == "flush_failed", "unexpected_flush_result")
                    raise InjectedStreamFailure(fault) from exc
        elif fault == "timeout":
            try:
                original(native, source, out, size, expected, time.monotonic() - 1)
            except RuntimeError as exc:
                require(str(exc) == "copy_deadline", "unexpected_timeout_result")
                raise InjectedStreamFailure(fault) from exc
        raise RuntimeError("expected_stream_fault_not_observed")

    return copy


def allocation(native: Native, handle: int, size: int) -> int:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    get = bind(kernel, "GetFileInformationByHandleEx", [w.HANDLE, c.c_int, c.c_void_p, w.DWORD])
    result = StandardInfo()
    require(bool(get(handle, 1, c.byref(result), c.sizeof(result)))
            and result.length == size and result.allocation >= size
            and result.links == 1 and not result.directory and not result.delete_pending,
            "native_allocation_unconfirmed")
    return result.allocation


def cluster_size(workspace: Path) -> int:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    get = bind(kernel, "GetDiskFreeSpaceW", [w.LPCWSTR, *([c.POINTER(w.DWORD)] * 4)])
    sectors, sector_size, free, total = (w.DWORD() for _ in range(4))
    require(bool(get(workspace.anchor, c.byref(sectors), c.byref(sector_size),
                     c.byref(free), c.byref(total))), "native_cluster_size_unavailable")
    return sectors.value * sector_size.value


def reserve_size(workspace: Path, manifest: GeneratedManifest) -> int:
    return minimum_copy_space(manifest.total_bytes, len(manifest.entries), cluster_size(workspace))


def private_dacl(sid: str) -> str:
    return f"D:P(A;OICI;FA;;;{sid})"


def private_file_dacl(sid: str) -> str:
    return f"D:P(A;;FA;;;{sid})"


def new_private_file(native: Native, stack: ExitStack, path: Path, sid: str) -> int:
    fd = native.handle(stack, path, READ | WRITE | WRITE_DAC, creation=CREATE_NEW)
    expected = private_file_dacl(sid)
    native.dacl(fd, expected)
    native.require_dacl(fd, expected)
    return fd


def readonly_dacl(sid: str, *, directory: bool = False) -> str:
    rights = "FRFX" if directory else "FR"
    return f"D:P(A;;{rights};;;{sid})(A;;RC;;;S-1-3-4)"


# Permit normal reads/writes through other handles, but deny delete sharing
# on the exact directory throughout the bounded restore.
SHARE_NO_DELETE = 3


def create_dir(native: Native, stack: ExitStack, path: Path, sid: str, volume: int,
               *, pin_namespace: bool = False) -> int:
    path.mkdir()
    handle = native.handle(stack, path, (READ if pin_namespace else READ_CONTROL) | WRITE_DAC,
                           SHARE_NO_DELETE if pin_namespace else SHARE_ALL, directory=True)
    native.dacl(handle, private_dacl(sid))
    native.require_dacl(handle, private_dacl(sid))
    require(identity(native, handle)[0] == volume, "destination_volume_changed")
    return handle


def deny_writes(native: Native, path: Path, *, directory: bool) -> None:
    accesses = (2, 4, 0x40, WRITE_DAC, 0x10000) if directory else (WRITE, WRITE_DAC, 0x10000)
    for access in accesses:
        flags = OPEN_REPARSE | (BACKUP_SEMANTICS if directory else 0)
        denied = native.create_file(str(path), access, SHARE_ALL, None, OPEN_EXISTING, flags, None)
        if denied not in (None, INVALID):
            native.close(denied)
            raise RuntimeError("source_write_open_allowed")
        require(c.get_last_error() in (5, 32), "unexpected_source_denial")


def prove_sacl_access_denied(native: Native, workspace: Path) -> None:
    # Never request or enable SeSecurityPrivilege in a recovery worker.
    path = workspace / "source" / sorted(fixture())[0]
    handle = native.create_file(str(path), READ_CONTROL | 0x01000000, SHARE_ALL,
                                None, OPEN_EXISTING, OPEN_REPARSE, None)
    if handle not in (None, INVALID):
        native.close(handle)
        raise RuntimeError("unexpected_full_sacl_access")
    require(c.get_last_error() in (5, 1314), "full_sacl_denial_unconfirmed")


def tree_dirs(native: Native, stack: ExitStack, root: Path, volume: int,
              paths: set[str], *, locked: bool = False,
              replica_empty_target: bool = False,
              pin_namespace: bool = False) -> dict[str, int]:
    require(not (locked and pin_namespace), "directory_lock_profile_invalid")
    dirs: dict[str, int] = {}

    def visit(path: Path, prefix: str, remaining: set[str]) -> None:
        handle = native.handle(stack, path, READ if locked or pin_namespace else READ_CONTROL,
                               SHARE_READ if locked else (SHARE_NO_DELETE if pin_namespace else SHARE_ALL),
                               directory=True)
        require(identity(native, handle)[0] == volume, "directory_volume_changed")
        dirs[prefix] = handle
        children = {item.split("/")[0] for item in remaining}
        # Preserve every generated directory, even if its last file moved.
        # The fixed L3 restore also includes this exact empty namespace.
        known_dirs = (rehearsal._fixture_directories() - {"."}
                      if replica_empty_target else set())
        child_dirs = {Path(relative).name for relative in known_dirs
                      if Path(relative).parent.as_posix() == (prefix or ".")}
        children.update(child_dirs)
        require({child.name for child in path.iterdir()} == children, "fixture_selection_changed")
        if locked:
            deny_writes(native, path, directory=True)
        for child in sorted(children):
            rest = {p.split("/", 1)[1] for p in remaining if p.startswith(child + "/")}
            if rest or child in child_dirs:
                visit(path / child, f"{prefix}/{child}" if prefix else child, rest)

    visit(root, "", paths)
    return dirs


def reconcile_directory(native: Native, path: Path, expected: int, sid: str) -> None:
    with ExitStack() as check:
        current = native.handle(check, path, READ_CONTROL, directory=True)
        native.require_dacl(current, private_dacl(sid))
        require(identity(native, current) == identity(native, expected),
                "restore_namespace_changed")


def prove_namespace_delete_denied(native: Native, path: Path) -> None:
    # A distinct native handle requests DELETE, without performing deletion.
    c.set_last_error(0)
    competing = native.create_file(str(path), 0x10000, SHARE_ALL, None, OPEN_EXISTING,
                                  OPEN_REPARSE | BACKUP_SEMANTICS, None)
    if competing not in (None, INVALID):
        native.close(competing)
        raise RuntimeError("namespace_delete_open_allowed")
    require(c.get_last_error() == 32, "namespace_sharing_denial_unconfirmed")


def make_parents(native: Native, stack: ExitStack, root: Path, path: str,
                 created: dict[str, int], sid: str, volume: int,
                 *, pin_namespace: bool = False) -> None:
    parts = path.split("/")[:-1]
    for depth in range(1, len(parts) + 1):
        relative = "/".join(parts[:depth])
        if relative not in created:
            created[relative] = create_dir(native, stack, root / relative, sid, volume,
                                           pin_namespace=pin_namespace)
        elif pin_namespace:
            reconcile_directory(native, root / relative, created[relative], sid)


def operation_parents() -> frozenset[str]:
    return frozenset(Path(path).parent.as_posix() for path in _hosted_selection())


def operation_dacl(sid: str) -> str:
    # FR | FX | FILE_ADD_FILE | FILE_DELETE_CHILD. No FILE_ADD_SUBDIRECTORY,
    # DELETE, WRITE_DAC or WRITE_OWNER grant; the only SID is the existing
    # fixture principal, and OWNER RIGHTS continues to limit owner access.
    return f"D:P(A;;0x1200eb;;;{sid})(A;;RC;;;S-1-3-4)"


def prepare(native: Native, workspace: Path, sid: str, *, extra_stream: bool = False,
            hardlink: bool = False, sparse: bool = False,
            operation_setup: bool = False) -> None:
    require(not operation_setup or (l3_profile() and not (extra_stream or hardlink or sparse)),
            "operation_fixture_profile_invalid")
    require(not list(workspace.iterdir()), "workspace_not_empty")
    with ExitStack() as stack:
        root = native.handle(stack, workspace, READ_CONTROL, directory=True)
        volume = identity(native, root)[0]
        source = workspace / "source"
        dirs = {"": create_dir(native, stack, source, sid, volume)}
        for path, (data, created, modified) in fixture().items():
            make_parents(native, stack, source, path, dirs, sid, volume)
            with ExitStack() as file_stack:
                handle = native.handle(file_stack, source / path, READ | WRITE | WRITE_DAC,
                                       creation=CREATE_NEW)
                native.write_fixture(handle, data, created, modified)
                if extra_stream and path == 'fictional.txt':
                    # Intentionally unsupported synthetic fixture only.
                    with Path(str(source / path) + ':fixture-extra').open('xb') as alternate:
                        alternate.write(b'fictional alternate stream')
                    creation, modification = ft(created), ft(modified)
                    require(bool(native.set_time(handle, c.byref(creation), None, c.byref(modification))),
                            'fixture_timestamp_failed')
                if sparse and path == "fictional.txt":
                    # Fixed unsupported fixture only; no data deallocation.
                    # FSCTL_SET_SPARSE sets the attribute without an input buffer.
                    kernel = c.WinDLL("kernel32", use_last_error=True)
                    control = bind(kernel, "DeviceIoControl",
                                   [w.HANDLE, w.DWORD, c.c_void_p, w.DWORD,
                                    c.c_void_p, w.DWORD, c.POINTER(w.DWORD), c.c_void_p])
                    returned = w.DWORD()
                    require(bool(control(handle, 0x000900C4, None, 0, None, 0,
                                         c.byref(returned), None))
                            and bool(native.stat(handle).attributes & 0x200),
                            "sparse_fixture_unavailable")
                    require(bool(native.flush(handle)), "sparse_fixture_flush_failed")
                if hardlink and path == "fictional.txt":
                    # Alias outside the selected source, still inside private fixture workspace.
                    os.link(source / path, workspace / "fixture-alias")
                native.dacl(handle, readonly_dacl(sid))
        if l3_profile():
            dirs["empty"] = create_dir(native, stack, source / "empty", sid, volume)
        require(not operation_setup or operation_parents() <= dirs.keys(),
                "operation_parent_selection_invalid")
        for path in sorted(dirs, key=lambda p: p.count("/"), reverse=True):
            # The existing controller must retain WRITE_DAC handles to the
            # two fixed parents before sealing them for the actual L2 run.
            if not operation_setup or path not in operation_parents():
                native.dacl(dirs[path], readonly_dacl(sid, directory=True))


def replica_config(native: Native, workspace: Path, sid: str) -> Config:
    fixed_workspace(workspace)
    require(l3_profile() and workspace.name.startswith("docrefactor-l2b-win-l3-"),
            "replica_workspace_changed")
    with ExitStack() as stack:
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        planning = native.handle(stack, workspace / "planning", READ_CONTROL, directory=True)
        native.require_dacl(parent, private_dacl(sid))
        native.require_dacl(planning, private_dacl(sid))
        require(identity(native, parent)[0] == identity(native, planning)[0],
                "replica_workspace_changed")
    return Config((workspace / "source",), workspace / "planning", 8, 64)


def replica_plan(native: Native, workspace: Path, sid: str) -> tuple[str, str, tuple[str, str]]:
    config = replica_config(native, workspace, sid)
    saved = rehearsal._selected_fixture_plan(config, _hosted_selection())
    item = plans._selected(saved)[0]
    return config.scope_digest, saved["revision_digest"], (item["source_path"], item["target_path"])


def replica_plan_binding(native: Native, workspace: Path, sid: str) -> tuple[str, str]:
    scope, revision, _ = replica_plan(native, workspace, sid)
    return scope, revision


def replica_selection(native: Native, workspace: Path, sid: str) -> tuple[str, str]:
    return replica_plan(native, workspace, sid)[2]


def prepare_replica_plan(native: Native, workspace: Path, sid: str) -> None:
    require(l3_profile() and {p.name for p in workspace.iterdir()} == {"source"},
            "replica_plan_not_fresh")
    with ExitStack() as stack:
        handles, _, _ = source_context(native, workspace, stack, sid, bind_replica_plan=False)
        for path, values in fixture().items():
            native.compare_fixture(handles[path], workspace / "source" / path, *values)
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        create_dir(native, stack, workspace / "planning", sid, identity(native, parent)[0])
    saved = _save_selected_fixture_plan(replica_config(native, workspace, sid), _hosted_selection())
    require(replica_plan_binding(native, workspace, sid)[1] == saved["revision_digest"],
            "replica_plan_changed")
    print("L3 Windows blocked plan saved for exact read-only generated replica")


def prepared_config(native: Native, workspace: Path, sid: str) -> Config:
    fixed_workspace(workspace)
    require(prepared_seed() is not None and workspace.name.startswith("docrefactor-l2b-win-prepared-"),
            "prepared_fixture_workspace_invalid")
    with ExitStack() as stack:
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        state = native.handle(stack, workspace / "planning", READ_CONTROL, directory=True)
        native.require_dacl(parent, private_dacl(sid))
        native.require_dacl(state, private_dacl(sid))
        require(identity(native, parent)[0] == identity(native, state)[0],
                "prepared_fixture_workspace_invalid")
    return Config((workspace / "source",), workspace / "planning", 8, 64)


def prepared_plan(native: Native, workspace: Path, sid: str) -> tuple[str, str, str]:
    seed = prepared_seed()
    require(seed is not None, "prepared_fixture_profile_invalid")
    config = prepared_config(native, workspace, sid)
    current = plans.current(config)
    saved = current.get("revision")
    require(current.get("status") == "current_blocked" and type(saved) is dict
            and saved["placement"]["planning_mode"] == "manual"
            and not saved["excluded_item_ids"]
            and all(saved[name] is False for name in
                    ("plan_approved", "execution_authorized", "source_writes", "egress_authorized"))
            and "duplicate_retirement" not in saved and "version_retirement" not in saved,
            "prepared_fixture_plan_changed")
    selected = plans._selected(saved)
    require(len(selected) == len(saved["placement"]["candidates"]) == 2
            and {(item["source_path"], item["target_path"]) for item in selected}
            == set(prepared_selection(seed))
            and all(item["status"] == "blocked" and set(item["blockers"]) == set(placement.BASE_BLOCKERS)
                    for item in selected), "prepared_fixture_plan_changed")
    key = source_id(config.roots[0])
    known = set(fixture())
    directories = {".", "nested", "nested/section"}
    with database(config.state, create=False, config=config) as db:
        completed = db.execute("SELECT status FROM scans WHERE id=? AND scope_digest=?",
                               (saved["scan_id"], config.scope_digest)).fetchone()
        require(completed is not None and completed["status"] == "completed" and not db.execute(
            "SELECT 1 FROM issues WHERE scan_id=? LIMIT 1", (saved["scan_id"],)).fetchone(),
            "prepared_fixture_scan_incomplete")
        rows = list(db.execute("SELECT relative_path,kind,size,mtime_ns,device,inode,mode,nlink "
                               "FROM entries WHERE scan_id=? AND source_id=? LIMIT 7",
                               (saved["scan_id"], key)))
        require(len(rows) == len(known | directories)
                and {row["relative_path"] for row in rows} == known | directories
                and all(matches_entry((config.roots[0] / row["relative_path"]).lstat(), row)
                        for row in rows), "prepared_fixture_inventory_changed")
    return config.scope_digest, saved["scan_id"], saved["revision_digest"]


def prepare_variable_plan(native: Native, workspace: Path, sid: str) -> None:
    seed = prepared_seed()
    require(seed is not None and {p.name for p in workspace.iterdir()} == {"source"},
            "prepared_fixture_plan_not_fresh")
    with ExitStack() as stack:
        handles, _, _ = source_context(native, workspace, stack, sid, bind_replica_plan=False)
        for path, values in fixture().items():
            native.compare_fixture(handles[path], workspace / "source" / path, *values)
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        create_dir(native, stack, workspace / "planning", sid, identity(native, parent)[0])
    config = prepared_config(native, workspace, sid)
    key = source_id(config.roots[0])
    args = {"expected_scope": config.scope_digest, "scan_id": scan(config)["scan_id"],
            "manual_moves": [item_id(key, source) + "=" + target
                             for source, target in prepared_selection(seed)]}
    preview = plans.preview(config, [], **args)
    saved = plans.save(config, [], preview["revision_digest"], confirmed=True, **args)
    require(prepared_plan(native, workspace, sid)[2] == saved["revision_digest"],
            "prepared_fixture_plan_changed")
    print("L2b Windows generated variable copy: exact blocked two-operation plan saved")


def source_context(native: Native, workspace: Path, stack: ExitStack, sid: str,
                   *, bind_replica_plan: bool = True
                   ) -> tuple[dict[str, int], GeneratedManifest, dict[str, dict[str, object]]]:
    require(not os.path.lexists(workspace / "state"), "unexpected_state")
    parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
    parent_id = identity(native, parent)
    native.require_dacl(parent, private_dacl(sid))
    source = workspace / "source"
    known = fixture()
    dirs = tree_dirs(native, stack, source, parent_id[0], set(known), locked=True,
                     replica_empty_target=l3_profile())
    for directory in dirs.values():
        native.require_dacl(directory, readonly_dacl(sid, directory=True))
    entries, handles, native_metadata = [], {}, {}
    for path, (data, created, modified) in known.items():
        handle = native.handle(stack, source / path, READ, SHARE_READ)
        info = native.stat(handle)
        require(info.volume == parent_id[0] and (info.size_high, info.size_low,
                ticks(info.creation), ticks(info.write)) == (0, len(data), created, modified),
                "source_metadata_changed")
        native.streams(source / path, len(data))
        deny_writes(native, source / path, directory=False)
        native.require_dacl(handle, readonly_dacl(sid))
        native_metadata[path] = metadata(native, handle)
        handles[path] = handle
        entries.append(GeneratedEntry(path, len(data), sha(data), revision(native, handle)))
    source_id = identity(native, dirs[""])
    seed = prepared_seed()
    profile = ["generated-windows-prepared-fixture-v1", seed] if seed is not None else "fixed-generated-windows-runner-v2"
    bindings = {key: digest([profile, key]) for key in BINDINGS}
    bindings.update(
        source_root=digest(source_id), backup_parent=digest(parent_id),
        restore_parent=digest(parent_id), principal=digest(["restricted-fixture-principal", sid]),
        scope=digest([parent_id, {p: identity(native, fd) for p, fd in dirs.items()}]),
        metadata=digest(native_metadata),
    )
    if l3_profile() and bind_replica_plan:
        scope, revision_digest = replica_plan_binding(native, workspace, sid)
        bindings["scope"] = digest([bindings["scope"], scope])
        bindings["predecessor"] = digest(["fixed-l3-replica-plan-v1", revision_digest])
    if seed is not None and bind_replica_plan:
        scope, scan_id, revision_digest = prepared_plan(native, workspace, sid)
        bindings["scope"] = digest([bindings["scope"], scope])
        bindings["scan"] = digest(scan_id)
        bindings["predecessor"] = digest(["generated-windows-prepared-plan-v1", revision_digest])
    return handles, build_manifest(tuple(entries), bindings), native_metadata


def record_write(native: Native, stack: ExitStack, path: Path, record: dict[str, object],
                 *, sid: str, interrupt: str | None = None) -> str:
    raw = encode(record)
    pending = path.with_name(path.name + ".pending")
    require(not os.path.lexists(path), "completion_destination_exists")
    with ExitStack() as staging:
        handle = new_private_file(native, staging, pending, sid)
        write_bytes(native, handle, raw)
        require(bool(native.flush(handle)), "manifest_flush_failed")
        check = native.handle(staging, pending, READ)
        expected_id = identity(native, handle)
        require(identity(native, check) == expected_id
                and read_bytes(native, check, len(raw)) == raw, "manifest_reread_failed")
    if interrupt == "before-publication":
        os._exit(74)
    # Same private directory, no replacement or cross-volume copying.
    kernel = c.WinDLL("kernel32", use_last_error=True)
    move = bind(kernel, "MoveFileExW", [w.LPCWSTR, w.LPCWSTR, w.DWORD])
    require(bool(move(str(pending), str(path), 8)), "manifest_publication_failed")
    check = native.handle(stack, path, READ)
    native.require_dacl(check, private_file_dacl(sid))
    require(identity(native, check) == expected_id and read_bytes(native, check, len(raw)) == raw
            and not os.path.lexists(pending), "manifest_publication_changed")
    # Measure directory flush availability separately. This does not certify
    # parent/ancestor namespace durability or hardware power-loss behavior.
    try:
        with ExitStack() as dirs:
            parent = native.handle(dirs, path.parent, WRITE, directory=True)
            directory_flushed = bool(native.flush(parent))
    except RuntimeError:
        directory_flushed = False
    print("L2b Windows directory flush " + ("observed" if directory_flushed else "unavailable"),
          flush=True)
    if interrupt == "after-publication":
        os._exit(75)
    return sha(raw)


def observe_backup(native: Native, stack: ExitStack, workspace: Path,
                   manifest: GeneratedManifest, native_metadata: dict[str, dict[str, object]],
                   *, sid: str, completed: bool) -> tuple[dict[str, object], dict[str, int]]:
    target = workspace / "backup"
    directory = native.handle(stack, target, READ_CONTROL, SHARE_READ, directory=True)
    backup_id = identity(native, directory)
    native.require_dacl(directory, private_dacl(sid))
    parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
    native.require_dacl(parent, private_dacl(sid))
    require(backup_id[0] == identity(native, parent)[0], "backup_volume_changed")
    expected_names = {"reservation.bin", *(f"data-{i:02d}.bin" for i in range(len(manifest.entries)))}
    if completed:
        expected_names.add("complete.json")
    require({p.name for p in target.iterdir()} == expected_names, "backup_incomplete_or_unexpected")
    reserved = native.handle(stack, target / "reservation.bin", READ, SHARE_READ)
    native.require_dacl(reserved, private_file_dacl(sid))
    size = reserve_size(workspace, manifest)
    allocated = allocation(native, reserved, size)
    native.streams(target / "reservation.bin", size)
    files, handles = [], {}
    known = fixture()
    for i, entry in enumerate(manifest.entries):
        name = f"data-{i:02d}.bin"
        path = target / name
        handle = native.handle(stack, path, READ, SHARE_READ)
        check = native.handle(stack, path, READ, SHARE_READ)
        native.require_dacl(handle, private_file_dacl(sid))
        native.streams(path, entry.size)
        require(identity(native, check) == identity(native, handle)
                and identity(native, handle)[0] == backup_id[0]
                and matches_data(native, check, known[entry.relative_path][0]),
                "backup_corrupt")
        files.append({"name": name, "path": entry.relative_path, "revision": revision(native, handle),
                      "metadata": native_metadata[entry.relative_path]})
        handles[entry.relative_path] = handle
    profile = ("generated-windows-prepared-fixture-v1" if prepared_seed() is not None
               else "fixed-windows-generated-only")
    return {"version": 2, "profile": profile,
            "manifest": manifest_payload(manifest), "workspace": identity(native, parent),
            "backup": backup_id, "files": files, "reservation_size": size,
            "reservation_allocation": allocated, "reservation_revision": revision(native, reserved)}, handles


class NativeDestinationRefusal(Exception):
    """The actual worker could not obtain native destination creation rights."""


def require_destination_create(native: Native, workspace: Path) -> None:
    # FILE_ADD_FILE | FILE_ADD_SUBDIRECTORY on the directory; do not write.
    c.set_last_error(0)
    handle = native.create_file(str(workspace), 2 | 4, SHARE_ALL, None, OPEN_EXISTING,
                                OPEN_REPARSE | BACKUP_SEMANTICS, None)
    if handle in (None, INVALID):
        if c.get_last_error() == 5:
            raise NativeDestinationRefusal()
        raise RuntimeError("destination_create_rights_unconfirmed")
    native.close(handle)


def backup(native: Native, workspace: Path, approval: str, sid: str, interrupt: str | None) -> None:
    deadline = time.monotonic() + PHASE_SECONDS
    require({p.name for p in workspace.iterdir()} ==
            ({"source", "planning"} if l3_profile() or prepared_seed() is not None else {"source"}),
            "workspace_not_fresh")
    require_destination_create(native, workspace)
    with ExitStack() as stack:
        sources, manifest, native_metadata = source_context(native, workspace, stack, sid)
        require(check_manifest_binding(manifest, approval), "backup_approval_changed")
        size = reserve_size(workspace, manifest)
        require(shutil.disk_usage(workspace).free >= 2 * size, "capacity_insufficient")
        target = workspace / "backup"
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        create_dir(native, stack, target, sid, identity(native, parent)[0])
        with ExitStack() as reservation_stack:
            reservation = new_private_file(native, reservation_stack, target / "reservation.bin", sid)
            # Materialize actual nonsparse allocation, not just logical EOF.
            remaining = size
            while remaining:
                require(time.monotonic() < deadline, "allocation_deadline")
                block = min(remaining, CHUNK)
                write_bytes(native, reservation, b"\0" * block)
                remaining -= block
            require(bool(native.flush(reservation)), "reservation_flush_failed")
            allocation(native, reservation, size)
        for i, entry in enumerate(manifest.entries):
            with ExitStack() as data_stack:
                out = new_private_file(native, data_stack, target / f"data-{i:02d}.bin", sid)
                stream(native, sources[entry.relative_path], out, entry.size,
                       entry.expected_sha256, deadline)
            require(revision(native, sources[entry.relative_path]) == entry.source_revision,
                    "source_revision_changed")
            if interrupt == "stall" and i == 0:
                time.sleep(120)
                raise RuntimeError("watchdog_not_enforced")
            if interrupt == "during-copy" and i == 0:
                os._exit(73)
        _, after, after_meta = source_context(native, workspace, stack, sid)
        require(after == manifest and after_meta == native_metadata, "source_manifest_changed")
        record, _ = observe_backup(native, stack, workspace, manifest, native_metadata, sid=sid, completed=False)
        require(time.monotonic() < deadline, "backup_deadline")
        record_write(native, stack, target / "complete.json", record, sid=sid, interrupt=interrupt)


def verified(native: Native, stack: ExitStack, workspace: Path, anchor: str, sid: str
             ) -> tuple[GeneratedManifest, dict[str, int], dict[str, object]]:
    require(not os.path.lexists(workspace / "state"), "unexpected_state")
    parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
    target = workspace / "backup"
    native.handle(stack, target, READ_CONTROL, SHARE_READ, directory=True)
    completion = native.handle(stack, target / "complete.json", READ, SHARE_READ)
    native.require_dacl(parent, private_dacl(sid))
    native.require_dacl(completion, private_file_dacl(sid))
    raw = read_bytes(native, completion, MAX_RECORD_BYTES)
    native.streams(target / "complete.json", len(raw))
    record = decode_verified_record(raw, anchor)
    manifest = manifest_from_payload(record["manifest"])
    known = fixture()
    require([(e.relative_path, e.size, e.expected_sha256) for e in manifest.entries]
            == [(p, len(d), sha(d)) for p, (d, _, _) in sorted(known.items())],
            "manifest_fixture_changed")
    bindings = dict(manifest.bindings)
    parent_id = digest(identity(native, parent))
    require(bindings["backup_parent"] == bindings["restore_parent"] == parent_id
            and bindings["principal"] == digest(["restricted-fixture-principal", sid]),
            "manifest_workspace_changed")
    if l3_profile():
        _, revision_digest = replica_plan_binding(native, workspace, sid)
        require(bindings["predecessor"] == digest(["fixed-l3-replica-plan-v1", revision_digest]),
                "replica_plan_changed")
    native_metadata = {}
    for i, entry in enumerate(manifest.entries):
        item = record["files"][i]
        meta = item["metadata"]
        _, created, modified = known[entry.relative_path]
        require(type(meta) is dict and set(meta) == {"created", "modified", "attributes", "descriptor", "integrity_label"}
                and (meta["created"], meta["modified"]) == (created, modified)
                and meta["attributes"] in (0x20, 0x80)
                and type(meta["descriptor"]) is str and "D:P" in meta["descriptor"]
                and type(meta["integrity_label"]) is str,
                "manifest_metadata_invalid")
        native_metadata[entry.relative_path] = meta
    require(digest(native_metadata) == bindings["metadata"], "manifest_metadata_changed")
    expected, handles = observe_backup(native, stack, workspace, manifest, native_metadata, sid=sid, completed=True)
    require(record == expected, "backup_binding_changed")
    return manifest, handles, record


def restore_approval(anchor: str, record: dict[str, object]) -> str:
    return restore_confirmation(anchor, record["workspace"], record["backup"],
                                record["manifest"]["approval"])


def restore(native: Native, workspace: Path, anchor: str, approval: str,
            sid: str, interrupt: bool, *, stall: bool = False,
            publication_interrupt: str | None = None, namespace_test: bool = False) -> None:
    deadline = time.monotonic() + PHASE_SECONDS
    require(not os.path.lexists(workspace / "restore"), "restore_destination_exists")
    require_destination_create(native, workspace)
    with ExitStack() as stack:
        parent = native.handle(stack, workspace, READ, SHARE_NO_DELETE, directory=True)
        native.require_dacl(parent, private_dacl(sid))
        manifest, data, record = verified(native, stack, workspace, anchor, sid)
        require(identity(native, parent) == record["workspace"], "restore_namespace_changed")
        require(restore_approval(anchor, record) == approval, "restore_approval_changed")
        require(shutil.disk_usage(workspace).free >= reserve_size(workspace, manifest) // 2,
                "capacity_insufficient")
        target = workspace / "restore"
        volume = record["workspace"][0]
        dirs = {"": create_dir(native, stack, target, sid, volume, pin_namespace=True)}
        require(identity(native, dirs[""]) != record["backup"], "restore_alias")
        if namespace_test:
            prove_namespace_delete_denied(native, workspace)
            prove_namespace_delete_denied(native, target)
        revisions: dict[str, str] = {}
        known = fixture()
        for i, entry in enumerate(manifest.entries):
            path = entry.relative_path
            meta = record["files"][i]["metadata"]
            reconcile_directory(native, workspace, parent, sid)
            reconcile_directory(native, target, dirs[""], sid)
            make_parents(native, stack, target, path, dirs, sid, volume, pin_namespace=True)
            with ExitStack() as data_stack:
                out = native.handle(data_stack, target / path, READ | WRITE | WRITE_DAC,
                                    creation=CREATE_NEW)
                stream(native, data[path], out, entry.size, entry.expected_sha256, deadline)
                created, modified = ft(meta["created"]), ft(meta["modified"])
                require(bool(native.set_time(out, c.byref(created), None, c.byref(modified))),
                        "restore_timestamp_failed")
                native.dacl(out, "D:" + meta["descriptor"].split("D:", 1)[1])
                require(bool(native.flush(out)), "restore_flush_failed")
                output_id = identity(native, out)
            check = native.handle(stack, target / path, READ, SHARE_READ)
            actual = native.compare_fixture(check, target / path, *known[path])
            require(list(actual[:3]) == output_id and metadata(native, check) == meta,
                    "restore_native_mismatch")
            revisions[path] = revision(native, check)
            if stall and i == 0:
                time.sleep(120)
                raise RuntimeError("watchdog_not_enforced")
            if interrupt and i == 0:
                os._exit(73)
        def reconcile() -> None:
            reconcile_directory(native, workspace, parent, sid)
            for relative, handle in dirs.items():
                path = target / relative
                reconcile_directory(native, path, handle, sid)
                if namespace_test:
                    prove_namespace_delete_denied(native, path)
            with ExitStack() as check:
                for relative, expected in revisions.items():
                    current = native.handle(check, target / relative, READ, SHARE_READ)
                    require(revision(native, current) == expected, "restore_namespace_changed")

        if l3_profile():
            dirs["empty"] = create_dir(native, stack, target / "empty", sid, volume, pin_namespace=True)
        reconcile()
        tree_dirs(native, stack, target, volume, set(known), replica_empty_target=l3_profile())
        verified(native, stack, workspace, anchor, sid)
        require(time.monotonic() < deadline, "restore_deadline")
        record_write(native, stack, target / "restored.json",
                     {"version": 2, "backup": anchor, "approval": approval,
                      "restore": identity(native, dirs[""]), "manifest": manifest.digest},
                     sid=sid, interrupt=publication_interrupt)
        reconcile()
        if namespace_test:
            print("L2b Windows restore namespace delete sharing denied on workspace and created ancestors")


def verify_replica_restored(native: Native, workspace: Path, stack: ExitStack, sid: str,
                            anchor: str, approval: str, manifest: GeneratedManifest,
                            sources: Mapping[str, int], backups: Mapping[str, int],
                            record: dict[str, object], meta: dict[str, dict[str, object]]) -> None:
    target = workspace / "restore"
    directories = tree_dirs(native, stack, target, record["workspace"][0],
                            set(fixture()) | {"restored.json"}, replica_empty_target=True)
    for directory in directories.values():
        native.require_dacl(directory, private_dacl(sid))
    restored_record = {"version": 2, "backup": anchor, "approval": approval,
                       "restore": identity(native, directories[""]), "manifest": manifest.digest}
    require(restored_record["restore"] != record["backup"]
            and digest(restored_record["restore"]) != dict(manifest.bindings)["source_root"],
            "replica_recovery_alias")
    completed = native.handle(stack, target / "restored.json", READ, SHARE_READ)
    native.require_dacl(completed, private_file_dacl(sid))
    raw = read_bytes(native, completed, MAX_RECORD_BYTES)
    native.streams(target / "restored.json", len(raw))
    require(raw == encode(restored_record), "independent_restore_record_mismatch")
    for path, value in fixture().items():
        source = sources[path]
        restored = native.handle(stack, target / path, READ, SHARE_READ)
        native.compare_fixture(source, workspace / "source" / path, *value)
        native.compare_fixture(restored, target / path, *value)
        identities = {tuple(identity(native, handle)) for handle in (source, backups[path], restored)}
        require(len(identities) == 3 and metadata(native, restored) == meta[path],
                "replica_recovery_alias_or_metadata_changed")


def check_replica_recovery(native: Native, workspace: Path, anchor: str, approval: str,
                           sid: str) -> None:
    """Bind the existing native recovery to the still-read-only selected replica."""
    require(l3_profile(), "replica_profile_required")
    with ExitStack() as stack:
        sources, current, meta = source_context(native, workspace, stack, sid)
        manifest, backups, record = verified(native, stack, workspace, anchor, sid)
        require(current == manifest, "replica_recovery_binding_changed")
        require(restore_approval(anchor, record) == approval, "restore_approval_changed")
        verify_replica_restored(native, workspace, stack, sid, anchor, approval, manifest,
                                sources, backups, record, meta)
        _, after, after_meta = source_context(native, workspace, stack, sid)
        require(after == manifest and after_meta == meta, "replica_recovery_binding_changed")
    print("L3 Windows exact selected replica, immutable blocked plan, native backup and distinct restore bound")


OPERATION_JOURNAL = "replica-operation.jsonl"


def operation_state(native: Native, workspace: Path, anchor: str, sid: str, *,
                    readonly: bool, journal_allowed: bool = False) -> tuple[dict, tuple[bool, bool]]:
    """Bind the same native recovery to the observed exact fixed name state."""
    require(l3_profile(), "replica_profile_required")
    fixed_workspace(workspace)
    require(workspace.name.startswith("docrefactor-l2b-win-l3-"), "operation_workspace_changed")
    names = {p.name for p in workspace.iterdir()}
    expected_names = {"source", "planning", "backup", "restore"}
    require(names == expected_names or (journal_allowed and names == expected_names | {OPERATION_JOURNAL}),
            "operation_workspace_changed")
    scope, plan, (old_path, new_path) = replica_plan(native, workspace, sid)
    replica = workspace / "source"
    old, new = rehearsal._exists(replica / old_path), rehearsal._exists(replica / new_path)
    require(old != new and (not readonly or old), "operation_name_conflict")
    baseline = rehearsal._tree(replica, moved=not old, selection=(old_path, new_path))
    if new:
        baseline[old_path] = baseline.pop(new_path)
    live = {path: new_path if path == old_path and not old else path for path in fixture()}
    paths = set(live.values())
    with ExitStack() as stack:
        parent = native.handle(stack, workspace, READ_CONTROL, directory=True)
        parent_id = identity(native, parent)
        native.require_dacl(parent, private_dacl(sid))
        manifest, backups, record = verified(native, stack, workspace, anchor, sid)
        approved_restore = restore_approval(anchor, record)
        if readonly:
            _, current, _ = source_context(native, workspace, stack, sid)
            require(current == manifest, "replica_recovery_binding_changed")
        source = workspace / "source"
        # The workspace's existing private DACL permits DELETE_CHILD.
        # Pin the complete source directory namespace with native no-delete
        # sharing, as in the verified L2 restore namespace witness. This
        # does not block add-file/delete-child operations inside the two
        # selected parents, nor change their effective DACLs.
        dirs = tree_dirs(native, stack, source, parent_id[0], paths,
                         replica_empty_target=True, pin_namespace=not readonly)
        bindings = dict(manifest.bindings)
        dir_ids = {relative: identity(native, handle) for relative, handle in dirs.items()}
        require(digest(dir_ids[""]) == bindings["source_root"]
                and digest([digest([parent_id, dir_ids]), scope]) == bindings["scope"]
                and bindings["principal"] == digest(["restricted-fixture-principal", sid]),
                "operation_replica_identity_changed")
        directory_security = {}
        for relative, handle in dirs.items():
            selected = relative in operation_parents()
            expected = (operation_dacl(sid) if selected and not readonly
                        else readonly_dacl(sid, directory=True))
            native.require_dacl(handle, expected)
            directory_security[relative] = [native.descriptor(handle, 3), native.label(handle)]
            location = source / relative
            if selected and not readonly:
                # Request exactly traverse, add-file, delete-child and
                # READ_CONTROL; no mutation or WRITE_DAC with this handle.
                rights = native.handle(stack, location, READ_CONTROL | 0x62, SHARE_ALL,
                                       directory=True)
                require(identity(native, rights) == dir_ids[relative],
                        "operation_parent_identity_changed")
                for access in (4, WRITE_DAC, 0x10000, 0x80000):
                    denied = native.create_file(str(location), access, SHARE_ALL, None, OPEN_EXISTING,
                                                OPEN_REPARSE | BACKUP_SEMANTICS, None)
                    if denied not in (None, INVALID):
                        native.close(denied)
                        raise RuntimeError("operation_excess_parent_rights")
                    require(c.get_last_error() in ((5, 32) if access == 0x10000 else (5,)),
                            "operation_parent_denial_unconfirmed")
            elif not readonly:
                # Root DELETE may be authorized through the workspace;
                # the retained no-delete handle must independently reject
                # that actual open via sharing, not merely DACL inference.
                if relative == "":
                    prove_namespace_delete_denied(native, location)
                for access, category in ((2, "add_file"), (4, "add_subdirectory"),
                                         (0x40, "delete_child"), (WRITE_DAC, "write_dac"),
                                         (0x10000, "delete")):
                    denied = native.create_file(str(location), access, SHARE_ALL, None, OPEN_EXISTING,
                                                OPEN_REPARSE | BACKUP_SEMANTICS, None)
                    if denied not in (None, INVALID):
                        native.close(denied)
                        raise RuntimeError("operation_unselected_parent_" + category + "_allowed")
                    require(c.get_last_error() in ((5, 32) if access == 0x10000 else (5,)),
                            "operation_unselected_parent_denial_unconfirmed")
        sources, meta, observed = {}, {}, {}
        entries = {entry.relative_path: entry for entry in manifest.entries}
        require(set(entries) == set(fixture()), "operation_fixture_selection_changed")
        recorded_metadata = {item["path"]: item["metadata"] for item in record["files"]}
        for path, (data, created, modified) in fixture().items():
            location = source / live[path]
            handle = native.handle(stack, location, READ, SHARE_ALL)
            native.require_dacl(handle, readonly_dacl(sid))
            native.streams(location, len(data))
            actual = revision(native, handle)
            require(identity(native, handle)[0] == parent_id[0]
                    and actual == entries[path].source_revision,
                    "operation_source_revision_changed")
            observed[path] = actual
            sources[path] = handle
            meta[path] = metadata(native, handle)
            require(meta[path] == recorded_metadata[path],
                    "operation_source_metadata_changed")
        if not readonly:
            relative = live[old_path]
            # Complete actual DELETE/identity observation before CRT reread.
            with ExitStack() as rights_check:
                moving = native.handle(rights_check, source / relative, READ_CONTROL | 0x10000,
                                       SHARE_ALL)
                require(identity(native, moving) == identity(native, sources[old_path]),
                        "operation_source_identity_changed")
            for access in (WRITE, WRITE_DAC, 0x80000):
                denied = native.create_file(str(source / relative), access, SHARE_ALL, None,
                                            OPEN_EXISTING, OPEN_REPARSE, None)
                if denied not in (None, INVALID):
                    native.close(denied)
                    raise RuntimeError("operation_excess_file_rights")
                require(c.get_last_error() == 5, "operation_file_denial_unconfirmed")
        verify_replica_restored(native, workspace, stack, sid, anchor, approved_restore,
                                manifest, sources, backups, record, meta)
        after = rehearsal._tree(replica, moved=not old, selection=(old_path, new_path))
        if new:
            after[old_path] = after.pop(new_path)
        require(after == baseline, "operation_tree_changed")
        # No general reference analysis: the five known fixture strings
        # are the complete dependency closure for this fixed experiment.
        return {"version": 3, "profile": "fixed-windows-native-no-replace-rename-inverse",
                       "workspace": parent_id, "scope": scope, "plan_revision": plan,
                       "principal": bindings["principal"], "manifest": manifest.digest,
                       "backup_anchor": anchor, "restore_approval": approved_restore,
                       "source": old_path, "target": new_path, "fixture": digest(FIXTURE),
                       "directories": dir_ids, "directory_security": directory_security,
                       "files": observed, "baseline": {p: list(v) for p, v in baseline.items()},
                       "expected_transition": digest([readonly_dacl(sid, directory=True),
                                                       operation_dacl(sid), sorted(operation_parents())])}, (old, new)


def operation_binding(native: Native, workspace: Path, anchor: str, sid: str, *,
                      readonly: bool, journal_allowed: bool = False) -> str:
    binding, state = operation_state(native, workspace, anchor, sid, readonly=readonly,
                                     journal_allowed=journal_allowed)
    require(state == (True, False), "operation_name_conflict")
    return digest(binding)


def pin_operation_namespace(native: Native, stack: ExitStack, workspace: Path, sid: str) -> None:
    root = native.handle(stack, workspace, READ, SHARE_NO_DELETE, directory=True)
    native.require_dacl(root, private_dacl(sid))
    source = workspace / "source"
    for relative in sorted(rehearsal._fixture_directories()):
        handle = native.handle(stack, source / relative, READ, SHARE_NO_DELETE, directory=True)
        require(identity(native, handle)[0] == identity(native, root)[0], "operation_parent_identity_changed")
        native.require_dacl(handle, operation_dacl(sid) if relative in operation_parents()
                            else readonly_dacl(sid, directory=True))
    for relative in sorted(set(fixture()) - {replica_selection(native, workspace, sid)[0]}):
        location = source / relative
        handle = native.handle(stack, location, READ, SHARE_READ)
        native.require_dacl(handle, readonly_dacl(sid))
        native.compare_fixture(handle, location, *fixture()[relative])
        denied = native.create_file(str(location), 0x10000, SHARE_ALL, None, OPEN_EXISTING,
                                    OPEN_REPARSE, None)
        if denied not in (None, INVALID):
            native.close(denied)
            raise RuntimeError("operation_unselected_file_delete_allowed")
        require(c.get_last_error() in (5, 32), "operation_unselected_file_denial_unconfirmed")


def require_operation_state(native: Native, workspace: Path, anchor: str, approval: str, sid: str,
                            expected: tuple[bool, bool] | None = None,
                            *, journal_allowed: bool = True) -> tuple[dict, tuple[bool, bool]]:
    binding, state = operation_state(native, workspace, anchor, sid, readonly=False,
                                     journal_allowed=journal_allowed)
    require(digest(binding) == approval, "operation_approval_changed")
    require(expected is None or state == expected, "operation_name_conflict")
    return binding, state


@contextmanager
def operation_phase(stage: str) -> Iterator[None]:
    # Report only fixed stages and numeric native error codes; never
    # emit exception text, paths, descriptors, PIDs or fixture contents.
    require(stage in {"pin", "initial-admission", "journal-open", "journal-admission",
                      "intent", "forward-rename",
                      "forward-postcondition", "inverse", "inverse-postcondition",
                      "terminal-record"}, "operation_stage_invalid")
    try:
        yield
    except OSError as exc:
        code = getattr(exc, "winerror", None)
        code = code if type(code) is int and 0 <= code <= 65535 else 0
        errno = exc.errno if type(exc.errno) is int and 0 <= exc.errno <= 65535 else 0
        print(f"L3 Windows operation native refusal: stage={stage} winerror={code} errno={errno}",
              file=sys.stderr, flush=True)
        raise


def fixed_rename(source: Path, destination: Path, inode: tuple, *,
                 original: Path, target: Path, security: dict[str, str], data: bytes) -> None:
    """Same-volume fixed native rename, no copy, replace or retry fallback."""
    require(sys.platform == "win32" and (source, destination) in
            {(original, target), (target, original)}, "operation_rename_scope_invalid")
    rehearsal._require_security(original, target, security)
    rehearsal._file(source, data, inode)
    require(not rehearsal._exists(destination)
            and source.parent.stat().st_dev == destination.parent.stat().st_dev == inode[0],
            "operation_rename_conflict")
    # MoveFileExW with flags=0: no REPLACE_EXISTING or COPY_ALLOWED.
    # See Microsoft Win32 MoveFileExW contract. Independent pins and
    # before/after exact native identity checks remain mandatory.
    move = bind(c.WinDLL("kernel32", use_last_error=True), "MoveFileExW",
                [w.LPCWSTR, w.LPCWSTR, w.DWORD])
    if not move(str(source), str(destination), 0):
        raise c.WinError(c.get_last_error())
    require(not rehearsal._exists(source), "operation_rename_conflict")
    rehearsal._file(destination, data, inode)
    rehearsal._require_security(original, target, security)


def replica_operation(native: Native, workspace: Path, anchor: str, approval: str, sid: str, *,
                      recover: bool = False, interrupt: str | None = None) -> None:
    """Only the fixed move/inverse; no forward replay after an interrupted intent."""
    require(interrupt in {None, "forward-renamed", "inverse-renamed"}
            and (interrupt != "inverse-renamed" or recover), "operation_interrupt_invalid")
    old_path, new_path = replica_selection(native, workspace, sid)
    data = FIXTURE[old_path].encode("utf-8")
    original, target = workspace / "source" / old_path, workspace / "source" / new_path
    with ExitStack() as pins:
        with operation_phase("pin"):
            pin_operation_namespace(native, pins, workspace, sid)
        if not recover:
            with operation_phase("initial-admission"):
                require_operation_state(native, workspace, anchor, approval, sid, (True, False),
                                        journal_allowed=False)
        with ExitStack() as journal_stack:
            with operation_phase("journal-open"):
                journal = journal_stack.enter_context(
                    rehearsal._journal(workspace / OPERATION_JOURNAL, create=not recover))
            with operation_phase("journal-admission"):
                binding, state = require_operation_state(native, workspace, anchor, approval, sid)
            if recover:
                events, phases = rehearsal._read_events(journal)
                require(events[0] == {"phase": "intent", "binding": binding,
                                      "intent_digest": approval}, "operation_intent_changed")
                if phases[-1] == "restored":
                    require(state == (True, False) and interrupt is None, "operation_name_conflict")
                    print("L3 Windows completed inverse reverified without journal mutation")
                    return
                require(interrupt != "inverse-renamed" or state == (False, True), "operation_interrupt_invalid")
                require(os.fstat(journal.fileno()).st_size <= rehearsal.MAX_JOURNAL_BYTES - 4096,
                        "operation_journal_limit")
                rehearsal._event(journal, "restart_recovery_started")
            else:
                require(state == (True, False), "operation_name_conflict")
                with operation_phase("intent"):
                    rehearsal._event(journal, "intent", binding=binding, intent_digest=approval)
            inode = tuple(binding["baseline"][old_path])
            with operation_phase("journal-admission"):
                security = rehearsal._security_state(original, target)
            if not recover:
                with operation_phase("journal-admission"):
                    require_operation_state(native, workspace, anchor, approval, sid, (True, False))
                with operation_phase("forward-rename"):
                    fixed_rename(original, target, inode, original=original, target=target,
                                 security=security, data=data)
                if interrupt == "forward-renamed":
                    os._exit(73)
                with operation_phase("forward-postcondition"):
                    require_operation_state(native, workspace, anchor, approval, sid, (False, True))
                    rehearsal._event(journal, "source_removed")
                    rehearsal._event(journal, "move_verified")
                print("L3 Windows exact same-volume move and postconditions verified", flush=True)

            with operation_phase("inverse"):
                _, current = require_operation_state(native, workspace, anchor, approval, sid)
                rehearsal._event(journal, "rollback_intent",
                                 original_exists=current[0], target_exists=current[1])
                if current == (False, True):
                    fixed_rename(target, original, inode, original=original, target=target,
                                 security=security, data=data)
                    if interrupt == "inverse-renamed":
                        os._exit(74)
                    rehearsal._event(journal, "rollback_target_removed")
                else:
                    require(current == (True, False), "operation_name_conflict")
            with operation_phase("inverse-postcondition"):
                require_operation_state(native, workspace, anchor, approval, sid, (True, False))
            with operation_phase("terminal-record"):
                rehearsal._event(journal, "restored", interrupted=recover, move_verified=not recover)
    print("L3 Windows exact replica inverse and native recovery independently reverified")


def observe_operation_state(native: Native, workspace: Path, anchor: str, approval: str, sid: str,
                            expected: tuple[bool, bool], before: dict, sacls: dict) -> None:
    require_operation_state(native, workspace, anchor, approval, sid, expected)
    old, new = expected
    old_path, new_path = replica_selection(native, workspace, sid)
    with ExitStack() as check:
        for path, values in fixture().items():
            relative = new_path if path == old_path and new else path
            location = workspace / "source" / relative
            handle = native.handle(check, location, READ, SHARE_READ)
            require(native.compare_fixture(handle, location, *values) == before[path]
                    and observe_fixture_sacl(native, workspace, "source", relative, handle) == sacls[path],
                    "operation_independent_native_mismatch")


class NativeCapacityRefusal(Exception):
    """Expected refusal from the actual free-space check."""


def bounded_capacity_root(native: Native, root: Path) -> None:
    label, fs = c.create_unicode_buffer(64), c.create_unicode_buffer(32)
    usage = shutil.disk_usage(root)
    require(os.environ.get("GITHUB_ACTIONS") == "true"
            and root.parent == Path(root.anchor)
            and root.name.startswith("docrefactor-l2b-fixtures-")
            and 32 * 1024**2 <= usage.total <= 64 * 1024**2
            and native.drive_type(root.anchor) == 3
            and bool(native.volume_info(root.anchor, label, len(label), None, None, None,
                                        fs, len(fs)))
            and fs.value == "NTFS" and label.value == "DOCREFACTOR_L2B",
            "bounded_capacity_volume_required")


def fill_capacity_fixture(native: Native, root: Path, sid: str) -> None:
    bounded_capacity_root(native, root)
    with ExitStack() as stack:
        folder = native.handle(stack, root, READ_CONTROL, directory=True)
        native.require_dacl(folder, private_dacl(sid))
        free = shutil.disk_usage(root).free
        cluster = cluster_size(root)
        size = (free - 512 * 1024) // cluster * cluster
        require(0 < size <= 64 * 1024**2, "capacity_ballast_bound")
        out = new_private_file(native, stack, root / "ballast.bin", sid)
        remaining = size
        while remaining:
            amount = min(CHUNK, remaining)
            write_bytes(native, out, bytes(amount))
            remaining -= amount
        require(bool(native.flush(out)), "capacity_ballast_flush_failed")
        allocation(native, out, size)
    require(shutil.disk_usage(root).free <= 512 * 1024 + cluster,
            "capacity_ballast_insufficient")


def worker(native: Native, mode: str, workspace: Path, args: list[str]) -> None:
    fixed_workspace(workspace)
    require(workspace.name.startswith("docrefactor-l2b-win-l3-") == l3_profile(),
            "replica_workspace_changed")
    require(workspace.name.startswith("docrefactor-l2b-win-prepared-") == (prepared_seed() is not None),
            "prepared_fixture_workspace_invalid")
    if prepared_seed() is not None:
        require(mode in {"prepare", "prepared-plan", "backup", "verify", "restore"},
                "prepared_fixture_command_unsupported")
    if l3_profile():
        require(mode in {"prepare", "prepare-operation", "replica-plan", "backup", "verify", "restore",
                         "replica-check", "operation-preflight", "replica-move", "replica-recover",
                         "replica-interrupt-move", "replica-interrupt-inverse"},
                "replica_command_unsupported")
    require(all(len(arg) == 64 and all(ch in "0123456789abcdef" for ch in arg) for arg in args),
            "invalid_approval")
    with ExitStack() as stack:
        token = native.token(stack)
        native.non_elevated(token)
        sid = native.user_sid(token)
        if mode in ("prepare", "prepare-ads", "prepare-hardlink", "prepare-sparse") and not args:
            prepare(native, workspace, sid, extra_stream=mode == "prepare-ads",
                    hardlink=mode == "prepare-hardlink", sparse=mode == "prepare-sparse")
        elif mode == "prepare-operation" and not args:
            prepare(native, workspace, sid, operation_setup=True)
        elif mode == "operation-preflight" and len(args) == 2:
            require(operation_binding(native, workspace, args[0], sid, readonly=False) == args[1],
                    "operation_approval_changed")
            print("L3 Windows exact replica and restricted forward/inverse parent rights verified")
        elif mode in {"replica-move", "replica-recover", "replica-interrupt-move",
                      "replica-interrupt-inverse"} and len(args) == 2:
            replica_operation(native, workspace, args[0], args[1], sid,
                              recover=mode in {"replica-recover", "replica-interrupt-inverse"},
                              interrupt={"replica-interrupt-move": "forward-renamed",
                                         "replica-interrupt-inverse": "inverse-renamed"}.get(mode))
        elif mode == "replica-plan" and not args:
            prepare_replica_plan(native, workspace, sid)
        elif mode == "prepared-plan" and not args:
            prepare_variable_plan(native, workspace, sid)
        elif mode == "replica-check" and len(args) == 2:
            check_replica_recovery(native, workspace, args[0], args[1], sid)
        elif mode in ("backup", "interrupt-backup", "interrupt-publication",
                      "interrupt-after-publication", "stall-backup") and len(args) == 1:
            prove_sacl_access_denied(native, workspace)
            interrupts = {"interrupt-backup": "during-copy",
                          "interrupt-publication": "before-publication",
                          "interrupt-after-publication": "after-publication", "stall-backup": "stall"}
            backup(native, workspace, args[0], sid, interrupts.get(mode))
        elif mode in ("capacity-backup", "capacity-restore"):
            bounded_capacity_root(native, workspace.parent)
            try:
                if mode == "capacity-backup" and len(args) == 1:
                    prove_sacl_access_denied(native, workspace)
                    backup(native, workspace, args[0], sid, None)
                elif mode == "capacity-restore" and len(args) == 2:
                    restore(native, workspace, args[0], args[1], sid, False)
                else:
                    raise RuntimeError("invalid_invocation")
            except RuntimeError as exc:
                require(str(exc) == "capacity_insufficient", "unexpected_capacity_refusal")
                raise NativeCapacityRefusal() from exc
            raise RuntimeError("expected_capacity_refusal_not_observed")
        elif mode == "fault-restore-metadata" and len(args) == 2:
            with patch.object(native, "set_time", return_value=False) as fault:
                try:
                    restore(native, workspace, args[0], args[1], sid, False)
                except RuntimeError as exc:
                    require(str(exc) == "restore_timestamp_failed" and fault.call_count == 1,
                            "unexpected_metadata_fault")
                    raise InjectedStreamFailure("metadata") from exc
            raise RuntimeError("expected_metadata_fault_not_observed")
        elif mode.startswith(("fault-backup-", "fault-restore-")):
            _, phase, fault = mode.split("-", 2)
            require(fault in {"short-write", "flush", "timeout"}, "invalid_fault")
            with patch.object(sys.modules[__name__], "stream", side_effect=fault_stream(fault)):
                if phase == "backup" and len(args) == 1:
                    prove_sacl_access_denied(native, workspace)
                    backup(native, workspace, args[0], sid, None)
                elif phase == "restore" and len(args) == 2:
                    restore(native, workspace, args[0], args[1], sid, False)
                else:
                    raise RuntimeError("invalid_invocation")
            raise RuntimeError("expected_stream_fault_not_observed")
        elif mode == "restore-namespace-locks" and len(args) == 2:
            require(os.environ.get("GITHUB_ACTIONS") == "true"
                    and os.environ.get("DOCREFACTOR_L2_BOUNDARY") != "1", "namespace_test_ci_only")
            restore(native, workspace, args[0], args[1], sid, False, namespace_test=True)
        elif mode == "verify" and len(args) == 1:
            verified(native, stack, workspace, args[0], sid)
        elif mode in ("restore", "interrupt-restore", "stall-restore",
                      "interrupt-restore-before-publication",
                      "interrupt-restore-after-publication") and len(args) == 2:
            publication = {"interrupt-restore-before-publication": "before-publication",
                           "interrupt-restore-after-publication": "after-publication"}.get(mode)
            restore(native, workspace, args[0], args[1], sid, mode == "interrupt-restore",
                    stall=mode == "stall-restore", publication_interrupt=publication)
        else:
            raise RuntimeError("invalid_invocation")


def operation_conflict_witness(native: Native, workspace: Path, holding: Path,
                               sid: str, anchor: str, approval: str, run: Callable[..., None],
                               before: dict, sacls: dict, *, inverse: bool = False) -> None:
    """Controller creates exactly one conflicting fictional name; retain it."""
    require(l3_profile() and native.observer is not None, "replica_observer_required")
    fixed_workspace(workspace)
    require(holding.parent == workspace.parent and holding != workspace
            and holding.name.startswith("docrefactor-l2b-win-l3-conflict-"),
            "operation_conflict_scope_invalid")
    old_path, new_path = replica_selection(native, workspace, sid)
    source = workspace / "source"
    conflict = source / (old_path if inverse else new_path)
    retained = holding / ("inverse-conflict" if inverse else "forward-conflict")
    journal = workspace / OPERATION_JOURNAL
    expected = (False, True) if inverse else (True, False)
    observe_operation_state(native, workspace, anchor, approval, sid, expected, before, sacls)
    marker = b"Fictional intervening operation destination\n"
    with ExitStack() as stage:
        handle = new_private_file(native, stage, conflict, sid)
        write_bytes(native, handle, marker)
        require(bool(native.flush(handle)), "operation_conflict_flush_failed")
        marker_id = identity(native, handle)
        marker_meta = metadata(native, handle)
    with ExitStack() as check:
        handle = native.handle(check, conflict, READ, SHARE_READ)
        require(read_bytes(native, handle, len(marker)) == marker
                and identity(native, handle) == marker_id
                and metadata(native, handle) == marker_meta, "operation_conflict_changed")
        if inverse:
            fd = native.handle(check, journal, READ)
            journal_before = read_bytes(native, fd, rehearsal.MAX_JOURNAL_BYTES)
        else:
            require(not journal.exists(), "operation_refusal_created_journal")
    # Close the observation handles before launch; the fixture conflict
    # itself, not a competing test-handle lock, must cause refusal.
    run("replica-recover" if inverse else "replica-move", anchor, approval, exit_code=1)
    with ExitStack() as check:
        handle = native.handle(check, conflict, READ)
        require(read_bytes(native, handle, len(marker)) == marker
                and identity(native, handle) == marker_id
                and metadata(native, handle) == marker_meta, "operation_conflict_changed")
        if inverse:
            fd = native.handle(check, journal, READ)
            require(read_bytes(native, fd, rehearsal.MAX_JOURNAL_BYTES) == journal_before,
                    "operation_conflict_journal_changed")
        else:
            require(not journal.exists(), "operation_refusal_created_journal")
    require(not os.path.lexists(retained), "operation_conflict_retention_exists")
    conflict.rename(retained)
    with ExitStack() as check:
        handle = native.handle(check, retained, READ)
        require(read_bytes(native, handle, len(marker)) == marker
                and identity(native, handle) == marker_id
                and metadata(native, handle) == marker_meta, "operation_conflict_changed")
    observe_operation_state(native, workspace, anchor, approval, sid, expected, before, sacls)
    print("L3 Windows intervening " + ("inverse" if inverse else "forward")
          + " destination refused and retained; journal unchanged")


def operation_restore_drift(native: Native, workspace: Path, holding: Path,
                            sid: str, anchor: str, approval: str, run: Callable[..., None],
                            before: dict, sacls: dict) -> None:
    require(l3_profile() and native.observer is not None, "replica_observer_required")
    fixed_workspace(workspace)
    require(holding.parent == workspace.parent and holding != workspace
            and holding.name.startswith("docrefactor-l2b-win-l3-conflict-"),
            "operation_conflict_scope_invalid")
    old_path, _ = replica_selection(native, workspace, sid)
    journal = workspace / OPERATION_JOURNAL
    dest = workspace / "restore" / old_path
    retained, changed_path = holding / "original-restore", holding / "metadata-drift"
    require(not journal.exists() and not os.path.lexists(retained)
            and not os.path.lexists(changed_path), "operation_conflict_scope_invalid")
    data, created, modified = fixture()[old_path]
    with ExitStack() as check:
        handle = native.handle(check, dest, READ)
        retained_meta = native.compare_fixture(handle, dest, data, created, modified)
        retained_sacl = observe_fixture_sacl(native, workspace, "restore", old_path, handle)
    dest.rename(retained)
    with ExitStack() as stage:
        handle = new_private_file(native, stage, dest, sid)
        native.write_fixture(handle, data, created, modified + 10_000_000)
        native.dacl(handle, readonly_dacl(sid))
    with ExitStack() as check:
        handle = native.handle(check, dest, READ)
        changed = native.compare_fixture(handle, dest, data, created, modified + 10_000_000)
        require(changed[1:3] != retained_meta[1:3], "operation_drift_identity_unconfirmed")
    run("replica-move", anchor, approval, exit_code=1)
    require(not journal.exists(), "operation_refusal_created_journal")
    with ExitStack() as check:
        handle = native.handle(check, dest, READ)
        require(native.compare_fixture(handle, dest, data, created, modified + 10_000_000) == changed,
                "operation_drift_changed")
    run("verify", anchor)
    dest.rename(changed_path)
    retained.rename(dest)
    with ExitStack() as check:
        handle = native.handle(check, dest, READ)
        require(native.compare_fixture(handle, dest, data, created, modified) == retained_meta
                and observe_fixture_sacl(native, workspace, "restore", old_path, handle) == retained_sacl,
                "operation_drift_reconciliation_changed")
        handle = native.handle(check, changed_path, READ)
        require(native.compare_fixture(handle, changed_path, data, created, modified + 10_000_000)
                == changed, "operation_drift_changed")
    observe_operation_state(native, workspace, anchor, approval, sid, (True, False), before, sacls)
    print("L3 Windows identical-byte restore metadata drift refused before intent; both copies retained")


def prove_replica_recovery(native: Native, workspace: Path, sid: str,
                           run: Callable[..., None], restricted: int,
                           transition: Mapping[str, int] | None = None,
                           operation_case: str | None = None) -> None:
    require(operation_case in {None, "complete", "interrupted"}
            and (operation_case is None or transition is not None), "operation_case_invalid")
    # Controller observes exact source identities and SACLs before any worker
    # copies bytes. No new SACL write or privilege assignment is introduced.
    require(l3_profile() and native.observer is not None, "replica_observer_required")
    run("replica-plan")
    with ExitStack() as locks:
        sources, manifest, meta = source_context(native, workspace, locks, sid)
        before = {path: native.compare_fixture(handle, workspace / "source" / path,
                                              *fixture()[path])
                  for path, handle in sources.items()}
        sacls = observe_source_sacls(native, workspace, sources)
        run("backup", manifest.digest)
        require(observe_source_sacls(native, workspace, sources) == sacls,
                "full_sacl_changed_during_backup")
        with ExitStack() as check:
            record, _ = observe_backup(native, check, workspace, manifest, meta, sid=sid, completed=True)
            anchor = digest(record)
            completion = native.handle(check, workspace / "backup" / "complete.json", READ)
            require(read_bytes(native, completion, MAX_RECORD_BYTES) == encode(record),
                    "independent_manifest_mismatch")
        reviewed = restore_approval(anchor, record)
        run("verify", anchor)
        run("restore", anchor, reviewed)
        run("replica-check", anchor, reviewed)
        run("replica-check", "0" * 64, reviewed, exit_code=1)
        check_replica_recovery(native, workspace, anchor, reviewed, sid)
        with ExitStack() as check:
            for path, values in fixture().items():
                restored = native.handle(check, workspace / "restore" / path, READ)
                actual = native.compare_fixture(restored, workspace / "restore" / path, *values)
                # The controller's original handle has already been read to
                # EOF. Reopen for independent reread while retaining its lock,
                # and require the fresh handle to identify the same file.
                original = native.handle(check, workspace / "source" / path, READ, SHARE_READ)
                require(identity(native, original) == identity(native, sources[path])
                        and native.compare_fixture(original, workspace / "source" / path,
                                                   *values) == before[path]
                        and actual[0] == before[path][0] and actual[1:3] != before[path][1:3]
                        and actual[3:] == before[path][3:]
                        and observe_fixture_sacl(native, workspace, "restore", path, restored) == sacls[path],
                        "independent_replica_restore_mismatch")
            require(observe_source_sacls(native, workspace, sources) == sacls,
                    "independent_full_sacl_mismatch")
    if transition is not None:
        require(set(transition) == operation_parents(), "operation_parent_selection_invalid")
        approval = operation_binding(native, workspace, anchor, sid, readonly=True)
        run("operation-preflight", anchor, approval, exit_code=1)
        if operation_case is not None:
            run("replica-move", anchor, approval, exit_code=1)
            require(not (workspace / OPERATION_JOURNAL).exists(), "operation_refusal_created_journal")
        # Reuse the retained exact WRITE_DAC handles opened before sealing.
        # Only the existing SID receives the minimal two-parent permissions,
        # and both DACLs are returned to readonly even on ordinary failure.
        try:
            for relative, handle in transition.items():
                with ExitStack() as check:
                    current = native.handle(check, workspace / "source" / relative,
                                            READ_CONTROL, directory=True)
                    require(identity(native, current) == identity(native, handle),
                            "operation_parent_identity_changed")
                    native.require_dacl(current, readonly_dacl(sid, directory=True))
                native.dacl(handle, operation_dacl(sid))
                native.require_dacl(handle, operation_dacl(sid))
            run("operation-preflight", anchor, "0" * 64, exit_code=1)
            run("operation-preflight", anchor, approval)
            if operation_case is not None:
                with ExitStack() as pins:
                    pin_operation_namespace(native, pins, workspace, sid)
                    run("replica-move", anchor, "0" * 64, exit_code=1)
                    require(not (workspace / OPERATION_JOURNAL).exists(),
                            "operation_refusal_created_journal")
                    holding = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-l3-conflict-",
                                                     dir=workspace.parent))
                    with ExitStack() as hold:
                        fd = native.handle(hold, holding, READ_CONTROL | WRITE_DAC, directory=True)
                        native.dacl(fd, private_dacl(sid))
                        native.require_dacl(fd, private_dacl(sid))
                    operation_conflict_witness(native, workspace, holding, sid, anchor, approval,
                                               run, before, sacls)
                    operation_restore_drift(native, workspace, holding, sid, anchor, approval,
                                            run, before, sacls)
                    if operation_case == "complete":
                        run("replica-move", anchor, approval)
                    else:
                        run("replica-interrupt-move", anchor, approval, exit_code=73)
                        observe_operation_state(native, workspace, anchor, approval, sid,
                                                (False, True), before, sacls)
                        operation_conflict_witness(native, workspace, holding, sid, anchor, approval,
                                                   run, before, sacls, inverse=True)
                        run("replica-interrupt-inverse", anchor, approval, exit_code=74)
                        observe_operation_state(native, workspace, anchor, approval, sid,
                                                (True, False), before, sacls)
                        run("replica-recover", anchor, approval)
                    observe_operation_state(native, workspace, anchor, approval, sid,
                                            (True, False), before, sacls)
                    with ExitStack() as check:
                        fd = native.handle(check, workspace / OPERATION_JOURNAL, READ)
                        journal_before = read_bytes(native, fd, rehearsal.MAX_JOURNAL_BYTES)
                    run("replica-recover", anchor, approval)
                    with ExitStack() as check:
                        fd = native.handle(check, workspace / OPERATION_JOURNAL, READ)
                        require(read_bytes(native, fd, rehearsal.MAX_JOURNAL_BYTES) == journal_before,
                                "operation_terminal_journal_changed")
                    run("verify", anchor)
        finally:
            for handle in transition.values():
                native.dacl(handle, readonly_dacl(sid, directory=True))
                native.require_dacl(handle, readonly_dacl(sid, directory=True))
        run("replica-check", anchor, reviewed)
        require(operation_binding(native, workspace, anchor, sid, readonly=True,
                                  journal_allowed=operation_case is not None) == approval,
                "operation_approval_changed")
        with ExitStack() as check:
            sources, after, after_meta = source_context(native, workspace, check, sid)
            require(after == manifest and after_meta == meta
                    and observe_source_sacls(native, workspace, sources) == sacls,
                    "operation_source_or_sacl_changed")
        if operation_case is None:
            print("L3 Windows restricted parent transition and readonly restoration verified; no move dispatched")
        else:
            print("L3 Windows selected move/inverse, full file SACL and idempotent recovery verified: "
                  + operation_case + " / " + os.environ.get("DOCREFACTOR_L3_SELECTION", "fixed"))
        return
    # Retain both generated trees; a different identical-byte source must
    # not inherit the original source's recovery. The controller alone
    # performs this negative-fixture namespace substitution, as in L2.
    root = Path(os.environ["RUNNER_TEMP"]).resolve()
    replacement = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-l3-", dir=root))
    with ExitStack() as check:
        folder = native.handle(check, replacement, READ_CONTROL | WRITE_DAC, directory=True)
        native.dacl(folder, private_dacl(sid))
        native.require_dacl(folder, private_dacl(sid))
        native.launch(restricted, "prepare", replacement, script=SCRIPT)
        (workspace / "source").rename(workspace / "source-offline")
        (replacement / "source").rename(workspace / "source")
        try:
            check_replica_recovery(native, workspace, anchor, reviewed, sid)
        except RuntimeError as exc:
            require(str(exc) == "replica_recovery_binding_changed", "unexpected_replica_refusal")
        else:
            raise RuntimeError("replacement_replica_not_detected")
        run("replica-check", anchor, reviewed, exit_code=1)
        for path, values in fixture().items():
            original = native.handle(check, workspace / "source-offline" / path, READ)
            changed = native.handle(check, workspace / "source" / path, READ)
            require(native.compare_fixture(original, workspace / "source-offline" / path,
                                           *values) == before[path]
                    and native.compare_fixture(changed, workspace / "source" / path,
                                               *values)[1:3] != before[path][1:3],
                    "replacement_replica_identity_unconfirmed")
    print("L3 Windows different generated replica refused despite identical bytes; full SACL comparison passed")


def parent(native: Native, capacity_phase: str | None = None) -> None:
    global _PREPARED_CONTROLLER
    # Ignore any inherited prepared-profile selection. Only a fresh internal
    # seed created by this controller may activate the privileged observation.
    os.environ.pop(PREPARED_SEED, None)
    _PREPARED_CONTROLLER = None
    with ExitStack() as stack:
        primary = native.token(stack, 0xB)
        sid = native.user_sid(primary)
        root = Path(os.environ["RUNNER_TEMP"]).resolve()
        fs = c.create_unicode_buffer(32)
        require(native.drive_type(root.anchor) == 3 and bool(native.volume_info(
            root.anchor, None, 0, None, None, None, fs, len(fs))) and fs.value == "NTFS",
            "local_ntfs_required")
        restricted = w.HANDLE()
        require(bool(native.restrict(primary, 5, 0, None, 0, None, 0, None, c.byref(restricted))),
                "restricted_token_unavailable")
        stack.callback(native.close, restricted)
        native.non_elevated(restricted)
        require(native.user_sid(restricted) == sid, "restricted_principal_changed")
        zero = "0" * 64
        faults = tuple(f"fault-{phase}-{kind}" for phase in ("backup", "restore")
                       for kind in ("short-write", "flush", "timeout"))
        phases = ("complete", "nonempty-sacl", "interrupt-backup", "interrupt-restore", "unsupported-stream", "unsupported-sparse",
                      "interrupt-publication", "interrupt-after-publication", "hardlink",
                      "backup-hardlink", "restore-junction", "changed-workspace",
                      "interrupt-restore-before-publication", "interrupt-restore-after-publication",
                      "manifest-change", "directory-dacl-change", "data-dacl-change",
                      "target-conflict", "state-conflict", "stale-review", "stall-backup", "stall-restore",
                      "restore-namespace-locks", "destination-denied-backup", "destination-denied-restore",
                      "fault-restore-metadata", "boundary", *faults)
        if os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1" and capacity_phase is None:
            phases += ("replica-recovery", "replica-operation-preflight",
                       "replica-operation-complete", "replica-operation-interrupted",
                       "replica-operation-alternate", "replica-operation-operator", "prepared-variable")
        manual = os.environ.get("DOCREFACTOR_L3_OPERATOR_MANUAL") == "1"
        if manual and capacity_phase is None:
            require(os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1",
                    "operator_observer_required")
            os.environ["DOCREFACTOR_L3_REPLICA"] = "1"
            os.environ["DOCREFACTOR_L3_SELECTION"] = "operator"
            os.environ["DOCREFACTOR_L2_BOUNDARY"] = "0"
            _hosted_selection()  # Reject stale/invalid input before fixture creation.
            phases = ("replica-operation-operator",)
        if capacity_phase is not None:
            bounded_capacity_root(native, root)
            require(capacity_phase in {"capacity-backup", "capacity-restore"}, "invalid_capacity_phase")
            phases = (capacity_phase,)
        for phase in phases:
            _PREPARED_CONTROLLER = None
            os.environ.pop(PREPARED_SEED, None)
            prepared = phase == "prepared-variable"
            boundary = phase == "boundary"
            os.environ["DOCREFACTOR_L2_BOUNDARY"] = "1" if boundary else "0"
            os.environ["DOCREFACTOR_L3_REPLICA"] = "1" if phase in {
                "replica-recovery", "replica-operation-preflight",
                "replica-operation-complete", "replica-operation-interrupted",
                "replica-operation-alternate", "replica-operation-operator"} else "0"
            os.environ["DOCREFACTOR_L3_SELECTION"] = (
                "alternate" if phase == "replica-operation-alternate"
                else "operator" if phase == "replica-operation-operator" else "fixed")
            if phase == "replica-operation-operator":
                if not manual:
                    # Independent CI control: moving the last file leaves an
                    # existing empty directory, with no basename change.
                    source, target = "engineering/project-b/report.txt", "empty/report.txt"
                    os.environ["DOCREFACTOR_L3_OPERATOR_SOURCE"] = source
                    os.environ["DOCREFACTOR_L3_OPERATOR_TARGET"] = target
                    os.environ["DOCREFACTOR_L3_OPERATOR_DIGEST"] = (
                        rehearsal.preview_selection(source, target)["selection_digest"])
                _hosted_selection()
            if prepared:
                os.environ[PREPARED_SEED] = secrets.token_hex(6)
            known = fixture()
            with ExitStack() as scenario:
                prefix = ("docrefactor-l2b-win-prepared-" if prepared else
                          "docrefactor-l2b-win-l3-" if l3_profile() else "docrefactor-l2b-win-")
                workspace = Path(tempfile.mkdtemp(prefix=prefix, dir=root))
                folder = native.handle(scenario, workspace, READ_CONTROL | WRITE_DAC,
                                       SHARE_NO_DELETE if prepared else SHARE_ALL, directory=True)
                native.dacl(folder, private_dacl(sid))
                if prepared:
                    native.require_dacl(folder, private_dacl(sid))
                    _PREPARED_CONTROLLER = (workspace, tuple(identity(native, folder)))
                if native.observer is not None and not native.observer.controls:
                    native.launch(restricted, "loopback-control", workspace,
                                  script=SCRIPT.with_name("recovery_ci_windows_observation.py"))

                def run(mode: str, *args: str, exit_code: int = 0, watchdog: bool = False) -> None:
                    native.launch(restricted, mode, workspace, script=SCRIPT,
                                  args=args, expected_exit=exit_code, expect_watchdog=watchdog)

                def deny_destination(mode: str, *args: str) -> None:
                    require(os.environ.get("GITHUB_ACTIONS") == "true" and not boundary,
                            "destination_test_ci_only")
                    # Only the disposable controller narrows and restores
                    # the original exact DACL of its generated workspace.
                    native.require_dacl(folder, private_dacl(sid))
                    try:
                        native.dacl(folder, readonly_dacl(sid, directory=True))
                        native.require_dacl(folder, readonly_dacl(sid, directory=True))
                        run(mode, *args, exit_code=79)
                    finally:
                        native.dacl(folder, private_dacl(sid))
                        native.require_dacl(folder, private_dacl(sid))

                if phase == "hardlink":
                    run("prepare-hardlink")
                    with ExitStack() as check:
                        try:
                            source_context(native, workspace, check, sid)
                        except RuntimeError as exc:
                            require(str(exc) == "file_profile_unsupported", "hardlink_refusal_unconfirmed")
                        else:
                            raise RuntimeError("hardlink_not_detected")
                    run("backup", zero, exit_code=1)
                    require(not (workspace / "backup").exists(), "hardlink_created_backup")
                    print("L2b Windows source hardlink refused before backup")
                    continue
                if phase == "unsupported-sparse":
                    run("prepare-sparse")
                    path = workspace / "source" / "fictional.txt"
                    require(bool(path.lstat().st_file_attributes & 0x200)
                            and path.read_bytes() == known["fictional.txt"][0],
                            "sparse_fixture_unconfirmed")
                    with ExitStack() as check:
                        try:
                            source_context(native, workspace, check, sid)
                        except RuntimeError as exc:
                            require(str(exc) == "file_profile_unsupported",
                                    "sparse_refusal_unconfirmed")
                        else:
                            raise RuntimeError("sparse_fixture_not_detected")
                    run("backup", zero, exit_code=1)
                    require(not (workspace / "backup").exists()
                            and path.read_bytes() == known["fictional.txt"][0],
                            "sparse_refusal_modified_fixture")
                    print("L2b Windows native sparse attribute refused before backup")
                    continue
                if phase == "unsupported-stream":
                    run("prepare-ads")
                    with ExitStack() as check:
                        try:
                            source_context(native, workspace, check, sid)
                        except RuntimeError as exc:
                            require(str(exc) in {"unexpected_stream", "additional_stream_or_error"},
                                    "unexpected_stream_fixture_refusal")
                        else:
                            raise RuntimeError("unsupported_stream_not_detected")
                    run("backup", zero, exit_code=1)
                    require(not (workspace / "backup").exists(), "unsupported_stream_created_backup")
                    print("L2b Windows additional stream refused before backup")
                    continue
                if phase.startswith("replica-operation-"):
                    run("prepare-operation")
                    transition = {}
                    for relative in sorted(operation_parents()):
                        handle = native.handle(scenario, workspace / "source" / relative,
                                               READ_CONTROL | WRITE_DAC, directory=True)
                        native.require_dacl(handle, private_dacl(sid))
                        transition[relative] = handle
                    for handle in transition.values():
                        native.dacl(handle, readonly_dacl(sid, directory=True))
                        native.require_dacl(handle, readonly_dacl(sid, directory=True))
                    operation_case = (None if phase == "replica-operation-preflight"
                                      else "interrupted" if phase in {"replica-operation-alternate", "replica-operation-operator"}
                                      else phase.removeprefix("replica-operation-"))
                    prove_replica_recovery(native, workspace, sid, run, restricted, transition,
                                           operation_case)
                    continue
                run("prepare")
                if prepared:
                    run("prepared-plan")
                if phase == "replica-recovery":
                    prove_replica_recovery(native, workspace, sid, run, restricted)
                    continue
                if phase == "stale-review":
                    with ExitStack() as check:
                        _, prior, _ = source_context(native, workspace, check, sid)
                    # Preserve the old synthetic tree in a separately private
                    # controller-owned sibling; prepare a new exact tree under
                    # the original approved root name, not a byte mutation.
                    holding = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-", dir=root))
                    with ExitStack() as hold:
                        fd = native.handle(hold, holding, READ_CONTROL | WRITE_DAC, directory=True)
                        native.dacl(fd, private_dacl(sid))
                        native.require_dacl(fd, private_dacl(sid))
                        (workspace / "source").rename(holding / "source")
                    run("prepare")
                    with ExitStack() as check:
                        _, current, _ = source_context(native, workspace, check, sid)
                        require(current.digest != prior.digest, "stale_manifest_not_detected")
                        run("backup", prior.digest, exit_code=1)
                        require(not (workspace / "backup").exists(), "stale_approval_created_output")
                    print("L2b Windows replacement source identity invalidated approval")
                    continue
                with ExitStack() as source_locks:
                    sources, manifest, meta = source_context(native, workspace, source_locks, sid)
                    expected = {p: native.compare_fixture(fd, workspace / "source" / p, *known[p])
                                for p, fd in sources.items()}
                    approval = manifest.digest
                    # Positive independent SACL evidence only on the exact
                    # normal and boundary fixtures. Other scenarios remain
                    # negative/engineering-only tests, not admission.
                    sacls = {}
                    if phase == "nonempty-sacl":
                        path = "fictional.txt"
                        install_negative_fixture_sacl(native, workspace, sources[path])
                        # The exact admission observer used by positive fixtures
                        # must refuse before any backup or restore worker launch.
                        try:
                            observe_source_sacls(native, workspace, sources)
                        except RuntimeError as exc:
                            require(str(exc) == "nonempty_sacl_unsupported",
                                    "unexpected_negative_sacl_refusal")
                        else:
                            raise RuntimeError("negative_sacl_not_detected")
                        with ExitStack() as check:
                            fd = native.handle(check, workspace / "source" / path, READ)
                            require(native.compare_fixture(fd, workspace / "source" / path,
                                                           *known[path]) == expected[path]
                                    and metadata(native, fd) == meta[path],
                                    "negative_sacl_fixture_content_or_dacl_changed")
                        require({p.name for p in workspace.iterdir()} == {"source"},
                                "negative_sacl_created_output")
                        native.non_elevated(restricted)
                        print("L2b Windows native nonempty audit SACL refused before recovery dispatch")
                        continue
                    if phase in {"complete", "boundary", "restore-namespace-locks", "prepared-variable"}:
                        sacls = observe_source_sacls(native, workspace, sources)
                    if phase == "destination-denied-backup":
                        deny_destination("backup", approval)
                        require({p.name for p in workspace.iterdir()} == {"source"},
                                "denied_destination_created_output")
                        with ExitStack() as check:
                            current, current_manifest, current_meta = source_context(native, workspace, check, sid)
                            require(current_manifest == manifest and current_meta == meta,
                                    "denied_destination_changed_source")
                            for path, handle in current.items():
                                require(native.compare_fixture(handle, workspace / "source" / path, *known[path])
                                        == expected[path], "denied_destination_changed_source")
                        print("L2b Windows native destination creation denied before backup")
                        continue
                    if phase == "capacity-backup":
                        fill_capacity_fixture(native, root, sid)
                        run(phase, approval, exit_code=78)
                        require(not (workspace / "backup").exists(), "capacity_created_backup")
                        print("L2b Windows native bounded-volume capacity refusal: backup")
                        continue
                    if phase == "stall-backup":
                        run(phase, approval, watchdog=True)
                        require((workspace / "backup" / "data-00.bin").is_file()
                                and not (workspace / "backup" / "complete.json").exists(),
                                "watchdog_backup_incomplete_not_observed")
                        run("verify", zero, exit_code=1)
                        run("restore", zero, zero, exit_code=1)
                        require(not (workspace / "restore").exists(), "watchdog_created_restore")
                        print("L2b Windows external watchdog killed and reaped incomplete backup")
                        continue
                    if phase.startswith("fault-backup-"):
                        run(phase, approval, exit_code=76)
                        require((workspace / "backup" / "data-01.bin").is_file()
                                and not (workspace / "backup" / "complete.json").exists(),
                                "fault_backup_incomplete_not_observed")
                        run("verify", zero, exit_code=1)
                        run("restore", zero, zero, exit_code=1)
                        require(not (workspace / "restore").exists(), "fault_backup_created_restore")
                        print("L2b Windows incomplete " + phase + " verified")
                        continue
                    if phase in ("interrupt-publication", "interrupt-after-publication"):
                        before = phase == "interrupt-publication"
                        run(phase, approval, exit_code=74 if before else 75)
                        target = workspace / "backup"
                        require((target / "complete.json.pending").exists() == before
                                and (target / "complete.json").exists() != before,
                                "publication_interruption_not_observed")
                        # A controller must not mint a trusted anchor after an
                        # interrupted worker merely because a file exists.
                        run("verify", zero, exit_code=1)
                        run("restore", zero, zero, exit_code=1)
                        require(not (workspace / "restore").exists(),
                                "unanchored_restore_created")
                        print("L2b Windows interrupted publication refused without external anchor")
                        continue
                    if phase == "interrupt-backup":
                        run(phase, approval, exit_code=73)
                        require((workspace / "backup" / "data-00.bin").is_file()
                                and not (workspace / "backup" / "complete.json").exists(),
                                "interruption_not_observed")
                        run("verify", zero, exit_code=1)
                        run("restore", zero, zero, exit_code=1)
                        require(not (workspace / "restore").exists(), "interrupted_restore_created")
                        incomplete = workspace / "backup" / "data-00.bin"
                        with ExitStack() as check:
                            fd = native.handle(check, incomplete, READ)
                            before = revision(native, fd), read_bytes(native, fd, 1024 * 1024)
                        entries = {p.name for p in (workspace / "backup").iterdir()}
                        run("expire", zero, exit_code=1)
                        run("delete", zero, exit_code=1)
                        with ExitStack() as check:
                            fd = native.handle(check, incomplete, READ)
                            require((revision(native, fd), read_bytes(native, fd, 1024 * 1024)) == before
                                    and {p.name for p in (workspace / "backup").iterdir()} == entries
                                    and not (workspace / "backup" / "complete.json").exists(),
                                    "incomplete_retention_changed")
                        print("L2b Windows incomplete backup refused after abrupt process exit")
                        continue
                    if not boundary:
                        run("backup", zero, exit_code=1)
                        require(not (workspace / "backup").exists(), "wrong_approval_created_output")
                    run("backup", approval)
                    if sacls:
                        require({p: observe_fixture_sacl(native, workspace, "source", p, fd)
                                 for p, fd in sources.items()} == sacls,
                                "full_sacl_changed_during_backup")
                    with ExitStack() as check:
                        expected_record, _ = observe_backup(native, check, workspace, manifest, meta,
                                                           sid=sid, completed=True)
                        anchor = digest(expected_record)
                        completion = native.handle(check, workspace / "backup" / "complete.json", READ)
                        require(read_bytes(native, completion, MAX_RECORD_BYTES) == encode(expected_record),
                                "independent_manifest_mismatch")
                    if not boundary:
                        run("verify", anchor)
                # Independent fixture controller simulates a missing original.
                # All source handles are closed; the worker never moves source.
                (workspace / "source").rename(workspace / "source-offline")
                require(not (workspace / "source").exists(), "source_still_available")
                if prepared:
                    (workspace / "planning").rename(workspace / "planning-offline")
                    require(not (workspace / "planning").exists(), "prepared_plan_still_available")
                run("verify", anchor)
                reviewed = restore_approval(anchor, expected_record)
                if not boundary:
                    run("verify", zero, exit_code=1)
                    run("restore", anchor, zero, exit_code=1)
                    require(not (workspace / "restore").exists(), "wrong_restore_created_output")
                if phase == "destination-denied-restore":
                    deny_destination("restore", anchor, reviewed)
                    require({p.name for p in workspace.iterdir()} == {"backup", "source-offline"},
                            "denied_destination_created_output")
                    run("verify", anchor)
                    with ExitStack() as check:
                        for path, value in known.items():
                            original = workspace / "source-offline" / path
                            handle = native.handle(check, original, READ)
                            require(native.compare_fixture(handle, original, *value) == expected[path]
                                    and metadata(native, handle) == meta[path],
                                    "denied_destination_changed_source")
                    print("L2b Windows native destination creation denied before restore")
                    continue
                if phase == "capacity-restore":
                    fill_capacity_fixture(native, root, sid)
                    run(phase, anchor, reviewed, exit_code=78)
                    require(not (workspace / "restore").exists(), "capacity_created_restore")
                    run("verify", anchor)
                    print("L2b Windows native bounded-volume capacity refusal: restore")
                    continue
                if phase in ("manifest-change", "directory-dacl-change", "data-dacl-change"):
                    target = workspace / "backup"
                    # Only the independent controller mutates synthetic backup artifacts.
                    # DACL faults remove rights/inheritance; never grant a new principal access.
                    if phase == "manifest-change":
                        with (target / "complete.json").open("ab") as altered:
                            altered.write(b" ")
                            altered.flush()
                            os.fsync(altered.fileno())
                    else:
                        directory = phase == "directory-dacl-change"
                        changed = target if directory else target / "data-02.bin"
                        with ExitStack() as mutation:
                            fd = native.handle(mutation, changed, READ_CONTROL | WRITE_DAC,
                                               directory=directory)
                            native.dacl(fd, private_file_dacl(sid) if directory else readonly_dacl(sid))
                    run("verify", anchor, exit_code=1)
                    run("restore", anchor, reviewed, exit_code=1)
                    require(not (workspace / "restore").exists(), "changed_backup_created_restore")
                    print("L2b Windows " + phase + " refused before restore")
                    continue
                if phase == "changed-workspace":
                    other = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-", dir=root))
                    with ExitStack() as check:
                        parent = native.handle(check, other, READ_CONTROL | WRITE_DAC, directory=True)
                        native.dacl(parent, private_dacl(sid))
                        native.require_dacl(parent, private_dacl(sid))
                        require(identity(native, parent) != expected_record["workspace"],
                                "workspace_replacement_identity_unconfirmed")
                        (workspace / "backup").rename(other / "backup")
                        try:
                            verified(native, check, other, anchor, sid)
                        except RuntimeError as exc:
                            require(str(exc) == "manifest_workspace_changed",
                                    "workspace_replacement_refusal_unconfirmed")
                        else:
                            raise RuntimeError("workspace_replacement_not_detected")
                    native.launch(restricted, "verify", other, script=SCRIPT,
                                  args=(anchor,), expected_exit=1)
                    native.launch(restricted, "restore", other, script=SCRIPT,
                                  args=(anchor, reviewed), expected_exit=1)
                    require(not (other / "restore").exists()
                            and not (workspace / "restore").exists()
                            and (other / "backup" / "complete.json").is_file()
                            and (workspace / "source-offline" / "fictional.txt").is_file(),
                            "workspace_replacement_modified_fixture")
                    print("L2b Windows changed workspace identity refused before restore")
                    continue
                if phase == "backup-hardlink":
                    backup_file = workspace / "backup" / "data-02.bin"
                    alias = workspace / "fixture-backup-alias.bin"
                    os.link(backup_file, alias)
                    with ExitStack() as check:
                        try:
                            native.handle(check, backup_file, READ)
                        except RuntimeError as exc:
                            require(str(exc) == "file_profile_unsupported", "backup_alias_refusal_unconfirmed")
                        else:
                            raise RuntimeError("backup_alias_not_detected")
                    run("verify", anchor, exit_code=1)
                    run("restore", anchor, reviewed, exit_code=1)
                    require(not (workspace / "restore").exists()
                            and os.path.samefile(backup_file, alias), "backup_alias_modified")
                    print("L2b Windows backup hardlink refused before restore")
                    continue
                if phase == "restore-junction":
                    # Controller creates only this fixed link in a private generated workspace.
                    # Neither the source-offline tree nor its contents are modified.
                    target = workspace / "restore"
                    original = workspace / "source-offline"
                    env = dict(os.environ, DOCREFACTOR_FIXTURE_LINK=str(target),
                               DOCREFACTOR_FIXTURE_TARGET=str(original))
                    result = subprocess.run(
                        ["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                         "$ErrorActionPreference = 'Stop'; New-Item -ItemType Junction "
                         "-Path $env:DOCREFACTOR_FIXTURE_LINK -Target $env:DOCREFACTOR_FIXTURE_TARGET "
                         "| Out-Null"], env=env, stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL, timeout=15, check=False)
                    require(result.returncode == 0 and bool(target.lstat().st_file_attributes & 0x400)
                            and os.path.samefile(target, original), "restore_junction_fixture_unavailable")
                    run("restore", anchor, reviewed, exit_code=1)
                    with ExitStack() as check:
                        for path, value in known.items():
                            fd = native.handle(check, original / path, READ)
                            require(native.compare_fixture(fd, original / path, *value) == expected[path],
                                    "restore_alias_modified_source")
                    require(bool(target.lstat().st_file_attributes & 0x400)
                            and os.path.samefile(target, original)
                            and not (original / "restored.json").exists(), "restore_alias_modified")
                    run("verify", anchor)
                    print("L2b Windows restore junction to original source refused")
                    continue
                if phase == "state-conflict":
                    target = workspace / "state"
                    target.mkdir()
                    marker = target / "marker.txt"
                    marker.write_bytes(b"fictional state marker")
                    run("verify", anchor, exit_code=1)
                    run("restore", anchor, reviewed, exit_code=1)
                    require(not (workspace / "restore").exists()
                            and marker.read_bytes() == b"fictional state marker"
                            and {p.name for p in target.iterdir()} == {marker.name},
                            "state_conflict_modified")
                    print("L2b Windows state presence refused; marker preserved")
                    continue
                if phase == "target-conflict":
                    target = workspace / "restore"
                    target.mkdir()
                    marker = target / "fixture-marker.txt"
                    marker.write_bytes(b"fictional intervening file")
                    run("restore", anchor, reviewed, exit_code=1)
                    require(marker.read_bytes() == b"fictional intervening file"
                            and {p.name for p in target.iterdir()} == {marker.name},
                            "restore_conflict_modified")
                    run("verify", anchor)
                    print("L2b Windows intervening restore target preserved")
                    continue
                if phase in ("stall-restore", "fault-restore-metadata"):
                    run(phase, anchor, reviewed, watchdog=phase == "stall-restore",
                        exit_code=76 if phase == "fault-restore-metadata" else 0)
                    require((workspace / "restore").is_dir()
                            and not (workspace / "restore" / "restored.json").exists(),
                            "restore_failure_incomplete_not_observed")
                    run("restore", anchor, reviewed, exit_code=1)
                    run("verify", anchor)
                    print("L2b Windows " + phase + " incomplete restore verified")
                    continue
                if phase.startswith("fault-restore-"):
                    run(phase, anchor, reviewed, exit_code=76)
                    require((workspace / "restore" / "fictional.txt").is_file()
                            and not (workspace / "restore" / "restored.json").exists(),
                            "fault_restore_incomplete_not_observed")
                    run("restore", anchor, reviewed, exit_code=1)
                    run("verify", anchor)
                    print("L2b Windows incomplete " + phase + " verified")
                    continue
                if phase in ("interrupt-restore-before-publication", "interrupt-restore-after-publication"):
                    before = phase == "interrupt-restore-before-publication"
                    run(phase, anchor, reviewed, exit_code=74 if before else 75)
                    target = workspace / "restore"
                    require((target / "restored.json.pending").exists() == before
                            and (target / "restored.json").exists() != before,
                            "restore_publication_interruption_not_observed")
                    run("restore", anchor, reviewed, exit_code=1)
                    run("verify", anchor)
                    print("L2b Windows restore publication interrupted; no blind retry: " +
                          ("before" if before else "after"))
                    continue
                if phase == "interrupt-restore":
                    run(phase, anchor, reviewed, exit_code=73)
                    require(not (workspace / "restore" / "restored.json").exists(),
                            "interruption_not_observed")
                    run("restore", anchor, reviewed, exit_code=1)
                    run("verify", anchor)
                    print("L2b Windows incomplete restore refused after abrupt process exit")
                    continue
                run("restore-namespace-locks" if phase == "restore-namespace-locks" else "restore",
                    anchor, reviewed)
                if not boundary:
                    run("restore", anchor, reviewed, exit_code=1)
                retained_restored = {}
                with ExitStack() as check:
                    target = workspace / "restore"
                    directories = tree_dirs(native, check, target, expected_record["workspace"][0],
                                            set(known) | {"restored.json"})
                    for directory in directories.values():
                        native.require_dacl(directory, private_dacl(sid))
                    restored_record = {"version": 2, "backup": anchor, "approval": reviewed,
                                       "restore": identity(native, directories[""]),
                                       "manifest": manifest.digest}
                    completed = native.handle(check, target / "restored.json", READ, SHARE_READ)
                    native.require_dacl(completed, private_file_dacl(sid))
                    raw = read_bytes(native, completed, MAX_RECORD_BYTES)
                    native.streams(target / "restored.json", len(raw))
                    require(raw == encode(restored_record), "independent_restore_record_mismatch")
                    for path, value in known.items():
                        dest = workspace / "restore" / path
                        restored_handle = native.handle(check, dest, READ)
                        actual = native.compare_fixture(restored_handle, dest, *value)
                        retained_restored[path] = actual
                        require(metadata(native, restored_handle) == meta[path], "independent_label_mismatch")
                        before = expected[path]
                        require(actual[0] == before[0] and actual[1:3] != before[1:3]
                                and actual[3:] == before[3:], "independent_restore_mismatch")
                        original = workspace / "source-offline" / path
                        original_handle = native.handle(check, original, READ)
                        require(native.compare_fixture(original_handle, original, *value) == before
                                and metadata(native, original_handle) == meta[path], "source_changed")
                        if sacls:
                            require(observe_fixture_sacl(native, workspace, "restore", path, restored_handle)
                                    == sacls[path]
                                    and observe_fixture_sacl(native, workspace, "source-offline", path,
                                                             original_handle) == sacls[path],
                                    "independent_full_sacl_mismatch")
                run("verify", anchor)
                if phase == "complete":
                    run("expire", anchor, exit_code=1)
                    run("delete", anchor, exit_code=1)
                    run("verify", anchor)
                    with ExitStack() as check:
                        target = workspace / "restore"
                        complete = native.handle(check, target / "restored.json", READ)
                        require(read_bytes(native, complete, MAX_RECORD_BYTES) == encode(restored_record),
                                "retained_restore_record_changed")
                        for path, value in known.items():
                            restored_handle = native.handle(check, target / path, READ)
                            require(native.compare_fixture(restored_handle, target / path, *value) == retained_restored[path]
                                    and metadata(native, restored_handle) == meta[path],
                                    "retained_restore_changed")
                    print("L2b Windows expiration and deletion requests refused; verified copy retained")
                if sacls:
                    print("L2b Windows independent full descriptor: nonempty SACL refused, "
                          "exact empty/absent/null SACL state preserved on " + str(len(sacls)) + " files")
                if phase == "restore-namespace-locks":
                    print("L2b Windows independently reconciled restore after namespace sharing witness")
                    continue
                if prepared:
                    require(not (workspace / "source").exists() and not (workspace / "planning").exists(),
                            "prepared_offline_inputs_recreated")
                    print("L2b Windows generated variable plan backup and offline restoration verified; "
                          "exact bytes, native metadata and full SACL comparison")
                    _PREPARED_CONTROLLER = None
                    os.environ.pop(PREPARED_SEED, None)
                    continue
                if boundary:
                    print("L2b Windows boundary recovery: 32 files, 64 MiB total, 16 MiB per file, source absent")
                else:
                    # Only the normal generated restore reaches this negative case.
                    # Retain the original restored file in a new private sibling.
                    holding = workspace / "mismatch-holding"
                    path = "fictional.txt"
                    data, created, modified = known[path]
                    dest = workspace / "restore" / path
                    with ExitStack() as mutation:
                        create_dir(native, mutation, holding, sid, expected_record["workspace"][0])
                        dest.rename(holding / path)
                        replacement = new_private_file(native, mutation, dest, sid)
                        native.write_fixture(replacement, data, created, modified + 10_000_000)
                        native.dacl(replacement, readonly_dacl(sid))
                    with ExitStack() as check:
                        retained = native.handle(check, holding / path, READ)
                        native.compare_fixture(retained, holding / path, *known[path])
                        changed = native.handle(check, dest, READ)
                        try:
                            native.compare_fixture(changed, dest, *known[path])
                        except RuntimeError as exc:
                            require(str(exc) == "fixture_metadata_changed",
                                    "unexpected_independent_metadata_refusal")
                        else:
                            raise RuntimeError("independent_metadata_mismatch_not_detected")
                    run("verify", anchor)
                    print("L2b Windows independent restored metadata mismatch refused with unchanged bytes")
                    with (workspace / "backup" / "data-02.bin").open("r+b") as output:
                        output.write(b"X")
                        output.flush()
                        os.fsync(output.fileno())
                    run("verify", anchor, exit_code=1)
                    print("L2b Windows multi-file restore with source absent, exact metadata, integrity-label observation, allocation and refusal checks observed")
                    print("L2b Windows full SACL access denied under restricted worker; "
                          "independent controller evidence only")
        if native.observer is not None:
            native.launch(restricted, "loopback-control", workspace,
                          script=SCRIPT.with_name("recovery_ci_windows_observation.py"))


def main() -> int:
    try:
        require(sys.platform == "win32", "windows_required")
        native = Native()
        if len(sys.argv) == 1 or (len(sys.argv) == 2
                                  and sys.argv[1] in {"--capacity-backup", "--capacity-restore"}):
            phase = sys.argv[1][2:] if len(sys.argv) == 2 else None
            if os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1":
                from recovery_ci_windows_observation import Observer

                with Observer() as observer:
                    native.observer = observer
                    parent(native, phase)
            else:
                parent(native, phase)
        elif len(sys.argv) >= 3:
            worker(native, sys.argv[1], Path(sys.argv[2]), sys.argv[3:])
        else:
            raise RuntimeError("invalid_invocation")
        return 0
    except NativeDestinationRefusal:
        print("L2b Windows native destination creation refused", file=sys.stderr)
        return 79
    except NativeCapacityRefusal:
        print("L2b Windows native capacity refusal observed", file=sys.stderr)
        return 78
    except InjectedStreamFailure as exc:
        print("L2b Windows injected stream fault observed: " + str(exc), file=sys.stderr)
        return 76
    except (OSError, ValueError, RuntimeError, AuditError, KeyError, TypeError, IndexError) as exc:
        print("L2b Windows multi-file recovery refused: " +
              (str(exc) if type(exc) is RuntimeError else type(exc).__name__), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

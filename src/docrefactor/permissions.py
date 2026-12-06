"""Native permission observations, not access decisions or ACL equivalence.

Only trusted static copies are supported. Native metadata reads are bounded and
explicit; no descriptor changes, privilege elevation or account lookup.
"""

from __future__ import annotations

import ctypes
import errno
import os
import sqlite3
import stat
import struct
import sys
from pathlib import Path

from .core import AuditError, Config, is_link, plain_directory
from .duplicates import fingerprint, verified_path
from .inventory import _kind, now, select_scan, source_id
from .storage import database

MAX_PAGE = 50
MAX_DESCRIPTOR = 65536
ACL_TAGS = {1: "user_obj", 2: "user", 4: "group_obj", 8: "group", 16: "mask", 32: "other"}


def parse_linux_acl(raw: bytes) -> list[dict[str, object]]:
    if len(raw) < 4 or len(raw) > MAX_DESCRIPTOR or (len(raw) - 4) % 8:
        raise AuditError("invalid_acl_encoding")
    if struct.unpack_from("<I", raw)[0] != 2:
        raise AuditError("unsupported_acl_version")
    result = []
    seen = set()
    for tag, perm, identity in struct.iter_unpack("<HHI", raw[4:]):
        if tag not in ACL_TAGS or perm > 7:
            raise AuditError("invalid_acl_entry")
        named = tag in {2, 8}
        if named == (identity == 0xFFFFFFFF):
            raise AuditError("invalid_acl_identity")
        key = (tag, identity)
        if key in seen:
            raise AuditError("invalid_acl_entry")
        seen.add(key)
        result.append({"tag": ACL_TAGS[tag], "id": identity if named else None,
                       "permissions": perm})
    tags = {tag for tag, _ in seen}
    if not {1, 4, 32} <= tags or (tags & {2, 8} and 16 not in tags):
        raise AuditError("invalid_acl_entry")
    return result


def linux_acl(path: Path, name: str) -> dict[str, object]:
    try:
        raw = os.getxattr(path, name, follow_symlinks=False)
    except OSError as exc:
        if exc.errno == errno.ENODATA:
            return {"status": "not_present", "entries": []}
        if exc.errno in {errno.ENOTSUP, errno.EOPNOTSUPP, errno.ENOSYS}:
            return {"status": "unsupported", "entries": []}
        return {"status": "unavailable", "entries": []}
    return {"status": "observed", "entries": parse_linux_acl(raw)}


def _windows_security_buffer(path: Path):
    """Bounded owner/group/DACL descriptor, never request SACL."""
    from ctypes import wintypes as w

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    get = advapi.GetFileSecurityW
    get.argtypes = [w.LPCWSTR, w.DWORD, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD)]
    get.restype = w.BOOL
    dacl = advapi.GetSecurityDescriptorDacl
    dacl.argtypes = [ctypes.c_void_p, ctypes.POINTER(w.BOOL),
                     ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.BOOL)]
    dacl.restype = w.BOOL
    requested = 0x1 | 0x2 | 0x4
    needed = w.DWORD()
    ctypes.set_last_error(0)
    if get(str(path), requested, None, 0, ctypes.byref(needed)):
        raise AuditError("invalid_security_descriptor")
    if ctypes.get_last_error() != 122:
        raise AuditError("security_descriptor_unavailable")
    if not 0 < needed.value <= MAX_DESCRIPTOR:
        raise AuditError("security_descriptor_limit")
    buffer = ctypes.create_string_buffer(needed.value)
    if not get(str(path), requested, buffer, len(buffer), ctypes.byref(needed)):
        raise AuditError("security_descriptor_unavailable")
    present, defaulted, pointer = w.BOOL(), w.BOOL(), ctypes.c_void_p()
    if not dacl(buffer, ctypes.byref(present), ctypes.byref(pointer), ctypes.byref(defaulted)):
        raise AuditError("invalid_security_descriptor")
    valid = advapi.IsValidSecurityDescriptor
    valid.argtypes = [ctypes.c_void_p]
    valid.restype = w.BOOL
    if not valid(buffer) or not 0 < needed.value <= len(buffer):
        raise AuditError("invalid_security_descriptor")
    state = "absent" if not present.value else "null" if not pointer.value else "present"
    return buffer, state


def windows_descriptor(path: Path) -> dict[str, object]:
    """Get owner, primary group and DACL in SDDL without requesting SACL."""
    from ctypes import wintypes as w

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    buffer, state = _windows_security_buffer(path)
    if state != "present":
        return {"status": "partial", "scheme": "windows_dacl",
                "dacl_state": state, "sddl": None}
    convert = advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes = [ctypes.c_void_p, w.DWORD, w.DWORD,
                        ctypes.POINTER(ctypes.c_void_p), ctypes.POINTER(w.DWORD)]
    convert.restype = w.BOOL
    free = kernel.LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    requested = 0x1 | 0x2 | 0x4
    output, length = ctypes.c_void_p(), w.DWORD()
    if not convert(buffer, 1, requested, ctypes.byref(output), ctypes.byref(length)):
        raise AuditError("security_descriptor_conversion_failed")
    try:
        if not output.value or not 0 < length.value <= MAX_DESCRIPTOR:
            raise AuditError("security_descriptor_limit")
        sddl = ctypes.wstring_at(output.value, length.value).rstrip("\x00")
        return {"status": "observed", "scheme": "windows_dacl",
                "dacl_state": "present", "sddl": sddl}
    finally:
        if output.value:
            free(output)



def windows_dacl_access(paths: tuple[Path, Path, Path]) -> tuple[dict, tuple]:
    """Observe six specific DACL decisions for the primary process token.

    No token attachment, elevation, file-content read or write. The returned
    private comparison material must not leave the preflight call.
    """
    from ctypes import wintypes as w

    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr = ctypes.c_void_p
    handle_ptr = ctypes.POINTER(w.HANDLE)

    def bind(library, name, args, result=w.BOOL):
        fn = getattr(library, name)
        fn.argtypes, fn.restype = args, result
        return fn

    process = bind(kernel, "GetCurrentProcess", [], w.HANDLE)
    thread = bind(kernel, "GetCurrentThread", [], w.HANDLE)
    close = bind(kernel, "CloseHandle", [w.HANDLE])
    open_thread = bind(advapi, "OpenThreadToken", [w.HANDLE, w.DWORD, w.BOOL, handle_ptr])
    open_process = bind(advapi, "OpenProcessToken", [w.HANDLE, w.DWORD, handle_ptr])
    duplicate = bind(advapi, "DuplicateToken", [w.HANDLE, ctypes.c_int, handle_ptr])
    info = bind(advapi, "GetTokenInformation", [w.HANDLE, ctypes.c_int, ptr,
                                               w.DWORD, ctypes.POINTER(w.DWORD)])

    class GenericMapping(ctypes.Structure):
        _fields_ = [(name, w.DWORD) for name in ("read", "write", "execute", "all")]

    access = bind(advapi, "AccessCheck", [ptr, w.HANDLE, w.DWORD, ctypes.POINTER(GenericMapping),
                                         ptr, ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD),
                                         ctypes.POINTER(w.BOOL)])

    def require_primary_context():
        current = w.HANDLE()
        ctypes.set_last_error(0)
        if open_thread(thread(), 0x0008, True, ctypes.byref(current)):
            close(current)
            raise AuditError("thread_impersonation_unsupported")
        if ctypes.get_last_error() != 1008:  # ERROR_NO_TOKEN
            raise AuditError("token_observation_unavailable")

    def statistics(token):
        # TokenStatistics is a fixed structure containing token/modified LUIDs,
        # not pointers. Keep the bounded raw result private for equality checks.
        buffer, size = ctypes.create_string_buffer(256), w.DWORD()
        if not info(token, 10, buffer, len(buffer), ctypes.byref(size)):
            raise AuditError("token_observation_unavailable")
        if not 0 < size.value <= len(buffer):
            raise AuditError("token_observation_unavailable")
        return buffer.raw[:size.value]

    def check(descriptor, token, mask):
        # FILE_GENERIC_READ/WRITE/EXECUTE, FILE_ALL_ACCESS; request specific
        # rights, not GENERIC_* or MAXIMUM_ALLOWED.
        mapping = GenericMapping(0x120089, 0x120116, 0x1200A0, 0x1F01FF)
        privileges = ctypes.create_string_buffer(4096)
        size, granted, allowed = w.DWORD(len(privileges)), w.DWORD(), w.BOOL()
        if not access(descriptor, token, mask, ctypes.byref(mapping), privileges,
                      ctypes.byref(size), ctypes.byref(granted), ctypes.byref(allowed)):
            raise AuditError("dacl_access_unavailable")
        if not 4 <= size.value <= len(privileges):
            raise AuditError("dacl_access_unavailable")
        # A positive observation cannot depend on an exercised privilege.
        privilege_count = struct.unpack_from("<I", privileges.raw)[0]
        return "observed_allowed" if (allowed.value and not privilege_count
                                     and granted.value & mask == mask) else "not_confirmed"

    primary, copied = w.HANDLE(), w.HANDLE()
    require_primary_context()
    if not open_process(process(), 0x0008 | 0x0002, ctypes.byref(primary)):
        raise AuditError("token_observation_unavailable")
    try:
        before = statistics(primary)
        # SecurityIdentification: sufficient for AccessCheck, not impersonation.
        if not duplicate(primary, 1, ctypes.byref(copied)):
            raise AuditError("token_observation_unavailable")
        if statistics(primary) != before:
            raise AuditError("permission_revision_changed")
        descriptors = tuple(_windows_security_buffer(path) for path in paths)
        if any(state != "present" for _, state in descriptors):
            raise AuditError("dacl_access_unavailable")
        leaf, source_parent, target_parent = (buffer for buffer, _ in descriptors)
        observations = {
            "status": "observed", "scheme": "windows_dacl",
            "source_read": check(leaf, copied, 0x0001),
            "source_delete": check(leaf, copied, 0x10000),
            "source_parent_delete_child": check(source_parent, copied, 0x0040),
            "source_parent_traverse": check(source_parent, copied, 0x0020),
            "target_parent_add_file": check(target_parent, copied, 0x0002),
            "target_parent_traverse": check(target_parent, copied, 0x0020),
        }
        require_primary_context()
        if statistics(primary) != before:
            raise AuditError("permission_revision_changed")
        return observations, (before, *(buffer.raw for buffer, _ in descriptors))
    finally:
        if copied:
            close(copied)
        close(primary)


def native_observation(path: Path, info: os.stat_result) -> dict[str, object]:
    if os.name == "nt":
        return windows_descriptor(path)
    if os.name != "posix":
        return {"status": "unsupported", "scheme": "unknown"}
    value = {"scheme": "posix_mode", "uid": info.st_uid, "gid": info.st_gid,
             "mode": stat.S_IMODE(info.st_mode)}
    if sys.platform != "linux" or not hasattr(os, "getxattr"):
        return {**value, "status": "partial", "acl_status": "unsupported"}
    access = linux_acl(path, "system.posix_acl_access")
    default = (linux_acl(path, "system.posix_acl_default") if stat.S_ISDIR(info.st_mode)
               else {"status": "not_applicable", "entries": []})
    complete = all(x["status"] in {"observed", "not_present", "not_applicable"}
                   for x in (access, default))
    return {**value, "scheme": "linux_posix_acl", "status": "observed" if complete else "partial",
            "access_acl": access, "default_acl": default}


def matches_entry(info: os.stat_result, row: sqlite3.Row) -> bool:
    return (
        not is_link(info) and _kind(info) == row["kind"]
        and row["kind"] in {"file", "directory"}
        and info.st_ino != 0 and str(info.st_ino) == row["inode"]
        and str(info.st_dev) == row["device"]
        and stat.S_IMODE(info.st_mode) == row["mode"]
        and info.st_nlink == row["nlink"] and info.st_mtime_ns == row["mtime_ns"]
        and (row["kind"] != "file" or info.st_size == row["size"])
    )


def observed_path(db: sqlite3.Connection, scan_id: str, root: Path,
                  source: str, row: sqlite3.Row) -> Path:
    relative = row["relative_path"]
    if relative == ".":
        plain_directory(root)
        return root
    path = verified_path(db, scan_id, root, source, relative)
    # No crossing device boundaries, including mounted files.
    original = db.execute(
        "SELECT device FROM entries WHERE scan_id=? AND source_id=? AND relative_path='.'",
        (scan_id, source),
    ).fetchone()
    if original is None or original["device"] != row["device"]:
        raise AuditError("mount_boundary")
    return path


def inspect_entry(db: sqlite3.Connection, scan_id: str, root: Path,
                  source: str, row: sqlite3.Row) -> dict[str, object]:
    if row["kind"] not in {"file", "directory"}:
        raise AuditError("unsupported_permission_item")
    path = observed_path(db, scan_id, root, source, row)
    before = path.lstat()
    if not matches_entry(before, row):
        raise AuditError("permission_snapshot_mismatch")
    first = native_observation(path, before)
    # Revalidate identity and native security information; this is not a
    # hostile concurrent-filesystem sandbox or a snapshot of effective rights.
    observed_path(db, scan_id, root, source, row)
    middle = path.lstat()
    if not matches_entry(middle, row) or fingerprint(before) != fingerprint(middle):
        raise AuditError("permission_revision_changed")
    second = native_observation(path, middle)
    observed_path(db, scan_id, root, source, row)
    after = path.lstat()
    if (first != second or not matches_entry(after, row)
            or fingerprint(middle) != fingerprint(after)):
        raise AuditError("permission_revision_changed")
    return first


def permissions(config: Config, *, confirm_inspect: bool = False, root_index: int = 0,
                after: str = "", limit: int = 20, scan_id: str | None = None) -> dict[str, object]:
    if confirm_inspect is not True:
        raise AuditError("explicit_permission_inspection_required")
    if (not 0 <= root_index < len(config.roots) or not 1 <= limit <= MAX_PAGE
            or len(after) > 32768 or "\x00" in after):
        raise AuditError("invalid_permission_page")
    root = config.roots[root_index]
    source = source_id(root)
    with database(config.state, create=False, config=config) as db:
        snapshot = select_scan(db, config, scan_id)
        scan_id = snapshot["id"]
        rows = db.execute(
            "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND relative_path>? "
            "ORDER BY relative_path LIMIT ?", (scan_id, source, after, limit + 1),
        ).fetchall()
        items = []
        partial = snapshot["status"] != "completed"
        for row in rows[:limit]:
            relative = row["relative_path"]
            value = {"item_id": row["item_id"], "path": relative, "kind": row["kind"]}
            try:
                if not config.allows("read", root_index, relative,
                                     directory=row["kind"] == "directory", size=row["size"]):
                    raise AuditError("read_restricted")
                observation = inspect_entry(db, scan_id, root, source, row)
            except AuditError as exc:
                observation = {"status": "unavailable", "reason": str(exc)}
            except OSError:
                observation = {"status": "unavailable", "reason": "permission_metadata_unavailable"}
            if observation["status"] != "observed":
                partial = True
            items.append({**value, "observation": observation})
        return {
            "scan_id": scan_id, "root_index": root_index, "observed_at": now(),
            "status": "partial" if partial else "completed",
            "inventory_status": snapshot["status"], "items": items,
            "next_after": rows[limit - 1]["relative_path"] if len(rows) > limit else None,
            "coverage": "page_only", "effective_access": "not_evaluated",
            "share_permissions": "not_evaluated", "sacl": "not_evaluated",
            "eligible_for_removal": False,
        }

"""Windows fixed-fixture feasibility witness, not a recovery implementation.

The runner creates a private disposable workspace and launches a restricted
child. The parent holds read-sharing-only source handles across the witness.
No source path, credential, privilege grant or product API is accepted.
"""
from __future__ import annotations

import ctypes as c
from collections.abc import Callable
from ctypes import wintypes as w
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack

DATA = b"DocRefactor Windows generated-only recovery witness\n"
NAME = "fictional.txt"
CREATED = 132000000000000000
MODIFIED = 132000000012345678
READ_CONTROL = 0x20000
WRITE_DAC = 0x40000
READ = 0x80000000
WRITE = 0x40000000
SHARE_READ = 1
SHARE_ALL = 7
OPEN_EXISTING = 3
CREATE_NEW = 1
OPEN_REPARSE = 0x00200000
BACKUP_SEMANTICS = 0x02000000
INVALID = c.c_void_p(-1).value


def require(condition: bool, code: str) -> None:
    if not condition:
        raise RuntimeError(code)


def bind(lib: object, name: str, args: list, result: object = w.BOOL) -> object:
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


class FileInfo(c.Structure):
    _fields_ = [
        ("attributes", w.DWORD), ("creation", w.FILETIME), ("access", w.FILETIME),
        ("write", w.FILETIME), ("volume", w.DWORD), ("size_high", w.DWORD),
        ("size_low", w.DWORD), ("links", w.DWORD), ("id_high", w.DWORD), ("id_low", w.DWORD),
    ]


class Startup(c.Structure):
    _fields_ = [
        ("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
        *[(name, w.DWORD) for name in ("x", "y", "xsize", "ysize", "xchars", "ychars", "fill", "flags")],
        ("show", w.WORD), ("reserved_size", w.WORD), ("reserved_data", c.c_void_p),
        ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE),
    ]


class Process(c.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class StreamInfo(c.Structure):
    _fields_ = [("size", c.c_longlong), ("name", w.WCHAR * 296)]


def ft(value: int) -> w.FILETIME:
    return w.FILETIME(value & 0xFFFFFFFF, value >> 32)


def ticks(value: w.FILETIME) -> int:
    return (value.dwHighDateTime << 32) | value.dwLowDateTime


class Native:
    def __init__(self) -> None:
        self.observer = None
        k, a = c.WinDLL("kernel32", use_last_error=True), c.WinDLL("advapi32", use_last_error=True)
        ptr, hp, dp = c.c_void_p, c.POINTER(w.HANDLE), c.POINTER(w.DWORD)
        self.close = bind(k, "CloseHandle", [w.HANDLE])
        self.local_free = bind(k, "LocalFree", [ptr], ptr)
        self.current = bind(k, "GetCurrentProcess", [], w.HANDLE)
        self.open_token = bind(a, "OpenProcessToken", [w.HANDLE, w.DWORD, hp])
        self.token_info = bind(a, "GetTokenInformation", [w.HANDLE, c.c_int, ptr, w.DWORD, dp])
        self.restrict = bind(a, "CreateRestrictedToken", [w.HANDLE, w.DWORD, w.DWORD, ptr,
                                                        w.DWORD, ptr, w.DWORD, ptr, hp])
        self.create_process = bind(a, "CreateProcessAsUserW",
                                   [w.HANDLE, w.LPCWSTR, w.LPWSTR, ptr, ptr, w.BOOL, w.DWORD,
                                    ptr, w.LPCWSTR, c.POINTER(Startup), c.POINTER(Process)])
        self.wait = bind(k, "WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD)
        self.terminate = bind(k, "TerminateProcess", [w.HANDLE, w.UINT])
        self.exit_code = bind(k, "GetExitCodeProcess", [w.HANDLE, dp])
        self.create_file = bind(k, "CreateFileW", [w.LPCWSTR, w.DWORD, w.DWORD, ptr,
                                                  w.DWORD, w.DWORD, w.HANDLE], w.HANDLE)
        self.info = bind(k, "GetFileInformationByHandle", [w.HANDLE, c.POINTER(FileInfo)])
        self.flush = bind(k, "FlushFileBuffers", [w.HANDLE])
        self.read = bind(k, "ReadFile", [w.HANDLE, ptr, w.DWORD, dp, ptr])
        self.write = bind(k, "WriteFile", [w.HANDLE, ptr, w.DWORD, dp, ptr])
        self.set_time = bind(k, "SetFileTime", [w.HANDLE, c.POINTER(w.FILETIME),
                                               c.POINTER(w.FILETIME), c.POINTER(w.FILETIME)])
        self.get_security = bind(a, "GetSecurityInfo", [w.HANDLE, w.DWORD, w.DWORD,
                                                        ptr, ptr, ptr, ptr, c.POINTER(ptr)], w.DWORD)
        self.set_security = bind(a, "SetSecurityInfo", [w.HANDLE, w.DWORD, w.DWORD,
                                                        ptr, ptr, ptr, ptr], w.DWORD)
        self.get_dacl = bind(a, "GetSecurityDescriptorDacl",
                             [ptr, c.POINTER(w.BOOL), c.POINTER(ptr), c.POINTER(w.BOOL)])
        self.get_sacl = bind(a, "GetSecurityDescriptorSacl",
                             [ptr, c.POINTER(w.BOOL), c.POINTER(ptr), c.POINTER(w.BOOL)])
        self.valid_acl = bind(a, "IsValidAcl", [ptr])
        self.get_ace = bind(a, "GetAce", [ptr, w.DWORD, c.POINTER(ptr)])
        self.to_sddl = bind(a, "ConvertSecurityDescriptorToStringSecurityDescriptorW",
                            [ptr, w.DWORD, w.DWORD, c.POINTER(ptr), dp])
        self.from_sddl = bind(a, "ConvertStringSecurityDescriptorToSecurityDescriptorW",
                              [w.LPCWSTR, w.DWORD, c.POINTER(ptr), dp])
        self.sid_string = bind(a, "ConvertSidToStringSidW", [ptr, c.POINTER(ptr)])
        self.first_stream = bind(k, "FindFirstStreamW", [w.LPCWSTR, c.c_int, ptr, w.DWORD], w.HANDLE)
        self.next_stream = bind(k, "FindNextStreamW", [w.HANDLE, ptr])
        self.find_close = bind(k, "FindClose", [w.HANDLE])
        self.drive_type = bind(k, "GetDriveTypeW", [w.LPCWSTR], w.UINT)
        self.volume_info = bind(k, "GetVolumeInformationW", [w.LPCWSTR, w.LPWSTR, w.DWORD,
                                                              dp, dp, dp, w.LPWSTR, w.DWORD])

    def token(self, stack: ExitStack, rights: int = 8) -> w.HANDLE:
        value = w.HANDLE()
        require(bool(self.open_token(self.current(), rights, c.byref(value))), "token_unavailable")
        stack.callback(self.close, value)
        return value

    def token_data(self, token: w.HANDLE, kind: int) -> object:
        size = w.DWORD()
        self.token_info(token, kind, None, 0, c.byref(size))
        require(0 < size.value <= 65536, "token_size")
        buf = c.create_string_buffer(size.value)
        require(bool(self.token_info(token, kind, buf, len(buf), c.byref(size))), "token_info")
        return buf

    def user_sid(self, token: w.HANDLE) -> str:
        data = self.token_data(token, 1)
        sid = c.cast(data, c.POINTER(c.c_void_p))[0]
        text = c.c_void_p()
        require(bool(self.sid_string(sid, c.byref(text))), "sid_conversion")
        try:
            return c.wstring_at(text)
        finally:
            self.local_free(text)

    def non_elevated(self, token: w.HANDLE) -> None:
        elevation = self.token_data(token, 20)
        require(c.cast(elevation, c.POINTER(w.DWORD))[0] == 0, "elevated_worker")
        # DISABLE_MAX_PRIVILEGE retains traverse; no enabled backup/restore/
        # security or take-ownership privilege may be exercised by the witness.
        raw = self.token_data(token, 3)
        count = c.cast(raw, c.POINTER(w.DWORD))[0]
        require(4 + count * 12 <= len(raw), "privilege_layout")
        enabled = 0
        for i in range(count):
            low, high, attrs = (w.DWORD * 3).from_buffer(raw, 4 + 12 * i)
            if attrs & 2:
                require((low, high) == (23, 0), "unexpected_enabled_privilege")
                enabled += 1
        require(enabled <= 1, "unexpected_enabled_privilege")

    def launch(self, token: w.HANDLE, mode: str, workspace: Path, *, script: Path | None = None,
               args: tuple[str, ...] = (), expected_exit: int = 0,
               expect_watchdog: bool = False) -> None:
        require(not expect_watchdog or mode in {"stall-backup", "stall-restore"}, "invalid_watchdog_case")
        argv = [sys.executable, str(script or Path(__file__).resolve()), mode, str(workspace), *args]
        command = c.create_unicode_buffer(subprocess.list2cmdline(argv))
        start, process = Startup(), Process()
        start.cb = c.sizeof(start)
        if self.observer is not None:
            self.observer.before_launch()
        require(bool(self.create_process(token, sys.executable, command, None, None, False,
                                         4 if self.observer is not None else 0,
                                         None, None, c.byref(start), c.byref(process))),
                "restricted_process_unavailable")
        job = None
        primary_error: BaseException | None = None
        try:
            if self.observer is not None:
                job = self.observer.start(process, argv)
            status = self.wait(process.process, 10000 if expect_watchdog else 120000)
            if status != 0:
                # A wait error is not successful watchdog evidence. Always
                # terminate/reap before closing the process handle.
                killed = self.terminate(process.process, 77)
                require(self.wait(process.process, 10000) == 0, "worker_reap_failed")
                result = w.DWORD()
                require(status == 258 and bool(killed)
                        and bool(self.exit_code(process.process, c.byref(result)))
                        and result.value == 77, "worker_termination_unconfirmed")
                require(expect_watchdog, "worker_watchdog")
                return
            result = w.DWORD()
            require(not expect_watchdog and bool(self.exit_code(process.process, c.byref(result)))
                    and result.value == expected_exit, "restricted_worker_failed")
        except BaseException as exc:
            primary_error = exc
            raise
        finally:
            cleanup_failure: BaseException | None = None

            def attempt(action: Callable[[], None]) -> None:
                nonlocal cleanup_failure
                try:
                    action()
                except BaseException as exc:  # noqa: BLE001 - attempt every cleanup action.
                    if cleanup_failure is None:
                        cleanup_failure = exc
                    else:
                        cleanup_failure.add_note("Additional worker cleanup failed: "
                                                 + type(exc).__name__)

            if self.observer is not None:
                def reap_worker() -> None:
                    if self.wait(process.process, 0) != 0:
                        self.terminate(process.process, 90)
                        require(self.wait(process.process, 10000) == 0,
                                "observed_worker_reap_failed")

                attempt(reap_worker)
                if job is not None:
                    attempt(lambda: self.observer.finish(job))
            attempt(lambda: self.close(process.thread))
            attempt(lambda: self.close(process.process))
            if cleanup_failure is not None:
                if primary_error is None:
                    raise cleanup_failure
                detail = (str(cleanup_failure) if isinstance(cleanup_failure, RuntimeError)
                          else type(cleanup_failure).__name__)
                primary_error.add_note("Worker cleanup also failed: " + detail)
                print("L2b Windows worker cleanup also failed: " + detail, file=sys.stderr)

    def handle(self, stack: ExitStack, path: Path, access: int, share: int = SHARE_ALL,
               creation: int = OPEN_EXISTING, *, directory: bool = False) -> int:
        flags = OPEN_REPARSE | (BACKUP_SEMANTICS if directory else 0)
        handle = self.create_file(str(path), access, share, None, creation, flags, None)
        require(handle not in (None, INVALID), "native_open_failed")
        stack.callback(self.close, handle)
        info = self.stat(handle)
        require(not info.attributes & 0x400 and bool(info.attributes & 0x10) == directory,
                "reparse_or_kind_unsupported")
        if not directory:
            require(info.links == 1 and info.attributes in (0x20, 0x80), "file_profile_unsupported")
        return handle

    def stat(self, handle: int) -> FileInfo:
        value = FileInfo()
        require(bool(self.info(handle, c.byref(value))), "native_stat_failed")
        return value

    def descriptor(self, handle: int, flags: int = 7, *, render_flags: int | None = None) -> str:
        value, output, length = c.c_void_p(), c.c_void_p(), w.DWORD()
        require(self.get_security(handle, 1, flags, None, None, None, None, c.byref(value)) == 0,
                "security_descriptor_unavailable")
        try:
            require(bool(self.to_sddl(value, 1, flags if render_flags is None else render_flags,
                                      c.byref(output), c.byref(length))),
                    "descriptor_conversion")
            require(0 < length.value <= 65536, "descriptor_limit")
            return c.wstring_at(output).rstrip("\x00")
        finally:
            if output.value:
                self.local_free(output)
            self.local_free(value)

    def label(self, handle: int) -> str:
        # Request only LABEL_SECURITY_INFORMATION, never the full SACL.
        # A filtered descriptor without an explicit mandatory label is a
        # valid observation; an empty SDDL string is not a conversion error.
        value, acl, present, defaulted = c.c_void_p(), c.c_void_p(), w.BOOL(), w.BOOL()
        require(self.get_security(handle, 1, 0x10, None, None, None, None,
                                  c.byref(value)) == 0 and value.value,
                "integrity_label_unavailable")
        try:
            require(bool(self.get_sacl(value, c.byref(present), c.byref(acl),
                                       c.byref(defaulted))), "integrity_label_unavailable")
            if not present.value or not acl.value:
                return "no-explicit-label"
            require(bool(self.valid_acl(acl)), "integrity_label_acl_invalid")
            header = c.string_at(acl, 8)
            size = int.from_bytes(header[2:4], "little")
            count = int.from_bytes(header[4:6], "little")
            require(8 <= size <= 65535 and count <= 1, "integrity_label_acl_unsupported")
            if not count:
                return "no-explicit-label"
            ace = c.c_void_p()
            require(bool(self.get_ace(acl, 0, c.byref(ace))) and ace.value,
                    "integrity_label_ace_unavailable")
            offset = ace.value - acl.value
            require(8 <= offset <= size - 4, "integrity_label_ace_invalid")
            ace_header = c.string_at(ace, 4)
            ace_size = int.from_bytes(ace_header[2:4], "little")
            require(ace_header[0] == 0x11 and 16 <= ace_size <= size - offset,
                    "integrity_label_ace_unsupported")
            return "explicit-label:" + c.string_at(ace, ace_size).hex()
        finally:
            self.local_free(value)

    def require_dacl(self, handle: int, sddl: str) -> None:
        """Compare protected DACL with a native canonical fixture expectation."""
        value, rendered, length = c.c_void_p(), c.c_void_p(), w.DWORD()
        require(bool(self.from_sddl(sddl, 1, c.byref(value), None)), "expected_dacl_invalid")
        try:
            require(bool(self.to_sddl(value, 1, 4, c.byref(rendered), c.byref(length)))
                    and 0 < length.value <= 65536, "expected_dacl_invalid")
            expected = c.wstring_at(rendered).rstrip("\x00")
            actual = self.descriptor(handle, 4)
            # Auto-inherited control history is not an access ACE. Preserve
            # protected status and all exact native ACEs; do not strip flags
            # from an unprotected descriptor or change the ACE sequence.
            if actual.startswith("D:PAI("):
                actual = "D:P(" + actual[len("D:PAI("):]
            if expected.startswith("D:PAI("):
                expected = "D:P(" + expected[len("D:PAI("):]
            require(expected.startswith("D:P(") and actual == expected,
                    "protected_dacl_changed")
        finally:
            if rendered.value:
                self.local_free(rendered)
            self.local_free(value)

    def dacl(self, handle: int, sddl: str) -> None:
        value, acl, present, defaulted = c.c_void_p(), c.c_void_p(), w.BOOL(), w.BOOL()
        require(bool(self.from_sddl(sddl, 1, c.byref(value), None)), "dacl_conversion")
        try:
            require(bool(self.get_dacl(value, c.byref(present), c.byref(acl), c.byref(defaulted)))
                    and present.value and acl.value, "dacl_missing")
            require(self.set_security(handle, 1, 0x80000004, None, None, acl, None) == 0,
                    "dacl_write_failed")
        finally:
            self.local_free(value)

    def streams(self, path: Path, expected_size: int = len(DATA)) -> None:
        value = StreamInfo()
        found = self.first_stream(str(path), 0, c.byref(value), 0)
        require(found not in (None, INVALID), "stream_enumeration_unavailable")
        try:
            require(value.name == "::$DATA" and value.size == expected_size, "unexpected_stream")
            require(not self.next_stream(found, c.byref(value)) and c.get_last_error() == 38,
                    "additional_stream_or_error")
        finally:
            self.find_close(found)

    def write_fixture(self, handle: int, data: bytes = DATA, created: int = CREATED,
                      modified: int = MODIFIED) -> None:
        for offset in range(0, len(data), 65536):
            piece = data[offset:offset + 65536]
            count = w.DWORD()
            require(bool(self.write(handle, piece, len(piece), c.byref(count), None))
                    and count.value == len(piece), "fixture_short_write")
        creation, modification = ft(created), ft(modified)
        require(bool(self.set_time(handle, c.byref(creation), None, c.byref(modification))),
                "timestamp_write_failed")
        require(bool(self.flush(handle)), "flush_failed")

    def compare_fixture(self, handle: int, path: Path, expected: bytes = DATA,
                        created: int = CREATED, modified: int = MODIFIED) -> tuple:
        for offset in range(0, len(expected), 65536):
            piece = expected[offset:offset + 65536]
            data, count = c.create_string_buffer(len(piece)), w.DWORD()
            require(bool(self.read(handle, data, len(piece), c.byref(count), None))
                    and count.value == len(piece) and data.raw == piece, "fixture_bytes_changed")
        end, count = c.create_string_buffer(1), w.DWORD()
        require(bool(self.read(handle, end, 1, c.byref(count), None))
                and count.value == 0, "fixture_bytes_changed")
        value = self.stat(handle)
        require((value.size_high, value.size_low, ticks(value.creation), ticks(value.write))
                == (0, len(expected), created, modified), "fixture_metadata_changed")
        # Exact owner/group/DACL including protected inheritance. SACL and
        # integrity are deliberately not accepted by this preliminary witness.
        return (value.volume, value.id_high, value.id_low, value.attributes, self.descriptor(handle))


def fixed_workspace(path: Path) -> None:
    root = Path(os.environ["RUNNER_TEMP"]).resolve()
    require(path.parent == root and path.name.startswith("docrefactor-l2b-win-")
            and path.is_dir() and not path.is_symlink()
            and not path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
            "generated_workspace_required")


def worker(native: Native, mode: str, workspace: Path) -> None:
    fixed_workspace(workspace)
    with ExitStack() as stack:
        token = native.token(stack)
        native.non_elevated(token)
        sid = native.user_sid(token)
        readonly = f"D:P(A;;FR;;;{sid})(A;;RC;;;S-1-3-4)"
        source = workspace / "source" / NAME
        if mode == "prepare":
            require(not list(workspace.iterdir()), "workspace_not_empty")
            source.parent.mkdir()
            handle = native.handle(stack, source, READ | WRITE | WRITE_DAC, creation=CREATE_NEW)
            native.write_fixture(handle)
            native.dacl(handle, readonly)
        else:
            require(mode == "probe" and sorted(p.name for p in workspace.iterdir()) == ["source"],
                    "workspace_changed")
            origin = native.handle(stack, source, READ, SHARE_READ)
            expected = native.compare_fixture(origin, source)
            # Verify denial at the native open, not via a mocked access result.
            for access in (WRITE, WRITE_DAC, 0x10000):
                denied = native.create_file(str(source), access, SHARE_ALL, None, OPEN_EXISTING,
                                            OPEN_REPARSE, None)
                if denied not in (None, INVALID):
                    native.close(denied)
                    raise RuntimeError("source_write_open_allowed")
                require(c.get_last_error() in (5, 32), "unexpected_write_denial")
            target = workspace / "metadata-witness"
            target.mkdir()
            dest = target / NAME
            out = native.handle(stack, dest, READ | WRITE | WRITE_DAC, creation=CREATE_NEW)
            native.write_fixture(out)
            native.dacl(out, readonly)
            # Reopen only after closing the writable handle. The stack still
            # owns it, so use a separate read handle with compatible sharing.
            check = native.handle(stack, dest, READ)
            actual = native.compare_fixture(check, dest)
            require(actual[0] == expected[0] and actual[1:3] != expected[1:3]
                    and actual[3:] == expected[3:], "metadata_roundtrip_failed")


def parent(native: Native) -> None:
    with ExitStack() as stack:
        primary = native.token(stack, 0xB)
        sid = native.user_sid(primary)
        root = Path(os.environ["RUNNER_TEMP"]).resolve()
        fs = c.create_unicode_buffer(32)
        require(native.drive_type(root.anchor) == 3 and bool(native.volume_info(
            root.anchor, None, 0, None, None, None, fs, len(fs))) and fs.value == "NTFS",
            "local_ntfs_required")
        workspace = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-", dir=root))
        handle = native.handle(stack, workspace, READ_CONTROL | WRITE_DAC, directory=True)
        native.dacl(handle, f"D:P(A;OICI;FA;;;{sid})")
        restricted = w.HANDLE()
        require(bool(native.restrict(primary, 5, 0, None, 0, None, 0, None, c.byref(restricted))),
                "restricted_token_unavailable")
        stack.callback(native.close, restricted)
        native.non_elevated(restricted)
        native.launch(restricted, "prepare", workspace)
        source = workspace / "source" / NAME
        # Parent retains independently opened source locks across the child.
        native.handle(stack, source.parent, READ_CONTROL, SHARE_READ, directory=True)
        origin = native.handle(stack, source, READ, SHARE_READ)
        expected = native.compare_fixture(origin, source)
        native.launch(restricted, "probe", workspace)
        dest = workspace / "metadata-witness" / NAME
        actual = native.compare_fixture(native.handle(stack, dest, READ), dest)
        require(actual[0] == expected[0] and actual[1:3] != expected[1:3]
                and actual[3:] == expected[3:], "independent_metadata_mismatch")
        after = native.compare_fixture(native.handle(stack, source, READ, SHARE_READ), source)
        require(after == expected, "source_changed")
        print("L2b Windows fixed witness: restricted token, source open denial, exact bytes, owner/group/DACL, attributes and timestamps observed")


def main() -> int:
    try:
        require(sys.platform == "win32", "windows_required")
        native = Native()
        if len(sys.argv) == 1:
            parent(native)
        elif len(sys.argv) == 3 and sys.argv[1] in ("prepare", "probe"):
            worker(native, sys.argv[1], Path(sys.argv[2]))
        else:
            raise RuntimeError("invalid_invocation")
        return 0
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        # Never print native paths, SIDs, descriptors or fixture data.
        print("L2b Windows witness refused: " + (str(exc) if type(exc) is RuntimeError else type(exc).__name__),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

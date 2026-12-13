"""Hosted-only native AppContainer feasibility. Never dispatch recovery.

Only a fresh per-run generated profile and fictional paths are admitted.
No privilege grants, SACL/firewall changes, runtime downloads or external traffic.
The profile and scratch are retained until disposal of the hosted runner.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import os
from pathlib import Path
import secrets
import socket
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack

from generated_recovery_windows_probe import (
    Native, Startup, Process, bind, require, READ_CONTROL, WRITE_DAC,
)


class StartupEx(c.Structure):
    _fields_ = [("startup", Startup), ("attributes", c.c_void_p)]


class SecurityCapabilities(c.Structure):
    _fields_ = [("sid", c.c_void_p), ("capabilities", c.c_void_p),
                ("count", w.DWORD), ("reserved", w.DWORD)]


def compile_probe(root: Path) -> Path:
    vswhere = Path(os.environ["ProgramFiles(x86)"]) / (
        "Microsoft Visual Studio/Installer/vswhere.exe")
    require(vswhere.is_file(), "hosted_compiler_locator_unavailable")
    result = subprocess.run(
        [str(vswhere), "-latest", "-products", "*", "-requires",
         "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
         "-property", "installationPath"],
        check=True, capture_output=True, text=True, timeout=30)
    locations = result.stdout.splitlines()
    require(len(locations) == 1, "hosted_compiler_unavailable")
    vcvars = Path(locations[0]) / "VC/Auxiliary/Build/vcvars64.bat"
    require(vcvars.is_file() and '"' not in str(vcvars) and "%" not in str(vcvars),
            "hosted_compiler_unavailable")
    (root / "probe.c").write_bytes(Path(__file__).with_suffix(".c").read_bytes())
    (root / "compile.cmd").write_text(
        '@echo off\ncall "' + str(vcvars) + '" >nul\n'
        'if errorlevel 1 exit /b 1\n'
        'cl /nologo /W4 /WX /O2 /MT /Fe:probe.exe probe.c ws2_32.lib\n'
        'exit /b %errorlevel%\n', encoding="ascii")
    cmd = Path(os.environ["SystemRoot"]) / "System32/cmd.exe"
    compiled = subprocess.run([str(cmd), "/d", "/c", "compile.cmd"], cwd=root,
                              capture_output=True, timeout=90)
    require(compiled.returncode == 0 and (root / "probe.exe").is_file(),
            "hosted_compile_failed")
    return root / "probe.exe"


def plain_directory(path: Path) -> None:
    require(path.is_absolute() and ".." not in path.parts, "profile_path_invalid")
    for parent in (path, *path.parents):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and not
                info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
                "profile_path_unsupported")


def appcontainer(native: Native, stack: ExitStack) -> tuple[c.c_void_p, str, Path]:
    api = c.WinDLL("userenv", use_last_error=True)
    advapi = c.WinDLL("advapi32", use_last_error=True)
    ole = c.WinDLL("ole32")
    ptr = c.c_void_p
    create = bind(api, "CreateAppContainerProfile",
                  [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, ptr, w.DWORD, c.POINTER(ptr)], c.c_long)
    free = bind(advapi, "FreeSid", [ptr], ptr)
    folder = bind(api, "GetAppContainerFolderPath", [w.LPCWSTR, c.POINTER(ptr)], c.c_long)
    free_folder = bind(ole, "CoTaskMemFree", [ptr], None)
    sid = ptr()
    name = "DocRefactor.Probe." + secrets.token_hex(16)
    # Never reuse an existing profile, even if a collision is improbable.
    require(create(name, name, "Fictional hosted isolation probe", None, 0, c.byref(sid))
            == 0 and bool(sid.value), "appcontainer_profile_creation_unavailable")
    stack.callback(free, sid)
    rendered = ptr()
    require(bool(native.sid_string(sid, c.byref(rendered))), "appcontainer_sid_unavailable")
    try:
        text = c.wstring_at(rendered)
    finally:
        native.local_free(rendered)
    require(text.startswith("S-1-15-2-"), "appcontainer_sid_invalid")
    location = ptr()
    require(folder(text, c.byref(location)) == 0 and bool(location.value),
            "appcontainer_folder_unavailable")
    try:
        path = Path(c.wstring_at(location))
    finally:
        free_folder(location)
    plain_directory(path)
    packages = Path(os.environ["LOCALAPPDATA"]) / "Packages"
    require(path.is_relative_to(packages) and path != packages,
            "appcontainer_folder_scope_unconfirmed")
    return sid, text, path


def token_scope(native: Native, token: w.HANDLE) -> None:
    # Each observation has its own diagnostic. TokenIsAppContainer is a
    # documented nonzero DWORD, TokenCapabilities is TOKEN_GROUPS (first
    # DWORD is GroupCount), and TokenElevation is a TOKEN_ELEVATION DWORD.
    # Do not log capability identities or other token contents.
    for kind, category in ((29, "identity"), (30, "capabilities"), (20, "elevation")):
        raw = native.token_data(token, kind)
        require(len(raw) >= 4, "appcontainer_token_" + category + "_invalid")
        value = c.c_uint32.from_buffer_copy(raw).value
        if kind == 29:
            require(value != 0, "appcontainer_identity_missing")
        elif kind == 30:
            require(value == 0, "appcontainer_capabilities_present")
        else:
            require(value == 0, "appcontainer_elevation_present")


def verify_child_token(native: Native, process: Process, expected_sid: c.c_void_p,
                       stack: ExitStack) -> None:
    token = w.HANDLE()
    require(bool(native.open_token(process.process, 8, c.byref(token))),
            "appcontainer_token_unavailable")
    stack.callback(native.close, token)
    token_scope(native, token)
    raw = native.token_data(token, 31)
    require(len(raw) >= c.sizeof(c.c_void_p), "appcontainer_sid_invalid")
    actual = c.cast(raw, c.POINTER(c.c_void_p))[0]
    equal = bind(c.WinDLL("advapi32"), "EqualSid", [c.c_void_p, c.c_void_p])
    require(bool(actual) and bool(equal(actual, expected_sid)), "appcontainer_sid_changed")
    native.non_elevated(token)


def launch(native: Native, sid: c.c_void_p, args: list[str], cwd: Path) -> None:
    kernel = c.WinDLL("kernel32", use_last_error=True)
    ptr = c.c_void_p
    size_t = c.c_size_t
    init = bind(kernel, "InitializeProcThreadAttributeList",
                [ptr, w.DWORD, w.DWORD, c.POINTER(size_t)])
    update = bind(kernel, "UpdateProcThreadAttribute",
                  [ptr, w.DWORD, size_t, ptr, size_t, ptr, ptr])
    delete = bind(kernel, "DeleteProcThreadAttributeList", [ptr], None)
    create = bind(c.WinDLL("advapi32", use_last_error=True), "CreateProcessAsUserW",
                  [w.HANDLE, w.LPCWSTR, w.LPWSTR, ptr, ptr, w.BOOL, w.DWORD, ptr,
                   w.LPCWSTR, c.POINTER(StartupEx), c.POINTER(Process)])
    resume = bind(kernel, "ResumeThread", [w.HANDLE], w.DWORD)
    size = size_t()
    require(not init(None, 1, 0, c.byref(size)) and c.get_last_error() == 122
            and 0 < size.value <= 65536, "appcontainer_attributes_unavailable")
    memory = c.create_string_buffer(size.value)
    require(bool(init(memory, 1, 0, c.byref(size))), "appcontainer_attributes_unavailable")
    with ExitStack() as stack:
        stack.callback(delete, memory)
        # Reuse the established restricted-worker token contract. Never
        # start from an elevated runner token or enable a missing privilege.
        primary = native.token(stack, 0xB)
        restricted = w.HANDLE()
        require(bool(native.restrict(primary, 5, 0, None, 0, None, 0, None,
                                     c.byref(restricted))), "restricted_token_unavailable")
        stack.callback(native.close, restricted)
        native.non_elevated(restricted)
        capabilities = SecurityCapabilities(sid, None, 0, 0)
        require(bool(update(memory, 0, 0x00020009, c.byref(capabilities),
                            c.sizeof(capabilities), None, None)),
                "appcontainer_capabilities_unavailable")
        startup = StartupEx()
        startup.startup.cb = c.sizeof(startup)
        startup.attributes = c.cast(memory, ptr)
        process = Process()
        command = c.create_unicode_buffer(subprocess.list2cmdline(args))
        # No inherited CI environment (tokens, credentials, repository
        # paths). A fixed system directory and private profile suffice.
        environment = c.create_unicode_buffer("\0".join(
            key + "=" + value for key, value in sorted({
                "SystemRoot": os.environ["SystemRoot"], "WINDIR": os.environ["WINDIR"],
                "TEMP": str(cwd), "TMP": str(cwd),
            }.items(), key=lambda item: item[0].casefold())) + "\0\0")
        require(bool(create(restricted, args[0], command, None, None, False, 0x08080404,
                            environment, str(cwd), c.byref(startup), c.byref(process))),
                "appcontainer_restricted_launch_unavailable")
        stack.callback(native.close, process.process)
        stack.callback(native.close, process.thread)
        try:
            verify_child_token(native, process, sid, stack)
            require(resume(process.thread) == 1, "appcontainer_resume_failed")
            require(native.wait(process.process, 20000) == 0, "appcontainer_watchdog")
            code = w.DWORD()
            require(bool(native.exit_code(process.process, c.byref(code))),
                    "appcontainer_exit_unavailable")
            require(code.value == 0, "appcontainer_native_witness_failed_" + str(code.value))
        finally:
            if native.wait(process.process, 0) != 0:
                native.terminate(process.process, 90)
                require(native.wait(process.process, 10000) == 0, "appcontainer_reap_failed")


def parent() -> None:
    require(sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted",
            "hosted_windows_required")
    require(len(sys.argv) == 1, "unexpected_probe_arguments")
    native = Native()
    with ExitStack() as stack:
        runner_temp = Path(os.environ["RUNNER_TEMP"]).resolve()
        plain_directory(runner_temp)
        root = Path(tempfile.mkdtemp(prefix="docrefactor-appcontainer-", dir=runner_temp))
        sid, package, profile = appcontainer(native, stack)
        user = native.user_sid(native.token(stack))
        # Change only DACLs on the generated scratch and files. Never label a
        # directory manually, grant privileges or widen system/runtime ACLs.
        directory = native.handle(stack, root, READ_CONTROL | WRITE_DAC, 3, directory=True)
        native.dacl(directory, f"D:P(A;;FA;;;{user})(A;;FRFX;;;{package})")
        native.require_dacl(directory, f"D:P(A;;FA;;;{user})(A;;FRFX;;;{package})")
        executable = compile_probe(root)
        source, outside = root / "source.txt", root / "outside.txt"
        forbidden = root / "forbidden-create.bin"
        source.write_bytes(b"fictional source")
        outside.write_bytes(b"fictional outside")
        for path, rights in ((executable, "FRFX"), (source, "FR"), (outside, "")):
            with ExitStack() as handles:
                handle = native.handle(handles, path, READ_CONTROL | WRITE_DAC)
                dacl = f"D:P(A;;FA;;;{user})" + (f"(A;;{rights};;;{package})" if rights else "")
                native.dacl(handle, dacl)
                native.require_dacl(handle, dacl)
        # Native profile storage is intentionally broader than an exact
        # destination sandbox. No SACL changes to manufacture a positive write.
        output = profile / "docrefactor-probe-result.bin"
        require(not os.path.lexists(output) and not os.path.lexists(forbidden),
                "probe_destination_exists")
        # A live loopback endpoint with a positive uncontained connection
        # distinguishes policy denial from an absent listener. No data sent.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(2)
            listener.settimeout(3)
            endpoint = listener.getsockname()
            with socket.create_connection(endpoint, timeout=3):
                with listener.accept()[0]:
                    pass
            launch(native, sid, [str(executable), str(source), str(outside),
                                 str(forbidden), str(output), str(endpoint[1])], profile)
            listener.settimeout(0.2)
            try:
                connection, _ = listener.accept()
            except TimeoutError:
                pass
            else:
                connection.close()
                raise RuntimeError("appcontainer_loopback_connection_observed")
        require(output.read_bytes() == b"fictional output"
                and source.read_bytes() == b"fictional source"
                and outside.read_bytes() == b"fictional outside"
                and not os.path.lexists(forbidden), "appcontainer_independent_evidence_changed")
        print("Windows AppContainer feasibility: zero capabilities, exact package token, "
              "fictional read and profile write, native outside write/read denials and "
              "loopback policy denial with positive control observed")


if __name__ == "__main__":
    try:
        parent()
    except (RuntimeError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        # Never print native paths, SIDs, compiler output or descriptors.
        reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print("Windows AppContainer feasibility blocked: " + reason, file=sys.stderr)
        sys.exit(1)

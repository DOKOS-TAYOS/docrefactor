"""Local generated-only Linux isolation feasibility; never execution authority.

No existing source, workspace or configuration is accepted. A private scratch
fixture is created and removed by the unprivileged parent. The controller
receives capabilities only within a new user namespace; the worker drops them.
Neither the hosted admission rules nor recovery contracts are relaxed.
"""
from __future__ import annotations

import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

TOOLS = ("/usr/bin/setpriv", "/usr/bin/unshare")
STRACE = "/usr/bin/strace"
NAMESPACES = ("user", "mnt", "net")
DATA = b"DocRefactor local isolation witness\n"
TIMEOUT = 20
ENV = {"PATH": "/usr/bin:/bin", "LC_ALL": "C"}

# Fixed snippets executed with isolated Python startup. No user-controlled code,
# shell, environment variables, paths or tool search enter the subprocesses.
WORKER = r'''
import errno, json, os, stat, sys

def require(value):
    if not value:
        raise RuntimeError("worker_isolation_unconfirmed")

path, raw = sys.argv[1:]
expected = json.loads(raw)
require(os.getuid() == os.geteuid() == expected["uid"] != 0)
require(os.getgid() == os.getegid() == expected["gid"])
with open("/proc/self/status", encoding="ascii") as stream:
    fields = dict(line.split(":", 1) for line in stream if ":" in line)
require(all(int(fields[key], 16) == 0 for key in
            ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb")))
require(fields["NoNewPrivs"].strip() == "1")
require(all(os.stat("/proc/self/ns/" + key).st_ino != prior
            for key, prior in expected["namespaces"].items()))
flags = os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK
fd = os.open(path, os.O_RDONLY | flags)
try:
    info = os.fstat(fd)
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    require([info.st_dev, info.st_ino] == expected["file"])
    require(os.read(fd, 128).hex() == expected["data"])
    require(os.fstatvfs(fd).f_flag & os.ST_RDONLY)
finally:
    os.close(fd)
try:
    fd = os.open(path, os.O_WRONLY | flags)
except OSError as exc:
    require(exc.errno == errno.EROFS)
else:
    os.close(fd)
    raise RuntimeError("write_open_not_denied")
print("namespace-probe-ok")
'''

CONTROLLER = r'''
import ctypes, json, os, subprocess, sys

path, raw, worker = sys.argv[1:]
expected = json.loads(raw)
if not (os.getuid() == os.geteuid() == expected["uid"] != 0 and
        all(os.stat("/proc/self/ns/" + key).st_ino != prior
            for key, prior in expected["namespaces"].items())):
    raise RuntimeError("controller_namespace_unconfirmed")
with open("/proc/self/status", encoding="ascii") as stream:
    fields = dict(line.split(":", 1) for line in stream if ":" in line)
if fields["NoNewPrivs"].strip() != "1":
    raise RuntimeError("controller_privilege_boundary_unconfirmed")
source = os.path.dirname(path)
info = os.lstat(source)
if [info.st_dev, info.st_ino] != expected["directory"]:
    raise RuntimeError("fixture_directory_changed")
mount = ctypes.CDLL(None, use_errno=True).mount
mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
                  ctypes.c_ulong, ctypes.c_void_p]
mount.restype = ctypes.c_int
name = os.fsencode(source)
# MS_BIND, then MS_REMOUNT | MS_BIND | MS_RDONLY | MS_NOSUID | MS_NODEV | MS_NOEXEC.
# Mount propagation is private and the namespace is destroyed when the child exits.
if mount(name, name, None, 4096, None) or mount(None, name, None, 4096 | 32 | 15, None):
    raise OSError(ctypes.get_errno(), "fixture_bind_mount_failed")
subprocess.run(["/usr/bin/setpriv", "--bounding-set=-all", "--inh-caps=-all",
                "--ambient-caps=-all", "--no-new-privs", sys.executable,
                "-I", "-S", "-c", worker, path, raw], check=True, timeout=8)
'''


def _trusted_tool(path: str) -> bool:
    try:
        info = os.stat(path)
        return (stat.S_ISREG(info.st_mode) and info.st_uid == 0
                and not info.st_mode & (0o022 | stat.S_ISUID | stat.S_ISGID)
                and os.access(path, os.X_OK))
    except OSError:
        return False


def _unprivileged() -> bool:
    if not (os.getuid() == os.geteuid() != 0 and os.getgid() == os.getegid()):
        return False
    try:
        with open("/proc/self/status", encoding="ascii") as stream:
            raw = stream.read(16385)
        if len(raw) > 16384:
            return False
        fields = dict(line.split(":", 1) for line in raw.splitlines() if ":" in line)
        return all(int(fields[key], 16) == 0 for key in ("CapEff", "CapPrm", "CapAmb"))
    except (OSError, KeyError, ValueError):
        return False


def _probe() -> bool:
    """Observe a real disposable namespace, not a configurable worker."""
    parent = Path("/tmp")
    try:
        info = parent.lstat()
        if not (stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_mode & stat.S_ISVTX):
            return False
        with tempfile.TemporaryDirectory(prefix="docrefactor-local-probe-", dir=parent) as scratch:
            source = Path(scratch) / "source"
            source.mkdir(mode=0o700)
            path = source / "fictional.txt"
            with path.open("xb") as stream:
                stream.write(DATA)
            path.chmod(0o600)
            file_info, dir_info = path.stat(), source.stat()
            expected = {"uid": os.getuid(), "gid": os.getgid(),
                        "namespaces": {key: os.stat("/proc/self/ns/" + key).st_ino for key in NAMESPACES},
                        "file": [file_info.st_dev, file_info.st_ino],
                        "directory": [dir_info.st_dev, dir_info.st_ino], "data": DATA.hex()}
            command = [TOOLS[0], "--no-new-privs", TOOLS[1], "--user",
                       "--map-user=" + str(os.getuid()), "--map-group=" + str(os.getgid()),
                       "--keep-caps", "--mount", "--net", "--propagation", "private",
                       "--fork", "--kill-child", sys.executable, "-I", "-S", "-c", CONTROLLER,
                       str(path), json.dumps(expected), WORKER]
            with subprocess.Popen(command, env=ENV, cwd="/", stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  start_new_session=True) as process:
                try:
                    output, _ = process.communicate(timeout=TIMEOUT)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.communicate()
                    return False
            return (process.returncode == 0 and output == b"namespace-probe-ok\n"
                    and os.path.samestat(path.stat(), file_info) and path.read_bytes() == DATA
                    and not (os.statvfs(source).f_flag & os.ST_RDONLY))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return False


def check() -> dict[str, object]:
    """Bounded feasibility report; positive observations are not admission."""
    result = {"profile_version": 1, "synthetic_only": True, "status": "blocked",
              "platform": "linux" if sys.platform == "linux" else "unsupported",
              "namespace_witness_verified": False, "readonly_write_open_denied": False,
              "worker_capabilities_dropped": False, "worker_no_new_privileges": False,
              "network_namespace_separated": False, "trace_tool_available": False,
              "independent_worker_observation_verified": False, "recovery_verified": False,
              "execution_authorized": False, "existing_source_accepted": False,
              "source_writes": False, "egress_authorized": False}
    blockers = ["local_recovery_contract_unverified", "independent_worker_observation_unverified"]
    if sys.platform != "linux":
        blockers.append("local_native_profile_unsupported")
    else:
        result["trace_tool_available"] = _trusted_tool(STRACE)
        if not result["trace_tool_available"]:
            blockers.append("trace_tool_unavailable")
        if not _unprivileged():
            blockers.append("non_elevated_linux_required")
        elif not all(_trusted_tool(path) for path in TOOLS):
            blockers.append("namespace_tools_unavailable")
        elif not _probe():
            blockers.append("namespace_witness_unconfirmed")
        else:
            for field in ("namespace_witness_verified", "readonly_write_open_denied",
                          "worker_capabilities_dropped", "worker_no_new_privileges",
                          "network_namespace_separated"):
                result[field] = True
            result["status"] = "partial"
    result["blockers"] = blockers
    return result

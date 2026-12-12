"""Strict local strace evidence for a fixed generated witness.

Only an exact single Python invocation and its exit are accepted. Calibration
allows one successful local socket creation, without a connection or payload.
No process arguments, raw trace records or paths are returned to callers.
This is witness evidence, never authority for a recovery worker.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path

MAX_TRACE = 256 * 1024
STRING = r'"(?:\\x[0-9a-f]{2})*"'
EXEC = re.compile(
    r"execve\((" + STRING + r"), (\[(?:" + STRING + r"(?:, " + STRING
    + r")*)?\]), 0x[0-9a-f]+ /\* \d+ vars? \*/\)\s+= 0"
)
PID = re.compile(r"(?:\[pid\s+)?([1-9][0-9]*)\]?\s+(.*)")
EXIT = re.compile(r"\+\+\+ exited with (\d+) \+\+\+")
NUMBER = r"(?:0x[0-9a-f]+|[0-9]+)"
SOCKET = re.compile(r"socket\((" + NUMBER + r"), (" + NUMBER + r"), ("
                    + NUMBER + r")\)\s+= (" + NUMBER + r")")
CONTROL = "import socket; socket.socket(socket.AF_UNIX, socket.SOCK_STREAM).close()"
TRACE_FLAGS = ("-f", "-q", "-xx", "-e", "trace=execve,execveat,%network",
               "-e", "raw=%network", "-s", "8192")


def _decode(value: str) -> bytes:
    return bytes.fromhex(value[1:-1].replace("\\x", ""))


def _number(value: str) -> int:
    return int(value, 16 if value.startswith("0x") else 10)


def verify_trace(raw: bytes, argv: list[str], *, calibration: bool = False,
                 interrupted: bool = False) -> bool:
    """Require the exact exit, or a separately selected SIGKILL fault witness."""
    if calibration and interrupted:
        return False
    if not raw or len(raw) > MAX_TRACE or not raw.endswith(b"\n") or not argv:
        return False
    try:
        lines = raw.decode("ascii").splitlines()
        if len(lines) != (3 if calibration else 2):
            return False
        records = [PID.fullmatch(line.strip()) for line in lines]
        if any(record is None for record in records):
            return False
        if len({record[1] for record in records}) != 1:
            return False
        match = EXEC.fullmatch(records[0][2])
        if match is None:
            return False
        expected = [os.fsencode(arg) for arg in argv]
        actual = [_decode(arg) for arg in re.findall(STRING, match[2])]
        if _decode(match[1]) != expected[0] or actual != expected:
            return False
        if interrupted:
            return records[-1][2] == "+++ killed by SIGKILL +++"
        ended = EXIT.fullmatch(records[-1][2])
        if ended is None or ended[1] != "0":
            return False
        if calibration:
            call = SOCKET.fullmatch(records[1][2])
            if call is None:
                return False
            family, kind, protocol, descriptor = map(_number, call.groups())
            # AF_UNIX, SOCK_STREAM with optional SOCK_CLOEXEC, protocol 0.
            if family != 1 or kind not in {1, 0x80001} or protocol != 0 or descriptor < 0:
                return False
        return True
    except (UnicodeError, ValueError, TypeError, IndexError, OSError):
        return False


def read_trace(path: Path, expected: os.stat_result) -> bytes:
    """Read the exact private trace inode created by the trusted parent."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_nlink != 1
                or before.st_uid != os.geteuid() or stat.S_IMODE(before.st_mode) != 0o600
                or not os.path.samestat(before, expected) or not 0 < before.st_size <= MAX_TRACE):
            raise ValueError("local_trace_scope_invalid")
        with os.fdopen(os.dup(fd), "rb") as stream:
            raw = stream.read(MAX_TRACE + 1)
        after = os.fstat(fd)
        if (len(raw) != before.st_size or after.st_size != before.st_size
                or after.st_mtime_ns != before.st_mtime_ns or after.st_ctime_ns != before.st_ctime_ns
                or not os.path.samestat(path.lstat(), before)):
            raise ValueError("local_trace_changed")
        return raw
    finally:
        os.close(fd)

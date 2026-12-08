"""Independent bounded Linux syscall observation of the fixed CI recovery worker.

Only fixed generated runner workspaces are admitted. Trace exec arguments and
network syscall numbers, never file buffers, environment contents or packets.
The disposable controller retains the private trace; publish no raw evidence.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import stat
import sys

MAX_TRACE = 256 * 1024
SCRIPT = Path(__file__).with_name("generated_recovery_roundtrip.py").resolve()
CHILDREN = {
    "prove-source-change": "source-change-backup",
    "prove-namespace-collision": "namespace-restore-collision",
    "prove-namespace-replacement": "namespace-restore-replacement",
    "watchdog-backup": "stall-backup",
    "watchdog-restore": "stall-restore",
}
EXEC = re.compile(r'^execve\(("(?:[^"\\]|\\.)*"), (\[.*\]), 0x[0-9a-f]+ /\* \d+ vars? \*/\)\s+= 0$')
DIGEST = re.compile(r"[0-9a-f]{64}")
MODE = re.compile(r"[a-z][a-z-]{0,63}")


def require(condition: bool, code: str) -> None:
    if not condition:
        raise RuntimeError(code)


def trace_calls(raw: str) -> list[str]:
    calls = []
    for line in raw.splitlines():
        # -f -o prefixes a PID. Single-process strace formats are accepted
        # only if the actual call is still independently recognizable.
        line = re.sub(r"^(?:\d+\s+|\[pid\s+\d+\]\s+)", "", line).strip()
        if not line or line.startswith(("--- SIG", "+++ killed by SIG", "+++ exited with ")):
            continue
        calls.append(line)
    return calls


def verify_trace(raw: str, expected: list[str], returncode: int) -> int:
    allowed = [expected]
    if expected[2] in CHILDREN:
        allowed.append([*expected[:2], CHILDREN[expected[2]], *expected[3:]])
    actual, pids, exits = [], [], {}
    for line in raw.splitlines():
        if not line.strip():
            continue
        record = re.fullmatch(r"(?:\[pid\s+)?(\d+)\]?\s+(.*)", line)
        require(record is not None, "trace_process_identity_missing")
        pid, call = int(record[1]), record[2].strip()
        if call.startswith("--- SIG"):
            continue
        ended = re.fullmatch(r"\+\+\+ exited with (\d+) \+\+\+", call)
        if ended or call == "+++ killed by SIGKILL +++":
            require(pid in pids and pid not in exits, "unexpected_trace_exit")
            exits[pid] = int(ended[1]) if ended else 137
            continue
        match = EXEC.fullmatch(call)
        require(match is not None, "unexpected_network_or_exec_trace")
        executable, argv = json.loads(match[1]), json.loads(match[2])
        require(executable == expected[0] and pid not in pids, "unexpected_executable")
        require(isinstance(argv, list) and all(isinstance(arg, str) for arg in argv),
                "invalid_exec_arguments")
        actual.append(argv)
        pids.append(pid)
    require(actual == allowed and set(exits) == set(pids)
            and exits[pids[0]] == returncode, "unexpected_exec_arguments_or_exit")
    if len(pids) == 2:
        require(exits[pids[1]] == (137 if expected[2].startswith("watchdog-") else 1),
                "unexpected_child_exit")
    return len(actual)

def read_private(path: Path) -> str:
    info = path.lstat()
    parent = path.parent.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
            and info.st_uid == os.geteuid() and stat.S_IMODE(info.st_mode) == 0o600
            and stat.S_ISDIR(parent.st_mode) and parent.st_uid == os.geteuid()
            and stat.S_IMODE(parent.st_mode) == 0o700
            and path.parent.parent == Path(os.environ["DOCREFACTOR_L2_OBSERVATION_ROOT"]).resolve()
            and path.parent.name.startswith("docrefactor-l2b-observation-")
            and 0 < info.st_size <= MAX_TRACE, "trace_scope_invalid")
    return path.read_text(encoding="ascii")


def main() -> int:
    try:
        require(sys.platform == "linux" and os.environ.get("GITHUB_ACTIONS") == "true"
                and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
                and os.getuid() == os.geteuid() != 0, "observer_hosted_ci_only")
        require(len(sys.argv) >= 3, "observer_arguments_invalid")
        action, trace, *args = sys.argv[1:]
        raw = read_private(Path(trace))
        if action == "calibrate":
            require(not args and any(re.match(r"socket\(", call) for call in trace_calls(raw)),
                    "network_observation_control_missing")
            print("L2b Linux independent network syscall observer calibrated")
        elif action == "verify":
            require(3 <= len(args) <= 5 and args[0].isdigit()
                    and 0 <= int(args[0]) <= 255, "observer_exit_invalid")
            returncode, args = int(args[0]), args[1:]
            require(2 <= len(args) <= 4 and MODE.fullmatch(args[0]) is not None
                    and all(DIGEST.fullmatch(arg) for arg in args[2:]),
                    "observer_arguments_invalid")
            workspace = Path(args[1])
            require(workspace.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
                    and workspace.name.startswith("docrefactor-l2b-"), "observer_scope_invalid")
            verify_trace(raw, [sys.executable, str(SCRIPT), *args], returncode)
        else:
            raise RuntimeError("observer_arguments_invalid")
        return 0
    except (OSError, ValueError, RuntimeError, TypeError, IndexError, KeyError) as exc:
        # Never disclose raw trace strings or decoded command lines.
        print("L2b Linux independent observation refused: " +
              (str(exc) if type(exc) is RuntimeError else type(exc).__name__), file=sys.stderr)
        return 90


if __name__ == "__main__":
    raise SystemExit(main())

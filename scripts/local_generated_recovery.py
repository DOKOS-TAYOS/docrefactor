"""Developer-only local native backup/restore witness, with no source inputs.

Run from a trusted checkout. This controller creates its own fictional fixture,
uses a separate local L2 metadata profile, and traces each fixed worker phase.
It never selects a placement plan, performs a move, or grants product authority.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import signal
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Callable

# Fixed trusted checkout, not a configurable plugin/import path.
REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "local_generated_recovery.py"
if __name__ in {"__main__", "local_generated_controller"}:
    sys.path.insert(0, str(REPO / "src"))
from docrefactor import local_namespace as namespace, local_observation as observation
from docrefactor.generated_recovery_record import digest, generated_fixture_files

PROFILE = "local-linux-l2-mapped-group-v1"
PREFIX = "docrefactor-local-recovery-"
WORKSPACE = "docrefactor-l2b-local"
LIMIT = 16 * 1024 * 1024  # reservation and each trace/output file hard bound
PHASE_TIMEOUT = 30
TOTAL_TIMEOUT = 240
DATA = b"DocRefactor generated-only recovery witness\n"
DIGEST = re.compile(r"[0-9a-f]{64}")
DROP = ["/usr/bin/setpriv", "--bounding-set=-all", "--inh-caps=-all",
        "--ambient-caps=-all", "--no-new-privs"]
BOOT = ("import sys,runpy; p=sys.argv.pop(1); "
        "runpy.run_path(p,run_name='local_generated_controller')['_child'](*sys.argv[1:])")
WORKER = ("import json,sys; root=sys.argv.pop(1); binding=json.loads(sys.argv.pop(1)); "
          "sys.path[:0]=[root+'/src',root+'/scripts']; "
          "from generated_recovery_roundtrip import local_main; "
          "raise SystemExit(local_main(binding))")
CODE_FILES = ("scripts/local_generated_recovery.py", "scripts/generated_recovery_roundtrip.py",
              "scripts/generated_recovery_probe.py", "src/docrefactor/generated_recovery.py",
              "src/docrefactor/generated_recovery_metadata.py",
              "src/docrefactor/generated_recovery_record.py",
              "src/docrefactor/generated_recovery_scope.py",
              "src/docrefactor/local_namespace.py", "src/docrefactor/local_observation.py")


def require(ok: bool, code: str) -> None:
    if not ok:
        raise RuntimeError(code)


def preview() -> dict:
    code = {}
    for name in CODE_FILES:
        with (REPO / name).open("rb") as stream:
            raw = stream.read(1024 * 1024 + 1)
        require(len(raw) <= 1024 * 1024, "controller_code_limit")
        code[name] = hashlib.sha256(raw).hexdigest()
    value = {"profile": PROFILE, "fixture_digest": digest({
        name: hashlib.sha256(data).hexdigest()
        for name, data in generated_fixture_files(DATA).items()}),
        "code_digest": digest(code), "synthetic_only": True, "source_writes": False,
        "execution_authorized": False, "existing_source_accepted": False,
        "egress_authorized": False, "plan_bound": False, "move_verified": False}
    return {**value, "scenario_digest": digest(value), "status": "preview"}


def _sequence(phase: Callable[..., str], readonly: Callable[[], None],
              offline: Callable[[], None]) -> None:
    """Advance only after the previous exact traced phase has succeeded."""
    phase("prepare")
    readonly()
    approval = phase("preview")
    anchor = phase("backup", approval)
    phase("verify-backup", anchor)
    offline()
    phase("verify-backup", anchor)
    restore_approval = phase("restore-preview", anchor)
    phase("restore", anchor, restore_approval)
    phase("check-restored", anchor, restore_approval)
    phase("check-offline-source")
    phase("verify-backup", anchor)


def _observe(root: Path, label: str, argv: list[str], *, calibration: bool = False) -> str:
    """Run one exact non-elevated worker and verify its own private trace."""
    trace = root / (label + ".trace")
    fd = os.open(trace, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    try:
        os.fchmod(fd, 0o600)
        expected = os.fstat(fd)
    finally:
        os.close(fd)
    with (root / (label + ".out")).open("xb") as out:
        os.fchmod(out.fileno(), 0o600)
        result = subprocess.run(
            DROP + [namespace.STRACE, *observation.TRACE_FLAGS, "-o", str(trace), *argv],
            env=namespace.ENV, cwd="/", stdin=subprocess.DEVNULL, stdout=out,
            stderr=subprocess.DEVNULL, timeout=PHASE_TIMEOUT,
        )
        require(result.returncode == 0, "local_phase_" + label)
    require(observation.verify_trace(observation.read_trace(trace, expected), argv,
                                     calibration=calibration), "local_trace_" + label)
    with (root / (label + ".out")).open("rb") as out:
        raw = out.read(4097)
    require(len(raw) <= 4096, "local_worker_output_limit")
    return raw.decode("ascii")


def _controller(root: Path, binding: dict, expected_digest: str) -> None:
    # Namespace-local capabilities are used only by the controller for the
    # fixture's read-only bind. No root privilege in the parent namespace.
    import resource

    info = root.lstat()
    require(root.parent == Path("/tmp") and root.name.startswith(PREFIX)
            and stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700 and not list(root.iterdir())
            and [info.st_dev, info.st_ino] == binding["identity"]
            and os.getuid() == os.geteuid() == binding["uid"] != 0
            and os.getgid() == os.getegid() == binding["gid"]
            and set(binding["namespaces"]) == set(namespace.NAMESPACES)
            and all(os.stat("/proc/self/ns/" + key).st_ino != prior
                    for key, prior in binding["namespaces"].items()),
            "local_controller_binding_invalid")
    with open("/proc/self/status", encoding="ascii") as stream:
        fields = dict(line.split(":", 1) for line in stream if ":" in line)
    require(fields["NoNewPrivs"].strip() == "1", "local_controller_privileges_unconfirmed")
    require(preview()["scenario_digest"] == expected_digest, "local_scenario_changed")
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    workspace = root / WORKSPACE
    workspace.mkdir(mode=0o700)
    python = [sys.executable, "-I", "-S", "-c"]
    require(_observe(root, "calibration", python + [observation.CONTROL],
                     calibration=True) == "", "local_calibration_output")
    raw_binding = json.dumps(binding, sort_keys=True)
    count = 0

    def phase(command: str, *args: str) -> str:
        nonlocal count
        count += 1
        value = _observe(root, f"{count:02d}-{command}",
                         python + [WORKER, str(REPO), raw_binding, command, str(workspace), *args])
        if command in {"preview", "backup", "restore-preview"}:
            require(DIGEST.fullmatch(value.rstrip("\n")) is not None
                    and value.count("\n") == 1 and value.endswith("\n"),
                    "local_phase_digest_invalid")
            return value.rstrip("\n")
        expected = {
            "prepare": "", "verify-backup": "L2b Linux multi-file backup verified\n",
            "restore": "L2b Linux multi-file fixture restored: independent bytes and native metadata matched\n",
            "check-restored": "L2b Linux independent restored record, exact tree and native metadata verified\n",
            "check-offline-source": "",
        }
        require(value == expected[command], "local_phase_output_invalid")
        return ""

    source = workspace / "source"
    offline_source = workspace / "source-offline"
    libc = ctypes.CDLL(None, use_errno=True)
    mount = libc.mount
    mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
                      ctypes.c_ulong, ctypes.c_void_p]
    mount.restype = ctypes.c_int
    umount = libc.umount2
    umount.argtypes = [ctypes.c_char_p, ctypes.c_int]
    umount.restype = ctypes.c_int
    name = os.fsencode(source)
    mounted = False

    def readonly() -> None:
        nonlocal mounted
        require(source.is_dir() and not source.is_symlink(), "local_source_invalid")
        require(mount(name, name, None, 4096, None) == 0, "local_source_bind_failed")
        mounted = True
        require(mount(None, name, None, 4096 | 32 | 15, None) == 0, "local_source_readonly_failed")
        file = source / "fictional.txt"
        info = file.lstat()
        expected = {"uid": binding["uid"], "gid": binding["gid"],
                    "namespaces": binding["namespaces"], "file": [info.st_dev, info.st_ino],
                    "data": DATA.hex()}
        require(_observe(root, "readonly", python + [namespace.WORKER, str(file), json.dumps(expected)])
                == "namespace-probe-ok\n", "local_readonly_witness_failed")

    def offline() -> None:
        nonlocal mounted
        require(mounted and not offline_source.exists(), "local_offline_state_invalid")
        require(umount(name, 0) == 0, "local_source_unmount_failed")
        mounted = False
        # The independent controller simulates a lost source only within its
        # own freshly generated scratch. The worker never renames this tree.
        source.rename(offline_source)
        require(not source.exists() and offline_source.is_dir(), "local_offline_state_invalid")

    try:
        _sequence(phase, readonly, offline)
        require(count == 10 and not source.exists(), "local_recovery_sequence_incomplete")
    finally:
        if mounted:
            require(umount(name, 0) == 0, "local_source_unmount_failed")


def _child(root: str, binding: str, expected_digest: str) -> None:
    try:
        _controller(Path(root), json.loads(binding), expected_digest)
    except (OSError, ValueError, RuntimeError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        # Only fixed categories, never worker trace, paths or metadata.
        code = str(exc) if type(exc) is RuntimeError else "local_native_phase_unconfirmed"
        if re.fullmatch(r"local_[a-z0-9_-]{1,100}", code) is None:
            code = "local_native_phase_unconfirmed"
        print(code, flush=True)
        raise SystemExit(1) from None
    print("local-recovery-verified", flush=True)


def execute(expected_digest: str, *, confirmed: bool = False) -> dict:
    result = preview()
    require(confirmed is True and expected_digest == result["scenario_digest"],
            "local_exact_scenario_confirmation_required")
    result.update(status="blocked", recovery_verified=False,
                  independent_recovery_worker_observation_verified=False,
                  synthetic_fixture_writes=False)
    witness = namespace.check()
    if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
            and witness["namespace_worker_trace_verified"]):
        return {**result, "blockers": ["local_namespace_trace_prerequisite_unconfirmed"]}
    try:
        info = Path("/tmp").lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_mode & stat.S_ISVTX,
                "local_scratch_parent_invalid")
        with tempfile.TemporaryDirectory(prefix=PREFIX, dir="/tmp") as temp:
            root = Path(temp)
            info = root.lstat()
            binding = {"root": str(root), "identity": [info.st_dev, info.st_ino],
                       "namespaces": {key: os.stat("/proc/self/ns/" + key).st_ino
                                      for key in namespace.NAMESPACES},
                       "uid": os.getuid(), "gid": os.getgid()}
            command = [namespace.TOOLS[0], "--no-new-privs", namespace.TOOLS[1],
                       "--user", "--map-user=" + str(os.getuid()), "--map-group=" + str(os.getgid()),
                       "--keep-caps", "--mount", "--net", "--propagation", "private",
                       "--fork", "--kill-child", sys.executable, "-I", "-S", "-c", BOOT,
                       str(SCRIPT), str(root), json.dumps(binding), expected_digest]
            result["synthetic_fixture_writes"] = True
            with subprocess.Popen(command, env=namespace.ENV, cwd="/", stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  start_new_session=True) as process:
                try:
                    output, _ = process.communicate(timeout=TOTAL_TIMEOUT)
                except subprocess.TimeoutExpired:
                    os.killpg(process.pid, signal.SIGKILL)
                    process.communicate()
                    raise RuntimeError("local_recovery_timeout") from None
                if process.returncode != 0 or output != b"local-recovery-verified\n":
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    code = output.decode("ascii", errors="ignore").strip()
                    require(False, code if re.fullmatch(r"local_[a-z0-9_-]{1,100}", code)
                            else "local_native_recovery_unconfirmed")
        return {**result, "status": "verified_generated_recovery", "recovery_verified": True,
                "independent_recovery_worker_observation_verified": True,
                "source_offline_restoration_verified": True, "blockers": ["local_plan_and_move_unverified"]}
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) is RuntimeError else "local_native_recovery_unconfirmed"
        return {**result, "blockers": [code]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-digest")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.confirm or args.scenario_digest is not None:
            result = execute(args.scenario_digest, confirmed=args.confirm)
        else:
            result = preview()
        print(json.dumps(result, sort_keys=True))
        return 1 if result["status"] == "blocked" else 0
    except (OSError, ValueError, RuntimeError):
        print("Local generated recovery refused", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

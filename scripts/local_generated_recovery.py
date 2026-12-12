"""Developer-only local native backup/restore witness, with no source inputs.

Run from a trusted checkout. This controller creates its own fictional fixture,
uses a separate local L2 metadata profile, and traces each fixed worker phase.
An optional separate profile binds one generated manual plan. Neither
profile performs a move or grants product authority.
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
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(REPO / "src"))
from docrefactor import local_namespace as namespace, local_observation as observation
from docrefactor.core import AuditError
from docrefactor.generated_recovery_record import digest, generated_fixture_files

PROFILE = "local-linux-l2-mapped-group-v2"
PLAN_PROFILE = "local-linux-l2-mapped-group-manual-plan-v1"
CAPSULE = "code"
MAX_CODE_FILE = 1024 * 1024
MAX_CODE_TOTAL = 4 * MAX_CODE_FILE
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
              "src/docrefactor/local_namespace.py", "src/docrefactor/local_observation.py",
              "src/docrefactor/__init__.py", "src/docrefactor/core.py",
              "src/docrefactor/bounded_regex.py")
PLAN_FILES = CODE_FILES + tuple("src/docrefactor/" + name + ".py" for name in (
    "generated_plan_binding", "plans", "placement", "versions", "duplicate_retirement",
    "duplicates", "permissions", "query", "inventory", "move_graph", "storage",
    "taxonomy", "analytics", "jobs", "evidence", "extraction", "organization",
    "text_worker", "worker_transport", "linux_text_isolation",
))


def require(ok: bool, code: str) -> None:
    if not ok:
        raise RuntimeError(code)


def _code_revision(info: os.stat_result, *, cross_api: bool = False) -> tuple:
    # Windows 3.12 may report creation time for a path and change time for
    # a handle in st_ctime. Compare explicit birth time across APIs only.
    # Preserve ctime for successive observations using the same API.
    birth = getattr(info, "st_birthtime_ns", None)
    timestamp = birth if cross_api and sys.platform == "win32" and birth is not None else info.st_ctime_ns
    return (info.st_dev, info.st_ino, info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, timestamp, birth)


def _read_code(root: Path, *, planned: bool = False) -> dict[str, bytes]:
    result = {}
    total = 0
    for name in PLAN_FILES if planned else CODE_FILES:
        path = root / name
        before = path.lstat()
        require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_CODE_FILE,
                "local_code_file_invalid")
        with path.open("rb") as stream:
            opened = os.fstat(stream.fileno())
            require(_code_revision(before, cross_api=True) == _code_revision(opened, cross_api=True),
                    "local_code_file_changed")
            raw = stream.read(MAX_CODE_FILE + 1)
            after = os.fstat(stream.fileno())
        require(len(raw) == before.st_size == after.st_size
                and _code_revision(opened) == _code_revision(after)
                and _code_revision(before) == _code_revision(path.lstat()),
                "local_code_file_changed")
        total += len(raw)
        require(total <= MAX_CODE_TOTAL, "local_code_limit")
        result[name] = raw
    return result


def _code_digest(code: dict[str, bytes]) -> str:
    return digest({name: hashlib.sha256(raw).hexdigest() for name, raw in code.items()})


def _capsule_digest(root: Path, *, planned: bool = False) -> str:
    # Fixed tree, no symlink directories or cached/extra module files.
    expected: dict[Path, set[str]] = {}
    for name in PLAN_FILES if planned else CODE_FILES:
        path = Path(name)
        for part in (path, *path.parents):
            if part != Path("."):
                expected.setdefault(part.parent, set()).add(part.name)
    for folder, children in expected.items():
        path = root / folder
        require(stat.S_ISDIR(path.lstat().st_mode), "local_code_directory_invalid")
        with os.scandir(path) as entries:
            names = set()
            for item in entries:
                require(item.name in children, "local_code_extra_entry")
                names.add(item.name)
        require(names == children, "local_code_missing_entry")
    return _code_digest(_read_code(root, planned=planned))


def _stage_code(root: Path, expected_digest: str, *, planned: bool = False) -> Path:
    code = _read_code(REPO, planned=planned)
    require(_code_digest(code) == expected_digest, "local_code_confirmation_changed")
    target = root / CAPSULE
    target.mkdir(mode=0o700)
    for name, raw in code.items():
        path = target / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    require(_capsule_digest(target, planned=planned) == expected_digest, "local_code_capsule_changed")
    return target


def preview(*, source: str | None = None, target: str | None = None) -> dict:
    planned = source is not None or target is not None
    choice = None
    if planned:
        from docrefactor.generated_plan_binding import selection_preview

        choice = selection_preview(source, target)
    value = {"profile": PLAN_PROFILE if planned else PROFILE, "fixture_digest": digest({
        name: hashlib.sha256(data).hexdigest()
        for name, data in generated_fixture_files(DATA).items()}),
        "code_digest": _code_digest(_read_code(REPO, planned=planned)), "synthetic_only": True, "source_writes": False,
        "execution_authorized": False, "existing_source_accepted": False,
        "egress_authorized": False, "plan_bound": False, "move_verified": False}
    if choice is not None:
        value["selection"] = choice
    return {**value, "scenario_digest": digest(value), "status": "preview"}


def _sequence(phase: Callable[..., str], readonly: Callable[[], None],
              offline: Callable[[], None], *, planned: bool = False) -> None:
    """Advance only after the previous exact traced phase has succeeded."""
    phase("prepare")
    readonly()
    if planned:
        phase("prepare-plan")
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


def _controller(root: Path, binding: dict, expected_digest: str) -> str | None:
    # Namespace-local capabilities are used only by the controller for the
    # fixture's read-only bind. No root privilege in the parent namespace.
    import resource

    info = root.lstat()
    require(root.parent == Path("/tmp") and root.name.startswith(PREFIX)
            and stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700 and set(root.iterdir()) == {root / CAPSULE}
            and REPO == root / CAPSULE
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
    choice = binding.get("plan")
    planned = "plan" in binding
    if planned:
        require(type(choice) is dict and set(choice) == {
            "source", "target", "selection_digest", "revision_digest"}
            and choice["revision_digest"] is None, "local_plan_binding_invalid")
        scenario = preview(source=choice["source"], target=choice["target"])
        require(scenario["selection"]["selection_digest"] == choice["selection_digest"],
                "local_plan_selection_changed")
    else:
        scenario = preview()
    require(scenario["scenario_digest"] == expected_digest, "local_scenario_changed")
    require(_capsule_digest(REPO, planned=planned) == scenario["code_digest"], "local_code_capsule_changed")
    resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
    workspace = root / WORKSPACE
    workspace.mkdir(mode=0o700)
    python = [sys.executable, "-I", "-S", "-B", "-c"]
    require(_observe(root, "calibration", python + [observation.CONTROL],
                     calibration=True) == "", "local_calibration_output")
    count = 0

    def phase(command: str, *args: str) -> str:
        nonlocal count
        count += 1
        require(bool(os.statvfs(REPO).f_flag & os.ST_RDONLY), "local_code_not_readonly")
        require(_capsule_digest(REPO, planned=planned) == scenario["code_digest"], "local_code_capsule_changed")
        raw_binding = json.dumps(binding, sort_keys=True)
        value = _observe(root, f"{count:02d}-{command}",
                         python + [WORKER, str(REPO), raw_binding, command, str(workspace), *args])
        require(_capsule_digest(REPO, planned=planned) == scenario["code_digest"], "local_code_capsule_changed")
        if command in {"prepare-plan", "preview", "backup", "restore-preview"}:
            require(DIGEST.fullmatch(value.rstrip("\n")) is not None
                    and value.count("\n") == 1 and value.endswith("\n"),
                    "local_phase_digest_invalid")
            observed = value.rstrip("\n")
            if command == "prepare-plan":
                require(planned and choice["revision_digest"] is None, "local_plan_revision_unexpected")
                choice["revision_digest"] = observed
            return observed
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

    capsule_name = os.fsencode(REPO)
    require(mount(capsule_name, capsule_name, None, 4096, None) == 0, "local_code_bind_failed")
    try:
        require(mount(None, capsule_name, None, 4096 | 32 | 15, None) == 0
                and bool(os.statvfs(REPO).f_flag & os.ST_RDONLY), "local_code_readonly_failed")
        _sequence(phase, readonly, offline, planned=planned)
        require(count == (11 if planned else 10) and not source.exists(),
                "local_recovery_sequence_incomplete")
        require(set(workspace.iterdir()) == {workspace / name for name in
                ("backup", "restore", "source-offline", *(("planning",) if planned else ()))},
                "local_recovery_workspace_changed")
    finally:
        try:
            if mounted:
                require(umount(name, 0) == 0, "local_source_unmount_failed")
        finally:
            require(umount(capsule_name, 0) == 0, "local_code_unmount_failed")
    return choice["revision_digest"] if planned else None


def _child(root: str, binding: str, expected_digest: str) -> None:
    try:
        revision = _controller(Path(root), json.loads(binding), expected_digest)
    except (OSError, ValueError, RuntimeError, AuditError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        # Only fixed categories, never worker trace, paths or metadata.
        code = str(exc) if type(exc) is RuntimeError else "local_native_phase_unconfirmed"
        if re.fullmatch(r"local_[a-z0-9_-]{1,100}", code) is None:
            code = "local_native_phase_unconfirmed"
        print(code, flush=True)
        raise SystemExit(1) from None
    print("local-recovery-verified" if revision is None else "local-plan-recovery-verified " + revision,
          flush=True)


def execute(expected_digest: str, *, confirmed: bool = False,
            source: str | None = None, target: str | None = None) -> dict:
    result = preview(source=source, target=target)
    planned = "selection" in result
    revision = None
    require(confirmed is True and expected_digest == result["scenario_digest"],
            "local_exact_scenario_confirmation_required")
    result.update(status="blocked", recovery_verified=False,
                  independent_recovery_worker_observation_verified=False,
                  synthetic_fixture_writes=False)
    witness = namespace.check()
    if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
            and witness["namespace_worker_trace_verified"]):
        return {**result, "blockers": ["local_namespace_trace_prerequisite_unconfirmed"],
                "namespace_blockers": witness.get("blockers", [])}
    try:
        info = Path("/tmp").lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and info.st_mode & stat.S_ISVTX,
                "local_scratch_parent_invalid")
        with tempfile.TemporaryDirectory(prefix=PREFIX, dir="/tmp") as temp:
            root = Path(temp)
            capsule = _stage_code(root, result["code_digest"], planned=planned)
            info = root.lstat()
            binding = {"root": str(root), "identity": [info.st_dev, info.st_ino],
                       "namespaces": {key: os.stat("/proc/self/ns/" + key).st_ino
                                      for key in namespace.NAMESPACES},
                       "uid": os.getuid(), "gid": os.getgid()}
            if planned:
                binding["plan"] = {"source": source, "target": target,
                                   "selection_digest": result["selection"]["selection_digest"],
                                   "revision_digest": None}
            command = [namespace.TOOLS[0], "--no-new-privs", namespace.TOOLS[1],
                       "--user", "--map-user=" + str(os.getuid()), "--map-group=" + str(os.getgid()),
                       "--keep-caps", "--mount", "--net", "--propagation", "private",
                       "--fork", "--kill-child", sys.executable, "-I", "-S", "-B", "-c", BOOT,
                       str(capsule / "scripts" / SCRIPT.name), str(root), json.dumps(binding), expected_digest]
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
                marker = re.fullmatch(rb"local-plan-recovery-verified ([0-9a-f]{64})\n", output) if planned else None
                if process.returncode != 0 or (marker is None if planned else output != b"local-recovery-verified\n"):
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    code = output.decode("ascii", errors="ignore").strip()
                    require(False, code if re.fullmatch(r"local_[a-z0-9_-]{1,100}", code)
                            else "local_native_recovery_unconfirmed")
                if marker is not None:
                    revision = marker[1].decode("ascii")
            require(_capsule_digest(capsule, planned=planned) == result["code_digest"], "local_code_capsule_changed")
        return {**result, "status": "verified_generated_recovery", "recovery_verified": True,
                "independent_recovery_worker_observation_verified": True,
                "source_offline_restoration_verified": True, "plan_bound": planned,
                **({"plan_revision_digest": revision} if planned else {}),
                "blockers": ["local_move_unverified" if planned else "local_plan_and_move_unverified"]}
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) is RuntimeError else "local_native_recovery_unconfirmed"
        return {**result, "blockers": [code]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-digest")
    parser.add_argument("--generated-source", help="fixed fictional relative filename only")
    parser.add_argument("--generated-target", help="fixed fictional relative destination only")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.confirm or args.scenario_digest is not None:
            result = execute(args.scenario_digest, confirmed=args.confirm,
                             source=args.generated_source, target=args.generated_target)
        else:
            result = preview(source=args.generated_source, target=args.generated_target)
        print(json.dumps(result, sort_keys=True))
        return 1 if result["status"] == "blocked" else 0
    except (OSError, ValueError, RuntimeError, AuditError):
        print("Local generated recovery refused", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

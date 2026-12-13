"""Developer-only local native backup/restore witness, with no source inputs.

Run from a trusted checkout. This controller creates its own fictional fixture,
uses a separate local L2 metadata profile, and traces each fixed worker phase.
An explicit separate generated-only move profile operates on the restored copy.
No external source or product authority is accepted.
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
from docrefactor.generated_recovery_record import digest, generated_fixture_files

PROFILE = "local-linux-l2-mapped-group-v2"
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


PLAN_CODE_FILES = CODE_FILES + ("scripts/local_generated_plan.py", *(
    "src/docrefactor/" + name + ".py" for name in (
        "generated_plan_binding", "plans", "placement", "inventory", "storage",
        "duplicate_retirement", "versions", "duplicates", "permissions", "query",
        "move_graph", "taxonomy", "analytics", "evidence", "organization",
        "extraction", "text_worker", "worker_transport", "linux_text_isolation", "jobs",
    )
))
PLAN_PROFILE = "local-linux-l2-manual-plan-v1"
MOVE_PROFILE = "local-linux-restored-copy-move-v1"
INTERRUPT_PROFILE = "local-linux-restored-copy-interruption-v1"
INTERRUPT_POINTS = ("intent", "forward", "inverse")
BATCH_INTERRUPT_POINTS = ("intent", "forward", "forward-last", "inverse", "inverse-last")
MOVE_CODE_FILES = PLAN_CODE_FILES + ("scripts/local_generated_move.py",)


def _selection(source: str | None, target: str | None, *, batch: bool = False,
               origin_plan_digest: str | None = None) -> dict | None:
    if source is None and target is None:
        return None
    require(source is not None and target is not None, "local_plan_selection_required")
    from docrefactor.core import AuditError
    from docrefactor.generated_plan_binding import selection_preview

    try:
        return selection_preview(source, target, batch=batch, origin_plan_digest=origin_plan_digest)
    except AuditError as exc:
        raise RuntimeError("local_plan_selection_invalid") from exc


def _code_files(selection: dict | None, move: bool = False) -> tuple[str, ...]:
    return MOVE_CODE_FILES if move else PLAN_CODE_FILES if selection is not None else CODE_FILES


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


def _read_code(root: Path, code_files: tuple[str, ...] = CODE_FILES) -> dict[str, bytes]:
    result = {}
    total = 0
    for name in code_files:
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


def _capsule_digest(root: Path, code_files: tuple[str, ...] = CODE_FILES) -> str:
    # Fixed tree, no symlink directories or cached/extra module files.
    expected: dict[Path, set[str]] = {}
    for name in code_files:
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
    return _code_digest(_read_code(root, code_files))


def _stage_code(root: Path, expected_digest: str,
                code_files: tuple[str, ...] = CODE_FILES) -> Path:
    code = _read_code(REPO, code_files)
    require(_code_digest(code) == expected_digest, "local_code_confirmation_changed")
    target = root / CAPSULE
    target.mkdir(mode=0o700)
    for name, raw in code.items():
        path = target / name
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(raw)
    require(_capsule_digest(target, code_files) == expected_digest, "local_code_capsule_changed")
    return target


def preview(*, source: str | None = None, target: str | None = None, move: bool = False,
            interrupt: str | None = None, batch: bool = False,
            origin_plan_digest: str | None = None) -> dict:
    require(type(batch) is bool and (not batch or
            (move and (interrupt is None or interrupt in BATCH_INTERRUPT_POINTS))),
            "local_batch_selection_invalid")
    require(origin_plan_digest is None or
            (move is True and not batch and interrupt is None and source is not None and target is not None),
            "local_origin_plan_invalid")
    selection = _selection(source, target, batch=batch, origin_plan_digest=origin_plan_digest)
    require(type(move) is bool and (not move or origin_plan_digest is not None or (source, target) ==
            ("fictional.txt", "nested/fictional.txt")), "local_move_selection_invalid")
    require(interrupt is None or (move and interrupt in
            (BATCH_INTERRUPT_POINTS if batch else INTERRUPT_POINTS)),
            "local_interrupt_selection_invalid")
    value = {"profile": "local-linux-restored-copy-batch-v1" if batch else
             INTERRUPT_PROFILE if interrupt else MOVE_PROFILE if move else
             PLAN_PROFILE if selection is not None else PROFILE, "fixture_digest": digest({
        name: hashlib.sha256(data).hexdigest()
        for name, data in generated_fixture_files(DATA).items()}),
        "code_digest": _code_digest(_read_code(REPO, _code_files(selection, move))), "synthetic_only": True, "source_writes": False,
        "execution_authorized": False, "existing_source_accepted": False,
        "egress_authorized": False, "plan_bound": False, "move_verified": False}
    if selection is not None:
        value["selection"] = selection
    if move:
        value["generated_restored_copy_move"] = True
        value["inverse_verified"] = False
    if batch:
        value.update(batch_verified=False, partial_batch_rollback_verified=False)
    if interrupt is not None:
        value.update(interrupt_at=interrupt, abrupt_interruption_verified=False,
                     restart_reconciliation_verified=False)
    return {**value, "scenario_digest": digest(value), "status": "preview"}


def _sequence(phase: Callable[..., str], readonly: Callable[[], None],
              offline: Callable[[], None], *,
              prepare_plan: Callable[[], None] | None = None,
              after_recovery: Callable[[str], None] | None = None) -> None:
    """Advance only after the previous exact traced phase has succeeded."""
    phase("prepare")
    readonly()
    if prepare_plan is not None:
        prepare_plan()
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
    if after_recovery is not None:
        after_recovery(anchor)


def _move_sequence(phase: Callable[..., str], anchor: str) -> None:
    approval = phase("move-review", anchor)
    phase("move-forward", anchor, approval)
    phase("move-check-forward", anchor, approval)
    phase("move-inverse", anchor, approval)
    phase("move-check-inverse", anchor, approval)
    phase("move-inverse", anchor, approval)
    phase("move-check-inverse", anchor, approval)


def _interrupt_sequence(phase: Callable[..., str], anchor: str, point: str,
                        *, batch: bool = False) -> None:
    require(point in (BATCH_INTERRUPT_POINTS if batch else INTERRUPT_POINTS),
            "local_interrupt_selection_invalid")
    approval = phase("move-review", anchor)
    inverse_fault = point in {"inverse", "inverse-last"}
    if inverse_fault:
        phase("move-forward", anchor, approval)
        phase("move-check-forward", anchor, approval)
    phase("move-interrupt-" + point, anchor, approval)
    partial = batch and point in {"forward", "inverse"}
    observed = ("move-check-prefix" if partial else
                "move-check-forward" if point in {"forward", "forward-last"} else
                "move-check-inverse")
    phase(observed, anchor, approval)
    if not inverse_fault or partial:
        phase("move-inverse", anchor, approval)
        phase("move-check-inverse", anchor, approval)
    phase("move-inverse", anchor, approval)
    phase("move-check-inverse", anchor, approval)


def _observe(root: Path, label: str, argv: list[str], *, calibration: bool = False,
             interrupted: bool = False) -> str:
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
        require(result.returncode == (-signal.SIGKILL if interrupted else 0), "local_phase_" + label)
    require(observation.verify_trace(observation.read_trace(trace, expected), argv,
                                     calibration=calibration, interrupted=interrupted), "local_trace_" + label)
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
    selection = binding.get("plan_selection")
    move = binding.get("move_profile", False)
    interrupt = binding.get("interrupt_at")
    batch = selection is not None and "moves" in selection
    scenario = preview(move=move, interrupt=interrupt, batch=batch,
                       origin_plan_digest=selection.get("origin_plan_digest") if selection else None, **({"source": selection["source_path"], "target": selection["target_path"]}
                                    if selection is not None else {}))
    require(scenario.get("selection") == selection and "plan_revision" not in binding,
            "local_plan_scenario_changed")
    require(scenario["scenario_digest"] == expected_digest, "local_scenario_changed")
    code_files = _code_files(selection, move)
    require(_capsule_digest(REPO, code_files) == scenario["code_digest"], "local_code_capsule_changed")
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
        require(_capsule_digest(REPO, code_files) == scenario["code_digest"], "local_code_capsule_changed")
        value = _observe(root, f"{count:02d}-{command}",
                         python + [WORKER, str(REPO), json.dumps(binding, sort_keys=True),
                                   command, str(workspace), *args],
                         interrupted=interrupt is not None and command == "move-interrupt-" + interrupt)
        require(_capsule_digest(REPO, code_files) == scenario["code_digest"], "local_code_capsule_changed")
        if command in {"prepare-plan", "preview", "backup", "restore-preview", "move-review"}:
            require(DIGEST.fullmatch(value.rstrip("\n")) is not None
                    and value.count("\n") == 1 and value.endswith("\n"),
                    "local_phase_digest_invalid")
            return value.rstrip("\n")
        expected = {
            "prepare": "", "verify-backup": "L2b Linux multi-file backup verified\n",
            "restore": "L2b Linux multi-file fixture restored: independent bytes and native metadata matched\n",
            "check-restored": "L2b Linux independent restored record, exact tree and native metadata verified\n",
            "check-offline-source": "",
            "move-forward": "", "move-check-forward": "",
            "move-inverse": "", "move-check-inverse": "", "move-check-prefix": "",
        }
        if interrupt is not None:
            expected["move-interrupt-" + interrupt] = ""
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

    def prepare_plan() -> None:
        # The controller accepts only the digest produced by the separately
        # traced synthetic draft phase, under the exact confirmed selection.
        # This is not human approval of a product plan or permission to move.
        binding["plan_revision"] = phase("prepare-plan")

    capsule_name = os.fsencode(REPO)
    require(mount(capsule_name, capsule_name, None, 4096, None) == 0, "local_code_bind_failed")
    try:
        require(mount(None, capsule_name, None, 4096 | 32 | 15, None) == 0
                and bool(os.statvfs(REPO).f_flag & os.ST_RDONLY), "local_code_readonly_failed")
        _sequence(phase, readonly, offline, prepare_plan=prepare_plan if selection is not None else None,
                  after_recovery=(lambda anchor: _interrupt_sequence(phase, anchor, interrupt, batch=batch))
                  if interrupt else (lambda anchor: _move_sequence(phase, anchor)) if move else None)
        require(count == (20 if batch and interrupt == "inverse" else
                          18 if move else 11 if selection is not None else 10) and not source.exists(),
                "local_recovery_sequence_incomplete")
    finally:
        try:
            if mounted:
                require(umount(name, 0) == 0, "local_source_unmount_failed")
        finally:
            require(umount(capsule_name, 0) == 0, "local_code_unmount_failed")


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
    settings = json.loads(binding)
    print("local-interruption-verified" if settings.get("interrupt_at") else
          "local-move-inverse-verified" if settings.get("move_profile") else
          "local-recovery-verified", flush=True)


def execute(expected_digest: str, *, confirmed: bool = False,
            source: str | None = None, target: str | None = None, move: bool = False,
            interrupt: str | None = None, batch: bool = False,
            origin_plan_digest: str | None = None) -> dict:
    result = preview(source=source, target=target, move=move, interrupt=interrupt, batch=batch,
                     origin_plan_digest=origin_plan_digest)
    selection = result.get("selection")
    code_files = _code_files(selection, move)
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
            capsule = _stage_code(root, result["code_digest"], code_files)
            info = root.lstat()
            binding = {"root": str(root), "identity": [info.st_dev, info.st_ino],
                       "namespaces": {key: os.stat("/proc/self/ns/" + key).st_ino
                                      for key in namespace.NAMESPACES},
                       "uid": os.getuid(), "gid": os.getgid()}
            if selection is not None:
                binding["plan_selection"] = selection
            if move:
                binding["move_profile"] = True
            if interrupt is not None:
                binding["interrupt_at"] = interrupt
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
                expected_output = (b"local-interruption-verified\n" if interrupt else
                                   b"local-move-inverse-verified\n" if move else b"local-recovery-verified\n")
                if process.returncode != 0 or output != expected_output:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    code = output.decode("ascii", errors="ignore").strip()
                    require(False, code if re.fullmatch(r"local_[a-z0-9_-]{1,100}", code)
                            else "local_native_recovery_unconfirmed")
            require(_capsule_digest(capsule, code_files) == result["code_digest"], "local_code_capsule_changed")
        if batch:
            full_batch = interrupt not in {"intent", "forward"}
            return {**result, "status": "verified_generated_batch_rollback" if interrupt else
                    "verified_generated_batch_inverse", "recovery_verified": True,
                    "independent_recovery_worker_observation_verified": True,
                    "source_offline_restoration_verified": True, "plan_bound": True,
                    "move_verified": full_batch, "inverse_verified": interrupt != "intent",
                    "batch_verified": full_batch,
                    "partial_batch_rollback_verified": interrupt in {"forward", "inverse"},
                    **({"abrupt_interruption_verified": True,
                        "restart_reconciliation_verified": True} if interrupt else {}),
                    "blockers": ["local_batch_other_cases_unverified",
                                 "local_general_execution_unverified"]}
        if interrupt is not None:
            return {**result, "status": "verified_generated_interruption", "recovery_verified": True,
                    "independent_recovery_worker_observation_verified": True,
                    "source_offline_restoration_verified": True, "plan_bound": True,
                    "move_verified": interrupt != "intent", "inverse_verified": interrupt != "intent",
                    "abrupt_interruption_verified": True, "restart_reconciliation_verified": True,
                    "blockers": ["local_other_interruption_cases_unverified",
                                 "local_multi_operation_unverified"]}
        if move:
            return {**result, "status": "verified_generated_move_inverse", "recovery_verified": True,
                    "independent_recovery_worker_observation_verified": True,
                    "source_offline_restoration_verified": True, "plan_bound": True,
                    "move_verified": True, "inverse_verified": True,
                    "blockers": ["local_abrupt_interruption_unverified"]}
        return {**result, "status": "verified_generated_recovery", "recovery_verified": True,
                "independent_recovery_worker_observation_verified": True,
                "source_offline_restoration_verified": True,
                "plan_bound": selection is not None,
                "blockers": ["local_move_unverified" if selection is not None else "local_plan_and_move_unverified"]}
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        code = str(exc) if type(exc) is RuntimeError else "local_native_recovery_unconfirmed"
        return {**result, "blockers": [code]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario-digest")
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--plan-source", help="Fixed generated fixture relative source only")
    parser.add_argument("--plan-target", help="Generated existing directory and new relative filename")
    parser.add_argument("--move-restored-copy", action="store_true",
                        help="Separate fixed generated-only move and inverse on restored copy")
    parser.add_argument("--interrupt-at", choices=BATCH_INTERRUPT_POINTS,
                        help="Separate generated-only worker SIGKILL and inverse reconciliation")
    parser.add_argument("--batch-restored-copy", action="store_true",
                        help="Fixed two-move generated plan; requires --move-restored-copy")
    args = parser.parse_args()
    try:
        if args.confirm or args.scenario_digest is not None:
            result = execute(args.scenario_digest, confirmed=args.confirm,
                             source=args.plan_source, target=args.plan_target, move=args.move_restored_copy,
                             interrupt=args.interrupt_at, batch=args.batch_restored_copy)
        else:
            result = preview(source=args.plan_source, target=args.plan_target, move=args.move_restored_copy,
                             interrupt=args.interrupt_at, batch=args.batch_restored_copy)
        print(json.dumps(result, sort_keys=True))
        return 1 if result["status"] == "blocked" else 0
    except (OSError, ValueError, RuntimeError):
        print("Local generated recovery refused", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Plan-bound standalone restored-copy moves with persistent inverse recovery.

Separate from the verified recovery command: its exact code closure and backup
records remain compatible. The input copy is never a mutation operand.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import signal
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import local_prepared_copy as base
import prepared_move_worker as move
import prepared_copy_worker as recovery
import generated_recovery_roundtrip as native
from docrefactor import plans
from docrefactor.core import AuditError, load_config
from docrefactor.generated_recovery_record import digest
from docrefactor.inventory import source_id
from docrefactor.storage import database

controller = base.controller
namespace = base.namespace
observation = base.observation
CODE_FILES = base.CODE_FILES + ("scripts/local_generated_move.py",
                               "scripts/local_prepared_move.py", "scripts/prepared_move_worker.py",
                               "scripts/prepared_dependencies.py")
BOOT = ("import sys,runpy; p=sys.argv.pop(1); sys.path.insert(0,p.rsplit('/',1)[0]); "
        "runpy.run_path(p,run_name='local_prepared_move_controller')['_child'](*sys.argv[1:])")
WORKER = ("import sys; p=sys.argv.pop(1); sys.path[:0]=[p+'/src',p+'/scripts']; "
          "from local_prepared_move import _worker; raise SystemExit(_worker(*sys.argv[1:]))")


def require(ok: bool, code: str) -> None:
    move.require(ok, code)


def _digest_valid(value: object) -> bool:
    return type(value) is str and controller.DIGEST.fullmatch(value) is not None


def _code_digest() -> str:
    return controller._code_digest(controller._read_code(controller.REPO, CODE_FILES))


def forward_request(config_path: Path, revision: str, backup_anchor: str, restore_anchor: str,
                    *, standalone: bool = False) -> dict:
    require(standalone is True, "standalone_scope_confirmation_required")
    require(_digest_valid(backup_anchor) and _digest_valid(restore_anchor), "anchor_invalid")
    # Bind the same exact current original draft and native inventory as the
    # already verified backup. No source content is read by this parent.
    reviewed = base.backup_review(config_path, revision, fresh=False)
    config = load_config(config_path)
    with database(config.state, create=False, config=config) as db:
        saved = plans._require_current(db, config, source_id(config.roots[0]), 0, revision)
        pairs = [[candidate["source_path"], candidate["target_path"]]
                 for candidate in plans._selected(saved)]
    require(config.scope_digest == reviewed["scope"], "scope_changed")
    move.selection(reviewed["rows"], pairs)
    request = {"profile": move.PROFILE, "action": "forward",
            "workspace_path": reviewed["workspace_path"], "workspace": reviewed["workspace"],
            "revision": revision, "backup_anchor": backup_anchor, "restore_anchor": restore_anchor,
            "backup_review_digest": digest(reviewed), "moves": pairs,
            "standalone_scope_confirmed": True, "recovery_code_digest": reviewed["code_digest"],
            "code_digest": _code_digest()}
    if "duplicate_retirement" in reviewed:
        request["duplicate_retirement"] = reviewed["duplicate_retirement"]
    if "version_retirement" in reviewed:
        request["version_retirement"] = reviewed["version_retirement"]
    return request


def rollback_request(workspace: Path, forward_approval: str) -> dict:
    require(_digest_valid(forward_approval), "approval_invalid")
    workspace = base._workspace(workspace)
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        parent = native.private_dir(stack, fd, recovery.RECOVERY)
        native.private_dir(stack, parent, move.JOURNAL)
        return {"profile": move.PROFILE, "action": "rollback",
                "workspace_path": str(workspace), "workspace": native.identity(fd),
                "forward_approval": forward_approval, "code_digest": _code_digest()}


def _worker(root_name: str, binding: str, expected: str, phase: str, *args: str) -> int:
    root = Path(root_name)
    base._binding(root, binding, dropped=True)
    request = base._review(root, expected)
    require(request["profile"] == move.PROFILE
            and request["code_digest"] == controller._capsule_digest(controller.REPO, CODE_FILES)
            and all(_digest_valid(arg) for arg in args), "worker_binding_invalid")
    workspace = base._workspace(Path(request["workspace_path"]))
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        require(native.identity(fd) == request["workspace"], "workspace_changed")
        if request["action"] == "forward":
            require(request["standalone_scope_confirmed"] is True
                    and request["recovery_code_digest"] == base._code_digest(), "scope_changed")
            if phase == "preview" and not args:
                value = move.preview(fd, request)
            elif phase == "forward" and len(args) == 1:
                value = move.forward(fd, request, args[0])
            elif phase == "verify" and len(args) == 1:
                value = move.verify(fd, args[0], request["code_digest"], inverse=False)
            else:
                raise RuntimeError("prepared_move_phase_invalid")
        elif request["action"] == "rollback":
            approval = request["forward_approval"]
            if phase == "preview" and not args:
                value = move.rollback_preview(fd, approval, request["code_digest"])
            elif phase == "rollback" and len(args) == 1:
                value = move.rollback_preview(fd, approval, request["code_digest"],
                                              execute=True, expected=args[0])
            elif phase == "verify" and not args:
                value = move.verify(fd, approval, request["code_digest"], inverse=True)
            else:
                raise RuntimeError("prepared_move_phase_invalid")
        else:
            raise RuntimeError("prepared_move_action_invalid")
    print(value)
    return 0


def _child(root_name: str, binding: str, expected: str, approval: str) -> None:
    import resource

    root = Path(root_name)
    base._binding(root, binding, dropped=False)
    request = base._review(root, expected)
    require(request["code_digest"] == controller._capsule_digest(controller.REPO, CODE_FILES),
            "code_changed")
    require(approval == "-" or _digest_valid(approval), "approval_invalid")
    resource.setrlimit(resource.RLIMIT_FSIZE, (controller.LIMIT, controller.LIMIT))
    libc = ctypes.CDLL(None, use_errno=True)
    mount = libc.mount
    mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_void_p,
                      ctypes.c_ulong, ctypes.c_void_p]
    mount.restype = ctypes.c_int
    umount = libc.umount2
    umount.argtypes = [ctypes.c_char_p, ctypes.c_int]
    umount.restype = ctypes.c_int
    code = os.fsencode(controller.REPO)
    require(mount(code, code, None, 4096, None) == 0, "code_bind_failed")
    try:
        require(mount(None, code, None, 4096 | 32 | 15, None) == 0
                and bool(os.statvfs(controller.REPO).f_flag & os.ST_RDONLY), "code_readonly_failed")
        python = [sys.executable, "-I", "-S", "-B", "-c"]
        require(controller._observe(root, "calibration", python + [observation.CONTROL],
                                    calibration=True) == "", "calibration_failed")

        def phase(name: str, *args: str) -> str:
            result = controller._observe(root, name, python + [
                WORKER, str(controller.REPO), str(root), binding, expected, name, *args])
            require(result.endswith("\n") and _digest_valid(result[:-1]), "phase_output_invalid")
            return result[:-1]

        workspace = base._workspace(Path(request["workspace_path"]))
        base._reject_nested_mounts(workspace / recovery.RECOVERY)
        with ExitStack() as stack:
            fd = native.open_dir(stack, workspace)
            require(native.identity(fd) == request["workspace"], "workspace_changed")
            reviewed = phase("preview")
            if approval == "-":
                result = reviewed
            else:
                require(reviewed == approval, "approval_changed")
                if request["action"] == "forward":
                    parent = native.private_dir(stack, fd, recovery.RECOVERY)
                    # Only the controller creates this fixed private journal,
                    # and only after independently observed exact confirmation.
                    native.private_dir(stack, parent, move.JOURNAL, create=True)
                    os.fsync(parent)
                    result = phase("forward", approval)
                    require(result == approval and phase("verify", approval) == result,
                            "forward_unconfirmed")
                    move.record_outcome(parent, result, inverse=False)
                else:
                    require(request["action"] == "rollback", "action_invalid")
                    result = phase("rollback", approval)
                    require(result == request["forward_approval"] and phase("verify") == result,
                            "rollback_unconfirmed")
                    parent = native.private_dir(stack, fd, recovery.RECOVERY)
                    move.record_outcome(parent, result, inverse=True)
            require(controller._capsule_digest(controller.REPO, CODE_FILES) == request["code_digest"],
                    "code_changed")
    finally:
        require(umount(code, 0) == 0, "code_unmount_failed")
    print(result, flush=True)


def _dispatch(request: dict, approval: str | None = None) -> str:
    require(namespace._unprivileged(), "non_elevated_linux_required")
    witness = namespace.check()
    require(all(witness.get(key) is True for key in (
        "namespace_witness_verified", "namespace_trace_calibrated", "namespace_worker_trace_verified")),
        "native_isolation_unconfirmed")
    require(request["code_digest"] == _code_digest(), "code_changed")
    expected = digest(request)
    with tempfile.TemporaryDirectory(prefix="docrefactor-prepared-", dir="/tmp") as scratch:
        root = Path(scratch)
        capsule = controller._stage_code(root, request["code_digest"], CODE_FILES)
        with ExitStack() as stack:
            fd = native.open_dir(stack, root)
            info = os.fstat(fd)
            require(recovery._write_record(stack, fd, "review.json", request) == expected,
                    "request_changed")
        binding = json.dumps({"identity": [info.st_dev, info.st_ino], "uid": os.getuid(),
                              "gid": os.getgid(), "namespaces": {
                                  name: os.stat("/proc/self/ns/" + name).st_ino
                                  for name in namespace.NAMESPACES}})
        command = [namespace.TOOLS[0], "--no-new-privs", namespace.TOOLS[1],
                   "--user", "--map-user=" + str(os.getuid()), "--map-group=" + str(os.getgid()),
                   "--keep-caps", "--mount", "--net", "--propagation", "private",
                   "--fork", "--kill-child", sys.executable, "-I", "-S", "-B", "-c", BOOT,
                   str(capsule / "scripts/local_prepared_move.py"), str(root), binding,
                   expected, approval or "-"]
        with subprocess.Popen(command, env=namespace.ENV, cwd="/", stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                output, _ = process.communicate(timeout=controller.TOTAL_TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                raise RuntimeError("prepared_move_timeout") from None
        require(process.returncode == 0 and len(output) == 65 and output.endswith(b"\n")
                and _digest_valid(output[:-1].decode("ascii")), "native_phase_unconfirmed")
        require(controller._capsule_digest(capsule, CODE_FILES) == request["code_digest"], "code_changed")
        return output[:-1].decode("ascii")


def _refresh(request: dict) -> dict:
    workspace = Path(request["workspace_path"])
    if request["action"] == "forward":
        return forward_request(workspace / "docrefactor.toml", request["revision"],
                               request["backup_anchor"], request["restore_anchor"],
                               standalone=request["standalone_scope_confirmed"])
    require(request["action"] == "rollback", "action_invalid")
    return rollback_request(workspace, request["forward_approval"])


def run(request: dict, approval: str | None = None, *, confirmed: bool = False) -> dict:
    require(_refresh(request) == request, "request_changed")
    require((confirmed is False and approval is None) or
            (confirmed is True and _digest_valid(approval)), "exact_confirmation_required")
    value = _dispatch(request, approval)
    action = request["action"]
    require(not confirmed or value == (approval if action == "forward" else
                                       request["forward_approval"]), "outcome_unconfirmed")
    result = {"status": "verified_" + action if confirmed else "preview",
              "action": action, "approval_digest": approval if confirmed else value,
              "workspace": request["workspace_path"], "source_writes": False,
              "egress_authorized": False, "general_execution_authorized": False,
              "restored_copy_state_verified": confirmed,
              "forward_verified": confirmed and action == "forward",
              "rollback_verified": confirmed and action == "rollback",
              "dependency_scope": "operator-declared-standalone-utf8-markdown-prefix",
              "supported_reference_preservation_verified": True,
              "complete_general_dependencies_verified": False}
    if action == "forward":
        result.update(plan_revision=request["revision"], moves=request["moves"],
                      forward_approval=approval if confirmed else value)
        if "duplicate_retirement" in request:
            result["duplicate_archival_bound"] = True
            result["restored_duplicate_equality_verified"] = True
        if "version_retirement" in request:
            result["version_archival_bound"] = True
            result["version_lineage_verified"] = False
    else:
        result["forward_approval"] = request["forward_approval"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path)
    mode.add_argument("--rollback-workspace", type=Path)
    parser.add_argument("--revision-digest")
    parser.add_argument("--backup-anchor")
    parser.add_argument("--restore-anchor")
    parser.add_argument("--standalone-copy", action="store_true",
                        help="Attest this unused restored derivative has no external or implicit references")
    parser.add_argument("--forward-approval")
    parser.add_argument("--approval-digest")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.config is not None:
            require(args.forward_approval is None, "arguments_invalid")
            request = forward_request(args.config, args.revision_digest, args.backup_anchor,
                                      args.restore_anchor, standalone=args.standalone_copy)
        else:
            require(args.revision_digest is None and args.backup_anchor is None
                    and args.restore_anchor is None and not args.standalone_copy,
                    "arguments_invalid")
            request = rollback_request(args.rollback_workspace, args.forward_approval)
        print(json.dumps(run(request, args.approval_digest, confirmed=args.confirm), sort_keys=True))
        return 0
    except (AuditError, OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        print(json.dumps({"status": "blocked", "category": "prepared_move_refused",
                          "retain_journal_and_outputs": True}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

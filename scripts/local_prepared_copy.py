"""Explicit bounded prepared-copy recovery, using the existing Linux isolation.

A saved plan identifies the historical inventory, but does not approve any
movement. The operator confirms the exact private workspace, plan and code.
Persistent backup and offline restore are separate actions; no source writes.
"""
from __future__ import annotations

import argparse
import ctypes
import re
import json
import os
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import local_generated_recovery as controller
import prepared_copy_worker as worker
from docrefactor import local_namespace as namespace, local_observation as observation, placement, plans
from docrefactor.core import AuditError, load_config, plain_directory
from docrefactor.generated_recovery import source_revision_digest
from docrefactor.generated_recovery_record import digest
from docrefactor.generated_recovery_scope import _mount_id
from docrefactor.inventory import source_id
from docrefactor.permissions import matches_entry
from docrefactor.storage import database
import generated_recovery_roundtrip as native

CODE_FILES = controller.PLAN_CODE_FILES + ("scripts/local_prepared_copy.py", "scripts/prepared_copy_worker.py")
BOOT = ("import sys,runpy; p=sys.argv.pop(1); sys.path.insert(0,p.rsplit('/',1)[0]); "
        "runpy.run_path(p,run_name='local_prepared_controller')['_child'](*sys.argv[1:])")
WORKER = ("import sys; p=sys.argv.pop(1); sys.path[:0]=[p+'/src',p+'/scripts']; "
          "from local_prepared_copy import _worker; raise SystemExit(_worker(*sys.argv[1:]))")
ROW_FIELDS = ("relative_path", "kind", "size", "mtime_ns", "device", "inode", "mode", "nlink")


def require(ok: bool, code: str) -> None:
    worker.require(ok, code)


def _workspace(path: Path) -> Path:
    require(sys.platform == "linux", "platform_unsupported")
    require(".." not in path.parts, "workspace_path_invalid")
    path = path.absolute()
    plain_directory(path)
    require(path == path.resolve() and path != Path("/"), "workspace_path_invalid")
    with ExitStack() as stack:
        fd = native.open_dir(stack, path)
        require(native.owned_private_directory(fd), "workspace_not_private")
    return path


def _code_digest() -> str:
    return controller._code_digest(controller._read_code(controller.REPO, CODE_FILES))


def backup_review(config_path: Path, revision_digest: str, *, fresh: bool = True) -> dict:
    require(config_path.name == "docrefactor.toml", "config_path_invalid")
    workspace = _workspace(config_path.parent)
    config = load_config(config_path)
    require(config.roots == (workspace / "copy",) and not config.restrictions
            and not config.policies and config.managed_revision == 0,
            "copy_scope_unsupported")
    key = source_id(config.roots[0])
    with database(config.state, create=False, config=config) as db:
        saved = plans._require_current(db, config, key, 0, revision_digest)
        data = saved["placement"]
        selected = plans._selected(saved)
        require(data["planning_mode"] == "manual" and not saved["excluded_item_ids"]
                and 1 <= len(selected) == len(data["candidates"]) <= 2
                and all(candidate["status"] == "blocked" and
                        set(candidate["blockers"]) == set(placement.BASE_BLOCKERS)
                        for candidate in selected)
                and all(saved[name] is False for name in
                        ("plan_approved", "execution_authorized", "source_writes", "egress_authorized")),
                "manual_plan_unsupported")
        scan = db.execute("SELECT status FROM scans WHERE id=? AND scope_digest=?",
                          (saved["scan_id"], config.scope_digest)).fetchone()
        require(scan is not None and scan["status"] == "completed" and not db.execute(
            "SELECT 1 FROM issues WHERE scan_id=? LIMIT 1", (saved["scan_id"],)).fetchone()
            and not db.execute("SELECT 1 FROM scans WHERE scope_digest=? AND status='running' LIMIT 1",
                               (config.scope_digest,)).fetchone(), "inventory_incomplete")
        rows = [dict(row) for row in db.execute(
            "SELECT " + ",".join(ROW_FIELDS) + " FROM entries WHERE scan_id=? AND source_id=? "
            "ORDER BY relative_path LIMIT ?", (saved["scan_id"], key, worker.MAX_ENTRIES + 1))]
        worker.inventory(rows)
        retirement = saved.get("duplicate_retirement")
        version = saved.get("version_retirement")
        require(retirement is None or version is None, "mixed_retirement_unsupported")
        if version is not None:
            version = {**version, "source_id": key}
        # _require_current reconstructs the exact immutable saved binding.
        # The parent observes metadata only; equality is rechecked by the
        # isolated movement worker on independently verified restored bytes.
        if retirement is not None:
            retirement = {**retirement, "source_id": key}
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        source = native.open_dir(stack, "copy", fd)
        require(native.owned_private_directory(fd)
                and _mount_id(source) == _mount_id(fd)
                and matches_entry(os.fstat(source), next(row for row in rows if row["relative_path"] == ".")),
                "copy_root_changed")
        if fresh:
            native.absent(fd, worker.RECOVERY)
        source_info = os.fstat(source)
        require(source_info.st_uid == os.geteuid() and not source_info.st_mode & 0o7022
                and not os.listxattr(source)
                and not (worker._file_flags(source) & ~worker._EXTENTS),
                "source_directory_unsupported")
        _reject_nested_mounts(workspace / "copy")
        handles = worker._tree(stack, source, rows, source=True, readonly=False)
        revisions = {name: source_revision_digest(os.fstat(handle)) for name, handle in handles.items()}
        review = {"profile": worker.PROFILE, "action": "backup", "workspace_path": str(workspace),
                "workspace": native.identity(fd), "source_root": native.identity(source),
                "scope": config.scope_digest, "scan": saved["scan_id"], "revision": revision_digest,
                "rows": rows, "native_revisions": revisions, "code_digest": _code_digest()}
        if retirement is not None:
            review["duplicate_retirement"] = retirement
        if version is not None:
            review["version_retirement"] = version
        return review


def restore_review(workspace: Path, anchor: str) -> dict:
    workspace = _workspace(workspace)
    require(type(anchor) is str and controller.DIGEST.fullmatch(anchor) is not None, "anchor_invalid")
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        recovery = native.private_dir(stack, fd, worker.RECOVERY)
        native.absent(recovery, "restore")
        return {"profile": worker.PROFILE, "action": "restore", "workspace_path": str(workspace),
                "workspace": native.identity(fd), "recovery": native.identity(recovery),
                "anchor": anchor, "code_digest": _code_digest()}


def report(review: dict) -> dict:
    result = {"status": "preview", "action": review["action"], "workspace": review["workspace_path"],
              "approval_digest": digest(review), "source_writes": False,
              "execution_authorized": False, "egress_authorized": False,
              "recovery_verified": False}
    if review["action"] == "backup":
        files, dirs, size = worker.inventory(review["rows"])
        result.update(plan_revision=review["revision"], file_count=len(files),
                      directory_count=len(dirs), logical_bytes=size)
        if "duplicate_retirement" in review:
            result["duplicate_archival_bound"] = True
            result["live_equality_verified"] = False
        if "version_retirement" in review:
            result["version_archival_bound"] = True
            result["version_lineage_verified"] = False
    else:
        result["backup_anchor"] = review["anchor"]
    return result


def _review(root: Path, expected: str) -> dict:
    with ExitStack() as stack:
        fd = native.open_dir(stack, root)
        require(native.owned_private_directory(fd), "scratch_not_private")
        return worker._read_record(stack, fd, "review.json", expected)


def _binding(root: Path, raw: str, *, dropped: bool) -> None:
    value = json.loads(raw)
    info = root.lstat()
    require(root.parent == Path("/tmp") and root.name.startswith("docrefactor-prepared-")
            and stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and stat.S_IMODE(info.st_mode) == 0o700
            and [info.st_dev, info.st_ino] == value["identity"]
            and os.getuid() == os.geteuid() == value["uid"] != 0
            and os.getgid() == os.getegid() == value["gid"]
            and set(value["namespaces"]) == set(namespace.NAMESPACES)
            and all(os.stat("/proc/self/ns/" + key).st_ino != prior
                    for key, prior in value["namespaces"].items())
            and controller.REPO == root / "code", "namespace_binding_changed")
    with open("/proc/self/status", encoding="ascii") as stream:
        fields = dict(line.split(":", 1) for line in stream if ":" in line)
    require(fields["NoNewPrivs"].strip() == "1", "privilege_boundary_unconfirmed")
    if dropped:
        require(all(int(fields[key], 16) == 0 for key in
                    ("CapEff", "CapPrm", "CapBnd", "CapInh", "CapAmb"))
                and bool(os.statvfs(controller.REPO).f_flag & os.ST_RDONLY),
                "worker_boundary_unconfirmed")


def _worker(root_name: str, binding: str, expected: str, phase: str, *args: str) -> int:
    root = Path(root_name)
    _binding(root, binding, dropped=True)
    review = _review(root, expected)
    require(review["code_digest"] == controller._capsule_digest(controller.REPO, CODE_FILES),
            "code_changed")
    require(all(controller.DIGEST.fullmatch(arg) is not None for arg in args), "argument_invalid")
    workspace = _workspace(Path(review["workspace_path"]))
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        require(native.identity(fd) == review["workspace"], "workspace_changed")
        if review["action"] == "backup" and phase == "backup" and not args:
            value = worker.backup(fd, review)
        elif review["action"] == "backup" and phase == "verify" and len(args) == 1:
            value = worker.verify(fd, args[0], review, source=True)
        elif review["action"] == "restore":
            recovery = native.private_dir(stack, fd, worker.RECOVERY)
            require(native.identity(recovery) == review["recovery"], "recovery_changed")
            if phase == "restore" and not args:
                value = worker.restore(fd, review["anchor"], review)
            elif phase == "verify-restore" and len(args) == 1:
                value = worker.verify_restore(fd, review["anchor"], args[0], review)
            else:
                raise RuntimeError("prepared_phase_invalid")
        else:
            raise RuntimeError("prepared_phase_invalid")
    print(value)
    return 0


def _reject_nested_mounts(path: Path) -> None:
    # Parse mountpoint fields, including mountinfo octal escapes. Bound this
    # observation and refuse ambiguous or unavailable namespace evidence.
    with open("/proc/self/mountinfo", "rb") as stream:
        raw = stream.read(1024 * 1024 + 1)
    require(0 < len(raw) <= 1024 * 1024, "mountinfo_limit")
    for line in raw.splitlines():
        fields = line.split()
        require(len(fields) >= 10, "mountinfo_invalid")
        decoded = re.sub(rb"\\([0-7]{3})", lambda match: bytes([int(match[1], 8)]), fields[4])
        mountpoint = Path(os.fsdecode(decoded))
        require(path not in mountpoint.parents, "nested_mount")


def _child(root_name: str, binding: str, expected: str) -> None:
    import resource

    root = Path(root_name)
    _binding(root, binding, dropped=False)
    review = _review(root, expected)
    require(review["code_digest"] == controller._capsule_digest(controller.REPO, CODE_FILES),
            "code_changed")
    resource.setrlimit(resource.RLIMIT_FSIZE, (controller.LIMIT, controller.LIMIT))
    libc = ctypes.CDLL(None, use_errno=True)
    mount = libc.mount
    mount.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p,
                      ctypes.c_ulong, ctypes.c_void_p]
    mount.restype = ctypes.c_int
    umount = libc.umount2
    umount.argtypes = [ctypes.c_char_p, ctypes.c_int]
    umount.restype = ctypes.c_int
    mounted = []

    def readonly(path: Path) -> None:
        raw = os.fsencode(path)
        require(mount(raw, raw, None, 4096, None) == 0, "bind_failed")
        mounted.append(raw)
        require(mount(None, raw, None, 4096 | 32 | 15, None) == 0
                and bool(os.statvfs(path).f_flag & os.ST_RDONLY), "readonly_failed")

    python = [sys.executable, "-I", "-S", "-B", "-c"]
    def phase(name: str, *args: str) -> str:
        value = controller._observe(root, name, python + [
            WORKER, str(controller.REPO), str(root), binding, expected, name, *args])
        require(value.endswith("\n") and value.count("\n") == 1
                and controller.DIGEST.fullmatch(value[:-1]) is not None, "phase_output_invalid")
        return value[:-1]

    workspace = _workspace(Path(review["workspace_path"]))
    with ExitStack() as stack:
        fd = native.open_dir(stack, workspace)
        require(native.identity(fd) == review["workspace"], "workspace_changed")
        try:
            readonly(controller.REPO)
            require(controller._observe(root, "calibration", python + [observation.CONTROL],
                                        calibration=True) == "", "calibration_failed")
            if review["action"] == "backup":
                source = native.open_dir(stack, "copy", fd)
                require(native.identity(source) == review["source_root"]
                        and _mount_id(source) == _mount_id(fd), "source_root_changed")
                native.absent(fd, worker.RECOVERY)
                _reject_nested_mounts(workspace / "copy")
                readonly(workspace / "copy")
                with ExitStack() as check:
                    read_only = native.open_dir(check, "copy", fd)
                    require(native.identity(read_only) == review["source_root"]
                            and _mount_id(read_only) != _mount_id(fd), "source_mount_changed")
                anchor = phase("backup")
                require(phase("verify", anchor) == anchor, "backup_verification_failed")
                require(controller._capsule_digest(controller.REPO, CODE_FILES) == review["code_digest"],
                        "code_changed")
                recovery = native.private_dir(stack, fd, worker.RECOVERY)
                value = {"profile": worker.PROFILE, "anchor": anchor, "review_digest": expected,
                         "workspace": native.identity(fd)}
                worker._write_record(stack, recovery, worker.RECEIPT, value)
            else:
                require(review["action"] == "restore", "action_invalid")
                anchor = phase("restore")
                require(phase("verify-restore", anchor) == anchor, "restore_verification_failed")
            require(controller._capsule_digest(controller.REPO, CODE_FILES) == review["code_digest"],
                    "code_changed")
        finally:
            for path in reversed(mounted):
                require(umount(path, 0) == 0, "unmount_failed")
    print(anchor, flush=True)


def execute(review: dict, expected: str | None, *, confirmed: bool = False) -> dict:
    require(confirmed is True and expected == digest(review), "exact_confirmation_required")
    workspace = Path(review["workspace_path"])
    if review["action"] == "backup":
        require(backup_review(workspace / "docrefactor.toml", review["revision"]) == review,
                "review_changed")
    else:
        require(review["action"] == "restore"
                and restore_review(workspace, review["anchor"]) == review, "review_changed")
    result = report(review)
    require(namespace._unprivileged(), "non_elevated_linux_required")
    witness = namespace.check()
    if not all(witness.get(key) is True for key in (
            "namespace_witness_verified", "namespace_trace_calibrated", "namespace_worker_trace_verified")):
        return {**result, "status": "blocked", "blockers": ["prepared_native_isolation_unconfirmed"]}
    require(review["code_digest"] == _code_digest(), "code_changed")
    with tempfile.TemporaryDirectory(prefix="docrefactor-prepared-", dir="/tmp") as scratch:
        root = Path(scratch)
        capsule = controller._stage_code(root, review["code_digest"], CODE_FILES)
        with ExitStack() as stack:
            fd = native.open_dir(stack, root)
            info = os.fstat(fd)
            require(worker._write_record(stack, fd, "review.json", review) == expected, "review_changed")
        binding = json.dumps({"identity": [info.st_dev, info.st_ino], "uid": os.getuid(),
                              "gid": os.getgid(), "namespaces": {
                                  name: os.stat("/proc/self/ns/" + name).st_ino
                                  for name in namespace.NAMESPACES}})
        command = [namespace.TOOLS[0], "--no-new-privs", namespace.TOOLS[1],
                   "--user", "--map-user=" + str(os.getuid()), "--map-group=" + str(os.getgid()),
                   "--keep-caps", "--mount", "--net", "--propagation", "private",
                   "--fork", "--kill-child", sys.executable, "-I", "-S", "-B", "-c", BOOT,
                   str(capsule / "scripts/local_prepared_copy.py"), str(root), binding, expected]
        with subprocess.Popen(command, env=namespace.ENV, cwd="/", stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              start_new_session=True) as process:
            try:
                output, _ = process.communicate(timeout=controller.TOTAL_TIMEOUT)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.communicate()
                raise RuntimeError("prepared_timeout") from None
        require(process.returncode == 0 and len(output) == 65 and output.endswith(b"\n")
                and controller.DIGEST.fullmatch(output[:-1].decode("ascii")) is not None,
                "native_phase_unconfirmed")
        require(controller._capsule_digest(capsule, CODE_FILES) == review["code_digest"],
                "code_changed")
    if review["action"] == "backup":
        require(backup_review(workspace / "docrefactor.toml", review["revision"], fresh=False) == review,
                "review_changed")
    field = "backup_anchor" if review["action"] == "backup" else "restore_anchor"
    return {**result, "status": "verified_" + review["action"], field: output[:-1].decode("ascii"),
            "recovery_verified": review["action"] == "restore", "backup_verified": True,
            "independent_worker_observation_verified": True,
            "blockers": ["prepared_move_not_authorized"]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--config", type=Path)
    mode.add_argument("--restore-workspace", type=Path)
    parser.add_argument("--revision-digest")
    parser.add_argument("--backup-anchor")
    parser.add_argument("--approval-digest")
    parser.add_argument("--confirm", action="store_true")
    args = parser.parse_args()
    try:
        if args.config is not None:
            require(args.revision_digest is not None and args.backup_anchor is None, "arguments_invalid")
            review = backup_review(args.config, args.revision_digest)
        else:
            require(args.backup_anchor is not None and args.revision_digest is None, "arguments_invalid")
            review = restore_review(args.restore_workspace, args.backup_anchor)
        if args.confirm or args.approval_digest is not None:
            result = execute(review, args.approval_digest, confirmed=args.confirm)
        else:
            result = report(review)
        print(json.dumps(result, sort_keys=True))
        return 1 if result["status"] == "blocked" else 0
    except (AuditError, OSError, ValueError, RuntimeError, TypeError, KeyError, sqlite3.Error):
        print(json.dumps({"status": "blocked", "category": "prepared_recovery_refused",
                          "retain_incomplete_outputs": True}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

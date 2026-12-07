"""Fixed Windows generated-only recovery experiment, never a product writer.

The parent creates the fixture and owns external source locks. Restricted
workers receive an independent exact digest; no user source paths or data.
"""
from __future__ import annotations

import ctypes as c
from ctypes import wintypes as w
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
from contextlib import ExitStack

from docrefactor.generated_recovery import PHASE_SECONDS
from generated_recovery_windows_probe import (
    DATA, NAME, CREATED, MODIFIED, READ, WRITE, WRITE_DAC, READ_CONTROL,
    SHARE_READ, SHARE_ALL, OPEN_EXISTING, OPEN_REPARSE, CREATE_NEW, INVALID,
    Native, bind, fixed_workspace, ft, require, ticks,
)

SCRIPT = Path(__file__).resolve()
MAX_RECORD = 65536
CHUNK = 16


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value: object) -> str:
    return sha(encode(value))


def identity(native: Native, handle: int) -> list[int]:
    value = native.stat(handle)
    return [value.volume, value.id_high, value.id_low]


def source_record(native: Native, workspace: Path, stack: ExitStack) -> tuple[int, dict[str, object]]:
    require(sorted(p.name for p in (workspace / "source").iterdir()) == [NAME],
            "source_selection_changed")
    parent = native.handle(stack, workspace, READ_CONTROL, SHARE_ALL, directory=True)
    source_dir = native.handle(stack, workspace / "source", READ_CONTROL, SHARE_READ, directory=True)
    source = native.handle(stack, workspace / "source" / NAME, READ, SHARE_READ)
    info = native.stat(source)
    native.streams(workspace / "source" / NAME)
    require((info.size_high, info.size_low, ticks(info.creation), ticks(info.write))
            == (0, len(DATA), CREATED, MODIFIED), "source_metadata_changed")
    require(info.volume == native.stat(parent).volume == native.stat(source_dir).volume,
            "source_volume_changed")
    for access in (WRITE, WRITE_DAC, 0x10000):
        denied = native.create_file(str(workspace / "source" / NAME), access, SHARE_ALL,
                                    None, OPEN_EXISTING, OPEN_REPARSE, None)
        if denied not in (None, INVALID):
            native.close(denied)
            raise RuntimeError("source_write_open_allowed")
        require(c.get_last_error() in (5, 32), "unexpected_source_denial")
    return source, {"profile": "fixed-windows-generated-v1",
                    "workspace": identity(native, parent),
                    "source_dir": identity(native, source_dir),
                    "source": identity(native, source), "bytes": len(DATA), "sha256": sha(DATA),
                    "created": CREATED, "modified": MODIFIED, "attributes": info.attributes,
                    "descriptor": native.descriptor(source)}


def read_bytes(native: Native, handle: int, maximum: int) -> bytes:
    require(0 <= maximum <= MAX_RECORD, "read_limit")
    buf, count = c.create_string_buffer(maximum + 1), w.DWORD()
    require(bool(native.read(handle, buf, maximum + 1, c.byref(count), None))
            and count.value <= maximum, "read_failed_or_over_limit")
    return buf.raw[:count.value]


def write_bytes(native: Native, handle: int, raw: bytes) -> None:
    for offset in range(0, len(raw), CHUNK):
        piece = raw[offset:offset + CHUNK]
        count = w.DWORD()
        require(bool(native.write(handle, piece, len(piece), c.byref(count), None))
                and count.value == len(piece), "short_write")


def stream(native: Native, source: int, out: int) -> None:
    remaining = len(DATA)
    deadline = time.monotonic() + PHASE_SECONDS
    seen = hashlib.sha256()
    while remaining:
        require(time.monotonic() < deadline, "copy_deadline")
        size = min(remaining, CHUNK)
        buf, count = c.create_string_buffer(size), w.DWORD()
        require(bool(native.read(source, buf, size, c.byref(count), None))
                and count.value == size, "short_source_read")
        raw = buf.raw[:size]
        write_bytes(native, out, raw)
        seen.update(raw)
        remaining -= size
    require(not read_bytes(native, source, 0) and seen.hexdigest() == sha(DATA),
            "source_bytes_changed")
    require(bool(native.flush(out)), "flush_failed")


def new_dir(native: Native, stack: ExitStack, workspace: Path, name: str, sid: str) -> Path:
    path = workspace / name
    path.mkdir()
    handle = native.handle(stack, path, READ_CONTROL | WRITE_DAC, directory=True)
    native.dacl(handle, f"D:P(A;OICI;FA;;;{sid})")
    require(native.stat(handle).volume == workspace.stat().st_dev or
            identity(native, handle)[0] == identity(native, native.handle(
                stack, workspace, READ_CONTROL, directory=True))[0], "destination_volume_changed")
    return path


def record_write(native: Native, stack: ExitStack, path: Path, record: dict[str, object]) -> str:
    raw = encode(record)
    require(len(raw) <= MAX_RECORD, "manifest_limit")
    handle = native.handle(stack, path, READ | WRITE, creation=CREATE_NEW)
    write_bytes(native, handle, raw)
    require(bool(native.flush(handle)), "manifest_flush_failed")
    check = native.handle(stack, path, READ)
    require(identity(native, check) == identity(native, handle)
            and read_bytes(native, check, len(raw)) == raw, "manifest_reread_failed")
    return sha(raw)


def backup(native: Native, workspace: Path, approval: str, sid: str, interrupt: bool) -> str:
    require(sorted(p.name for p in workspace.iterdir()) == ["source"], "workspace_not_fresh")
    with ExitStack() as stack:
        source, record = source_record(native, workspace, stack)
        require(digest(record) == approval, "backup_approval_changed")
        require(shutil.disk_usage(workspace).free >= 4 * 1024 * 1024, "capacity_insufficient")
        target = new_dir(native, stack, workspace, "backup", sid)
        data = native.handle(stack, target / "data.bin", READ | WRITE, creation=CREATE_NEW)
        stream(native, source, data)
        check = native.handle(stack, target / "data.bin", READ)
        require(identity(native, check) == identity(native, data)
                and read_bytes(native, check, len(DATA)) == DATA, "backup_reread_failed")
        _, after = source_record(native, workspace, stack)
        require(after == record, "source_revision_changed")
        if interrupt:
            # Immediate process exit without unwinding Python handles or
            # publishing a completion record. Parent checks actual exit code.
            os._exit(73)
        directory = native.handle(stack, target, READ_CONTROL, directory=True)
        return record_write(native, stack, target / "complete.json",
                            {"approval": approval, "source": record, "backup": identity(native, directory),
                             "data": identity(native, data)})


def verified(native: Native, stack: ExitStack, workspace: Path, anchor: str
             ) -> tuple[int, dict[str, object]]:
    _, current = source_record(native, workspace, stack)
    target = workspace / "backup"
    directory = native.handle(stack, target, READ_CONTROL, directory=True)
    require(sorted(p.name for p in target.iterdir()) == ["complete.json", "data.bin"],
            "backup_incomplete_or_unexpected")
    manifest = native.handle(stack, target / "complete.json", READ, SHARE_READ)
    raw = read_bytes(native, manifest, MAX_RECORD)
    require(sha(raw) == anchor, "backup_anchor_mismatch")
    record = json.loads(raw)
    require(type(record) is dict and encode(record) == raw, "manifest_encoding")
    data = native.handle(stack, target / "data.bin", READ, SHARE_READ)
    expected = {"approval": digest(current), "source": current,
                "backup": identity(native, directory), "data": identity(native, data)}
    require(record == expected, "backup_binding_changed")
    check = native.handle(stack, target / "data.bin", READ, SHARE_READ)
    require(identity(native, check) == identity(native, data)
            and read_bytes(native, check, len(DATA)) == DATA, "backup_corrupt")
    return data, record


def restore_approval(anchor: str, record: dict[str, object]) -> str:
    return digest(["restore", anchor, record["backup"], record["source"]])


def restore(native: Native, workspace: Path, anchor: str, approval: str, sid: str) -> None:
    require(not os.path.lexists(workspace / "restore"), "restore_destination_exists")
    with ExitStack() as stack:
        data, record = verified(native, stack, workspace, anchor)
        require(restore_approval(anchor, record) == approval, "restore_approval_changed")
        target = new_dir(native, stack, workspace, "restore", sid)
        path = target / NAME
        out = native.handle(stack, path, READ | WRITE | WRITE_DAC, creation=CREATE_NEW)
        stream(native, data, out)
        created, modified = ft(CREATED), ft(MODIFIED)
        require(bool(native.set_time(out, c.byref(created), None, c.byref(modified))),
                "restore_timestamp_failed")
        source = record["source"]
        require(type(source) is dict, "source_record_invalid")
        # Fixed protected DACL only: owner/group are inherited from the same
        # restricted principal and checked, never assigned via privileges.
        descriptor = source["descriptor"]
        require(type(descriptor) is str and "D:" in descriptor, "descriptor_invalid")
        native.dacl(out, "D:" + descriptor.split("D:", 1)[1])
        require(bool(native.flush(out)), "restore_flush_failed")
        check = native.handle(stack, path, READ)
        actual = native.compare_fixture(check, path)
        require(list(actual[:3]) == identity(native, out)
                and list(actual[:3]) != source["source"]
                and actual[3] == source["attributes"] and actual[4] == descriptor,
                "restore_native_mismatch")
        verified(native, stack, workspace, anchor)
        directory = native.handle(stack, target, READ_CONTROL, directory=True)
        record_write(native, stack, target / "restored.json",
                     {"backup": anchor, "approval": approval, "restore": identity(native, directory),
                      "sha256": sha(DATA)})


def worker(native: Native, mode: str, workspace: Path, args: list[str]) -> None:
    fixed_workspace(workspace)
    require(all(len(arg) == 64 and all(ch in "0123456789abcdef" for ch in arg) for arg in args),
            "invalid_approval")
    with ExitStack() as stack:
        token = native.token(stack)
        native.non_elevated(token)
        sid = native.user_sid(token)
        if mode in ("backup", "interrupt") and len(args) == 1:
            backup(native, workspace, args[0], sid, mode == "interrupt")
        elif mode == "verify" and len(args) == 1:
            verified(native, stack, workspace, args[0])
        elif mode == "restore" and len(args) == 2:
            restore(native, workspace, args[0], args[1], sid)
        else:
            raise RuntimeError("invalid_invocation")


def parent(native: Native) -> None:
    with ExitStack() as stack:
        primary = native.token(stack, 0xB)
        sid = native.user_sid(primary)
        root = Path(os.environ["RUNNER_TEMP"]).resolve()
        fs = c.create_unicode_buffer(32)
        require(native.drive_type(root.anchor) == 3 and bool(native.volume_info(
            root.anchor, None, 0, None, None, None, fs, len(fs))) and fs.value == "NTFS",
            "local_ntfs_required")
        restricted = w.HANDLE()
        require(bool(native.restrict(primary, 5, 0, None, 0, None, 0, None, c.byref(restricted))),
                "restricted_token_unavailable")
        stack.callback(native.close, restricted)
        native.non_elevated(restricted)
        zero = "0" * 64
        for interrupted in (False, True):
            with ExitStack() as scenario:
                workspace = Path(tempfile.mkdtemp(prefix="docrefactor-l2b-win-", dir=root))
                folder = native.handle(scenario, workspace, READ_CONTROL | WRITE_DAC, directory=True)
                native.dacl(folder, f"D:P(A;OICI;FA;;;{sid})")
                native.launch(restricted, "prepare", workspace)
                origin, record = source_record(native, workspace, scenario)
                expected = native.compare_fixture(origin, workspace / "source" / NAME)
                approval = digest(record)

                def run(mode: str, *args: str, exit_code: int = 0) -> None:
                    native.launch(restricted, mode, workspace, script=SCRIPT,
                                  args=args, expected_exit=exit_code)

                if interrupted:
                    run("interrupt", approval, exit_code=73)
                    require((workspace / "backup" / "data.bin").is_file()
                            and not (workspace / "backup" / "complete.json").exists(), "interruption_not_observed")
                    run("verify", zero, exit_code=1)
                    run("restore", zero, zero, exit_code=1)
                    require(not (workspace / "restore").exists(), "interrupted_restore_created")
                    print("L2b Windows incomplete backup refused after abrupt process exit")
                    continue
                run("backup", zero, exit_code=1)
                require(not (workspace / "backup").exists(), "wrong_approval_created_output")
                run("backup", approval)
                # Independent parent derives the expected completion record
                # from the approved fixture and native output identities.
                with ExitStack() as check:
                    target = workspace / "backup"
                    directory = native.handle(check, target, READ_CONTROL, directory=True)
                    data = native.handle(check, target / "data.bin", READ)
                    expected_record = {"approval": approval, "source": record,
                                       "backup": identity(native, directory), "data": identity(native, data)}
                    anchor = digest(expected_record)
                    manifest = native.handle(check, target / "complete.json", READ)
                    require(read_bytes(native, manifest, MAX_RECORD) == encode(expected_record),
                            "independent_manifest_mismatch")
                    require(read_bytes(native, data, len(DATA)) == DATA, "independent_backup_mismatch")
                run("verify", anchor)
                run("verify", zero, exit_code=1)
                reviewed = restore_approval(anchor, expected_record)
                run("restore", anchor, zero, exit_code=1)
                require(not (workspace / "restore").exists(), "wrong_restore_created_output")
                run("restore", anchor, reviewed)
                run("restore", anchor, reviewed, exit_code=1)
                with ExitStack() as check:
                    dest = workspace / "restore" / NAME
                    actual = native.compare_fixture(native.handle(check, dest, READ), dest)
                    require(actual[0] == expected[0] and actual[1:3] != expected[1:3]
                            and actual[3:] == expected[3:], "independent_restore_mismatch")
                    require(native.compare_fixture(native.handle(check, workspace / "source" / NAME,
                                                                 READ, SHARE_READ),
                                                   workspace / "source" / NAME) == expected, "source_changed")
                run("verify", anchor)
                # External corruption of a generated backup, never the source.
                with (workspace / "backup" / "data.bin").open("r+b") as stream:
                    stream.write(b"X")
                    stream.flush()
                    os.fsync(stream.fileno())
                run("verify", anchor, exit_code=1)
                print("L2b Windows fixed backup and restore: exact independent bytes and native metadata; approval, overwrite and corruption refusals observed")


def main() -> int:
    try:
        require(sys.platform == "win32", "windows_required")
        native = Native()
        if len(sys.argv) == 1:
            parent(native)
        elif len(sys.argv) >= 3:
            worker(native, sys.argv[1], Path(sys.argv[2]), sys.argv[3:])
        else:
            raise RuntimeError("invalid_invocation")
        return 0
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        print("L2b Windows fixed recovery refused: " +
              (str(exc) if type(exc) is RuntimeError else type(exc).__name__), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

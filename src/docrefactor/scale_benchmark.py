"""Opt-in synthetic scale benchmark; no existing source trees are accepted.

Bound fixture/validation memory by directory fanout, not total file count.
Process resource observations are not physical disk or cold-cache measurements.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import shutil
import sqlite3
import stat
import sys
import time
from pathlib import Path
from typing import Callable, TypeVar

from .benchmark import require
from .core import AuditError, load_config
from .demo import CONFIG, initialize
from .inventory import scan
from .query import page
from .reconcile import compare

T = TypeVar("T")
FANOUT = 250
MAX_FILES = 1_000_000
SEED = 20261205
SIZES = (64, 256, 1024, 4096)
REVISION = b"\nsynthetic changed length\n"


def file_name(index: int) -> str:
    return f"document-{index:07d}{('.txt', '.md', '.csv', '.log')[index % 4]}"


def folder_name(group: int) -> str:
    return f"group-{group:05d}"


def payload(index: int, modified: bool) -> bytes:
    header = hashlib.sha256(f"{SEED}:{index}".encode("ascii")).hexdigest().encode("ascii")
    size = SIZES[index % len(SIZES)]
    data = (header * ((size + len(header) - 1) // len(header)))[:size]
    return data + REVISION if modified else data


def required_free_bytes(files: int) -> int:
    # Conservative planning allowance for allocated small files, two SQLite
    # snapshots, indices, journal and filesystem overhead. Not a hard quota.
    return files * 16_384 + 128 * 1024**2


def windows_resources() -> dict[str, int | None]:
    import ctypes
    from ctypes import wintypes

    class Memory(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD)] + [
            (key, ctypes.c_size_t) for key in (
                "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
            )
        ]

    class IO(ctypes.Structure):
        _fields_ = [(key, ctypes.c_ulonglong) for key in (
            "ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
            "ReadTransferCount", "WriteTransferCount", "OtherTransferCount",
        )]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    psapi = ctypes.WinDLL("psapi", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    process = kernel.GetCurrentProcess()
    memory = Memory()
    memory.cb = ctypes.sizeof(memory)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
    io = IO()
    kernel.GetProcessIoCounters.argtypes = [wintypes.HANDLE, ctypes.POINTER(IO)]
    kernel.GetProcessIoCounters.restype = wintypes.BOOL
    memory_ok = psapi.GetProcessMemoryInfo(process, ctypes.byref(memory), memory.cb)
    io_ok = kernel.GetProcessIoCounters(process, ctypes.byref(io))
    return {
        "peak_resident_bytes": int(memory.PeakWorkingSetSize) if memory_ok else None,
        "read_transfer_bytes": int(io.ReadTransferCount) if io_ok else None,
        "write_transfer_bytes": int(io.WriteTransferCount) if io_ok else None,
        "read_operations": int(io.ReadOperationCount) if io_ok else None,
        "write_operations": int(io.WriteOperationCount) if io_ok else None,
    }


def resources() -> dict[str, int | None]:
    if sys.platform == "win32":
        try:
            return windows_resources()
        except (OSError, AttributeError):
            return {"peak_resident_bytes": None}
    result: dict[str, int | None] = {"peak_resident_bytes": None}
    if sys.platform.startswith("linux"):
        import resource

        result["peak_resident_bytes"] = int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss) * 1024
        try:
            counters = {}
            for line in Path("/proc/self/io").read_text(encoding="ascii").splitlines():
                key, value = line.split(":", 1)
                counters[key] = int(value.strip())
        except (OSError, ValueError):
            return result
        for key in ("rchar", "wchar", "syscr", "syscw", "read_bytes", "write_bytes"):
            result[key] = counters.get(key)
    return result


def phase(metrics: dict[str, object], name: str, action: Callable[[], T]) -> T:
    before = resources()
    start = time.perf_counter()
    value = action()
    seconds = time.perf_counter() - start
    after = resources()
    delta = {key: count - before[key] for key, count in after.items()
             if key != "peak_resident_bytes" and count is not None
             and before.get(key) is not None and count >= before[key]}
    metrics[name] = {"seconds": round(seconds, 6), "io_counter_delta": delta,
                     "process_peak_resident_bytes": after.get("peak_resident_bytes")}
    return value


def run(path: Path, *, files: int, modify_every: int = 100) -> dict[str, object]:
    if (type(files) is not int or not 10 <= files <= MAX_FILES
            or type(modify_every) is not int or not 1 <= modify_every <= files):
        raise AuditError("invalid_scale_benchmark_size")
    path = path.absolute()
    if os.path.lexists(path):
        raise FileExistsError("benchmark_destination_exists")
    # Reject unsafe parents before querying capacity or creating the fixture.
    from .core import plain_directory

    plain_directory(path.parent)
    free = shutil.disk_usage(path.parent).free
    required = required_free_bytes(files)
    require(free >= required, "benchmark_insufficient_free_space")
    initialize(path)
    root = path / "copy"
    groups = (files + FANOUT - 1) // FANOUT
    config_path = path / "docrefactor.toml"
    # Count the root and all fixture directories, plus one spare entry.
    config_path.write_text(CONFIG.replace("max_entries = 100000",
                           f"max_entries = {files + groups + 2}"), encoding="utf-8")
    config = load_config(config_path)
    metrics: dict[str, object] = {}

    def create_fixture() -> None:
        for group in range(groups):
            directory = root / folder_name(group)
            directory.mkdir()
            for index in range(group * FANOUT, min(files, (group + 1) * FANOUT)):
                (directory / file_name(index)).write_bytes(payload(index, False))

    def modify_fixture() -> None:
        for index in range(0, files, modify_every):
            (root / folder_name(index // FANOUT) / file_name(index)).write_bytes(payload(index, True))

    def validate(scan_id: str, *, modified: bool) -> tuple[str, int]:
        digest = hashlib.sha256()
        total_bytes = 0

        def verify_directory(parent: str, expected: set[str]) -> None:
            # At the root, the set is at most 4,000 group names; below it at
            # most 250 files. Verify inventory pages against the actual tree.
            seen: set[str] = set()
            after = ""
            while True:
                result = page(config, 0, parent=parent, after=after, limit=1000, scan_id=scan_id)
                for row in result["items"]:
                    relative = row["relative_path"]
                    require(relative in expected and relative not in seen,
                            "benchmark_inventory_paths_mismatch")
                    target = root / relative
                    info = target.lstat()
                    directory = stat.S_ISDIR(info.st_mode)
                    require(row["kind"] == ("directory" if directory else "file")
                            and row["size"] == (None if directory else info.st_size)
                            and row["mtime_ns"] == info.st_mtime_ns
                            and row["nlink"] == info.st_nlink,
                            "benchmark_inventory_metadata_mismatch")
                    seen.add(relative)
                if result["next_after"] is None:
                    break
                after = result["next_after"]
            require(seen == expected, "benchmark_inventory_paths_mismatch")

        expected_groups = {folder_name(group) for group in range(groups)}
        require({p.name for p in root.iterdir()} == expected_groups, "benchmark_source_paths_mismatch")
        verify_directory(".", expected_groups)
        for group in range(groups):
            folder = folder_name(group)
            indices = range(group * FANOUT, min(files, (group + 1) * FANOUT))
            names = {file_name(index) for index in indices}
            require({p.name for p in (root / folder).iterdir()} == names,
                    "benchmark_source_paths_mismatch")
            verify_directory(folder, {folder + "/" + name for name in names})
            for index in indices:
                relative = folder + "/" + file_name(index)
                expected = payload(index, modified and index % modify_every == 0)
                data = (root / relative).read_bytes()
                require(data == expected, "benchmark_source_bytes_mismatch")
                total_bytes += len(data)
                digest.update(relative.encode("ascii") + b"\0" + hashlib.sha256(data).digest())
        return digest.hexdigest(), total_bytes

    phase(metrics, "fixture", create_fixture)
    initial = phase(metrics, "initial_scan", lambda: scan(config))
    require(initial["status"] == "completed", "benchmark_scan_incomplete")
    baseline_digest, initial_bytes = phase(
        metrics, "initial_validation", lambda: validate(initial["scan_id"], modified=False))
    require(initial["counts"] == {"directory": groups + 1, "file": files}
            and initial["logical_file_bytes"] == initial_bytes and not initial["issues"],
            "benchmark_report_mismatch")
    phase(metrics, "modify_fixture", modify_fixture)
    final = phase(metrics, "final_scan", lambda: scan(config))
    require(final["status"] == "completed", "benchmark_scan_incomplete")
    final_digest, final_bytes = phase(
        metrics, "final_validation", lambda: validate(final["scan_id"], modified=True))
    require(final["counts"] == initial["counts"] and final["logical_file_bytes"] == final_bytes
            and not final["issues"], "benchmark_report_mismatch")
    changed = (files + modify_every - 1) // modify_every
    # One dynamic comparison: repeated aggregate queries for every page are
    # not a scalable measurement. Full inventory validation above is exact.
    delta = phase(metrics, "delta_summary", lambda: compare(
        config, initial["scan_id"], final["scan_id"], limit=1))
    require(delta["counts"] == {"added": 0, "missing": 0, "metadata_changed": changed},
            "benchmark_delta_counts_mismatch")
    require(baseline_digest != final_digest, "benchmark_manifest_unchanged")
    peak = resources().get("peak_resident_bytes")
    result = {
        "status": "completed", "fixture": "synthetic_only", "seed": SEED,
        "files": files, "directories": groups + 1, "modify_every": modify_every,
        "modified_files": changed, "initial_logical_bytes": initial_bytes,
        "final_logical_bytes": final_bytes, "initial_manifest_sha256": baseline_digest,
        "final_manifest_sha256": final_digest, "manifest_verified": True,
        "source_bytes_verified_after_analysis": True, "delta_counts": delta["counts"],
        "phases": metrics, "db_bytes": (config.state / "inventory.sqlite3").stat().st_size,
        "free_bytes_before": free, "estimated_required_free_bytes": required,
        "peak_memory_measured": peak is not None, "process_peak_resident_bytes": peak,
        "io_counter_source": "windows_process_io_counters" if sys.platform == "win32"
                             else "linux_proc_self_io" if sys.platform.startswith("linux") else "unavailable",
        "environment": {"os": platform.system(), "release": platform.release(),
                        "machine": platform.machine(), "python": platform.python_version(),
                        "sqlite": sqlite3.sqlite_version, "logical_cpus": os.cpu_count()},
        "initial_metadata_efficiency": initial["metadata_efficiency"],
        "final_metadata_efficiency": final["metadata_efficiency"],
        "timing_samples": 1, "os_cache_controlled": False, "model_calls": 0,
        "source_scope": "new_synthetic_workspace_only",
    }
    (path / "scale-result.json").write_text(json.dumps(result, sort_keys=True), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new, nonexistent synthetic workspace")
    parser.add_argument("--files", type=int, required=True)
    parser.add_argument("--modify-every", type=int, default=100)
    args = parser.parse_args()
    try:
        result = run(args.path, files=args.files, modify_every=args.modify_every)
    except (AuditError, OSError, sqlite3.Error) as exc:
        category = str(exc) if isinstance(exc, AuditError) else "scale_benchmark_operation_failed"
        print(json.dumps({"status": "error", "category": category}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

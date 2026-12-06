"""Reproducible, exclusively synthetic filesystem acceptance benchmark.

Creates a NEW workspace; never accepts an existing source tree. Timing is
observational, not an SLA or a cold OS-cache measurement.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import random
import sqlite3
import sys
import time
from pathlib import Path
from typing import Callable, TypeVar

from .core import AuditError, Config, load_config
from .demo import initialize
from .inventory import scan
from .query import page
from .reconcile import compare, materialize

T = TypeVar("T")
SEED = 20261204


def timed(metrics: dict[str, float], name: str, task: Callable[[], T]) -> T:
    start = time.perf_counter()
    result = task()
    metrics[name] = time.perf_counter() - start
    return result


def require(condition: bool, category: str) -> None:
    if not condition:
        raise AuditError(category)


def ground_truth(root: Path, expected: dict[str, bytes]) -> None:
    actual = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    require(actual == set(expected), "benchmark_source_paths_mismatch")
    for relative, content in expected.items():
        require((root / relative).read_bytes() == content, "benchmark_source_bytes_mismatch")


def inventory_truth(config: Config, scan_id: str, expected: dict[str, bytes]) -> int:
    # Validate the public paginated query rather than reading the SQLite table.
    observed = {}
    pending = ["."]
    seen_dirs = {"."}
    while pending:
        parent = pending.pop()
        after = ""
        while True:
            result = page(config, 0, parent=parent, after=after, limit=100, scan_id=scan_id)
            for item in result["items"]:
                relative = item["relative_path"]
                require(relative not in observed and relative not in seen_dirs,
                        "benchmark_duplicate_observation")
                if item["kind"] == "directory":
                    seen_dirs.add(relative)
                    pending.append(relative)
                elif item["kind"] == "file":
                    observed[relative] = item["size"]
                else:
                    raise AuditError("benchmark_unexpected_item_kind")
            if result["next_after"] is None:
                break
            after = result["next_after"]
    dirs = {"."}
    for relative in expected:
        dirs.update(parent.as_posix() for parent in Path(relative).parents)
    require(seen_dirs == dirs, "benchmark_inventory_directories_mismatch")
    require(observed == {p: len(data) for p, data in expected.items()},
            "benchmark_inventory_files_mismatch")
    return len(seen_dirs)


def run(path: Path, *, files: int = 1000, modified: int = 100, varied: bool = False) -> dict[str, object]:
    if (type(files) is not int or not 10 <= files <= 10_000
            or type(modified) is not int or not 1 <= modified <= files):
        raise AuditError("invalid_benchmark_size")
    metrics: dict[str, float] = {}
    start = time.perf_counter()
    initialize(path, synthetic=False)
    root = path / "copy"
    config = load_config(path / "docrefactor.toml")
    generator = random.Random(SEED)
    expected: dict[str, bytes] = {}
    # Use a fixed number of files per directory and independent project groups.
    for index in range(files):
        if varied:
            extension = (".txt", ".md", ".csv", ".log", "")[index % 5]
            name = f"department-{index // 1000:02}/project-{index // 250:03}/document-é-{index:05}{extension}"
            header = f"Synthetic fixture {index} {generator.randrange(1 << 32):08x}\n".encode()
            size = (64, 256, 1024, 4096, 16384)[index % 5]
            raw = (header * ((size + len(header) - 1) // len(header)))[:size]
        else:
            name = f"department-{index // 500:02}/project-{index // 50:03}/document-{index:05}.txt"
            raw = f"Synthetic fixture {index} {generator.randrange(1 << 32):08x}\n".encode()
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(raw)
        expected[name] = raw
    original = {p: hashlib.sha256(raw).hexdigest() for p, raw in expected.items()}
    metrics["fixture_seconds"] = time.perf_counter() - start
    initial = timed(metrics, "initial_scan_seconds", lambda: scan(config))
    require(initial["status"] == "completed", "benchmark_scan_incomplete")
    directories = timed(metrics, "inventory_validation_seconds",
                        lambda: inventory_truth(config, initial["scan_id"], expected))
    ground_truth(root, expected)
    repeated = timed(metrics, "unchanged_rescan_seconds", lambda: scan(config))
    require(repeated["status"] == "completed", "benchmark_scan_incomplete")
    require(not any(compare(config, initial["scan_id"], repeated["scan_id"])["counts"].values()),
            "benchmark_unchanged_delta_mismatch")
    changed = sorted(generator.sample(sorted(expected), modified))
    for relative in changed:
        expected[relative] += b"synthetic revision with changed length\n"
        (root / relative).write_bytes(expected[relative])
    target = timed(metrics, "modified_rescan_seconds", lambda: scan(config))
    require(target["status"] == "completed", "benchmark_scan_incomplete")
    base_id, target_id = repeated["scan_id"], target["scan_id"]
    def collect() -> list[dict[str, object]]:
        rows = []
        after = ""
        while True:
            result = compare(config, base_id, target_id, after=after, limit=20)
            rows.extend(result["items"])
            require(result["counts"] == {"added": 0, "missing": 0, "metadata_changed": modified},
                    "benchmark_delta_counts_mismatch")
            if result["next_after"] is None:
                return rows
            after = result["next_after"]
    dynamic = timed(metrics, "dynamic_delta_pages_seconds", collect)
    require([row["relative_path"] for row in dynamic] == changed, "benchmark_delta_paths_mismatch")
    saved = timed(metrics, "materialize_seconds",
                  lambda: materialize(config, base_id, target_id, confirmed=True))
    require(saved["delta_materialized"], "benchmark_materialization_missing")
    cached = timed(metrics, "materialized_delta_pages_seconds", collect)
    require(cached == dynamic, "benchmark_delta_cache_mismatch")
    inventory_truth(config, target_id, expected)
    ground_truth(root, expected)
    manifest = {"seed": SEED, "original_sha256": original, "modified_paths": changed,
                "final_sha256": {p: hashlib.sha256(raw).hexdigest() for p, raw in expected.items()}}
    (path / "benchmark-manifest.json").write_text(json.dumps(manifest, sort_keys=True), encoding="utf-8")
    return {
        "status": "completed", "fixture": "synthetic_only", "seed": SEED,
        "files": files, "directories": directories, "total_items": files + directories,
        "fixture_profile": "varied_sizes_and_names" if varied else "small_uniform_text",
        "modified_files": modified, "final_logical_bytes": sum(map(len, expected.values())),
        "environment": {"os": platform.system(), "release": platform.release(),
                        "machine": platform.machine(), "python": platform.python_version(),
                        "sqlite": sqlite3.sqlite_version, "logical_cpus": os.cpu_count()},
        "seconds": {k: round(v, 6) for k, v in metrics.items()},
        "db_bytes": (config.state / "inventory.sqlite3").stat().st_size,
        "initial_metadata_efficiency": initial["metadata_efficiency"],
        "modified_metadata_efficiency": target["metadata_efficiency"],
        "delta_counts": saved["counts"], "manifest_verified": True,
        "source_bytes_verified_after_analysis": True,
        "timing_samples": 1, "os_cache_controlled": False, "peak_memory_measured": False,
        "model_calls": 0, "source_scope": "new_synthetic_workspace_only",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, help="new, nonexistent synthetic workspace")
    parser.add_argument("--files", type=int, default=1000)
    parser.add_argument("--modified", type=int, default=100)
    parser.add_argument("--varied", action="store_true")
    args = parser.parse_args()
    try:
        result = run(args.path, files=args.files, modified=args.modified, varied=args.varied)
    except (AuditError, OSError, sqlite3.Error) as exc:
        category = str(exc) if isinstance(exc, AuditError) else "benchmark_operation_failed"
        print(json.dumps({"status": "error", "category": category}), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Read-only evidence for the fixed fictional L1 demo, not arbitrary sources.

Run from the checkout containing a newly generated synthetic-demo. This
trusted static fixture check is not an OS isolation or ACL verifier.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tomllib

# Independent expected demo contract, deliberately not imported from the writer.
FILES = {
    "engineering/project-a/report.txt": b"Fictional engineering report\n",
    "engineering/project-a/report-copy.txt": b"Fictional engineering report\n",
    "engineering/project-a/notes.md": b"# Fictional notes\n",
    "engineering/project-b/report.txt": b"Fictional engineering report\n",
    "administration/registro.txt": b"Synthetic administrative record\n",
}
DIRECTORIES = {".", "engineering", "engineering/project-a", "engineering/project-b",
               "administration", "empty"}
EXPECTED_MANIFEST = {
    "files": sorted(FILES), "directories": sorted(DIRECTORIES),
    "expected_file_bytes": sum(map(len, FILES.values())),
    "expected_sibling_equal": ["engineering/project-a/report.txt",
                               "engineering/project-a/report-copy.txt"],
}
EXPECTED_CONFIG = {
    "schema_version": 1, "roots": ["./copy"], "max_depth": 64,
    "max_entries": 100000, "cloud_enabled": False, "source_writes_enabled": False,
}


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError(code)


def checked_stat(path: Path, *, directory: bool) -> os.stat_result:
    info = path.lstat()
    require(not stat.S_ISLNK(info.st_mode)
            and not getattr(info, "st_file_attributes", 0) & 0x400,
            "fixture_link_unsupported")
    require(stat.S_ISDIR(info.st_mode) if directory else
            stat.S_ISREG(info.st_mode) and info.st_nlink == 1,
            "fixture_kind_unsupported")
    return info


def observation(info: os.stat_result) -> list[int]:
    # Access time changes on reads. This is not a native ACL/rights check.
    return [info.st_dev, info.st_ino, info.st_mode, info.st_nlink,
            info.st_uid, info.st_gid, info.st_mtime_ns, info.st_ctime_ns,
            getattr(info, "st_file_attributes", 0)]


def bounded_read(path: Path, limit: int, *, volume: int) -> tuple[bytes, os.stat_result]:
    before = checked_stat(path, directory=False)
    require(before.st_dev == volume and 0 <= before.st_size <= limit,
            "fixture_size_or_volume_changed")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        # Path and handle observations can expose different metadata on
        # Windows. Bind the open handle to the exact file identity and size,
        # then compare each observation with a second observation of its own
        # kind. Do not equate path and handle timestamp representations.
        require(bool(before.st_ino)
                and (opened.st_dev, opened.st_ino, opened.st_size)
                == (before.st_dev, before.st_ino, before.st_size)
                and stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1
                and not getattr(opened, "st_file_attributes", 0) & 0x400,
                "fixture_handle_identity_changed")
        data = stream.read(limit + 1)
        after = os.fstat(stream.fileno())
        current = checked_stat(path, directory=False)
        require(len(data) == before.st_size and after.st_size == opened.st_size
                and current.st_size == before.st_size
                and observation(after) == observation(opened)
                and observation(current) == observation(before),
                "fixture_changed_during_read")
    # Use one consistent path-based representation for the before/after
    # fingerprint on both OS; retain the handle stability check above.
    return data, current


def snapshot(workspace: Path) -> dict[str, object]:
    workspace = workspace.absolute()
    require(workspace.name == "synthetic-demo" and ".." not in workspace.parts,
            "fixed_demo_required")
    for parent in (*reversed(workspace.parents), workspace):
        checked_stat(parent, directory=True)
    workspace_info = checked_stat(workspace, directory=True)
    volume = workspace_info.st_dev
    manifest, _ = bounded_read(workspace / "manifest.json", 8192, volume=volume)
    require(json.loads(manifest) == EXPECTED_MANIFEST, "fixture_manifest_mismatch")
    config, _ = bounded_read(workspace / "docrefactor.toml", 8192, volume=volume)
    require(tomllib.loads(config.decode("utf-8")) == EXPECTED_CONFIG, "fixture_config_mismatch")
    root = workspace / "copy"
    rows = []
    directories = {}

    for relative in sorted(DIRECTORIES, key=lambda p: (len(Path(p).parts), p)):
        path = root / relative
        before = checked_stat(path, directory=True)
        require(before.st_dev == volume, "fixture_volume_changed")
        expected_children = {Path(p).name for p in (DIRECTORIES | set(FILES)) - {"."}
                             if Path(p).parent == Path(relative)}
        with os.scandir(path) as entries:
            observed = set()
            for item in entries:
                require(item.name in expected_children, "fixture_unexpected_entry")
                observed.add(item.name)
        require(observed == expected_children, "fixture_missing_entry")
        directories[relative] = before
        rows.append(["directory", relative, observation(before)])

    for relative, expected in sorted(FILES.items()):
        raw, info = bounded_read(root / relative, len(expected), volume=volume)
        require(raw == expected, "fixture_bytes_mismatch")
        rows.append(["file", relative, len(raw), hashlib.sha256(raw).hexdigest(),
                     observation(info)])

    for relative, before in directories.items():
        require(observation(checked_stat(root / relative, directory=True)) == observation(before),
                "fixture_directory_changed")
    fingerprint = hashlib.sha256(json.dumps(
        rows, separators=(",", ":"), ensure_ascii=True).encode("ascii")).hexdigest()
    return {"status": "verified", "files": len(FILES), "directories": len(DIRECTORIES),
            "bytes": EXPECTED_MANIFEST["expected_file_bytes"], "source_fingerprint": fingerprint,
            "manifest_matches": True, "expected_bytes_match": True,
            "native_acl_verified": False, "os_readonly_verified": False,
            "transient_writes_excluded": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expect", help="Exact before-run source fingerprint")
    args = parser.parse_args()
    try:
        require(args.expect is None or bool(re.fullmatch(r"[a-f0-9]{64}", args.expect)),
                "invalid_expected_fingerprint")
        result = snapshot(Path("synthetic-demo"))
        if args.expect is not None:
            require(result["source_fingerprint"] == args.expect, "source_fingerprint_changed")
            result["before_after_match"] = True
    except (OSError, ValueError, UnicodeError) as exc:
        # Fixed category only; never print local paths or content.
        code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]+", str(exc)) else "fixture_check_failed"
        result = {"status": "failed", "category": code}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

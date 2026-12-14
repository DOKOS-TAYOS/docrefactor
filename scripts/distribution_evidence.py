"""CI-only wheelhouse and installed-preview evidence, not artifact authenticity.

Bind pip's offline installation reports to the local wheel bytes and exact
dependency pins. Compare the project package in the wheel and installed
environment with the checked-out source. Never upload reports or artifacts.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import re
import stat
import sys
import tomllib
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit
from urllib.request import url2pathname

from scripts.dependency_inventory import MAX_NOTICE_BYTES, canonical, expected, inspect, notice_path

MAX_REPORT_BYTES = 8 * 1024**2
MAX_WHEEL_BYTES = 256 * 1024**2
MAX_PACKAGE_BYTES = 64 * 1024**2
MAX_MEMBER_BYTES = 16 * 1024**2
MAX_MEMBERS = 10000


def require(condition: bool, code: str) -> None:
    if not condition:
        raise ValueError(code)


def file_digest(path: Path, limit: int = MAX_WHEEL_BYTES) -> str:
    require(path.is_file() and not path.is_symlink(), "invalid_evidence_file")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024**2):
            size += len(chunk)
            require(size <= limit, "evidence_size_limit")
            digest.update(chunk)
    return digest.hexdigest()


def read_report(path: Path) -> dict:
    require(path.is_file() and not path.is_symlink(), "invalid_report_file")
    with path.open("rb") as stream:
        raw = stream.read(MAX_REPORT_BYTES + 1)
    require(len(raw) <= MAX_REPORT_BYTES, "report_size_limit")
    value = json.loads(raw)
    require(type(value) is dict, "report_invalid")
    return value


def bind_wheelhouse(reports: list[dict], wheelhouse: Path,
                    pins: dict[str, str]) -> list[dict[str, str]]:
    root = wheelhouse.resolve(strict=True)
    require(root.is_dir(), "wheelhouse_invalid")
    selected = {}
    seen = set()
    for report in reports:
        require(report.get("version") == "1" and type(report.get("install")) is list,
                "report_version_or_shape_invalid")
        for item in report["install"]:
            require(type(item) is dict and type(item.get("metadata")) is dict
                    and type(item.get("download_info")) is dict, "report_item_invalid")
            require(item.get("is_yanked") is False, "yanked_installation")
            meta = item["metadata"]
            name = canonical(meta["name"])
            version = meta["version"]
            require(name in pins and pins[name] == version and name not in selected,
                    "wheel_pin_or_duplicate_mismatch")
            download = item["download_info"]
            url = urlsplit(download["url"])
            require(url.scheme == "file" and not url.netloc and not url.query
                    and not url.fragment, "nonlocal_wheel_report")
            path = Path(url2pathname(url.path))
            require(path.is_absolute() and path.parent.resolve(strict=True) == root
                    and path.suffix == ".whl" and not path.is_symlink(),
                    "wheel_outside_wheelhouse")
            path = path.resolve(strict=True)
            require(path.parent == root and path.name not in seen,
                    "wheel_outside_or_reused")
            recorded = download["archive_info"]["hashes"]["sha256"]
            require(type(recorded) is str and bool(re.fullmatch(r"[a-f0-9]{64}", recorded)),
                    "wheel_hash_missing")
            actual = file_digest(path)
            require(actual == recorded, "wheel_hash_mismatch")
            seen.add(path.name)
            selected[name] = {"name": name, "version": version,
                              "wheel": path.name, "sha256": actual}
    require(set(selected) == set(pins), "wheel_pin_closure_incomplete")
    require(seen == {p.name for p in root.iterdir() if p.suffix == ".whl"},
            "wheelhouse_closure_mismatch")
    return [selected[name] for name in sorted(selected)]


def wheel_notices(wheel: Path, component: dict) -> list[tuple[dict, bytes]]:
    """Bind the wheel's notice bytes to the verified installed notice inventory.

    Only the finite dist-info notice scope is covered, not bundled native or
    OS components. Never extract archive paths to the filesystem.
    """
    name = component["name"]
    require(type(name) is str and bool(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)),
            "invalid_notice_component")
    rows = component["notice_files"]
    require(type(rows) is list and 0 < len(rows) <= 64,
            "notice_inventory_missing_or_limit")
    expected_rows = {}
    seen = set()
    for row in rows:
        path = row["path"]
        require(type(path) is str and len(path) <= 512 and notice_path(path)
                and "\\" not in path and ":" not in path
                and all(part not in {"", ".", ".."} for part in path.split("/"))
                and path.casefold() not in seen
                and canonical(path.split("/")[0].removesuffix(".dist-info").rsplit("-", 1)[0]) == name
                and type(row["bytes"]) is int and 0 < row["bytes"] <= MAX_NOTICE_BYTES
                and type(row["sha256"]) is str and bool(re.fullmatch(r"[a-f0-9]{64}", row["sha256"]))
                and row["record_sha256_matches"] is True,
                "invalid_notice_inventory")
        seen.add(path.casefold())
        expected_rows[path] = row
    require(wheel.is_file() and not wheel.is_symlink() and wheel.stat().st_size <= MAX_WHEEL_BYTES,
            "invalid_notice_wheel")
    results = []
    with zipfile.ZipFile(wheel) as archive:
        members = archive.infolist()
        require(0 < len(members) <= MAX_MEMBERS, "wheel_member_limit")
        matches = {}
        member_names = set()
        for member in members:
            path = member.filename
            require(path and not PurePosixPath(path).is_absolute()
                    and "\\" not in path and ":" not in path
                    and all(part not in {"", ".", ".."} for part in path.rstrip("/").split("/"))
                    and path.casefold() not in member_names
                    and not stat.S_ISLNK(member.external_attr >> 16),
                    "wheel_member_unsupported")
            member_names.add(path.casefold())
            if not member.is_dir() and notice_path(path):
                matches[path] = member
        require(set(matches) == set(expected_rows), "wheel_notice_set_mismatch")
        total = 0
        for ordinal, path in enumerate(sorted(matches), 1):
            member, row = matches[path], expected_rows[path]
            total += member.file_size
            require(member.file_size == row["bytes"] and total <= 8 * MAX_NOTICE_BYTES
                    and not member.flag_bits & 1, "wheel_notice_size_or_encryption")
            with archive.open(member) as stream:
                raw = stream.read(MAX_NOTICE_BYTES + 1)
            require(len(raw) == row["bytes"] and hashlib.sha256(raw).hexdigest() == row["sha256"],
                    "wheel_notice_hash_mismatch")
            # Construct a flat, portable destination independent of archive names.
            relative = f"LICENSE_NOTICES/{name}/{ordinal:02d}.txt"
            results.append(({"archive_member": path, "bundle_path": relative,
                             "bytes": len(raw), "sha256": row["sha256"]}, raw))
    return results


def package_files(root: Path) -> dict[str, Path]:
    require(root.is_dir() and not root.is_symlink(), "package_tree_invalid")
    files = {}
    total = 0
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if "__pycache__" in relative.parts:
            continue
        require(not path.is_symlink(), "package_symlink")
        if path.is_dir():
            continue
        name = "docrefactor/" + relative.as_posix()
        require(path.is_file() and (path.suffix == ".py" or
                (relative.parts[0] == "web" and path.suffix in {".js", ".css", ".html"})),
                "unexpected_package_file")
        size = path.stat().st_size
        total += size
        require(size <= MAX_MEMBER_BYTES and total <= MAX_PACKAGE_BYTES
                and len(files) < MAX_MEMBERS, "package_size_limit")
        files[name] = path
    require(bool(files) and "docrefactor/__init__.py" in files, "package_tree_empty")
    return files


def verify_payload(wheel: Path, source: Path, installed: Path) -> dict[str, int]:
    source_files = package_files(source)
    installed_files = package_files(installed)
    require(set(source_files) == set(installed_files), "installed_package_file_set_mismatch")
    with zipfile.ZipFile(wheel) as archive:
        members = archive.infolist()
        require(0 < len(members) <= MAX_MEMBERS, "wheel_member_limit")
        seen, package = set(), {}
        for member in members:
            name = member.filename
            relative = PurePosixPath(name)
            require(name and not relative.is_absolute() and not relative.drive
                    and "\\" not in name and ":" not in name
                    and all(part not in {".", "..", ""} for part in name.rstrip("/").split("/"))
                    and name.casefold() not in seen
                    and not stat.S_ISLNK(member.external_attr >> 16),
                    "wheel_member_unsupported")
            seen.add(name.casefold())
            if not member.is_dir() and name.startswith("docrefactor/"):
                package[name] = member
        require(set(package) == set(source_files), "wheel_package_file_set_mismatch")
        total = 0
        for name, source_path in source_files.items():
            entry = package[name]
            total += entry.file_size
            require(entry.file_size <= MAX_MEMBER_BYTES and total <= MAX_PACKAGE_BYTES,
                    "package_size_limit")
            with archive.open(entry) as stream:
                raw = stream.read(MAX_MEMBER_BYTES + 1)
            require(len(raw) == entry.file_size and raw == source_path.read_bytes()
                    and raw == installed_files[name].read_bytes(), "wheel_package_bytes_mismatch")
    return {"package_files": len(source_files), "package_bytes": total,
            "web_assets": sum(name.startswith("docrefactor/web/") for name in source_files)}


def verify(root: Path, wheelhouse: Path, reports: list[Path]) -> dict[str, object]:
    require(sys.prefix != sys.base_prefix, "isolated_environment_required")
    root = root.resolve(strict=True)
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    pins = expected(project, ["server"], sys.platform)
    require(set(read_report(reports[0]).keys()) >= {"version", "install"}, "base_report_invalid")
    records = bind_wheelhouse([read_report(path) for path in reports], wheelhouse, pins)
    inventory = inspect(root / "pyproject.toml", ["server"])
    require(inventory["status"] == "verified", "installed_dependency_inventory_failed")
    dist = metadata.distribution("docrefactor")
    installed = Path(dist.locate_file("docrefactor")).resolve(strict=True)
    require(installed.is_relative_to(Path(sys.prefix).resolve(strict=True)), "installed_package_outside_environment")
    wheel_name = next(row["wheel"] for row in records if row["name"] == "docrefactor")
    payload = verify_payload(wheelhouse / wheel_name, root / "src/docrefactor", installed)
    return {"status": "verified", "platform": sys.platform, "wheels": records,
            **payload, "installed_pin_and_record_checks": True,
            "artifact_authenticity_verified": False, "complete_sbom": False,
            "license_compliance_certified": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--wheelhouse", type=Path, required=True)
    parser.add_argument("--reports", type=Path, nargs=2, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.root, args.wheelhouse, args.reports)
    except (OSError, ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as exc:
        # Never echo report URLs, local paths or untrusted metadata.
        code = str(exc) if type(exc) is ValueError and re.fullmatch(r"[a-z_]+", str(exc)) else "distribution_evidence_failed"
        result = {"status": "failed", "category": code}
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

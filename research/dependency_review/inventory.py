"""Inspect downloaded research wheels without installing or importing them.

The proposed lock is an acquisition record, not a reviewed allowlist.
Only static ZIP metadata and bounded notice bytes are read.
"""
from __future__ import annotations

import argparse
import email.policy
import hashlib
import json
import re
import sys
import zipfile
from email.parser import BytesParser
from pathlib import Path, PurePosixPath

PROFILES = {
    "markitdown": {
        "name": "markitdown", "version": "0.1.10",
        "extras": "[docx,pdf,pptx,xlsx]",
        "sha256": "06972598b8181beac613fb4187625516f88f9c541a62db667a53f0b7edba7a1d",
    },
    "presidio": {
        "name": "presidio-analyzer", "version": "2.2.366",
        "extras": "",
        "sha256": "ae5f29b92d3751521ecc6e5d59b93167381488692c371f9816af72681d3592a9",
    },
}
MAX_WHEELS = 128
MAX_WHEEL_BYTES = 256 * 1024**2
MAX_TOTAL_BYTES = 768 * 1024**2
MAX_ENTRIES = 100_000
MAX_METADATA_BYTES = 1024**2
MAX_NOTICE_BYTES = 2 * 1024**2
MAX_NOTICES = 128
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*")
NOTICE = re.compile(r"(?:licen[cs]es?|copying|notices?|copyright|third[-_ ]?party[-_ ]?(?:notices?|licen[cs]es?))(?:[._-].*)?", re.I)


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024**2):
            digest.update(chunk)
    return digest.hexdigest()


def read_bounded(archive: zipfile.ZipFile, entry: zipfile.ZipInfo, limit: int) -> bytes:
    if entry.file_size > limit:
        raise ValueError("wheel_member_size_limit")
    with archive.open(entry) as stream:
        data = stream.read(limit + 1)
    if len(data) != entry.file_size or len(data) > limit:
        raise ValueError("wheel_member_size_limit")
    return data


def inspect(path: Path) -> dict[str, object]:
    if path.is_symlink() or not path.is_file() or path.suffix != ".whl":
        raise ValueError("wheel_file_required")
    size = path.stat().st_size
    if not 0 < size <= MAX_WHEEL_BYTES:
        raise ValueError("wheel_size_limit")
    with zipfile.ZipFile(path) as archive:
        entries = archive.infolist()
        if not 0 < len(entries) <= MAX_ENTRIES:
            raise ValueError("wheel_entry_limit")
        names = set()
        for entry in entries:
            value = entry.filename
            parts = value.rstrip("/").split("/")
            if (value != entry.orig_filename or "\\" in value or
                    any(part in {"", ".", ".."} or ":" in part for part in parts)
                    or value in names):
                raise ValueError("wheel_unsafe_member")
            names.add(value)
        metadata_entries = [entry for entry in entries
                            if len(PurePosixPath(entry.filename).parts) == 2
                            and entry.filename.endswith(".dist-info/METADATA")]
        if len(metadata_entries) != 1:
            raise ValueError("wheel_metadata_cardinality")
        metadata_entry = metadata_entries[0]
        message = BytesParser(policy=email.policy.default).parsebytes(
            read_bounded(archive, metadata_entry, MAX_METADATA_BYTES))
        if len(message.get_all("Name", [])) != 1 or len(message.get_all("Version", [])) != 1:
            raise ValueError("wheel_metadata_identity")
        name, version = str(message["Name"]), str(message["Version"])
        if not NAME.fullmatch(name) or not VERSION.fullmatch(version):
            raise ValueError("wheel_metadata_identity")
        dist_info = PurePosixPath(metadata_entry.filename).parts[0]
        notices = []
        total_notice_bytes = 0
        for entry in entries:
            if entry.is_dir():
                continue
            parts = PurePosixPath(entry.filename).parts
            # Legacy wheels may put notices outside .dist-info.
            if not (NOTICE.fullmatch(parts[-1]) or
                    (len(parts) >= 3 and parts[0] == dist_info and parts[1] == "licenses")):
                continue
            total_notice_bytes += entry.file_size
            if len(notices) >= MAX_NOTICES or total_notice_bytes > MAX_NOTICE_BYTES:
                raise ValueError("wheel_notice_limit")
            raw = read_bounded(archive, entry, MAX_NOTICE_BYTES)
            notices.append({"path": entry.filename, "bytes": len(raw),
                            "sha256": hashlib.sha256(raw).hexdigest(),
                            "text": raw.decode("utf-8", errors="replace")})
        return {
            "name": canonical(name), "version": version, "filename": path.name,
            "sha256": digest_file(path), "bytes": size,
            "license_expression": message.get("License-Expression"),
            "license_metadata": message.get("License"),
            "license_classifiers": [str(v) for v in message.get_all("Classifier", [])
                                    if str(v).startswith("License ::")],
            "requires_dist": [str(v) for v in message.get_all("Requires-Dist", [])],
            "requires_python": message.get("Requires-Python"),
            "project_urls": [str(v) for v in message.get_all("Project-URL", [])],
            "declared_license_files": [str(v) for v in message.get_all("License-File", [])],
            "notices": notices, "notice_missing": not notices,
        }


def review(profile: str, directory: Path) -> dict[str, object]:
    expected = PROFILES[profile]
    paths = sorted(directory.iterdir())
    if not 0 < len(paths) <= MAX_WHEELS:
        raise ValueError("wheel_count_limit")
    if any(path.is_symlink() or not path.is_file() or path.suffix != ".whl" for path in paths):
        raise ValueError("wheel_file_required")
    if sum(path.stat().st_size for path in paths) > MAX_TOTAL_BYTES:
        raise ValueError("wheelhouse_size_limit")
    rows = sorted((inspect(path) for path in paths), key=lambda row: row["name"])
    by_name = {row["name"]: row for row in rows}
    if len(by_name) != len(rows):
        raise ValueError("duplicate_wheel_distribution")
    root = by_name.get(expected["name"])
    if root is None or root["version"] != expected["version"] or root["sha256"] != expected["sha256"]:
        raise ValueError("root_wheel_mismatch")
    lock = []
    for row in rows:
        extras = expected["extras"] if row["name"] == expected["name"] else ""
        lock.append(f'{row["name"]}{extras}=={row["version"]} --hash=sha256:{row["sha256"]}')
    return {
        "profile": profile, "python": sys.version.split()[0], "platform": sys.platform,
        "package_count": len(rows), "wheel_bytes": sum(row["bytes"] for row in rows),
        "root_hash_verified": True, "packages": rows, "proposed_lock": lock,
        "missing_notices": [row["name"] for row in rows if row["notice_missing"]],
        "candidate_executed": False, "candidate_installed": False, "model_downloaded": False,
        "transitive_hashes_reviewed": False, "license_review_complete": False,
        "provenance_verified": False, "approved_for_execution": False,
    }


def verify_observed(profile: str, report: dict[str, object], snapshot: dict[str, object]) -> None:
    """Compare exact artifact identity, not mutable notice classification."""
    if (snapshot.get("profile") != profile or report.get("profile") != profile
            or snapshot.get("review_state") != "observed_not_approved"
            or snapshot.get("approved_for_execution") is not False
            or report.get("root_hash_verified") is not True):
        raise ValueError("invalid_observed_snapshot")
    fields = ("name", "version", "filename", "sha256", "bytes")
    def identities(rows: list[dict[str, object]]) -> list[tuple[object, ...]]:
        return sorted(tuple(row[key] for key in fields) for row in rows)
    if (report["package_count"] != snapshot["package_count"]
            or report["wheel_bytes"] != snapshot["wheel_bytes"]
            or report["proposed_lock"] != snapshot["proposed_lock"]
            or identities(report["packages"]) != identities(snapshot["packages"])):
        raise ValueError("observed_wheel_identity_mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=sorted(PROFILES))
    parser.add_argument("wheelhouse", type=Path)
    parser.add_argument("--expected", type=Path, help="historical unapproved acquisition snapshot")
    args = parser.parse_args()
    report = review(args.profile, args.wheelhouse)
    if args.expected is not None:
        snapshot = json.loads(args.expected.read_text(encoding="utf-8"))
        verify_observed(args.profile, report, snapshot)
        report["observed_artifact_identity_verified"] = True
    # Print bounded metadata separately from full notices; individual lines
    # remain readable in CI logs, and the proposed lock can be reviewed.
    for row in report["packages"]:
        for notice in row["notices"]:
            print(json.dumps({"notice_for": row["name"], **notice}, sort_keys=True))
            notice.pop("text")
    print(json.dumps(report, sort_keys=True, default=str))


if __name__ == "__main__":
    main()

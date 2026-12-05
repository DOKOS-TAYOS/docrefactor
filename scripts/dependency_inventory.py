"""Inspect the exact installed dependency profiles in a clean CI environment.

No network, installations, package imports, or source-document access. This
is an installed-distribution inventory, not a wheel hash or vulnerability
audit, SPDX document, or complete license compliance assessment.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import re
import sys
import tomllib
from pathlib import Path, PurePosixPath
from typing import Iterable

PIN = re.compile(r"([a-zA-Z0-9_.-]+)==([a-zA-Z0-9_.+!-]+)(?:;\s*sys_platform\s*==\s*'([a-zA-Z0-9_]+)')?")
TOOLS = frozenset({"pip", "setuptools", "wheel"})
MAX_NOTICE_BYTES = 2 * 1024**2
NOTICE = re.compile(r"^(?:licen[cs]e|copying|notice|copyright|authors)(?:[._-].*)?$", re.I)


def canonical(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def expected(project: dict, profiles: Iterable[str], platform: str) -> dict[str, str]:
    """Fail closed on any dependency expression outside the repository's grammar."""
    result = {canonical(project["name"]): project["version"]}
    requirements = list(project["dependencies"])
    for profile in profiles:
        if profile not in project["optional-dependencies"]:
            raise ValueError("unknown_profile")
        requirements.extend(project["optional-dependencies"][profile])
    for requirement in requirements:
        match = PIN.fullmatch(requirement)
        if match is None:
            raise ValueError("unsupported_dependency_pin")
        name, version, marker = match.groups()
        if marker is not None and marker != platform:
            continue
        name = canonical(name)
        if name in result and result[name] != version:
            raise ValueError("conflicting_dependency_pin")
        result[name] = version
    return result


def compare_versions(pins: dict[str, str], installed: dict[str, str]) -> list[dict[str, str]]:
    issues = []
    for name, version in sorted(pins.items()):
        if name not in installed:
            issues.append({"package": name, "issue": "missing"})
        elif installed[name] != version:
            issues.append({"package": name, "issue": "version_mismatch"})
    for name in sorted(installed.keys() - pins.keys() - TOOLS):
        issues.append({"package": name, "issue": "unexpected"})
    return issues


def notice_path(value: str) -> bool:
    path = PurePosixPath(value)
    return (
        not path.is_absolute() and ".." not in path.parts
        and len(path.parts) >= 2 and path.parts[0].endswith(".dist-info")
        and bool(NOTICE.fullmatch(path.name) or path.parts[1] == "licenses")
    )


def distribution_record(dist: metadata.Distribution) -> dict[str, object]:
    notices = []
    for entry in dist.files or []:
        relative = entry.as_posix()
        if not notice_path(relative):
            continue
        path = Path(dist.locate_file(entry))
        with path.open("rb") as stream:
            raw = stream.read(MAX_NOTICE_BYTES + 1)
        if len(raw) > MAX_NOTICE_BYTES:
            raise ValueError("license_notice_size_limit")
        digest = hashlib.sha256(raw).hexdigest()
        # RECORD may use a different digest or omit it. Report verification
        # only when the installed entry explicitly records SHA-256.
        recorded = entry.hash
        verified = None
        if recorded is not None and recorded.mode == "sha256":
            import base64

            actual = base64.urlsafe_b64encode(bytes.fromhex(digest)).decode().rstrip("=")
            verified = recorded.value == actual
            if not verified:
                raise ValueError("license_notice_record_mismatch")
        notices.append({"path": relative, "bytes": len(raw), "sha256": digest,
                        "record_sha256_matches": verified})
    license_text = dist.metadata.get("License", "")
    classifiers = [c for c in dist.metadata.get_all("Classifier", [])
                   if c.startswith("License ::")]
    expression = dist.metadata.get("License-Expression")
    record = dist.read_text("RECORD")
    if record is None:
        raise ValueError("installed_record_missing")
    if not (expression or license_text or classifiers or notices):
        raise ValueError("license_evidence_missing")
    return {
        "name": canonical(dist.metadata["Name"]), "version": dist.version,
        "license_expression": expression,
        "license_classifiers": sorted(classifiers),
        "license_metadata_sha256": hashlib.sha256(license_text.encode()).hexdigest() if license_text else None,
        "notice_files": sorted(notices, key=lambda n: n["path"]),
        "record_text_sha256": hashlib.sha256(record.encode()).hexdigest(),
        "record_all_files_verified": False,
    }


def inspect(manifest: Path, profiles: list[str]) -> dict[str, object]:
    project = tomllib.loads(manifest.read_text(encoding="utf-8"))["project"]
    pins = expected(project, profiles, sys.platform)
    distributions = {}
    for dist in metadata.distributions():
        name = canonical(dist.metadata["Name"])
        if name in distributions:
            raise ValueError("duplicate_installed_distribution")
        distributions[name] = dist
    versions = {name: dist.version for name, dist in distributions.items()}
    issues = compare_versions(pins, versions)
    if issues:
        return {"status": "failed", "profiles": profiles, "issues": issues}
    packages = [distribution_record(distributions[name]) for name in sorted(pins)]
    return {
        "status": "verified", "profiles": profiles, "python": sys.version.split()[0],
        "platform": sys.platform, "distributions": packages,
        "bootstrap_tools": {name: versions[name] for name in sorted(TOOLS & versions.keys())},
        "all_declared_pins_match": True, "unexpected_distributions": [],
        "vulnerability_audit_performed": False, "wheel_hash_verified": False,
        "license_compliance_certified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=Path("pyproject.toml"))
    parser.add_argument("--profiles", nargs="*", default=[])
    args = parser.parse_args()
    try:
        result = inspect(args.manifest, args.profiles)
    except (ValueError, KeyError, OSError, UnicodeError) as error:
        # Fixed category rather than an arbitrary local path or traceback.
        category = str(error) if isinstance(error, ValueError) and re.fullmatch(r"[a-z_]+", str(error)) else "inventory_failed"
        result = {"status": "failed", "category": category}
    print(json.dumps(result, sort_keys=True, ensure_ascii=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

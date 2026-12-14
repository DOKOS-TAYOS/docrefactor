"""CI-only restricted MVP trial bundle; no document/state inputs or release."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.distribution_evidence import file_digest, read_report, require, wheel_notices
from scripts.trial_sbom import generate as generate_sbom

NATIVE_SCRIPTS = (
    "local_generated_recovery.py", "generated_recovery_roundtrip.py",
    "generated_recovery_probe.py", "local_generated_plan.py",
    "local_generated_move.py", "local_prepared_copy.py", "prepared_copy_worker.py",
    "local_prepared_move.py", "prepared_move_worker.py", "prepared_dependencies.py",
    "local_prepared_code_identity.py", "local_prepared_status.py", "local_mvp_report.py",
)
GUIDES = (
    "docs/MVP_TRIAL_ES.md", "docs/MVP_START_ES.md",
    "docs/MVP_B_MATERIALIZATION_ES.md", "docs/OPERATOR_GUIDE_ES.md",
    "docs/PILOT_START_ES.md", "docs/V2_TRIAL_RECORD_ES.md",
    "docs/V2_CONSOLIDATION.md", "scripts/l1_demo_check.py", "LICENSE",
)


def git(*args: str) -> bytes:
    return subprocess.check_output(["git", *args], timeout=30)


def copy_tracked(path: str, dest: Path, revision: str) -> None:
    require(bool(re.fullmatch(r"[a-zA-Z0-9_./-]+", path))
            and all(part not in {"", ".", ".."} for part in path.split("/")),
            "invalid_bundle_path")
    source = Path(path)
    require(source.is_file() and not source.is_symlink(), "invalid_bundle_source")
    raw = git("show", revision + ":" + path)
    # Use the exact committed bytes. On Windows, checkout line endings may differ.
    if sys.platform == "linux":
        require(raw == source.read_bytes(), "bundle_source_changed")
    require(len(raw) <= 16 * 1024**2, "bundle_source_limit")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as stream:
        stream.write(raw)


def native_identity(root: Path) -> dict:
    result = json.loads(subprocess.check_output(
        [sys.executable, "-B", "scripts/local_prepared_code_identity.py"],
        cwd=root, timeout=30,
    ))
    require(result["status"] == "observed" and not result["execution_authorized"]
            and not result["workspace_read"], "native_code_identity_unconfirmed")
    return result["code_digests"]


def build() -> None:
    require(sys.platform in {"linux", "win32"} and sys.version_info[:2] == (3, 12),
            "unsupported_trial_platform")
    revision = git("rev-parse", "HEAD").decode("ascii").strip()
    require(bool(re.fullmatch(r"[a-f0-9]{40}", revision)), "invalid_trial_revision")
    target = Path("mvp-bundle")
    target.mkdir()
    wheels = target / "wheelhouse"
    wheels.mkdir()
    evidence = read_report(Path("distribution-smoke/wheel-evidence.json"))
    inventory = read_report(Path("distribution-smoke/component-inventory.json"))
    require(evidence["status"] == inventory["status"] == "verified"
            and evidence["platform"] == inventory["platform"] == sys.platform,
            "trial_evidence_unconfirmed")
    records = {row["wheel"]: row for row in evidence["wheels"]}
    require(len(records) == len(evidence["wheels"])
            and {row["name"]: row["version"] for row in records.values()}
            == {row["name"]: row["version"] for row in inventory["distributions"]},
            "trial_component_closure_mismatch")
    require(set(records) == {p.name for p in Path("wheelhouse").glob("*.whl")}
            and sum(name.startswith("docrefactor-") for name in records) == 1,
            "trial_wheelhouse_mismatch")
    for name, row in sorted(records.items()):
        require(Path(name).name == name and name.endswith(".whl")
                and "/" not in name and "\\" not in name, "invalid_trial_wheel")
        source = Path("wheelhouse") / name
        require(file_digest(source) == row["sha256"], "trial_wheel_changed")
        shutil.copyfile(source, wheels / name)
        require(file_digest(wheels / name) == row["sha256"], "trial_copy_changed")
    components = {row["name"]: row for row in inventory["distributions"]}
    require(len(components) == len(inventory["distributions"])
            and len(components) == len(records), "trial_component_closure_mismatch")
    notice_index = []
    for name, row in sorted(records.items()):
        component = components[row["name"]]
        notices = []
        for entry, raw in wheel_notices(wheels / name, component):
            destination = target / entry["bundle_path"]
            destination.parent.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as stream:
                stream.write(raw)
            require(file_digest(destination) == entry["sha256"], "trial_notice_copy_changed")
            notices.append(entry)
        notice_index.append({"name": row["name"], "version": row["version"],
                             "wheel": name, "wheel_sha256": row["sha256"],
                             "license_expression": component["license_expression"],
                             "license_classifiers": component["license_classifiers"],
                             "notices": notices})
    notice_evidence = {"status": "verified", "scope": "base_server_wheel_dist_info_notices",
                       "platform": sys.platform, "revision": revision,
                       "components": notice_index,
                       "complete_sbom": False, "license_compliance_certified": False,
                       "artifact_authenticity_verified": False}
    sbom = generate_sbom(wheels, evidence, inventory, revision)
    for name, value in (("SBOM.cdx.json", sbom),
                        ("LICENSE_NOTICE_INDEX.json", notice_evidence),
                        ("WHEEL_EVIDENCE.json", evidence),
                        ("COMPONENT_INVENTORY.json", inventory)):
        (target / name).write_text(json.dumps(value, sort_keys=True, indent=2) + "\n",
                                  encoding="utf-8")
    (target / "REVISION.txt").write_text(revision + "\n", encoding="ascii")
    for path in GUIDES:
        copy_tracked(path, target / Path(path).name, revision)
    code_digests = None
    if sys.platform == "linux":
        native = target / "native"
        tracked = git("ls-files", "-z", "--", "src/docrefactor").decode("utf-8").split("\x00")
        tracked = [path for path in tracked if path]
        require(bool(tracked) and len(tracked) <= 500, "trial_source_file_limit")
        for path in tracked:
            require(path.startswith("src/docrefactor/") and
                    (path.endswith(".py") or
                     (path.startswith("src/docrefactor/web/") and
                      Path(path).suffix in {".js", ".css", ".html"})), "trial_source_type")
        for path in (*tracked, *("scripts/" + name for name in NATIVE_SCRIPTS)):
            copy_tracked(path, native / path, revision)
        code_digests = native_identity(Path("."))
        require(native_identity(native) == code_digests, "trial_native_identity_mismatch")
    tree = git("rev-parse", "HEAD^{tree}").decode("ascii").strip()
    require(bool(re.fullmatch(r"[a-f0-9]{40}", tree)), "invalid_trial_tree")
    require(os.environ.get("GITHUB_SHA") == revision, "trial_checkout_revision_mismatch")
    run_id, attempt = os.environ.get("GITHUB_RUN_ID", ""), os.environ.get("GITHUB_RUN_ATTEMPT", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    event = os.environ.get("GITHUB_EVENT_NAME", "")
    require(bool(re.fullmatch(r"[1-9][0-9]*", run_id))
            and bool(re.fullmatch(r"[1-9][0-9]*", attempt))
            and bool(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository))
            and event in {"push", "pull_request", "workflow_dispatch"}, "invalid_trial_build_context")
    info = {
        "profile": "restricted-mvp-trial-v1", "revision": revision, "git_tree": tree,
        "platform": sys.platform, "python": sys.version.split()[0],
        "run_id": run_id, "run_attempt": attempt, "event": event,
        "repository": repository, "sbom_scope": "distributed_python_base_server_wheels",
        "native_source_included": code_digests is not None,
        "native_code_digests": code_digests,
        "native_execution_verified_by_bundle_build": False,
        "wheel_dist_info_notices_verified": True,
        "wheel_notice_count": sum(len(row["notices"]) for row in notice_index),
        "artifact_authenticity_verified": False, "complete_sbom": False,
        "license_compliance_certified": False, "release_authorized": False,
    }
    (target / "BUILD_INFO.json").write_text(json.dumps(info, sort_keys=True, indent=2) + "\n",
                                          encoding="utf-8")
    subjects = sorted(path for path in target.rglob("*") if path.is_file())
    require(all(not path.is_symlink() for path in subjects), "trial_symlink")
    materials = {}
    for path in (".github/workflows/distribution.yml", "pyproject.toml",
                 "scripts/mvp_trial_bundle.py", "scripts/trial_sbom.py",
                 "scripts/distribution_evidence.py", "scripts/dependency_inventory.py",
                 "scripts/installed_preview_smoke.py"):
        raw = git("show", revision + ":" + path)
        materials[path] = hashlib.sha256(raw).hexdigest()
    provenance = {
        "format": "docrefactor-unsigned-build-evidence-v1", "repository": repository,
        "revision": revision, "git_tree": tree, "event": event, "run_id": run_id,
        "run_attempt": attempt, "platform": sys.platform, "python": sys.version.split()[0],
        "workflow": ".github/workflows/distribution.yml", "materials_sha256": materials,
        "subjects_sha256": {path.relative_to(target).as_posix(): file_digest(path)
                            for path in subjects},
        "scope": "bundle_files_before_provenance_and_checksum_manifest",
        "signed": False, "artifact_authenticity_verified": False,
        "upstream_wheel_provenance_verified": False, "slsa_level_claimed": False,
        "release_authorized": False,
    }
    (target / "BUILD_PROVENANCE.json").write_text(json.dumps(provenance, sort_keys=True, indent=2) + "\n",
                                                  encoding="utf-8")
    files = sorted(path for path in target.rglob("*") if path.is_file())
    hashes = [file_digest(path) + "  " + path.relative_to(target).as_posix()
              for path in files]
    (target / "SHA256SUMS.txt").write_text("\n".join(hashes) + "\n", encoding="utf-8")
    print(json.dumps({"status": "trial_bundle_prepared", "revision": revision,
                      "wheel_count": len(records), "file_count": len(files),
                      "native_source_included": code_digests is not None,
                      "git_tree": tree, "sbom_python_components": len(sbom["dependencies"]),
                      "sbom_dependency_edges": sum(len(row["dependsOn"]) for row in sbom["dependencies"]),
                      "sbom_native_members": sum(len(row.get("components", []))
                                                 for row in [sbom["metadata"]["component"], *sbom["components"]]),
                      "signed_provenance": False}, sort_keys=True))


if __name__ == "__main__":
    build()

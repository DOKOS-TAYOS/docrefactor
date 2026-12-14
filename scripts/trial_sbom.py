"""Offline CycloneDX wheel-profile evidence, not a complete native SBOM.

The finite requirement grammar covers the admitted Python 3.12 base/server
wheel profile only. Unknown markers, active dependency extras or unsupported
versions stop the build rather than silently dropping dependency edges.
"""
from __future__ import annotations

import ast
import email
import hashlib
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from scripts.dependency_inventory import canonical
from scripts.distribution_evidence import MAX_MEMBERS, MAX_MEMBER_BYTES, file_digest, require

ROOT = "docrefactor"
NATIVE = re.compile(r"(?:\.so(?:\.[0-9]+)*|\.(?:pyd|dll|dylib|exe|a|lib|wasm))$", re.I)
MAX_REQUIREMENTS = 256


def version_key(value: str) -> tuple[int, ...]:
    require(bool(re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,9}){0,3}", value)),
            "sbom_unsupported_version")
    parts = tuple(map(int, value.split(".")))
    return parts + (0,) * (4 - len(parts))


def compare(left: object, right: object, op: ast.cmpop) -> bool:
    if isinstance(op, ast.Eq):
        return left == right
    if isinstance(op, ast.NotEq):
        return left != right
    require(type(left) is tuple and type(right) is tuple, "sbom_marker_order_unsupported")
    if isinstance(op, ast.Lt):
        return left < right
    if isinstance(op, ast.LtE):
        return left <= right
    if isinstance(op, ast.Gt):
        return left > right
    if isinstance(op, ast.GtE):
        return left >= right
    raise ValueError("sbom_marker_operator_unsupported")


def marker_active(marker: str, environment: dict[str, str]) -> bool:
    """Evaluate only the explicit admitted subset; no eval or short-circuit skips."""
    require(0 < len(marker) <= 1024 and bool(re.fullmatch(r"""[a-zA-Z0-9_.<>=!() '"\-]+""", marker)),
            "sbom_marker_unsupported")

    def visit(node: ast.AST) -> bool:
        if isinstance(node, ast.BoolOp) and isinstance(node.op, (ast.And, ast.Or)):
            values = [visit(child) for child in node.values]
            return all(values) if isinstance(node.op, ast.And) else any(values)
        require(isinstance(node, ast.Compare) and isinstance(node.left, ast.Name)
                and node.left.id in environment and len(node.ops) == len(node.comparators) == 1
                and isinstance(node.comparators[0], ast.Constant)
                and type(node.comparators[0].value) is str,
                "sbom_marker_unsupported")
        name, right = node.left.id, node.comparators[0].value
        left = environment[name]
        if name == "python_version":
            return compare(version_key(left), version_key(right), node.ops[0])
        return compare(left, right, node.ops[0])

    try:
        return visit(ast.parse(marker, mode="eval").body)
    except (SyntaxError, RecursionError) as exc:
        raise ValueError("sbom_marker_unsupported") from exc


def dependency(requirement: str, environment: dict[str, str],
               versions: dict[str, str]) -> str | None:
    require(type(requirement) is str and 0 < len(requirement) <= 2048
            and requirement.isascii() and all(32 <= ord(c) < 127 for c in requirement)
            and "@" not in requirement, "sbom_requirement_unsupported")
    expression, separator, marker = requirement.partition(";")
    active = not separator or marker_active(marker.strip(), environment)
    if not active:
        return None
    match = re.fullmatch(r"\s*([A-Za-z0-9][A-Za-z0-9_.-]*)(?:\s*(.*))?", expression)
    require(match is not None, "sbom_requirement_unsupported")
    name = canonical(match[1])
    require(name in versions, "sbom_dependency_missing")
    spec = (match[2] or "").strip()
    if spec:
        for constraint in spec.split(","):
            part = re.fullmatch(r"\s*(==|!=|<=|>=|<|>)\s*([0-9.]+)\s*", constraint)
            require(part is not None, "sbom_requirement_unsupported")
            left, right = version_key(versions[name]), version_key(part[2])
            ops = {"==": ast.Eq(), "!=": ast.NotEq(), "<": ast.Lt(),
                   "<=": ast.LtE(), ">": ast.Gt(), ">=": ast.GtE()}
            require(compare(left, right, ops[part[1]]), "sbom_dependency_version_mismatch")
    return name


def purl(name: str, version: str) -> str:
    return f"pkg:pypi/{name}@{quote(version, safe='.-_')}"


def wheel_metadata(wheel: Path, row: dict) -> tuple[list[str], list[dict]]:
    require(file_digest(wheel) == row["sha256"], "sbom_wheel_hash_mismatch")
    with zipfile.ZipFile(wheel) as archive:
        members = archive.infolist()
        require(0 < len(members) <= MAX_MEMBERS, "sbom_member_limit")
        seen, metadata, native = set(), [], []
        for member in members:
            name = member.filename
            require(name and len(name) <= 512 and not PurePosixPath(name).is_absolute()
                    and "\\" not in name and ":" not in name
                    and all(part not in {"", ".", ".."} for part in name.rstrip("/").split("/"))
                    and name.casefold() not in seen and not stat.S_ISLNK(member.external_attr >> 16),
                    "sbom_wheel_member_unsupported")
            seen.add(name.casefold())
            if not member.is_dir() and name.endswith(".dist-info/METADATA"):
                metadata.append(member)
            if not member.is_dir() and NATIVE.search(name):
                native.append(member)
        require(len(metadata) == 1 and 0 < metadata[0].file_size <= MAX_MEMBER_BYTES
                and len(native) <= 64, "sbom_metadata_or_native_limit")
        with archive.open(metadata[0]) as stream:
            raw = stream.read(MAX_MEMBER_BYTES + 1)
        require(len(raw) == metadata[0].file_size, "sbom_metadata_size_mismatch")
        meta = email.message_from_bytes(raw)
        require(len(meta.get_all("Name", [])) == len(meta.get_all("Version", [])) == 1
                and canonical(meta["Name"]) == row["name"] and meta["Version"] == row["version"],
                "sbom_metadata_identity_mismatch")
        requirements = meta.get_all("Requires-Dist", [])
        require(len(requirements) <= MAX_REQUIREMENTS, "sbom_requirement_limit")
        binaries = []
        total = 0
        for ordinal, member in enumerate(sorted(native, key=lambda x: x.filename), 1):
            total += member.file_size
            require(0 < member.file_size <= MAX_MEMBER_BYTES and total <= 64 * 1024**2,
                    "sbom_native_member_limit")
            with archive.open(member) as stream:
                raw = stream.read(MAX_MEMBER_BYTES + 1)
            require(len(raw) == member.file_size, "sbom_native_member_size_mismatch")
            binaries.append({"type": "file", "name": member.filename,
                             "bom-ref": purl(row["name"], row["version"]) + f"#native-{ordinal}",
                             "hashes": [{"alg": "SHA-256", "content": hashlib.sha256(raw).hexdigest()}]})
    return requirements, binaries


def prop(name: str, value: str) -> dict[str, str]:
    return {"name": "docrefactor:" + name, "value": value}


def generate(wheelhouse: Path, evidence: dict, inventory: dict, revision: str) -> dict:
    platform, python = inventory["platform"], inventory["python"]
    require(platform in {"linux", "win32"} and evidence["platform"] == platform
            and inventory["profiles"] == ["server"]
            and evidence["status"] == inventory["status"] == "verified"
            and bool(re.fullmatch(r"3\.12\.[0-9]+", python))
            and bool(re.fullmatch(r"[a-f0-9]{40}", revision)), "sbom_profile_unsupported")
    rows = {row["name"]: row for row in evidence["wheels"]}
    installed = {row["name"]: row for row in inventory["distributions"]}
    versions = {name: row["version"] for name, row in rows.items()}
    require(ROOT in rows and len(rows) == len(evidence["wheels"]) == len(installed)
            == len(inventory["distributions"]) <= 64
            and versions == {name: row["version"] for name, row in installed.items()}
            and all(name == canonical(name) and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
                    for name in rows)
            and {row["wheel"] for row in rows.values()} ==
            {path.name for path in wheelhouse.glob("*.whl")}, "sbom_closure_mismatch")
    environment = {"sys_platform": platform, "platform_system": "Linux" if platform == "linux" else "Windows",
                   "python_version": "3.12", "platform_python_implementation": "CPython"}
    components, graph = {}, {}
    for name, row in sorted(rows.items()):
        wheel = row["wheel"]
        require(type(wheel) is str and Path(wheel).name == wheel
                and "/" not in wheel and "\\" not in wheel and wheel.endswith(".whl")
                and bool(re.fullmatch(r"[a-f0-9]{64}", row["sha256"])), "sbom_wheel_invalid")
        requires, binaries = wheel_metadata(wheelhouse / wheel, row)
        env = {**environment, "extra": "server" if name == ROOT else ""}
        graph[name] = {dep for req in requires if (dep := dependency(req, env, versions)) is not None}
        ref = purl(name, row["version"])
        component = {"type": "application" if name == ROOT else "library", "name": name,
                     "version": row["version"], "bom-ref": ref, "purl": ref,
                     "hashes": [{"alg": "SHA-256", "content": row["sha256"]}],
                     "properties": [prop("wheel", wheel), prop("hash_scope", "wheel_archive"),
                                    *[prop("requires_dist", req) for req in requires],
                                    *[prop("license_classifier", c)
                                      for c in installed[name]["license_classifiers"]]]}
        expression = installed[name]["license_expression"]
        if expression:
            component["licenses"] = [{"expression": expression}]
        if binaries:
            component["components"] = binaries
        components[name] = component
    # All wheels must be reachable from the selected root's active metadata.
    reached, pending = set(), [ROOT]
    while pending:
        name = pending.pop()
        if name not in reached:
            reached.add(name)
            pending.extend(graph[name] - reached)
    require(reached == set(rows), "sbom_unreachable_component")
    root = components.pop(ROOT)
    return {
        "bomFormat": "CycloneDX", "specVersion": "1.6", "version": 1,
        "$schema": "http://cyclonedx.org/schema/bom-1.6.schema.json",
        "metadata": {"component": root, "properties": [
            prop("scope", "distributed_python_base_server_wheels"),
            prop("platform", platform), prop("python", python), prop("revision", revision),
            prop("native_scope", "filename-selected binary members only; linked and embedded dependencies unknown"),
            prop("full_bundle_sbom_complete", "false"), prop("artifact_authenticity_verified", "false"),
        ]},
        "components": list(components.values()),
        "dependencies": [{"ref": purl(name, versions[name]),
                          "dependsOn": sorted(purl(dep, versions[dep]) for dep in deps)}
                         for name, deps in sorted(graph.items())],
        "compositions": [{"aggregate": "incomplete", "assemblies": [root["bom-ref"]]}],
    }

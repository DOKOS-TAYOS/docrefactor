"""CI-only formal CycloneDX 1.6 validation; never a runtime dependency.

Use the unmodified upstream 1.6.1 release schemas, pinned by SHA-256.
Resolve references offline from exactly those documents. Optional JSON
Schema format assertions are not enabled. The result is structural schema
conformance, not completeness, authenticity or legal compliance.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import importlib.metadata as metadata
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

from scripts.dependency_advisories import NoRedirect, evaluate, query
from scripts.dependency_inventory import canonical

REVISION = "8a27bfd1be5be0dcb2c208a34d2f4fa0b6d75bd7"
SOURCE = f"https://raw.githubusercontent.com/CycloneDX/specification/{REVISION}/schema/"
MAIN = "bom-1.6.schema.json"
SCHEMAS = {
    MAIN: "efc54d749e32a6e16abd19394b80b4c67d846e12c782e04505130375f94ea541",
    "spdx.schema.json": "c41917196639055e9f9670811bac23ef777732144f3ff5a2f39686f61580dbe6",
    "jsf-0.82.schema.json": "8bae002c25e723db7ee1f26afde680ae1a2b1a8f6b4b4b0fd65dc3becb090aae",
}
IDS = {name: "http://cyclonedx.org/schema/" + name for name in SCHEMAS}
LIMIT = 2 * 1024**2
REQUIREMENTS = Path(__file__).with_name("sbom_validation_requirements.txt")


def require(ok: bool, code: str) -> None:
    if not ok:
        raise ValueError(code)


def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in items:
        require(key not in result, "duplicate_json_key")
        result[key] = value
    return result


def nonfinite(value: str) -> Any:
    raise ValueError("nonfinite_json_number")


def parse(raw: bytes) -> dict[str, Any]:
    require(0 < len(raw) <= LIMIT, "json_size_limit")
    value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite)
    require(type(value) is dict, "json_object_required")
    return value


def read(path: Path) -> bytes:
    require(path.is_file() and not path.is_symlink(), "invalid_json_file")
    with path.open("rb") as stream:
        raw = stream.read(LIMIT + 1)
    require(0 < len(raw) <= LIMIT, "json_size_limit")
    return raw


def verified_schemas(raw: dict[str, bytes]) -> dict[str, dict[str, Any]]:
    require(set(raw) == set(SCHEMAS), "schema_set_mismatch")
    schemas = {}
    for name, digest in SCHEMAS.items():
        require(hashlib.sha256(raw[name]).hexdigest() == digest, "schema_hash_mismatch")
        value = parse(raw[name])
        require(value.get("$id") == IDS[name]
                and value.get("$schema") == "http://json-schema.org/draft-07/schema#",
                "schema_identity_mismatch")
        schemas[name] = value
    return schemas


def obtain(schema_dir: Path | None) -> dict[str, bytes]:
    if schema_dir is not None:
        return {name: read(schema_dir / name) for name in SCHEMAS}
    opener = urllib.request.build_opener(NoRedirect())
    result = {}
    for name in SCHEMAS:
        url = SOURCE + name
        request = urllib.request.Request(url, headers={"User-Agent": "DocRefactor-CI-SBOM/1"})
        with opener.open(request, timeout=30) as response:
            require(response.status == 200 and response.geturl() == url, "unexpected_schema_response")
            raw = response.read(LIMIT + 1)
        require(0 < len(raw) <= LIMIT, "json_size_limit")
        result[name] = raw
    return result


def pins() -> list[tuple[str, str]]:
    result = []
    for line in REQUIREMENTS.read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([a-z0-9-]+)==([0-9]+(?:\.[0-9]+)+)", line)
        require(match is not None, "invalid_validator_pin")
        result.append((canonical(match[1]), match[2]))
    require(len(result) == len({name for name, _ in result}) == 6, "validator_pin_closure")
    return sorted(result)


def audit_tools() -> dict[str, object]:
    result = evaluate(pins(), query(pins()))
    result["coverage"] = "ci_only_schema_validator_pins"
    return result


def installed_tools() -> dict[str, str]:
    require(sys.prefix != sys.base_prefix, "isolated_validator_required")
    expected = dict(pins())
    found = {}
    for dist in metadata.distributions():
        name = canonical(dist.metadata["Name"])
        require(name not in found, "duplicate_validator_distribution")
        found[name] = dist.version
    # pip and setuptools, when present, belong to the environment bootstrap,
    # not the six pinned validator components.
    observed = {name: version for name, version in found.items()
                if name not in {"pip", "setuptools"}}
    require(observed == expected, "validator_pin_mismatch")
    return observed


def validator_for(schemas: dict[str, dict[str, Any]]) -> Any:
    from jsonschema import Draft7Validator
    from referencing import Registry, Resource

    # Registry has no retrieval callback. Unknown external references fail.
    registry = Registry().with_resources(
        (IDS[name], Resource.from_contents(schema)) for name, schema in schemas.items())
    for schema in schemas.values():
        Draft7Validator.check_schema(schema)
    return Draft7Validator(schemas[MAIN], registry=registry)


def schema_check(raw: bytes, schemas: dict[str, dict[str, Any]]) -> dict[str, object]:
    from jsonschema import ValidationError

    value = parse(raw)
    require(value.get("bomFormat") == "CycloneDX" and value.get("specVersion") == "1.6",
            "sbom_version_mismatch")
    validator = validator_for(schemas)
    try:
        validator.validate(value)
    except ValidationError as exc:
        # The schema/instance path identifies the failure without dumping data.
        pointer = "/" + "/".join(str(part) for part in exc.absolute_path)
        raise ValueError("sbom_schema_invalid_at:" + pointer) from None
    controls = []
    altered = copy.deepcopy(value)
    altered.pop("bomFormat")
    controls.append(altered)
    altered = copy.deepcopy(value)
    altered["notACycloneDXProperty"] = True
    controls.append(altered)
    altered = copy.deepcopy(value)
    altered["metadata"]["component"]["hashes"][0]["content"] = "invalid"
    controls.append(altered)
    require(all(not validator.is_valid(test) for test in controls),
            "schema_negative_control_failed")
    return {"status": "verified", "schema_specification": "CycloneDX 1.6",
            "schema_release": "1.6.1", "json_schema_draft": "draft-07",
            "schema_revision": REVISION, "schemas_sha256": SCHEMAS,
            "sbom_sha256": hashlib.sha256(raw).hexdigest(),
            "negative_controls_rejected": len(controls),
            "format_assertions_enabled": False, "network_reference_resolution": False,
            "full_bundle_sbom_complete": False, "artifact_authenticity_verified": False,
            "license_compliance_certified": False}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sbom", type=Path, nargs="?")
    parser.add_argument("--schema-dir", type=Path)
    parser.add_argument("--audit-tools", action="store_true")
    args = parser.parse_args()
    try:
        if args.audit_tools:
            require(args.sbom is None and args.schema_dir is None, "invalid_audit_arguments")
            result = audit_tools()
            ok = result["status"] == "no_known_findings"
        else:
            require(args.sbom is not None, "sbom_required")
            versions = installed_tools()
            result = schema_check(read(args.sbom), verified_schemas(obtain(args.schema_dir)))
            result["validator_versions"] = versions
            ok = True
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        # Avoid echoing arbitrary downloaded content or local paths.
        code = str(exc) if type(exc) is ValueError and re.fullmatch(
            r"(?:[a-z_]+|sbom_schema_invalid_at:[A-Za-z0-9_/#.-]+)", str(exc)) else "schema_validation_failed"
        result = {"status": "failed", "category": code}
        ok = False
    print(json.dumps(result, sort_keys=True))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())

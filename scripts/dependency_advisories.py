"""CI-only OSV advisory check for declared public Python dependency pins.

Sends only package names and exact versions from the public dependency
manifest, never installation paths, document data, private state or tokens.
An incomplete response is an error, not a clean result. This check is not
a scan of the OS, Chromium, native libraries, actions or build provenance.
"""

from __future__ import annotations

import json
import re
import tomllib
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

if __package__:
    from .dependency_inventory import PIN, canonical
else:
    from dependency_inventory import PIN, canonical

ENDPOINT = "https://api.osv.dev/v1/querybatch"
MAX_RESPONSE = 2 * 1024**2
MAX_PACKAGES = 100
ADVISORY_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,127}", re.ASCII)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("unexpected_advisory_redirect")


def dependency_pins(manifest: dict[str, Any]) -> list[tuple[str, str]]:
    project = manifest["project"]
    requirements = list(manifest["build-system"]["requires"]) + list(project["dependencies"])
    for values in project["optional-dependencies"].values():
        requirements.extend(values)
    pins = set()
    for requirement in requirements:
        match = PIN.fullmatch(requirement)
        if match is None:
            raise ValueError("unsupported_dependency_pin")
        name, version, _ = match.groups()
        # Union across declared platform markers, including build/test extras.
        pins.add((canonical(name), version))
    if not 0 < len(pins) <= MAX_PACKAGES:
        raise ValueError("advisory_package_limit")
    return sorted(pins)


def request_body(pins: list[tuple[str, str]]) -> bytes:
    return json.dumps({"queries": [
        {"package": {"ecosystem": "PyPI", "name": name}, "version": version}
        for name, version in pins
    ]}, separators=(",", ":")).encode("ascii")


def evaluate(pins: list[tuple[str, str]], response: object) -> dict[str, object]:
    if not isinstance(response, dict) or set(response) != {"results"}:
        raise ValueError("invalid_advisory_response")
    results = response["results"]
    if not isinstance(results, list) or len(results) != len(pins):
        raise ValueError("incomplete_advisory_response")
    findings = []
    for (name, version), item in zip(pins, results):
        if not isinstance(item, dict) or set(item) - {"vulns", "next_page_token"}:
            raise ValueError("invalid_advisory_response")
        if item.get("next_page_token"):
            raise ValueError("incomplete_advisory_response")
        vulns = item.get("vulns", [])
        if not isinstance(vulns, list):
            raise ValueError("invalid_advisory_response")
        ids = set()
        for vuln in vulns:
            if (not isinstance(vuln, dict) or not isinstance(vuln.get("id"), str)
                    or not ADVISORY_ID.fullmatch(vuln["id"])):
                raise ValueError("invalid_advisory_response")
            ids.add(vuln["id"])
        if ids:
            findings.append({"name": name, "version": version, "advisory_ids": sorted(ids)})
    return {"status": "findings" if findings else "no_known_findings",
            "source": "OSV querybatch", "queried_packages": len(pins),
            "findings": findings, "complete_response": True,
            "coverage": "declared_public_PyPI_build_runtime_and_test_pins",
            "os_browser_actions_audited": False, "artifact_authenticity_verified": False}


def query(pins: list[tuple[str, str]]) -> object:
    request = urllib.request.Request(
        ENDPOINT, data=request_body(pins),
        headers={"Content-Type": "application/json", "Accept": "application/json",
                 "User-Agent": "DocRefactor-CI-advisory-check/1"},
        method="POST",
    )
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=30) as response:
        if response.status != 200 or response.geturl() != ENDPOINT:
            raise ValueError("unexpected_advisory_response")
        raw = response.read(MAX_RESPONSE + 1)
    if len(raw) > MAX_RESPONSE:
        raise ValueError("advisory_response_limit")
    return json.loads(raw)


def main() -> int:
    try:
        manifest = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))
        pins = dependency_pins(manifest)
        result = evaluate(pins, query(pins))
    except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError) as exc:
        category = str(exc) if isinstance(exc, ValueError) and re.fullmatch(r"[a-z_]+", str(exc)) else "advisory_check_unavailable"
        result = {"status": "incomplete", "category": category, "complete_response": False}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "no_known_findings" else 1


if __name__ == "__main__":
    raise SystemExit(main())

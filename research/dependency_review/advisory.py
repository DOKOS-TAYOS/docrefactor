"""CI-only OSV review of the public observed research closure.

Not execution approval, supply-chain authentication or a native library audit.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from dependency_advisories import evaluate, query, MAX_PACKAGES

NAME = re.compile(r"[a-z0-9][a-z0-9-]*")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9.!+_-]*")
SHA = re.compile(r"[a-f0-9]{64}")


def observed_pins(snapshot: dict[str, object], profile: str) -> list[tuple[str, str]]:
    if (snapshot.get("profile") != profile or snapshot.get("approved_for_execution") is not False
            or snapshot.get("review_state") != "observed_not_approved"):
        raise ValueError("invalid_observed_snapshot")
    rows = snapshot.get("packages")
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_PACKAGES:
        raise ValueError("advisory_package_limit")
    pins = []
    names = set()
    for row in rows:
        name, version, digest = row["name"], row["version"], row["sha256"]
        if (not NAME.fullmatch(name) or not VERSION.fullmatch(version)
                or not SHA.fullmatch(digest) or name in names):
            raise ValueError("invalid_observed_pin")
        names.add(name)
        pins.append((name, version))
    if len(pins) != snapshot["package_count"]:
        raise ValueError("invalid_observed_snapshot")
    return sorted(pins)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=["markitdown", "presidio"])
    args = parser.parse_args()
    try:
        path = Path(__file__).resolve().parent / f"observed-{args.profile}.json"
        snapshot = json.loads(path.read_text(encoding="utf-8"))
        pins = observed_pins(snapshot, args.profile)
        result = evaluate(pins, query(pins))
        result["coverage"] = "observed_public_PyPI_research_wheel_closure"
    except (ValueError, KeyError, TypeError, OSError):
        result = {"status": "incomplete", "complete_response": False}
    result.update(profile=args.profile, research_only=True, approved_for_execution=False,
                  candidate_installed=False, model_downloaded=False)
    print(json.dumps(result, sort_keys=True))
    # Findings are evidence, not approval. An incomplete lookup fails CI.
    return 0 if result["status"] in {"no_known_findings", "findings"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Research-only comparison on generated synthetic plain-text fixtures.

Never imports a third-party detector, accepts external text, or changes
production extraction. The candidate is not a clearance rule.
"""

from __future__ import annotations

import argparse
import json
import re
import time
from pathlib import Path

from .corpus_benchmark import score
from .gold_corpus import cases

CORPUS_VERSION = 2
from .text_worker import analyze_bytes

# Compare a conservative additive lexical detector, not a placeholder
# suppression rule. Do not remove any existing baseline positive.
ADDITIONAL = re.compile(
    r"(?im)\b(?:clave de acceso|passphrase)\s*[:=][ \t]*\S"
    r"|\b(?:clave de acceso|contrase(?:ñ|n)a)\s+es[ \t]+"
    r"(?=[^\s]{1,128}(?:\s|$))(?=[^\s]*[0-9_-])[^\s]+"
)


def evaluate() -> dict[str, object]:
    baseline = []
    candidate = []
    for case in cases(CORPUS_VERSION):
        # Only the exact generated UTF-8 text/Markdown subset is evaluated.
        # Read-denied, malformed and other formats are explicit abstentions.
        if Path(case.name).suffix not in {".txt", ".md"}:
            continue
        row = {"name": case.name, "positive": list(case.positive),
               "split": "holdout" if "-v2-" in case.name else "development"}
        start = time.perf_counter()
        if case.expected_status == "rejected":
            detected = []
            status = "rejected"
        else:
            result = analyze_bytes(case.raw, case.name.endswith(".md"), legacy=True)
            status = "rejected" if "error" in result else "completed"
            detected = sorted(label for label, count in result.get("signals", {}).items() if count)
        baseline.append({**row, "actual_status": status, "detected": detected,
                         "seconds": round(time.perf_counter() - start, 8)})
        start = time.perf_counter()
        proposed = set(detected)
        if status == "completed":
            value = case.raw.decode("utf-8-sig")
            if ADDITIONAL.search(value):
                proposed.add("credential_assignment")
        candidate.append({**row, "actual_status": status, "detected": sorted(proposed),
                          "seconds": round(time.perf_counter() - start, 8)})

    def partition(rows: list[dict[str, object]]) -> dict[str, object]:
        return {split: score([r for r in rows if r["split"] == split])
                for split in ("development", "holdout")}

    return {
        "corpus_version": CORPUS_VERSION, "synthetic_only": True,
        "subset": "generated_plain_text_and_markdown_only",
        "cases": len(baseline), "baseline": score(baseline), "candidate": score(candidate),
        "baseline_by_split": partition(baseline), "candidate_by_split": partition(candidate),
        "baseline_rows": baseline, "candidate_rows": candidate,
        "candidate_kind": "additive_standard_library_lexical_rules",
        "candidate_adopted": False, "third_party_evaluated": False,
        "clearance_authorized": False, "model_calls": 0,
    }


def main() -> int:
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(evaluate(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

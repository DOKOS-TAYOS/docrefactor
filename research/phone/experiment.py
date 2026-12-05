"""Isolated synthetic phone-recognition comparison, not identity validation."""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import json
import os
import resource
import socket
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Callable

from docrefactor.gold_corpus import cases
from docrefactor.pii_benchmark import Fixture, Span, detect, fixtures, truth, span_metrics, document_metrics
from docrefactor.text_worker import analyze_bytes

LABEL = "telephone_number"
PIN = "9.0.45"
MAX_TEXT = 1024**2
MAX_MATCHES = 128
NOTICE_SHA = "a6cba85bc92e0cff7a450b1d873c0eaa2e9fc96bf472df0247a26bec77bf3ff9"


def extension() -> tuple[Fixture, ...]:
    # NANP 555-0100..0199 fictional range; invalid Spanish shape deliberately
    # labeled as a synthetic phone representation, not a valid number.
    return (
        Fixture("intl-parentheses", "en", "Telephone: +1 (202) 555-0143.",
                ((LABEL, "+1 (202) 555-0143"),)),
        Fixture("intl-compact", "en", "Telephone: +12025550144.",
                ((LABEL, "+12025550144"),)),
        Fixture("intl-hyphen", "en", "Telephone: +1-202-555-0145.",
                ((LABEL, "+1-202-555-0145"),)),
        Fixture("national", "en", "Telephone: (202) 555-0146.",
                ((LABEL, "(202) 555-0146"),)),
        Fixture("invalid-es", "es", "Teléfono: +34 000 000 001.",
                ((LABEL, "+34 000 000 001"),)),
        Fixture("tracking", "en", "Fictional test identifier +12025550147."),
        Fixture("date", "es", "Fecha ficticia 2026-12-06."),
        Fixture("discussion", "en", "Telephone numbers require careful handling."),
    )


def baseline(value: str, *, contextual: bool) -> set[Span]:
    return {span for span in detect(value, contextual=contextual) if span[0] == LABEL}


def candidate(value: str, *, valid: bool) -> set[Span]:
    if len(value) > MAX_TEXT:
        raise ValueError("research_text_limit")
    import phonenumbers
    leniency = phonenumbers.Leniency.VALID if valid else phonenumbers.Leniency.POSSIBLE
    result = set()
    # No assumed country from document language, location or user data.
    # Only internationally qualified matches; no number normalization output.
    for match in phonenumbers.PhoneNumberMatcher(value, None, leniency=leniency, max_tries=64):
        if not value[match.start:match.end].startswith("+"):
            continue
        result.add((LABEL, match.start, match.end))
        if len(result) > MAX_MATCHES:
            raise ValueError("research_match_limit")
    return result


def compare(scorer: Callable[[str], set[Span]]) -> dict[str, object]:
    start = time.perf_counter()
    span_rows = []
    for group, documents in (("historical", fixtures()), ("extension", extension())):
        for doc in documents:
            expected = {span for span in truth(doc) if span[0] == LABEL}
            predicted = scorer(doc.text)
            span_rows.append({"name": doc.name, "group": group, "locale": doc.locale,
                              "sha256": hashlib.sha256(doc.text.encode()).hexdigest(),
                              "expected": sorted(expected), "predicted": sorted(predicted)})
    rows = []
    for case in cases(3):
        suffix = PurePosixPath(case.name).suffix
        status = "not_evaluated"
        detected = []
        if suffix in {".txt", ".md"} and case.expected_status != "rejected":
            if "error" not in analyze_bytes(case.raw, suffix == ".md"):
                status = "observed"
                detected = [LABEL] if scorer(case.raw.decode("utf-8-sig")) else []
        rows.append({"name": case.name, "status": status, "positive": list(case.pii),
                     "detected": detected})
    return {"span_metrics": span_metrics(span_rows, LABEL),
            "by_group": {group: span_metrics([row for row in span_rows if row["group"] == group], LABEL)
                         for group in ("historical", "extension")},
            "span_rows": span_rows, "gold_metrics": document_metrics(rows, LABEL),
            "gold_rows": rows, "seconds": round(time.perf_counter() - start, 6)}


def inventory() -> dict[str, object]:
    dist = metadata.distribution("phonenumbers")
    if dist.version != PIN or dist.requires or dist.metadata.get("License-Expression") != "Apache-2.0":
        raise RuntimeError("research_package_mismatch")
    notices = []
    for entry in dist.files or []:
        if ".dist-info/" not in str(entry) or not (
                "/licenses/" in str(entry) or entry.name.lower().startswith(("license", "notice", "copyright"))):
            continue
        raw = Path(dist.locate_file(entry)).read_bytes()
        if len(raw) > 1024**2:
            raise RuntimeError("notice_size_limit")
        notices.append({"path": str(entry), "sha256": hashlib.sha256(raw).hexdigest(),
                        "text": raw.decode("utf-8", errors="replace")})
    if not any(n["sha256"] == NOTICE_SHA for n in notices):
        raise RuntimeError("observed_notice_mismatch")
    return {"name": "phonenumbers", "version": dist.version, "requires": dist.requires or [],
            "license": dist.metadata["License-Expression"], "notices": notices}


def main() -> None:
    if len(sys.argv) != 1 or os.getuid() == 0:
        raise RuntimeError("research_requires_nonroot_and_no_arguments")
    with socket.socket() as sock:
        sock.settimeout(0.5)
        try:
            sock.connect(("192.0.2.1", 443))
        except OSError:
            pass
        else:
            raise RuntimeError("network_probe_unexpected_success")
    package = inventory()
    methods = {
        "shape": compare(lambda value: baseline(value, contextual=False)),
        "contextual": compare(lambda value: baseline(value, contextual=True)),
        "possible": compare(lambda value: candidate(value, valid=False)),
        "valid": compare(lambda value: candidate(value, valid=True)),
    }
    print(json.dumps({"synthetic_only": True, "span_fixtures": len(fixtures()) + len(extension()),
                      "gold_version": 3, "gold_documents": len(cases(3)),
                      "methods": methods, "package": package,
                      "process_peak_resident_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                      "peak_includes_all_methods": True, "assumed_region": None,
                      "max_invalid_attempts": 64, "max_matches": MAX_MATCHES,
                      "identity_verified": False, "candidate_adopted": False,
                      "clearance_authorized": False, "model_calls": 0}, sort_keys=True))


if __name__ == "__main__":
    main()

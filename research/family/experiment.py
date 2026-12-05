"""Isolated RapidFuzz family-candidate comparison on fixed fictional inputs."""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import itertools
import json
import os
import re
import resource
import socket
import statistics
import sys
import time
from pathlib import Path, PurePosixPath
from typing import Callable

from docrefactor.family_benchmark import Document, THRESHOLDS, evaluate, fixtures, lexical_name, metric
from docrefactor.versions import name_key

PIN = "3.14.7"
REPEATS = 30


def comparable_names(a: Document, b: Document) -> tuple[str, str] | None:
    left, right = PurePosixPath(a.path), PurePosixPath(b.path)
    ak, ae, _ = name_key(a.path)
    bk, be, _ = name_key(b.path)
    if left.parent != right.parent or not ae or ae != be:
        return None
    x, y = (" ".join(re.findall(r"[^\W_]+", v)) for v in (ak, bk))
    if not x or not y or max(len(x), len(y)) > 1024:
        return None
    return x, y


def candidate_score(a: Document, b: Document, scorer: Callable[[str, str], float]) -> float | None:
    names = comparable_names(a, b)
    return None if names is None else scorer(*names) / 100


def inventory() -> dict[str, object]:
    dist = metadata.distribution("rapidfuzz")
    if dist.version != PIN:
        raise RuntimeError("research_version_mismatch")
    notices = []
    for entry in dist.files or []:
        if ".dist-info/" not in str(entry):
            continue
        if not ("/licenses/" in str(entry) or any(
                word in entry.name.lower() for word in ("license", "licence", "notice", "copyright", "copying"))):
            continue
        raw = Path(dist.locate_file(entry)).read_bytes()
        if len(raw) > 1024**2:
            raise RuntimeError("notice_size_limit")
        notices.append({"file": str(entry), "sha256": hashlib.sha256(raw).hexdigest(),
                        "text": raw.decode("utf-8", errors="replace")})
    if not notices:
        raise RuntimeError("research_license_notice_missing")
    return {"package": "rapidfuzz", "version": dist.version, "requires": dist.requires or [],
            "license": dist.metadata.get("License-Expression") or dist.metadata.get("License"),
            "notices": notices}


def measure(pairs: list[tuple[Document, Document]],
            scorer: Callable[[Document, Document], float | None]) -> tuple[list[float | None], dict[str, object]]:
    expected = [scorer(a, b) for a, b in pairs]
    times = []
    for _ in range(REPEATS):
        start = time.perf_counter_ns()
        observed = [scorer(a, b) for a, b in pairs]
        times.append(time.perf_counter_ns() - start)
        if observed != expected:
            raise RuntimeError("nondeterministic_scores")
    return expected, {"repeats": REPEATS, "median_ns": statistics.median(times),
                      "min_ns": min(times), "max_ns": max(times)}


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
    packages = inventory()
    from rapidfuzz import fuzz
    baseline_report = evaluate()
    rows = baseline_report["rows"]
    pairs = list(itertools.combinations(fixtures(), 2))
    if len(rows) != len(pairs):
        raise RuntimeError("pair_inventory_mismatch")
    methods = {
        "sequence_matcher": lexical_name,
        "rapidfuzz_ratio": lambda a, b: candidate_score(a, b, fuzz.ratio),
        "rapidfuzz_token_sort": lambda a, b: candidate_score(a, b, fuzz.token_sort_ratio),
    }
    output = {}
    for method, scorer in methods.items():
        scores, timing = measure(pairs, scorer)
        if any((value is None) != (row["name_score"] is None)
               for value, row in zip(scores, rows, strict=True)):
            raise RuntimeError("candidate_admission_mismatch")
        if method == "sequence_matcher" and scores != [row["name_score"] for row in rows]:
            raise RuntimeError("baseline_score_mismatch")
        result = {}
        for threshold in THRESHOLDS:
            predictions = [bool(row["baseline"] or (value is not None and value >= threshold))
                           for value, row in zip(scores, rows, strict=True)]
            result[str(threshold)] = metric(rows, predictions)
        output[method] = {"metrics": result, "timing": timing, "scores": scores}
    print(json.dumps({"synthetic_only": True, "corpus_version": baseline_report["corpus_version"],
                      "fixture_hashes": baseline_report["fixture_hashes"],
                      "pairs": len(pairs), "unknown_truth": baseline_report["baseline_all"]["unknown_truth"],
                      "baseline": baseline_report["baseline_all"], "methods": output,
                      "package": packages, "python": sys.version.split()[0],
                      "process_peak_resident_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                      "peak_includes_all_methods": True, "candidate_adopted": False,
                      "threshold_selected": False, "lineage_verified": False,
                      "automatic_current": False, "eligible_for_removal": False,
                      "model_calls": 0}, sort_keys=True))


if __name__ == "__main__":
    main()

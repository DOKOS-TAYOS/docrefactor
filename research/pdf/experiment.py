"""Synthetic-only PDF coverage experiment with an additive metadata candidate.

Uses the same pinned parser as production but never registers a new adapter.
The runtime container is the isolation boundary; no external file inputs.
"""
from __future__ import annotations

import hashlib
import importlib.metadata as metadata
import io
import json
import os
import resource
import socket
import sys
import time
from pathlib import Path

from docrefactor.corpus_benchmark import coverage_score, score
from docrefactor.format_worker import analyze_format, MAX_PDF_PAGES
from docrefactor.gold_corpus import cases, pdf_objects
from docrefactor.text_worker import analyze_text, MAX_BYTES

PIN = "7.2.0"
MAX_ANNOTATIONS = 128
MAX_FIELD_CHARS = 4096
MAX_EXTRA_CHARS = 65536
INFO_KEYS = ("/Title", "/Author", "/Subject", "/Keywords", "/Creator", "/Producer")
ANNOTATION_KEYS = ("/Contents", "/T", "/Subj")


def annotation_fixture(*, count: int = 1, action_only: bool = False) -> bytes:
    if not 1 <= count <= MAX_ANNOTATIONS + 1:
        raise ValueError("fixture_limit")
    refs = " ".join(f"{i} 0 R" for i in range(5, 5 + count))
    annotation = (b"<< /Type /Annot /Subtype /Link /Rect [20 20 40 40] "
                  b"/A << /S /URI /URI (https://example.invalid/?token=fictional-action) >> >>"
                  if action_only else
                  b"<< /Type /Annot /Subtype /Text /Rect [20 20 40 40] "
                  b"/Contents (Routine fictional note.) >>")
    return pdf_objects([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R /Annots [{refs}] >>".encode(),
        b"<< /Length 0 >>\nstream\n\nendstream",
        *[annotation] * count,
    ])


def deterministic_fixtures() -> list[tuple[str, bytes, list[str], str]]:
    return [(case.name, case.raw, list(case.positive), "historical_v3")
            for case in cases(3) if case.name.endswith(".pdf")] + [
        ("pdf-neutral-annotation", annotation_fixture(), [], "additional"),
        ("pdf-annotation-limit", annotation_fixture(count=MAX_ANNOTATIONS + 1), [], "additional"),
        ("pdf-action-only", annotation_fixture(action_only=True), ["credential_assignment"], "additional"),
    ]


def fixtures() -> list[tuple[str, bytes, list[str], str]]:
    from pypdf import PdfReader, PdfWriter

    # A true encrypted PDF generated inside the isolated runtime, separate
    # from the deterministic v3 manifest. Its actual digest is recorded.
    writer = PdfWriter()
    writer.add_blank_page(width=100, height=100)
    writer.add_metadata({"/Title": "password=fictional-encrypted"})
    writer.encrypt("synthetic-password")
    stream = io.BytesIO()
    writer.write(stream)
    encrypted = stream.getvalue()
    if not PdfReader(io.BytesIO(encrypted), strict=True).is_encrypted:
        raise RuntimeError("encrypted_fixture_invalid")
    return deterministic_fixtures() + [
        ("pdf-encrypted-generated", encrypted, ["credential_assignment"], "generated_encrypted")
    ]


def candidate(raw: bytes, baseline: dict[str, object]) -> dict[str, object]:
    from pypdf import PdfReader
    from pypdf.generic import ArrayObject, DictionaryObject, TextStringObject, IndirectObject

    # Admission and all baseline failures are preserved. No password attempts,
    # no actions, links, forms, attachments, XMP or arbitrary recursive walk.
    if "error" in baseline:
        return {**baseline, "extra_status": "baseline_rejected"}
    if len(raw) > MAX_BYTES:
        return {"error": "file_size_limit", "extra_status": "rejected"}
    parts = []
    annotation_count = 0
    captured = 0

    def append(value: object) -> None:
        nonlocal captured
        if not isinstance(value, TextStringObject):
            return
        if len(value) > MAX_FIELD_CHARS or captured + len(value) + 1 > MAX_EXTRA_CHARS:
            raise ValueError("pdf_extra_text_limit")
        captured += len(value) + 1
        parts.append(str(value))

    try:
        reader = PdfReader(io.BytesIO(raw), strict=True, root_object_recovery_limit=100,
                           xref_stream_maximum_entries=100_000)
        if reader.is_encrypted or len(reader.pages) > MAX_PDF_PAGES:
            raise ValueError("pdf_extra_admission")
        info = reader.metadata
        if isinstance(info, DictionaryObject):
            for key in INFO_KEYS:
                append(info.get(key))
        for page in reader.pages:
            annotations = page.get("/Annots")
            if isinstance(annotations, IndirectObject):
                annotations = annotations.get_object()
            if annotations is None:
                continue
            if not isinstance(annotations, ArrayObject):
                raise ValueError("pdf_extra_annotation_shape")
            annotation_count += len(annotations)
            if annotation_count > MAX_ANNOTATIONS:
                raise ValueError("pdf_extra_annotation_limit")
            for annotation in annotations:
                if isinstance(annotation, IndirectObject):
                    annotation = annotation.get_object()
                if not isinstance(annotation, DictionaryObject):
                    raise ValueError("pdf_extra_annotation_shape")
                for key in ANNOTATION_KEYS:
                    append(annotation.get(key))
        extra = analyze_text("\n".join(parts), False)
        if "error" in extra:
            raise ValueError("pdf_extra_text_invalid")
    except Exception:
        # Keep baseline observations on any complementary failure; do not
        # report partially collected extra data as successful coverage.
        return {**baseline, "extra_status": "not_evaluated", "extra_reason": "pdf_extra_abstained"}
    signals = {key: baseline["signals"][key] + extra["signals"][key]
               for key in baseline["signals"]}
    return {**baseline, "signals": signals, "extra_status": "limited_observation",
            "annotations_examined": annotation_count, "metadata_fields_considered": len(INFO_KEYS)}


def inventory() -> dict[str, object]:
    dist = metadata.distribution("pypdf")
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
    return {"package": "pypdf", "version": dist.version, "requires": dist.requires or [],
            "license": dist.metadata.get("License-Expression") or dist.metadata.get("License"),
            "notices": notices}


def holdout_report() -> dict[str, object]:
    from holdout import cases as holdout_cases

    baseline_rows, candidate_rows = [], []
    paired = {key: {"added_tp": 0, "added_fp": 0, "lost_tp": 0, "lost_fp": 0}
              for key in ("credential_assignment", "email_pattern", "private_key_marker")}
    for name, raw, labels, expected in holdout_cases():
        digest = hashlib.sha256(raw).hexdigest()
        start = time.perf_counter()
        baseline = analyze_format(raw, "pdf")
        baseline_seconds = time.perf_counter() - start
        start = time.perf_counter()
        proposed = candidate(raw, baseline)
        candidate_seconds = time.perf_counter() - start
        if proposed.get("extra_status") != expected:
            raise RuntimeError("holdout_status_mismatch:" + name)
        if expected == "baseline_rejected":
            if baseline != {"error": "pdf_invalid"} or proposed != {**baseline, "extra_status": expected}:
                raise RuntimeError("holdout_baseline_rejection_changed:" + name)
        else:
            if "error" in baseline or "error" in proposed:
                raise RuntimeError("holdout_unexpected_rejection:" + name)
            retained = {key: value for key, value in proposed.items()
                        if key not in {"extra_status", "extra_reason", "annotations_examined",
                                       "metadata_fields_considered", "signals"}}
            if retained != {key: value for key, value in baseline.items() if key != "signals"}:
                raise RuntimeError("holdout_baseline_observation_changed:" + name)
            if set(proposed["signals"]) != set(baseline["signals"]) or any(
                    proposed["signals"][key] < value for key, value in baseline["signals"].items()):
                raise RuntimeError("holdout_baseline_signal_suppressed:" + name)
            if expected == "not_evaluated" and proposed != {
                    **baseline, "extra_status": expected, "extra_reason": "pdf_extra_abstained"}:
                raise RuntimeError("holdout_partial_extra_retained:" + name)
            if name in {"custom-info-omitted", "action-omitted", "widget-value-omitted"} and (
                    proposed["signals"] != baseline["signals"]):
                raise RuntimeError("holdout_excluded_field_examined:" + name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("holdout_fixture_changed:" + name)
        for key in paired:
            before = bool(baseline.get("signals", {}).get(key, 0))
            after = bool(proposed.get("signals", {}).get(key, 0))
            if before != after:
                paired[key][("added_" if after else "lost_") + ("tp" if key in labels else "fp")] += 1
        for result, rows, seconds in ((baseline, baseline_rows, baseline_seconds),
                                      (proposed, candidate_rows, candidate_seconds)):
            rows.append({"name": name, "fixture_kind": "a3b_frozen_v1", "sha256": digest,
                         "positive": labels, "actual_status": "rejected" if "error" in result else "partial",
                         "detected": sorted(key for key, value in result.get("signals", {}).items() if value),
                         "error": result.get("error"), "extra_status": result.get("extra_status"),
                         "seconds": round(seconds, 7)})
    return {"fixture_count": len(candidate_rows), "independently_annotated": False,
            "baseline": baseline_rows, "candidate": candidate_rows,
            "baseline_metrics": score(baseline_rows), "candidate_metrics": score(candidate_rows),
            "baseline_coverage_metrics": coverage_score(baseline_rows),
            "candidate_coverage_metrics": coverage_score(candidate_rows), "paired_changes": paired,
            "expected_extra_statuses_verified": True, "baseline_invariants_verified": True,
            "candidate_adopted": False, "complete_coverage": False}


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
    baseline_rows, candidate_rows = [], []
    for name, raw, labels, kind in fixtures():
        digest = hashlib.sha256(raw).hexdigest()
        start = time.perf_counter()
        baseline = analyze_format(raw, "pdf")
        baseline_seconds = time.perf_counter() - start
        start = time.perf_counter()
        proposed = candidate(raw, baseline)
        candidate_seconds = time.perf_counter() - start
        for result, rows, seconds in ((baseline, baseline_rows, baseline_seconds),
                                      (proposed, candidate_rows, candidate_seconds)):
            rows.append({"name": name, "fixture_kind": kind, "sha256": digest,
                         "positive": labels, "actual_status": "rejected" if "error" in result else "partial",
                         "detected": sorted(key for key, value in result.get("signals", {}).items() if value),
                         "error": result.get("error"), "extra_status": result.get("extra_status"),
                         "seconds": round(seconds, 7)})
        if hashlib.sha256(raw).hexdigest() != digest:
            raise RuntimeError("fixture_bytes_changed")
        if "error" in baseline:
            if proposed.get("error") != baseline["error"]:
                raise RuntimeError("baseline_rejection_not_preserved")
        elif any(proposed["signals"][key] < value for key, value in baseline["signals"].items()):
            raise RuntimeError("baseline_signal_suppressed")
    by_name = {row["name"]: row for row in candidate_rows}
    for name in ("en-v3-annotation.pdf", "en-v3-metadata.pdf"):
        if "credential_assignment" not in by_name[name]["detected"]:
            raise RuntimeError("expected_extra_fixture_missed")
    if by_name["pdf-encrypted-generated"]["error"] != "pdf_encrypted":
        raise RuntimeError("encrypted_fixture_not_rejected")
    if by_name["pdf-annotation-limit"]["extra_status"] != "not_evaluated":
        raise RuntimeError("annotation_limit_not_enforced")
    if by_name["pdf-action-only"]["detected"]:
        raise RuntimeError("action_content_unexpectedly_examined")
    holdout = holdout_report()
    print(json.dumps({"synthetic_only": True, "gold_version": 3,
                      "a3b_frozen_holdout": holdout,
                      "baseline": baseline_rows, "candidate": candidate_rows,
                      "baseline_metrics": score(baseline_rows), "candidate_metrics": score(candidate_rows),
                      "package": packages, "python": sys.version.split()[0],
                      "process_peak_resident_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
                      "candidate_time_excludes_baseline": True, "peak_includes_both": True,
                      "encrypted_fixture_deterministic_claim": False,
                      "candidate_adopted": False, "complete_coverage": False,
                      "clearance_authorized": False, "model_calls": 0}, sort_keys=True))


if __name__ == "__main__":
    main()

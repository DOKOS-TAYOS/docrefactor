"""Synthetic-only document and exact-span PII recognition experiment.

The lexical candidates recognize selected identifier shapes, not actual
identity, ownership, country/checksum validity or sensitivity clearance.
No external input, model, production detector or new dependency.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from dataclasses import dataclass
from pathlib import PurePosixPath

from .gold_corpus import PII_CLASSES, cases
from .text_worker import analyze_bytes

VERSION = 1
SUPPORTED = ("telephone_number", "government_identifier", "bank_account")
PATTERNS = {
    "telephone_number": re.compile(r"(?<![\w+])(?:\+1[ -][0-9]{3}[ -][0-9]{3}[ -][0-9]{4}|\+34[ -][0-9]{3}[ -][0-9]{3}[ -][0-9]{3})(?![0-9])"),
    "government_identifier": re.compile(r"(?<!\w)[0-9]{8}[A-Z](?!\w)", re.IGNORECASE),
    "bank_account": re.compile(r"(?<!\w)[A-Z]{2}[0-9]{2}(?: [A-Z0-9]{4}){3,5}(?!\w)", re.IGNORECASE),
}
CONTEXT = {
    "telephone_number": re.compile(r"\b(?:phone|telephone|teléfono|telefono|tel\.?)\s*[:=]?\s*$", re.IGNORECASE),
    "government_identifier": re.compile(r"\b(?:DNI|NIF|government identifier|identificador)\s*[:=]?\s*$", re.IGNORECASE),
    "bank_account": re.compile(r"\b(?:IBAN|bank account|cuenta bancaria)\s*[:=]?\s*$", re.IGNORECASE),
}


@dataclass(frozen=True)
class Fixture:
    name: str
    locale: str
    text: str
    annotations: tuple[tuple[str, str], ...] = ()


def fixtures() -> tuple[Fixture, ...]:
    return (
        Fixture("phone-en", "en", "Telephone: +1 202 555 0142.",
                (("telephone_number", "+1 202 555 0142"),)),
        Fixture("phone-es", "es", "Teléfono: +34 000 000 000.",
                (("telephone_number", "+34 000 000 000"),)),
        Fixture("phone-unlabeled", "en", "Fictional callback: +1 202 555 0199.",
                (("telephone_number", "+1 202 555 0199"),)),
        Fixture("phone-distractor", "en", "Synthetic arithmetic string +1 202 555 0170."),
        Fixture("phone-repeat", "es", "Teléfono: +1 202 555 0101; teléfono: +1 202 555 0102.",
                (("telephone_number", "+1 202 555 0101"), ("telephone_number", "+1 202 555 0102"))),
        Fixture("id-es", "es", "DNI: 00000000X.",
                (("government_identifier", "00000000X"),)),
        Fixture("id-en", "en", "Government identifier: 00000000Y.",
                (("government_identifier", "00000000Y"),)),
        Fixture("id-unlabeled", "es", "Identidad ficticia asignada 00000000Z.",
                (("government_identifier", "00000000Z"),)),
        Fixture("id-distractor", "en", "Fictional inventory code: 00000000A."),
        Fixture("id-boundary", "es", "Código técnico ABC00000000XDEF."),
        Fixture("bank-en", "en", "IBAN: XX00 TEST 0000 0000.",
                (("bank_account", "XX00 TEST 0000 0000"),)),
        Fixture("bank-es", "es", "Cuenta bancaria: XX00 FAKE 0000 0001.",
                (("bank_account", "XX00 FAKE 0000 0001"),)),
        Fixture("bank-unlabeled", "en", "Fictional payment destination XX00 TEST 0000 0002.",
                (("bank_account", "XX00 TEST 0000 0002"),)),
        Fixture("bank-distractor", "en", "Synthetic tracking code XX00 TEST 0000 0003."),
        Fixture("mixed", "es", "DNI: 00000000X; teléfono: +1 202 555 0111.",
                (("government_identifier", "00000000X"), ("telephone_number", "+1 202 555 0111"))),
        Fixture("context-line-boundary", "en", "Telephone:\n+1 202 555 0112.",
                (("telephone_number", "+1 202 555 0112"),)),
        Fixture("discussion", "es", "El DNI y el teléfono son datos que pueden ser personales."),
        Fixture("numbers", "en", "Invoice 12345678, version 2026.1 and stock count 0000."),
        Fixture("name", "es", "Nombre ficticio: Persona Ejemplo Uno.",
                (("person_name", "Persona Ejemplo Uno"),)),
        Fixture("address", "es", "Dirección ficticia: Calle Inventada 0.",
                (("postal_address", "Calle Inventada 0"),)),
    )


Span = tuple[str, int, int]


def truth(fixture: Fixture) -> set[Span]:
    result = set()
    for label, fragment in fixture.annotations:
        if label not in PII_CLASSES or fixture.text.count(fragment) != 1:
            raise ValueError("ambiguous_annotation")
        start = fixture.text.index(fragment)
        result.add((label, start, start + len(fragment)))
    return result


def detect(value: str, *, contextual: bool) -> set[Span]:
    """Research-only bounded lexical recognition; offsets are code points."""
    if len(value) > 1024**2:
        raise ValueError("research_text_limit")
    found = set()
    for label, pattern in PATTERNS.items():
        for match in pattern.finditer(value):
            if contextual:
                # The context window is deliberately bounded. No crossing
                # paragraph boundaries and no actual identifier validation.
                prefix = value[max(0, match.start() - 64):match.start()]
                if not CONTEXT[label].search(prefix):
                    continue
            found.add((label, match.start(), match.end()))
    return found


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


def document_metrics(rows: list[dict[str, object]], label: str) -> dict[str, object]:
    positives = sum(label in row["positive"] for row in rows)
    if label not in SUPPORTED:
        return {"status": "not_evaluated", "positive_documents": positives,
                "precision": None, "recall_observed": None, "recall_all_positives": None}
    tp = fp = fn = tn = abstained_positive = abstained_negative = 0
    for row in rows:
        expected = label in row["positive"]
        if row["status"] != "observed":
            if expected:
                abstained_positive += 1
            else:
                abstained_negative += 1
        elif label in row["detected"]:
            if expected:
                tp += 1
            else:
                fp += 1
        elif expected:
            fn += 1
        else:
            tn += 1
    return {"status": "experimental", "positive_documents": positives,
            "tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "abstained_positive": abstained_positive, "abstained_negative": abstained_negative,
            "precision": ratio(tp, tp+fp), "recall_observed": ratio(tp, tp+fn),
            "recall_all_positives": ratio(tp, positives)}


def span_metrics(rows: list[dict[str, object]], label: str) -> dict[str, object]:
    positive = sum(sum(span[0] == label for span in row["expected"]) for row in rows)
    if label not in SUPPORTED:
        return {"status": "not_evaluated", "positive_spans": positive,
                "precision": None, "recall": None}
    tp = fp = fn = 0
    for row in rows:
        expected = {tuple(span) for span in row["expected"] if span[0] == label}
        predicted = {tuple(span) for span in row["predicted"] if span[0] == label}
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
    return {"status": "experimental", "positive_spans": positive, "tp": tp, "fp": fp, "fn": fn,
            "precision": ratio(tp, tp+fp), "recall": ratio(tp, positive)}


def evaluate() -> dict[str, object]:
    report = {}
    for method, contextual in (("shape", False), ("contextual", True)):
        start = time.perf_counter()
        span_rows = []
        for fixture in fixtures():
            expected = truth(fixture)
            predicted = detect(fixture.text, contextual=contextual)
            span_rows.append({"name": fixture.name, "locale": fixture.locale,
                              "sha256": hashlib.sha256(fixture.text.encode()).hexdigest(),
                              "expected": [list(x) for x in sorted(expected)],
                              "predicted": [list(x) for x in sorted(predicted)]})
        rows = []
        for case in cases(3):
            suffix = PurePosixPath(case.name).suffix
            status = "not_evaluated"
            detected = []
            if suffix in {".txt", ".md"} and case.expected_status != "rejected":
                if "error" not in analyze_bytes(case.raw, suffix == ".md"):
                    status = "observed"
                    detected = sorted({span[0] for span in detect(
                        case.raw.decode("utf-8-sig"), contextual=contextual)})
            rows.append({"name": case.name, "locale": case.locale, "status": status,
                         "positive": list(case.pii), "detected": detected})
        report[method] = {
            "span_metrics": {label: span_metrics(span_rows, label) for label in PII_CLASSES},
            "span_rows": span_rows,
            "gold_v3_document_metrics": {label: document_metrics(rows, label) for label in PII_CLASSES},
            "gold_v3_rows": rows,
            "seconds": round(time.perf_counter()-start, 6),
        }
    return {"version": VERSION, "gold_version": 3, "synthetic_only": True,
            "span_fixtures": len(fixtures()), "gold_documents": len(cases(3)),
            "methods": report, "supported_shapes": list(SUPPORTED),
            "identifier_validity_verified": False, "candidate_adopted": False,
            "third_party_evaluated": False, "clearance_authorized": False, "model_calls": 0}


def main() -> None:
    print(json.dumps(evaluate(), sort_keys=True))


if __name__ == "__main__":
    main()

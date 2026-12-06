"""Research-only bounded explicit-field recognition of personal names/addresses.

No name dictionary, inferred identity, geocoding, model or external input.
Unlabeled entities and non-text gold documents remain explicit limitations.
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import PurePosixPath

from .gold_corpus import cases
from .pii_benchmark import Fixture, Span, fixtures, ratio, truth
from .text_worker import MAX_BYTES, analyze_bytes

LABELS = ("person_name", "postal_address")
MAX_FIELDS = 128
# Field grammar deliberately stays on a single line; Unicode letters, bounded
# lengths, and literal delimiters. No inference from capitalization alone.
FIELD = re.compile(
    r"(?im)^[ \t]*(?P<key>name|full name|person name|nombre|nombre completo|"
    r"nombre ficticio|address|postal address|dirección|direccion|"
    r"dirección postal|dirección ficticia)[ \t]*:[ \t]*(?P<value>[^\r\n;]{1,160})$"
)
WORD = re.compile(r"[^\W\d_]+(?:[-'’][^\W\d_]+)*", re.UNICODE)
STREET = re.compile(r"(?i)\b(?:street|road|avenue|lane|calle|avenida|paseo|plaza)\b")
PLACEHOLDER = re.compile(r"(?i)^(?:unknown|not provided|not applicable|n/a|none|pending|"
                         r"desconocido|no consta|pendiente|sin datos|ejemplo|sample|placeholder)$")


def extension() -> tuple[Fixture, ...]:
    return (
        Fixture("name-field-en", "en", "Full name: Fictional Person Alpha",
                (("person_name", "Fictional Person Alpha"),)),
        Fixture("name-field-es", "es", "Nombre completo: Áurea Ejemplo Ficticia",
                (("person_name", "Áurea Ejemplo Ficticia"),)),
        Fixture("name-hyphen", "en", "Name: Example-Anne Fictional",
                (("person_name", "Example-Anne Fictional"),)),
        Fixture("name-narrative", "es", "La persona ficticia se llama Persona Ejemplo Beta.",
                (("person_name", "Persona Ejemplo Beta"),)),
        Fixture("name-single", "en", "Name: Fictitia", (("person_name", "Fictitia"),)),
        Fixture("name-project", "en", "Name: Fictional Research Project"),
        Fixture("name-placeholder", "en", "Name: Not provided"),
        Fixture("name-number", "es", "Nombre: Proyecto 42"),
        Fixture("address-field-en", "en", "Postal address: 0 Fictional Example Street",
                (("postal_address", "0 Fictional Example Street"),)),
        Fixture("address-field-es", "es", "Dirección postal: Calle Inventada 0",
                (("postal_address", "Calle Inventada 0"),)),
        Fixture("address-no-street", "es", "Dirección: Apartado ficticio 0",
                (("postal_address", "Apartado ficticio 0"),)),
        Fixture("address-narrative", "en", "Fictional delivery to 0 Example Road.",
                (("postal_address", "0 Example Road"),)),
        Fixture("address-placeholder", "es", "Dirección: No consta"),
        Fixture("address-email", "en", "Address: synthetic@example.invalid"),
        Fixture("address-technical", "en", "Address: 192.0.2.1"),
        Fixture("address-distractor", "en", "Address: Fictional Road version 0"),
        Fixture("mixed-fields", "es", "Nombre: Persona Ejemplo Gamma\nDirección: Plaza Inventada 0",
                (("person_name", "Persona Ejemplo Gamma"), ("postal_address", "Plaza Inventada 0"))),
        Fixture("not-a-field", "es", "El nombre completo y la dirección son categorías de datos."),
    )


def detect_fields(value: str, *, constrained: bool) -> set[Span]:
    if len(value) > MAX_BYTES:
        raise ValueError("research_text_limit")
    found = set()
    for count, match in enumerate(FIELD.finditer(value), start=1):
        if count > MAX_FIELDS:
            raise ValueError("research_field_limit")
        key = match["key"].casefold()
        label = "person_name" if key.startswith(("name", "full name", "person name", "nombre")) else "postal_address"
        raw = match["value"]
        candidate = raw.strip()
        if not candidate:
            continue
        if constrained:
            if PLACEHOLDER.fullmatch(candidate):
                continue
            if label == "person_name":
                tokens = candidate.split()
                if not 2 <= len(tokens) <= 6 or not all(WORD.fullmatch(token) for token in tokens):
                    continue
            elif not STREET.search(candidate) or not any(c.isascii() and c.isdigit() for c in candidate):
                continue
        offset = match.start("value") + len(raw) - len(raw.lstrip())
        found.add((label, offset, offset + len(candidate)))
    return found


def span_score(rows: list[dict[str, object]], label: str) -> dict[str, object]:
    tp = fp = fn = 0
    for row in rows:
        expected = {tuple(s) for s in row["expected"] if s[0] == label}
        predicted = {tuple(s) for s in row["predicted"] if s[0] == label}
        tp += len(expected & predicted)
        fp += len(predicted - expected)
        fn += len(expected - predicted)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": ratio(tp, tp+fp), "recall": ratio(tp, tp+fn)}


def document_score(rows: list[dict[str, object]], label: str) -> dict[str, object]:
    tp = fp = fn = tn = ap = an = 0
    for row in rows:
        positive = label in row["positive"]
        if row["status"] != "observed":
            if positive:
                ap += 1
            else:
                an += 1
        elif label in row["detected"]:
            if positive:
                tp += 1
            else:
                fp += 1
        elif positive:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn, "abstained_positive": ap,
            "abstained_negative": an, "precision": ratio(tp, tp+fp),
            "recall_observed": ratio(tp, tp+fn), "recall_all_positives": ratio(tp, tp+fn+ap)}


def evaluate() -> dict[str, object]:
    methods = {}
    for method, constrained in (("field_only", False), ("constrained", True)):
        start = time.perf_counter()
        spans = []
        for group, documents in (("historical", fixtures()), ("extension", extension())):
            for doc in documents:
                spans.append({"name": doc.name, "group": group, "locale": doc.locale,
                              "sha256": hashlib.sha256(doc.text.encode()).hexdigest(),
                              "expected": sorted(s for s in truth(doc) if s[0] in LABELS),
                              "predicted": sorted(detect_fields(doc.text, constrained=constrained))})
        rows = []
        for case in cases(3):
            suffix = PurePosixPath(case.name).suffix
            status = "not_evaluated"
            detected = []
            if suffix in {".txt", ".md"} and case.expected_status != "rejected":
                if "error" not in analyze_bytes(case.raw, suffix == ".md"):
                    status = "observed"
                    detected = sorted({s[0] for s in detect_fields(
                        case.raw.decode("utf-8-sig"), constrained=constrained)})
            rows.append({"name": case.name, "positive": [x for x in case.pii if x in LABELS],
                         "status": status, "detected": detected})
        methods[method] = {"span_rows": spans, "gold_rows": rows,
                           "span_metrics": {label: span_score(spans, label) for label in LABELS},
                           "gold_metrics": {label: document_score(rows, label) for label in LABELS},
                           "seconds": round(time.perf_counter()-start, 6)}
    return {"version": 1, "synthetic_only": True, "span_fixtures": len(fixtures())+len(extension()),
            "gold_version": 3, "gold_documents": len(cases(3)), "methods": methods,
            "general_ner_evaluated": False, "identity_verified": False, "address_validated": False,
            "candidate_adopted": False, "clearance_authorized": False, "model_calls": 0}


def main() -> None:
    print(json.dumps(evaluate(), sort_keys=True))


if __name__ == "__main__":
    main()

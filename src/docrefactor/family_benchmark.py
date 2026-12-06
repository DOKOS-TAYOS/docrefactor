"""Research-only pair evaluation on independently labeled fictional documents.

The candidate is a standard-library lexical hint, not a production change.
No source paths, model calls, lineage verification or automatic designation.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import PurePosixPath

from .versions import name_key, _trigrams

VERSION = 1
THRESHOLDS = (0.6, 0.75, 0.9)


@dataclass(frozen=True)
class Document:
    path: str
    family: str | None
    content: bytes


def fixtures() -> tuple[Document, ...]:
    design = "The fictional hydraulic assembly uses a calibrated reservoir and a pressure valve for the test cycle."
    budget = "The fictional annual budget allocates staff hours to maintenance and reserves funds for the prototype."
    acta = "El comité ficticio revisa los acuerdos de mantenimiento y confirma el calendario de pruebas técnicas."
    template = "This fictional standard form contains a header and a common approval footer for internal records."
    def doc(path: str, family: str | None, text: str) -> Document:
        return Document(path, family, text.encode("utf-8"))
    return (
        doc("engineering/design_v1.txt", "assembly", design),
        doc("engineering/design_v2_final.txt", "assembly", design.replace("pressure valve", "relief valve")),
        doc("engineering/assembly redesign.txt", "assembly", design.replace("test cycle", "inspection cycle")),
        doc("archive/design_rev3.txt", "assembly", design),
        doc("engineering/design_v9.txt", "unrelated", budget),
        doc("finance/budget_v1.txt", "budget", budget),
        doc("finance/budget_v2.txt", "budget", budget.replace("annual", "quarterly")),
        doc("finance/budegt revision.txt", "budget", budget.replace("staff hours", "personnel hours")),
        doc("finance/budget 2026.txt", "separate-budget", budget.replace("prototype", "new office")),
        doc("es/acta_borrador.md", "minutes", acta),
        doc("es/acta_definitivo.md", "minutes", acta.replace("confirma", "modifica")),
        doc("es/acta-reunion.md", "minutes", acta),
        doc("es/actas_v2.md", "other-minutes", "La comisión ficticia examina los resultados financieros y solicita información sobre nuevas compras."),
        doc("forms/approval_v1.txt", "form-a", template + " Subject: design."),
        doc("forms/approval_v2.txt", "form-b", template + " Subject: budget."),
        doc("forms/approval-copy.txt", "form-a", template + " Subject: design."),
        doc("short/plan_v1.txt", "short", "fictional draft"),
        doc("short/plan_v2.txt", "short", "fictional final"),
        Document("bad/invalid_v1.txt", "invalid", b"\xff"),
        Document("bad/invalid_v2.txt", "invalid", b"\xff\xfe"),
        doc("engineering/design_v3.md", "assembly", design),
        doc("es/acta 2026.md", None, acta),
        doc("misc/unclassified.txt", None, "A fictional note without assigned lineage; the label is deliberately unknown."),
        doc("finance/other.txt", "unrelated-other", budget.replace("annual", "monthly")),
    )


def baseline(a: Document, b: Document) -> bool:
    left, right = PurePosixPath(a.path), PurePosixPath(b.path)
    ak, ae, am = name_key(a.path)
    bk, be, bm = name_key(b.path)
    return left.parent == right.parent and bool(ae) and ae == be and ak == bk and (am or bm)


def lexical_name(a: Document, b: Document) -> float | None:
    left, right = PurePosixPath(a.path), PurePosixPath(b.path)
    ak, ae, _ = name_key(a.path)
    bk, be, _ = name_key(b.path)
    # Scope and extension remain mandatory for the experimental name hint.
    if left.parent != right.parent or not ae or ae != be:
        return None
    def normalized(value: str) -> str:
        return " ".join(re.findall(r"[^\W_]+", value))
    x, y = normalized(ak), normalized(bk)
    if not x or not y or max(len(x), len(y)) > 1024:
        return None
    # Symmetric average because SequenceMatcher can depend on argument order.
    return (SequenceMatcher(None, x, y, autojunk=False).ratio()
            + SequenceMatcher(None, y, x, autojunk=False).ratio()) / 2


def content_score(a: Document, b: Document) -> tuple[float | None, str]:
    first, reason_a = _trigrams(a.content)
    second, reason_b = _trigrams(b.content)
    if first is None or second is None:
        return None, reason_a if first is None else reason_b
    return len(first & second) / len(first | second), "observed"


def metric(rows: list[dict[str, object]], predictions: list[bool | None]) -> dict[str, object]:
    tp = fp = fn = tn = abstained_positive = abstained_negative = unknown = 0
    for row, prediction in zip(rows, predictions, strict=True):
        truth = row["same_family"]
        if truth is None:
            unknown += 1
        elif prediction is None:
            if truth:
                abstained_positive += 1
            else:
                abstained_negative += 1
        elif prediction:
            if truth:
                tp += 1
            else:
                fp += 1
        elif truth:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "abstained_positive": abstained_positive, "abstained_negative": abstained_negative,
            "unknown_truth": unknown, "precision": tp/(tp+fp) if tp+fp else None,
            "recall_observed": tp/(tp+fn) if tp+fn else None,
            "recall_all_positives": tp/(tp+fn+abstained_positive) if tp+fn+abstained_positive else None}


def evaluate() -> dict[str, object]:
    documents = fixtures()
    rows: list[dict[str, object]] = []
    elapsed = {"baseline": 0.0, "name_candidate": 0.0, "content": 0.0}
    for a, b in itertools.combinations(documents, 2):
        truth = None if a.family is None or b.family is None else a.family == b.family
        start = time.perf_counter()
        matched = baseline(a, b)
        elapsed["baseline"] += time.perf_counter() - start
        start = time.perf_counter()
        fuzzy = lexical_name(a, b)
        elapsed["name_candidate"] += time.perf_counter() - start
        start = time.perf_counter()
        similarity, reason = content_score(a, b)
        elapsed["content"] += time.perf_counter() - start
        rows.append({"left": a.path, "right": b.path, "same_family": truth,
                     "baseline": matched, "name_score": fuzzy, "content_score": similarity,
                     "content_status": reason, "byte_equal": a.content == b.content,
                     "same_parent": PurePosixPath(a.path).parent == PurePosixPath(b.path).parent,
                     "same_extension": PurePosixPath(a.path).suffix == PurePosixPath(b.path).suffix})
    eligible = [row for row in rows if row["same_parent"] and row["same_extension"]]
    def sweep(selected: list[dict[str, object]], key: str, *, additive: bool = False) -> dict[str, object]:
        result = {}
        for threshold in THRESHOLDS:
            predictions = []
            for row in selected:
                value = row[key]
                if additive and row["baseline"]:
                    predictions.append(True)
                elif value is None:
                    # Ineligible names are non-candidates, not content abstentions.
                    predictions.append(False if key == "name_score" else None)
                else:
                    predictions.append(value >= threshold)
            result[str(threshold)] = metric(selected, predictions)
        return result
    return {
        "corpus_version": VERSION, "synthetic_only": True, "documents": len(documents),
        "pairs": len(rows), "same_parent_extension_pairs": len(eligible),
        "fixture_hashes": {doc.path: hashlib.sha256(doc.content).hexdigest() for doc in documents},
        "baseline_all": metric(rows, [row["baseline"] for row in rows]),
        "baseline_same_parent_extension": metric(eligible, [row["baseline"] for row in eligible]),
        "name_candidate_all": sweep(rows, "name_score", additive=True),
        "name_candidate_same_parent_extension": sweep(eligible, "name_score", additive=True),
        "content_similarity_all": sweep(rows, "content_score"),
        "content_similarity_same_parent_extension": sweep(eligible, "content_score"),
        "seconds": {key: round(value, 6) for key, value in elapsed.items()},
        "rows": rows, "candidate_adopted": False, "threshold_selected": False,
        "lineage_verified": False, "automatic_current": False, "eligible_for_removal": False,
        "model_calls": 0,
    }


def main() -> None:
    print(json.dumps(evaluate(), sort_keys=True))


if __name__ == "__main__":
    main()

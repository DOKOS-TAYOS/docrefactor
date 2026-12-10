"""Fixed fictional development corpus for product classification queries.

This is an author-labeled challenge set, not an independently annotated holdout.
Only fresh temporary synthetic workspaces are created; no user input is accepted.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path

from .analytics import _query, ask
from .core import AuditError, load_config
from .demo import CONFIG, initialize
from .evidence import record
from .inventory import scan
from .query import page
from .taxonomy import approve_revision, preview_revision

VERSION = 1
RULES = (".txt=records", ".csv=finance")
TARGET = "work/question.md"
METHODS = {
    "folder": "classification suggestions",
    "reference": "reference classification suggestions",
}
CANDIDATE = "corroborated"


@dataclass(frozen=True)
class Case:
    key: str
    locale: str
    truth: str | None
    content: str
    supporters: tuple[str, ...]
    links: tuple[str, ...] | None = None
    deny: str | None = None


def fixtures() -> tuple[Case, ...]:
    # The target's intended category follows its fictional purpose, not the
    # location, suffix or reference categories. None means unknown ground truth.
    return (
        Case("unanimous", "en", "records", "Fictional meeting minutes.",
             ("work/agenda.txt", "work/protocol.txt"), ("agenda.txt", "protocol.txt")),
        Case("remote_support", "es", "finance", "Presupuesto ficticio trimestral.",
             ("ledger/cost.csv", "ledger/revenue.csv"), ("../ledger/cost.csv", "../ledger/revenue.csv")),
        Case("misplaced", "en", "finance", "Fictional forecast of spending.",
             ("work/agenda.txt", "work/protocol.txt"), ("agenda.txt", "protocol.txt")),
        Case("heterogeneous", "es", "records", "Acta ficticia de reunión.",
             ("work/agenda.txt", "work/protocol.txt", "work/cost.csv"), ("agenda.txt", "protocol.txt")),
        Case("one_family", "en", "records", "Fictional meeting agenda.",
             ("work/agenda.txt",), ("agenda.txt", "agenda.txt")),
        Case("no_observation", "es", "records", "Acta ficticia de acuerdos.",
             ("work/agenda.txt", "work/protocol.txt")),
        Case("unresolved", "en", "records", "Fictional minutes of review.",
             ("work/agenda.txt", "work/protocol.txt"), ("agenda.txt", "missing.txt")),
        Case("restricted", "es", "records", "Acta ficticia de comité.",
             ("work/agenda.txt", "work/protocol.txt", "private/hidden.txt"),
             ("agenda.txt", "protocol.txt"), "private/hidden.txt"),
        Case("ambiguous_truth", "en", None, "Fictional note with unclear purpose.",
             ("work/agenda.txt", "work/protocol.txt"), ("agenda.txt", "protocol.txt")),
        Case("mixed_references", "es", "finance", "Previsión ficticia de ingresos.",
             ("work/cost.csv", "work/revenue.csv", "archive/agenda.txt"),
             ("cost.csv", "../archive/agenda.txt")),
    )


def score(rows: list[dict], method: str) -> dict[str, object]:
    correct = incorrect = abstained = unknown = unknown_suggested = 0
    for row in rows:
        truth = row["truth"]
        prediction = row[method]["suggested_category"]
        if truth is None:
            unknown += 1
            unknown_suggested += prediction is not None
        elif prediction is None:
            abstained += 1
        elif prediction == truth:
            correct += 1
        else:
            incorrect += 1
    known = correct + incorrect + abstained
    suggested = correct + incorrect
    return {
        "known_truth": known, "unknown_truth": unknown,
        "unknown_truth_suggested": unknown_suggested,
        "correct": correct, "incorrect": incorrect, "abstained": abstained,
        "precision": correct / suggested if suggested else None,
        "coverage": suggested / known if known else None,
        "correct_all_known": correct / known if known else None,
    }


def _run_case(workspace: Path, case: Case, *, include_candidate: bool = False) -> dict:
    initialize(workspace)
    config_path = workspace / "docrefactor.toml"
    if case.deny is not None:
        config_path.write_text(CONFIG + '\n[[deny]]\noperation="ai"\nkind="exact"\n'
                               f'pattern="{case.deny}"\n', encoding="utf-8")
    root = workspace / "copy"
    content = case.content + "\n"
    if case.links is not None:
        content += "".join(f"[Fictional reference]({target})\n" for target in case.links)
    files = {path: b"Fictional supporting document.\n" for path in case.supporters}
    files[TARGET] = content.encode("utf-8")
    for relative, raw in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    before = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
              for path in root.rglob("*") if path.is_file()}
    directories = {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_dir()}
    config = load_config(config_path)
    snapshot = scan(config)
    proposal = preview_revision(config, list(RULES), [])
    approved = approve_revision(config, list(RULES), [], proposal["approval_digest"], confirmed=True)
    if case.links is not None:
        item = next(row for row in page(config, 0, term="question.md")["items"]
                    if row["relative_path"] == TARGET)
        record(config, item["item_id"], confirmed=True, scan_id=snapshot["scan_id"])
    row = {"case": case.key, "locale": case.locale, "truth": case.truth,
           "restricted": case.deny is not None}
    methods = (*METHODS, CANDIDATE) if include_candidate else tuple(METHODS)
    for method in methods:
        if method == CANDIDATE:
            answer = _query(config, "reference_classification_suggestions", None,
                            root_index=0, scan_id=snapshot["scan_id"], corroborate_reference=True)
            if answer["suggestion_method"] != "corroborated_reference_families_v1":
                raise AuditError("classification_benchmark_candidate_mismatch")
        else:
            answer = ask(config, METHODS[method], scan_id=snapshot["scan_id"])
        if (answer["source_content_read"] is not False or answer["source_writes"] is not False
                or answer["model_calls"] != 0 or answer["egress_authorized"] is not False
                or answer["suggestions_approved"] is not False
                or answer["placement_authorized"] is not False
                or answer["taxonomy_revision_id"] != str(approved["revision"]["id"])):
            raise AuditError("classification_benchmark_safety_invariant")
        if answer["matched"] != 1 or len(answer["items"]) != 1 or answer["items"][0]["relative_path"] != TARGET:
            raise AuditError("classification_benchmark_target_mismatch")
        if case.deny is not None and (case.deny in json.dumps(answer)
                                     or answer["items"][0]["suggested_category"] is not None):
            raise AuditError("classification_benchmark_restricted_disclosure")
        row[method] = {"suggested_category": answer["items"][0]["suggested_category"],
                       "reason": answer["items"][0]["reason"], "status": answer["status"]}
    after = {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
             for path in root.rglob("*") if path.is_file()}
    if before != after or directories != {path.relative_to(root).as_posix()
                                         for path in root.rglob("*") if path.is_dir()}:
        raise AuditError("classification_benchmark_source_modified")
    return row


def evaluate() -> dict[str, object]:
    cases = fixtures()
    manifest = json.dumps({"version": VERSION, "rules": RULES,
                           "cases": [asdict(case) for case in cases]},
                          sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    with tempfile.TemporaryDirectory(prefix="docrefactor-classification-") as directory:
        rows = [_run_case(Path(directory).resolve() / case.key, case) for case in cases]
    return {
        "version": VERSION, "partition": "development", "synthetic_only": True,
        "independent_holdout": False,
        "manifest_sha256": hashlib.sha256(manifest.encode("ascii")).hexdigest(),
        "cases": rows, "metrics": {method: score(rows, method) for method in METHODS},
        "by_locale": {locale: {method: score([row for row in rows if row["locale"] == locale], method)
                               for method in METHODS} for locale in ("en", "es")},
        "source_fixture_bytes_and_directories_verified": True,
        "candidate_adopted": False, "model_calls": 0, "execution_authorized": False,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, ensure_ascii=True))

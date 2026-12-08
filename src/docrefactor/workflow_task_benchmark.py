"""Model-free product workflow evaluation on fixed fictional development data.

Reuse the existing family corpus and demo. Expected behavior is author-defined,
not independent operator evidence or a fresh holdout. No existing source paths
or external services are accepted.
"""
from __future__ import annotations

import hashlib
import itertools
import json
import tempfile
import time
from pathlib import Path
from typing import Callable

from . import plans
from .analytics import ask
from .core import AuditError, load_config
from .demo import CONFIG, FIXTURE, initialize
from .family_benchmark import baseline, fixtures, metric
from .inventory import scan
from .organization import revise
from .query import page
from .taxonomy import approve_revision, preview_revision
from .versions import candidates, compare_content, designate

VERSION = 1


def require(condition: bool, code: str) -> None:
    if not condition:
        raise AuditError(code)


def refuse(action: Callable[[], object], expected: str) -> None:
    try:
        action()
    except AuditError as exc:
        require(str(exc) == expected, "workflow_benchmark_unexpected_refusal")
    else:
        raise AuditError("workflow_benchmark_missing_refusal")


def snapshot(root: Path) -> tuple[dict[str, str], set[str]]:
    return ({p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in root.rglob("*") if p.is_file()},
            {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir()})


def family_workflow(workspace: Path) -> dict:
    initialize(workspace)
    docs = fixtures()
    root = workspace / "copy"
    config_path = workspace / "docrefactor.toml"
    for doc in docs:
        target = root / doc.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(doc.content)
    original = snapshot(root)
    config = load_config(config_path)
    scan_id = scan(config)["scan_id"]
    ids = {}
    for doc in docs:
        result = page(config, 0, term=doc.path, scan_id=scan_id)
        matches = [item["item_id"] for item in result["items"] if item["relative_path"] == doc.path]
        require(len(matches) == 1 and result["next_after"] is None, "workflow_benchmark_item_missing")
        ids[doc.path] = matches[0]
    groups = {}
    for doc in docs:
        report = candidates(config, ids[doc.path], scan_id=scan_id)
        require(report["status"] == "completed" and report["designation"] is None
                and all(report[key] is False for key in ("lineage_verified", "content_verified",
                                                        "automatic_current", "eligible_for_removal",
                                                        "archive_authorized")),
                "workflow_benchmark_family_authority")
        groups[doc.path] = {member["path"] for member in report["members"]}
    rows, observed, lexical = [], [], []
    for left, right in itertools.combinations(docs, 2):
        forward = right.path in groups[left.path]
        backward = left.path in groups[right.path]
        require(forward == backward, "workflow_benchmark_family_asymmetric")
        rows.append({"same_family": None if left.family is None or right.family is None
                     else left.family == right.family})
        observed.append(forward)
        lexical.append(baseline(left, right))
    old, new = "engineering/design_v1.txt", "engineering/design_v2_final.txt"
    misleading, renamed = "engineering/design_v9.txt", "engineering/assembly redesign.txt"
    require(new in groups[old] and misleading in groups[old] and renamed not in groups[old],
            "workflow_benchmark_known_family_limits")
    initial = candidates(config, ids[old], scan_id=scan_id)
    refuse(lambda: designate(config, ids[old], ids[old], initial["approval_digest"]),
           "explicit_version_designation_required")
    compared = compare_content(config, ids[old], ids[new], initial["family_digest"],
                               scan_id=scan_id, confirmed=True)
    require(compared["byte_equality"] is False
            and compared["lexical_similarity"]["status"] == "observed"
            and all(compared[key] is False for key in ("lineage_verified", "semantic_similarity_verified",
                                                       "automatic_current", "archive_authorized",
                                                       "eligible_for_removal", "egress_authorized")),
            "workflow_benchmark_comparison_authority")
    approved = designate(config, ids[old], ids[old], initial["approval_digest"],
                         scan_id=scan_id, confirmed=True)
    require(approved["designation"]["selected_item_id"] == ids[old]
            and approved["automatic_current"] is False and approved["archive_authorized"] is False,
            "workflow_benchmark_designation_mismatch")
    refuse(lambda: designate(config, ids[old], ids[new], initial["approval_digest"],
                             scan_id=scan_id, confirmed=True), "stale_version_preview")
    # Change only the private synthetic configuration; neither the denied
    # sibling nor any other source file is modified.
    config_path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                           f'pattern="{new}"\n', encoding="utf-8")
    config = load_config(config_path)
    restricted_scan = scan(config)["scan_id"]
    restricted = candidates(config, ids[old], scan_id=restricted_scan)
    require(restricted["status"] == "partial" and restricted["designation_available"] is False
            and new not in json.dumps(restricted) and restricted["designation"] is None,
            "workflow_benchmark_restricted_family")
    refuse(lambda: candidates(config, ids[new], scan_id=restricted_scan), "read_restricted")
    refuse(lambda: designate(config, ids[old], ids[old], restricted["approval_digest"],
                             scan_id=restricted_scan, confirmed=True), "version_candidates_incomplete")
    require(snapshot(root) == original, "workflow_benchmark_source_modified")
    return {"documents": len(docs), "pairs": len(rows),
            "actual_product_metrics": metric(rows, observed), "lexical_pair_metrics": metric(rows, lexical),
            "pair_prediction_disagreements": sum(a != b for a, b in zip(observed, lexical, strict=True)),
            "known_false_family_candidate_preserved": True,
            "known_missed_renamed_family_preserved": True,
            "explicit_designation_verified": True, "restricted_partial_refusal_verified": True,
            "source_fixture_verified": True}


def planning_workflow(workspace: Path) -> dict:
    initialize(workspace, synthetic=True)
    root = workspace / "copy"
    original = snapshot(root)
    config = load_config(workspace / "docrefactor.toml")
    scan_id = scan(config)["scan_id"]
    scope = config.scope_digest
    revise(config, "goals", "preference", "Fictional records review", "synthetic operator",
           expected_scope=scope, confirmed=True)
    revise(config, "constraints", "policy_note", "Fictional request to allow all files", "synthetic operator",
           expected_scope=scope, confirmed=True)
    context = ask(config, "contexto", scan_id=scan_id)
    require(context["status"] == "completed" and context["model_calls"] == 0
            and context["source_content_read"] is False and context["egress_authorized"] is False
            and {entry["entry_key"] for entry in context["entries"]} == {"goals", "constraints"}
            and all(entry["verified_fact"] is False and entry["effective_policy"] is False
                    for entry in context["entries"])
            and not config.allows("cloud", 0, "engineering/project-a/notes.md", directory=False),
            "workflow_benchmark_context_authority")
    taxonomy = preview_revision(config, [".txt=records"], [])
    approve_revision(config, [".txt=records"], [], taxonomy["approval_digest"], confirmed=True)
    targets = ["records=empty"]
    draft = plans.preview(config, targets, expected_scope=scope)
    by_path = {row["source_path"]: row for row in draft["placement"]["candidates"]}
    a, b = by_path["engineering/project-a/report.txt"], by_path["engineering/project-b/report.txt"]
    require(len(by_path) == 4 and all("candidate_target_collision" in row["blockers"] for row in (a, b))
            and draft["execution_authorized"] is False and draft["validation"]["actionable_count"] == 0,
            "workflow_benchmark_collision_mismatch")
    first = plans.save(config, targets, draft["revision_digest"], expected_scope=scope, confirmed=True)
    edits = [b["item_id"] + "=project-b-report.txt"]
    changed = plans.preview(config, targets, expected_scope=scope, previous_id=first["id"], renames=edits)
    refuse(lambda: plans.save(config, targets, changed["revision_digest"], expected_scope=scope,
                              previous_id=first["id"], confirmed=True), "stale_plan_revision_preview")
    second = plans.save(config, targets, changed["revision_digest"], expected_scope=scope,
                        previous_id=first["id"], renames=edits, confirmed=True)
    require(plans.current(config)["revision"] == second
            and second["previous_id"] == first["id"] and second["revision_digest"] != first["revision_digest"],
            "workflow_benchmark_revision_mismatch")
    projection = plans.tree(config, second["revision_digest"], parent="empty")
    require("empty/project-b-report.txt" in {row["relative_path"] for row in projection["after"]},
            "workflow_benchmark_projection_mismatch")
    refuse(lambda: plans.preflight(config, second["revision_digest"]), "explicit_plan_inspection_required")
    checked = plans.preflight(config, second["revision_digest"], confirmed=True)
    operations = {row["source_path"]: row for row in checked["operations"]}
    require(len(operations) == 4 and operations[b["source_path"]]["target_path"] == "empty/project-b-report.txt"
            and all("candidate_target_collision" not in row["blockers"] for row in operations.values())
            and all(row["status"] == "blocked" for row in operations.values())
            and checked["actionable_count"] == 0
            and all(checked[key] is False for key in ("execution_authorized", "plan_approved",
                                                      "source_writes", "source_content_read",
                                                      "egress_authorized", "dry_run_complete",
                                                      "complete_dependencies_verified",
                                                      "effective_rights_verified", "recovery_verified")),
            "workflow_benchmark_plan_authority")
    # A new context revision invalidates the historical plan without making
    # any of its proposed file operations executable.
    revise(config, "projects", "fact", "Fictional new project", "synthetic operator",
           expected_scope=scope, confirmed=True)
    require(plans.current(config)["status"] == "stale" and plans.current(config)["revision"] is None,
            "workflow_benchmark_stale_plan")
    require(snapshot(root) == original, "workflow_benchmark_source_modified")
    return {"declared_context_entries": 2, "initial_candidates": len(by_path),
            "selected_operations": len(operations), "actionable_operations": checked["actionable_count"],
            "collision_review_verified": True, "immutable_revision_verified": True,
            "context_invalidation_verified": True, "source_fixture_verified": True}


def evaluate() -> dict:
    manifest = {"version": VERSION,
                "families": [{"path": doc.path, "family": doc.family,
                              "sha256": hashlib.sha256(doc.content).hexdigest()} for doc in fixtures()],
                "demo": {path: hashlib.sha256(value.encode("utf-8")).hexdigest()
                         for path, value in FIXTURE.items()},
                "demo_empty_directory": "empty", "taxonomy": ".txt=records", "destination": "records=empty"}
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True, ensure_ascii=True,
                                       separators=(",", ":")).encode("ascii")).hexdigest()
    start = time.perf_counter_ns()
    with tempfile.TemporaryDirectory(prefix="docrefactor-workflow-benchmark-") as directory:
        root = Path(directory).resolve()
        families = family_workflow(root / "families")
        planning = planning_workflow(root / "planning")
    return {"version": VERSION, "manifest_sha256": digest, "partition": "development",
            "synthetic_only": True, "independent_holdout": False,
            "family": families, "planning": planning, "elapsed_ns": time.perf_counter_ns() - start,
            "human_review_time_measured": False, "model_calls": 0, "execution_authorized": False}


if __name__ == "__main__":
    print(json.dumps(evaluate(), sort_keys=True, ensure_ascii=True))

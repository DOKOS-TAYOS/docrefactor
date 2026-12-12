"""Synthetic migration fixtures from real historical checkouts, then current code.

CI sets PYTHONPATH to the pinned historical source only for fixture creation.
The current installed package is used by a separate process for rehearsal.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from docrefactor.core import load_config
from docrefactor.demo import initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import scan
from docrefactor.jobs import start_job, step_job
from docrefactor.organization import revise
from docrefactor.policy import approve, preview
from docrefactor.query import page
from docrefactor.reconcile import materialize
from docrefactor.recovery import backup, verify
from docrefactor.storage import SCHEMA_VERSION


def create(workspace: Path, version: int) -> None:
    assert SCHEMA_VERSION == version, "must run actual historical code"
    initialize(workspace, synthetic=True)
    config_path = workspace / "docrefactor.toml"
    cfg = load_config(config_path)
    (workspace / "copy/engineering/project-a/notes.md").write_text(
        "[synthetic](report.txt)\npassword=fictional\n", encoding="utf-8")
    initial = scan(cfg)["scan_id"]
    proposal = {"operation": "cloud" if version == 10 else "read", "kind": "extension", "pattern": ".bin"}
    approve(cfg, proposal, preview(cfg, proposal)["approval_digest"], confirmed=True)
    cfg = load_config(config_path)
    base = scan(cfg)["scan_id"]
    (workspace / "copy/new.txt").write_text("fictional added item", encoding="utf-8")
    target = scan(cfg)["scan_id"]
    materialize(cfg, base, target, confirmed=True)
    item = page(cfg, 0, term="notes.md")["items"][0]["item_id"]
    observation = record(cfg, item, confirmed=True)
    review(cfg, item, observation["evidence_digest"], "S3", confirmed=True)
    revise(cfg, "goals", "preference", "fictional objective", "synthetic interview",
           expected_scope=cfg.scope_digest, confirmed=True)
    if version >= 12:
        from docrefactor import extraction_batch

        proposal = extraction_batch.preview(cfg, target, [item])
        batch = extraction_batch.start(cfg, target, [item],
                                       proposal["approval_digest"], confirmed=True)
        extraction_batch.step(cfg, batch["batch_id"], confirmed=True)
    if version >= 13:
        from docrefactor.taxonomy import approve_revision, preview_revision

        taxonomy = preview_revision(cfg, [".txt=records"], ["no_whitespace"])
        approve_revision(cfg, [".txt=records"], ["no_whitespace"],
                         taxonomy["approval_digest"], confirmed=True)
    if version >= 14:
        from docrefactor import plans

        targets = ["records=empty"]
        binding = {"expected_scope": cfg.scope_digest}
        draft = plans.preview(cfg, targets, **binding)
        saved = plans.save(cfg, targets, draft["revision_digest"], confirmed=True, **binding)
        draft = plans.preview(cfg, ["records=administration"], previous_id=saved["id"], **binding)
        plans.save(cfg, ["records=administration"], draft["revision_digest"],
                   previous_id=saved["id"], confirmed=True, **binding)
    job = start_job(cfg)
    step_job(cfg, job["scan_id"], batch_size=1)
    result = backup(cfg, workspace / f"backup-v{version}", confirmed=True)
    assert result["schema_version"] == version
    print(json.dumps({"status": "historical_fixture_created", "schema": version, "synthetic": True,
                      "prior_inventory_created": bool(initial)}))


def check(workspace: Path, version: int) -> None:
    from docrefactor.recovery import rehearse

    assert SCHEMA_VERSION == 15
    cfg = load_config(workspace / "docrefactor.toml")
    active = cfg.state / "inventory.sqlite3"
    before = hashlib.sha256(active.read_bytes()).hexdigest()
    directory = workspace / f"backup-v{version}"
    checked = verify(cfg, directory)
    result = rehearse(cfg, directory, workspace / "recovery-v15",
                      checked["manifest_sha256"], confirmed=True)
    assert result["original_rows_preserved"] and not result["activated"]
    assert result["from_schema"] == version and result["schema_version"] == SCHEMA_VERSION
    counts = result["preserved_table_counts"]
    for name in ("policy_revisions", "document_evidence", "reference_edges",
                 "review_revisions", "organization_revisions", "inventory_delta_items",
                 "scan_queue"):
        assert counts[name] > 0, name
    assert hashlib.sha256(active.read_bytes()).hexdigest() == before
    expected = ["plan_revisions"] if version < 14 else []
    if version == 14:
        assert counts["plan_revisions"] == 2
    if version < 13:
        expected.append("taxonomy_revisions")
    else:
        assert counts["taxonomy_revisions"] > 0
    if version < 12:
        expected += ["extraction_batch_items", "extraction_batches"]
    else:
        assert counts["extraction_batches"] > 0 and counts["extraction_batch_items"] > 0
    if version == 10:
        expected.append("scan_events")
    else:
        assert counts["scan_events"] > 0
    assert result["new_tables"] == sorted(expected)
    print(json.dumps({"status": "historical_rehearsal_passed", "from_schema": version,
                      "to_schema": SCHEMA_VERSION, "preserved_table_counts": counts,
                      "active_unchanged": True, "activated": False}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["create", "check"])
    parser.add_argument("workspace", type=Path)
    parser.add_argument("--historical-schema", type=int, choices=[10, 11, 12, 13, 14], default=10)
    args = parser.parse_args()
    (create if args.mode == "create" else check)(args.workspace.resolve(), args.historical_schema)

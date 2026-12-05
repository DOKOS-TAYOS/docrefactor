"""Synthetic migration fixture from the real v10 checkout, then current code.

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


def create(workspace: Path) -> None:
    assert SCHEMA_VERSION == 10, "must run actual v10 code"
    initialize(workspace, synthetic=True)
    config_path = workspace / "docrefactor.toml"
    cfg = load_config(config_path)
    (workspace / "copy/engineering/project-a/notes.md").write_text(
        "[synthetic](report.txt)\npassword=fictional\n", encoding="utf-8")
    initial = scan(cfg)["scan_id"]
    proposal = {"operation": "cloud", "kind": "extension", "pattern": ".txt"}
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
    job = start_job(cfg)
    step_job(cfg, job["scan_id"], batch_size=1)
    result = backup(cfg, workspace / "backup-v10", confirmed=True)
    assert result["schema_version"] == 10
    print(json.dumps({"status": "historical_fixture_created", "schema": 10, "synthetic": True,
                      "prior_inventory_created": bool(initial)}))


def check(workspace: Path) -> None:
    from docrefactor.recovery import rehearse

    assert SCHEMA_VERSION == 11
    cfg = load_config(workspace / "docrefactor.toml")
    active = cfg.state / "inventory.sqlite3"
    before = hashlib.sha256(active.read_bytes()).hexdigest()
    directory = workspace / "backup-v10"
    checked = verify(cfg, directory)
    result = rehearse(cfg, directory, workspace / "recovery-v11",
                      checked["manifest_sha256"], confirmed=True)
    assert result["original_rows_preserved"] and not result["activated"]
    assert result["from_schema"] == 10 and result["schema_version"] == 11
    counts = result["preserved_table_counts"]
    for name in ("policy_revisions", "document_evidence", "reference_edges",
                 "review_revisions", "organization_revisions", "inventory_delta_items",
                 "scan_queue"):
        assert counts[name] > 0, name
    assert hashlib.sha256(active.read_bytes()).hexdigest() == before
    assert result["new_tables"] == ["scan_events"]
    print(json.dumps({"status": "historical_rehearsal_passed", "from_schema": 10,
                      "to_schema": 11, "preserved_table_counts": counts,
                      "active_unchanged": True, "activated": False}, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["create", "check"])
    parser.add_argument("workspace", type=Path)
    args = parser.parse_args()
    (create if args.mode == "create" else check)(args.workspace.resolve())

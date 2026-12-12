"""Scope changes and bounded inventory navigation."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import report, scan
from docrefactor.query import page
from docrefactor.storage import SCHEMA_VERSION


class ScopeTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.config = self.workspace / "docrefactor.toml"

    def test_paged_tree_and_search(self) -> None:
        cfg = load_config(self.config)
        first = scan(cfg)
        current = page(cfg, 0, limit=1)
        names = [current["items"][0]["relative_path"]]
        while current["next_after"] is not None:
            current = page(cfg, 0, limit=1, after=current["next_after"], scan_id=first["scan_id"])
            names.extend(item["relative_path"] for item in current["items"])
        self.assertEqual(names, ["administration", "empty", "engineering"])
        found = page(cfg, 0, term="report")
        self.assertEqual(len(found["items"]), 3)

    def test_restrictions_prune_and_hide_prior_scope(self) -> None:
        cfg = load_config(self.config)
        previous = scan(cfg)["scan_id"]
        self.config.write_text(CONFIG + """
[[exclude]]
kind = "subtree"
pattern = "engineering/project-a"
[[exclude]]
kind = "extension"
pattern = ".txt"
""")
        cfg = load_config(self.config)
        with self.assertRaisesRegex(AuditError, "no_scan_for_current_scope"):
            report(cfg)
        result = scan(cfg)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["issues"]["restricted"], 3)
        self.assertEqual(page(cfg, 0, term="report")["items"], [])
        with self.assertRaises(AuditError):
            page(cfg, 0, scan_id=previous)

    def test_invalid_rule_and_query(self) -> None:
        self.config.write_text(CONFIG + '\n[[exclude]]\nkind="regex"\npattern="(a+)+"\n')
        with self.assertRaises(AuditError):
            load_config(self.config)
        self.config.write_text(CONFIG)
        cfg = load_config(self.config)
        scan(cfg)
        with self.assertRaises(AuditError):
            page(cfg, 0, parent="../outside")
        with self.assertRaises(AuditError):
            page(cfg, 0, limit=1001)
        with self.assertRaises(AuditError):
            page(cfg, 1)

    def test_migration_preserves_old_scan(self) -> None:
        cfg = load_config(self.config)
        scan(cfg)
        with closing(sqlite3.connect(cfg.state / "inventory.sqlite3")) as db, db:
            for table in ("plan_revisions", "taxonomy_revisions", "extraction_batch_items", "extraction_batches", "scan_events", "inventory_delta_items", "inventory_deltas", "organization_revisions", "scan_efficiency", "review_revisions", "version_designations", "sensitivity_reviews", "reference_edges", "document_evidence", "evidence_sources"):
                db.execute("DROP TABLE " + table)
            db.execute("DROP TABLE policy_revisions")
            db.execute("DROP TABLE scan_queue")
            db.execute("DROP TABLE scan_roots")
            db.execute("DROP TABLE scan_jobs")
            db.execute("DROP INDEX scans_scope")
            db.execute("ALTER TABLE scans DROP COLUMN scope_digest")
            db.execute("PRAGMA user_version=1")
        scan(cfg)
        with closing(sqlite3.connect(cfg.state / "inventory.sqlite3")) as db:
            self.assertEqual(db.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM scans").fetchone()[0], 2)

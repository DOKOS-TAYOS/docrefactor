"""Snapshot comparison is scope-bound, bounded and metadata-only."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.jobs import start_job
from docrefactor.reconcile import compare, history, materialize


class ReconcileTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def test_detect_added_missing_and_metadata_changed(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "new.txt").write_text("fictional")
        (self.root / "administration/registro.txt").unlink()
        changed = self.root / "engineering/project-a/notes.md"
        changed.write_text("changed fictional notes with different size")
        target = scan(self.cfg)["scan_id"]
        result = compare(self.cfg, base, target, limit=1)
        expected = result["counts"]
        observed = []
        while True:
            observed.extend(result["items"])
            cursor = result["next_after"]
            if cursor is None:
                break
            result = compare(self.cfg, base, target, limit=1, after=cursor)
            self.assertEqual(result["counts"], expected)
        by_path = {row["relative_path"]: row["change"] for row in observed}
        self.assertEqual(len(observed), len(by_path))
        self.assertEqual(by_path["new.txt"], "added")
        self.assertEqual(by_path["administration/registro.txt"], "missing")
        self.assertEqual(by_path["engineering/project-a/notes.md"], "metadata_changed")
        self.assertFalse(result["deletion_authorized"])
        self.assertFalse(result["rename_inference"])
        self.assertEqual(expected["added"], 1)
        self.assertEqual(expected["missing"], 1)

    def test_identical_metadata_is_not_content_equality(self) -> None:
        base = scan(self.cfg)["scan_id"]
        path = self.root / "engineering/project-a/report.txt"
        info = path.stat()
        path.write_bytes(b"x" * info.st_size)
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        target = scan(self.cfg)["scan_id"]
        result = compare(self.cfg, base, target)
        self.assertEqual(result["comparison_kind"], "observed_metadata_only")
        self.assertNotIn(
            "engineering/project-a/report.txt",
            {row["relative_path"] for row in result["items"]},
        )

    def test_partial_never_infers_missing(self) -> None:
        self.path.write_text(CONFIG + '\n[[exclude]]\nkind="subtree"\npattern="engineering"\n')
        cfg = load_config(self.path)
        first = scan(cfg)["scan_id"]
        second = scan(cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "comparison_requires_complete_scans"):
            compare(cfg, first, second)

    def test_history_excludes_active_and_other_scope(self) -> None:
        first = scan(self.cfg)["scan_id"]
        active = start_job(self.cfg)["scan_id"]
        self.assertEqual([x["scan_id"] for x in history(self.cfg)["scans"]], [first])
        with self.assertRaises(AuditError):
            compare(self.cfg, first, active)
        self.path.write_text(CONFIG.replace("max_entries = 100000", "max_entries = 999"))
        cfg = load_config(self.path)
        self.assertEqual(history(cfg)["scans"], [])
        other = scan(cfg)["scan_id"]
        with self.assertRaises(AuditError):
            compare(cfg, first, other)

    def test_invalid_page_and_same_scan(self) -> None:
        first = scan(self.cfg)["scan_id"]
        second = scan(self.cfg)["scan_id"]
        for options in ({"limit": 0}, {"root_index": 1}, {"after": "\x00"}):
            with self.assertRaises(AuditError):
                compare(self.cfg, first, second, **options)
        with self.assertRaises(AuditError):
            compare(self.cfg, first, first)

    def test_materialized_pages_match_dynamic_and_reverse_is_distinct(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "new.txt").write_text("fictional")
        (self.root / "administration/registro.txt").unlink()
        target = scan(self.cfg)["scan_id"]
        dynamic = compare(self.cfg, base, target)
        self.assertFalse(dynamic["delta_materialized"])
        with self.assertRaisesRegex(AuditError, "explicit_delta_confirmation"):
            materialize(self.cfg, base, target)
        saved = materialize(self.cfg, base, target, confirmed=True)
        self.assertTrue(saved["delta_materialized"])
        self.assertEqual(saved["counts"], dynamic["counts"])
        self.assertEqual(saved["items"], dynamic["items"])
        self.assertEqual(materialize(self.cfg, base, target, confirmed=True), saved)
        result = compare(self.cfg, base, target, limit=1)
        rows = list(result["items"])
        while result["next_after"] is not None:
            result = compare(self.cfg, base, target, limit=1, after=result["next_after"])
            rows.extend(result["items"])
        self.assertEqual(rows, dynamic["items"])
        self.assertFalse(compare(self.cfg, target, base)["delta_materialized"])
        self.assertFalse(saved["deletion_authorized"])

    def test_delta_limits_rollback_and_partial_reject(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "new.txt").write_text("fictional")
        target = scan(self.cfg)["scan_id"]
        for limit in ("MAX_DELTAS", "MAX_DELTA_ITEMS", "MAX_DELTA_PATH_BYTES"):
            with patch("docrefactor.reconcile." + limit, 0):
                with self.assertRaisesRegex(AuditError, "delta_cache_limit"):
                    materialize(self.cfg, base, target, confirmed=True)
            self.assertFalse(compare(self.cfg, base, target)["delta_materialized"])
        self.path.write_text(CONFIG + '\n[[exclude]]\nkind="subtree"\npattern="engineering"\n')
        cfg = load_config(self.path)
        first = scan(cfg)["scan_id"]
        second = scan(cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "comparison_requires_complete_scans"):
            materialize(cfg, first, second, confirmed=True)
        with self.assertRaises(AuditError):
            materialize(cfg, base, target, confirmed=True)

    def test_delta_upgrade_and_insert_failure_atomicity(self) -> None:
        base = scan(self.cfg)["scan_id"]
        (self.root / "new.txt").write_text("fictional")
        target = scan(self.cfg)["scan_id"]
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            db.execute("DROP TABLE plan_revisions")
            db.execute("DROP TABLE taxonomy_revisions")
            db.execute("DROP TABLE extraction_batch_items")
            db.execute("DROP TABLE extraction_batches")
            db.execute("DROP TABLE scan_events")
            db.execute("DROP TABLE inventory_delta_items")
            db.execute("DROP TABLE inventory_deltas")
            db.execute("PRAGMA user_version=9")
        saved = materialize(load_config(self.path), base, target, confirmed=True)
        self.assertTrue(saved["delta_materialized"])
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            db.execute("CREATE TRIGGER reject_delta BEFORE INSERT ON inventory_delta_items "
                       "BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            materialize(self.cfg, target, base, confirmed=True)
        self.assertFalse(compare(self.cfg, target, base)["delta_materialized"])

    def test_replaced_root_cannot_be_compared_or_materialized(self) -> None:
        base = scan(self.cfg)["scan_id"]
        self.root.rename(self.workspace / "old-copy")
        self.root.mkdir()
        (self.root / "replacement.txt").write_text("fictional")
        target = scan(self.cfg)["scan_id"]
        for operation in (compare, lambda cfg, a, b: materialize(cfg, a, b, confirmed=True)):
            with self.assertRaisesRegex(AuditError, "comparison_root_identity_changed"):
                operation(self.cfg, base, target)

    def test_unknown_legacy_identity_blocks_cached_and_dynamic_comparison(self) -> None:
        base = scan(self.cfg)["scan_id"]
        target = scan(self.cfg)["scan_id"]
        self.assertEqual(materialize(self.cfg, base, target, confirmed=True)["root_identity_evidence"],
                         "matching_recorded_device_inode")
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db, db:
            db.execute("UPDATE scan_roots SET inode='0' WHERE scan_id=?", (base,))
        with self.assertRaisesRegex(AuditError, "comparison_root_identity_unknown"):
            compare(self.cfg, base, target)
        with self.assertRaisesRegex(AuditError, "comparison_root_identity_unknown"):
            materialize(self.cfg, base, target, confirmed=True)

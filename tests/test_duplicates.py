"""Exact equality is sibling-scoped, bounded and never authorizes removal."""

from __future__ import annotations

import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.duplicates import cross_fingerprint, duplicates, fingerprint, verified_path
from docrefactor.inventory import scan


class DuplicateTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.config = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.config)
        self.root = self.workspace / "copy"
        self.folder = self.root / "engineering/project-a"

    def test_siblings_only(self) -> None:
        inventory = scan(self.cfg)
        self.assertEqual(inventory["status"], "completed", inventory)
        result = duplicates(self.cfg, confirm_read=True)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(result["groups"]), 1)
        group = result["groups"][0]
        self.assertEqual(
            {item["path"] for item in group["items"]},
            {"engineering/project-a/report.txt", "engineering/project-a/report-copy.txt"},
        )
        self.assertFalse(group["eligible_for_removal"])

    def _archival_inputs(self):
        from docrefactor.query import page

        scan_id = scan(self.cfg)["scan_id"]
        ids = {x["relative_path"]: x["item_id"] for x in page(self.cfg, 0, term="report")["items"]}
        keep = ids["engineering/project-a/report.txt"]
        retire = ids["engineering/project-a/report-copy.txt"]
        return {"expected_scope": self.cfg.scope_digest, "scan_id": scan_id,
                "duplicate_keep_item_id": keep, "manual_moves": [retire + "=empty/report-copy.txt"]}, ids

    def test_duplicate_archival_exact_confirmation_and_historical_reopen(self) -> None:
        from docrefactor import plans

        inputs, _ = self._archival_inputs()
        with patch("docrefactor.duplicates.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "explicit_duplicate_retirement_read_required"):
                plans.preview(self.cfg, [], **inputs)
            reader.assert_not_called()
        proposal = plans.preview(self.cfg, [], **inputs, confirm_duplicate_read=True)
        binding = proposal["duplicate_retirement"]
        self.assertEqual(binding["keep_path"], "engineering/project-a/report.txt")
        self.assertEqual(binding["comparison_bytes"], 2 * (self.folder / "report.txt").stat().st_size)
        self.assertFalse(binding["live_equality_verified"])
        self.assertFalse(binding["archive_authorized"])
        self.assertFalse(proposal["execution_authorized"])
        with self.assertRaisesRegex(AuditError, "explicit_duplicate_retirement_read_required"):
            plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **inputs)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True,
                           **inputs, confirm_duplicate_read=True)
        with patch("docrefactor.duplicates.verified_open") as reader:
            self.assertEqual(plans.current(self.cfg)["revision"], saved)
            plans.tree(self.cfg, saved["revision_digest"])
            reader.assert_not_called()
        self.assertTrue((self.folder / "report-copy.txt").exists())
        self.assertFalse((self.root / "empty/report-copy.txt").exists())
        scan(self.cfg)
        self.assertEqual(plans.current(self.cfg)["status"], "stale")

    def test_duplicate_archival_impact_does_not_redirect_equal_files(self) -> None:
        from docrefactor import plans
        from docrefactor.evidence import record
        from docrefactor.query import page

        (self.folder / "archive-links.md").write_text(
            "[Retained](report.txt)\n[Archive](report-copy.txt)\n", encoding="utf-8")
        inputs, ids = self._archival_inputs()
        note = next(row["item_id"] for row in page(self.cfg, 0, term="archive-links.md")["items"]
                    if row["relative_path"].endswith("/archive-links.md"))
        record(self.cfg, note, confirmed=True)
        proposal = plans.preview(self.cfg, [], **inputs, confirm_duplicate_read=True)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True,
                           **inputs, confirm_duplicate_read=True)
        with patch("docrefactor.duplicates.verified_open") as reader:
            report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
            reader.assert_not_called()
        impact = report["retirement_impact"]
        self.assertEqual(impact["keep_item_id"], inputs["duplicate_keep_item_id"])
        self.assertEqual(impact["kind"], "duplicate")
        self.assertEqual(impact["status"], "partial")
        self.assertEqual(impact["counts"], {
            "incoming_from_retained": 0, "incoming_from_selected": 0,
            "incoming_from_other": 1, "incoming_from_unmoved_changed": 1,
            "outgoing_to_retained": 0, "outgoing_to_retained_changed": 0,
        })
        operation = report["operations"][0]
        self.assertEqual(operation["item_id"], ids["engineering/project-a/report-copy.txt"])
        self.assertEqual(operation["dependency_impact"]["archival_edges"], impact["counts"])
        self.assertIn("historical_reference_relation_changed", operation["blockers"])
        for flag in ("reference_redirect_authorized", "dependency_absence_proven",
                     "archive_authorized"):
            self.assertFalse(impact[flag])
        self.assertFalse(report["source_content_read"])
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["actionable_count"], 0)
        with patch("docrefactor.plans.MAX_DEPENDENCY_EDGES", 0):
            limited = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertEqual(limited["retirement_impact"]["status"], "incomplete")
        self.assertNotIn("counts", limited["retirement_impact"])
        self.assertEqual(limited["retirement_impact"]["observed_candidates"], 0)
        self.assertTrue((self.folder / "report-copy.txt").exists())
        self.assertFalse((self.root / "empty/report-copy.txt").exists())

    def test_duplicate_archival_refuses_non_sibling_keep_and_limits(self) -> None:
        from docrefactor import plans

        inputs, ids = self._archival_inputs()
        keep = inputs["duplicate_keep_item_id"]
        for move in (keep + "=empty/report.txt",
                     ids["engineering/project-b/report.txt"] + "=empty/report.txt",
                     ids["engineering/project-a/report-copy.txt"] + "=engineering/project-a/other.txt"):
            with self.subTest(move=move), patch("docrefactor.duplicates.verified_open") as reader:
                with self.assertRaisesRegex(AuditError, "invalid_duplicate_retirement_selection"):
                    plans.preview(self.cfg, [], **{**inputs, "manual_moves": [move]},
                                  confirm_duplicate_read=True)
                reader.assert_not_called()
        with patch("docrefactor.duplicate_retirement.MAX_READ_BYTES", 1), \
                patch("docrefactor.duplicates.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "duplicate_retirement_read_limit"):
                plans.preview(self.cfg, [], **inputs, confirm_duplicate_read=True)
            reader.assert_not_called()

    def test_duplicate_archival_save_rechecks_bytes(self) -> None:
        from docrefactor import plans

        inputs, _ = self._archival_inputs()
        proposal = plans.preview(self.cfg, [], **inputs, confirm_duplicate_read=True)
        path = self.folder / "report-copy.txt"
        info = path.stat()
        path.write_bytes(b"x" * info.st_size)
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        with self.assertRaisesRegex(AuditError, "duplicate_retirement_content_differs|file_revision_changed"):
            plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True,
                       **inputs, confirm_duplicate_read=True)
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")

    def test_hash_collision_does_not_claim_equality(self) -> None:
        path = self.folder / "report-copy.txt"
        path.write_bytes(b"x" * (self.folder / "report.txt").stat().st_size)
        scan(self.cfg)
        with patch("docrefactor.duplicates.digest", return_value="collision"):
            result = duplicates(self.cfg, confirm_read=True)
        self.assertEqual(result["groups"], [])

    def test_requires_explicit_read(self) -> None:
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "explicit_content_read_required"):
            duplicates(self.cfg)

    def test_changed_revision_blocks_equality(self) -> None:
        scan(self.cfg)
        path = self.folder / "report-copy.txt"
        path.write_bytes(b"changed")
        result = duplicates(self.cfg, confirm_read=True)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["issues"]["file_revision_changed"], 1)

    def test_read_budget_is_fail_closed(self) -> None:
        scan(self.cfg)
        result = duplicates(self.cfg, confirm_read=True, max_read_bytes=1)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["issues"]["read_budget_exhausted"], 1)
        self.assertLessEqual(result["reserved_read_bytes"], 1)

    def test_scope_and_hardlinks(self) -> None:
        try:
            os.link(self.folder / "report.txt", self.folder / "alias.txt")
        except OSError:
            self.skipTest("hardlinks unavailable")
        scan(self.cfg)
        result = duplicates(self.cfg, confirm_read=True)
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["issues"]["hardlink_not_evaluated"], 2)

    def test_excluded_files_not_opened(self) -> None:
        self.config.write_text(CONFIG + """
[[exclude]]
kind = "exact"
pattern = "engineering/project-a/report-copy.txt"
""")
        cfg = load_config(self.config)
        scan(cfg)
        with patch("docrefactor.duplicates.verified_open") as open_file:
            result = duplicates(cfg, confirm_read=True)
        open_file.assert_not_called()
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["status"], "partial")

    def test_windows_path_handle_timestamp_semantics(self) -> None:
        fields = dict(st_dev=1, st_ino=2, st_size=3, st_mtime_ns=4,
                      st_mode=0o100644, st_nlink=1, st_birthtime_ns=5)
        path = SimpleNamespace(**fields, st_ctime_ns=5)
        handle = SimpleNamespace(**fields, st_ctime_ns=6)
        with patch("docrefactor.duplicates.WINDOWS", True):
            self.assertEqual(cross_fingerprint(path), cross_fingerprint(handle))
            self.assertNotEqual(fingerprint(path), fingerprint(handle))
            # Same-API change timestamps and cross-API identity/revision
            # mismatches must not be hidden.
            for field in ("st_dev", "st_ino", "st_size", "st_mtime_ns",
                          "st_mode", "st_nlink", "st_birthtime_ns"):
                changed = SimpleNamespace(**vars(handle))
                setattr(changed, field, getattr(changed, field) + 1)
                self.assertNotEqual(cross_fingerprint(path), cross_fingerprint(changed))
            del handle.st_birthtime_ns
            self.assertNotEqual(cross_fingerprint(path), cross_fingerprint(handle))
        with patch("docrefactor.duplicates.WINDOWS", False):
            self.assertNotEqual(cross_fingerprint(path), cross_fingerprint(handle))

    def test_foreign_device_file_is_partial_and_never_opened(self) -> None:
        target = self.folder / "report-copy.txt"
        original_lstat = Path.lstat
        actual = target.lstat()
        fields = {name: getattr(actual, name) for name in dir(actual)
                  if name.startswith("st_")}
        fields["st_dev"] = self.root.stat().st_dev + 1
        foreign = SimpleNamespace(**fields)

        def observed(path: Path, *args: object, **kwargs: object) -> os.stat_result:
            if path == target:
                return foreign
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", autospec=True, side_effect=observed):
            inventory = scan(self.cfg)
            self.assertEqual(inventory["status"], "partial", inventory)
            self.assertEqual(inventory["issues"]["mount_boundary"], 1)
            with patch("docrefactor.duplicates.os.open", wraps=os.open) as open_file:
                result = duplicates(self.cfg, confirm_read=True)
            self.assertNotIn(target, [call.args[0] for call in open_file.call_args_list])
            self.assertEqual(result["groups"], [])
            self.assertEqual(result["issues"]["mount_boundary"], 1)
            self.assertEqual(result["status"], "partial")
        self.assertEqual(target.lstat().st_dev, actual.st_dev)

    def test_verified_path_refuses_observed_foreign_ancestor(self) -> None:
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute("CREATE TABLE entries (scan_id, source_id, relative_path, kind, device, inode)")
        original_lstat = Path.lstat
        for relative in (".", "engineering", "engineering/project-a"):
            info = (self.root / relative).lstat()
            device = info.st_dev + (1 if relative == "engineering/project-a" else 0)
            db.execute("INSERT INTO entries VALUES (?,?,?,?,?,?)",
                       ("scan", "source", relative, "directory", str(device), str(info.st_ino)))
        actual = self.folder.lstat()
        fields = {name: getattr(actual, name) for name in dir(actual)
                  if name.startswith("st_")}
        fields["st_dev"] = actual.st_dev + 1
        foreign = SimpleNamespace(**fields)

        def observed(path: Path, *args: object, **kwargs: object) -> os.stat_result:
            if path == self.folder:
                return foreign
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", autospec=True, side_effect=observed):
            with self.assertRaisesRegex(AuditError, "mount_boundary"):
                verified_path(db, "scan", self.root, "source",
                              "engineering/project-a/report.txt")

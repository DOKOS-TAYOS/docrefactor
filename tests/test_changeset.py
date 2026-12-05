"""Targeted changes never promote an incomplete observation."""

from __future__ import annotations

import hashlib
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.changeset import inspect_changes
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import report, scan


class ChangeSetTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def test_selected_added_missing_changed_and_unvisited(self) -> None:
        base = scan(self.cfg)["scan_id"]
        changed = "engineering/project-a/notes.md"
        missing = "administration/registro.txt"
        (self.root / changed).write_bytes(b"synthetic new length")
        (self.root / missing).unlink()
        (self.root / "new.txt").write_bytes(b"fictional")
        (self.root / "unlisted.txt").write_bytes(b"not selected")
        state = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(state.read_bytes()).hexdigest()
        with patch("docrefactor.changeset.os.scandir", side_effect=AssertionError("unexpected enumeration")):
            result = inspect_changes(self.cfg, base, [changed, missing, "new.txt",
                                     "engineering/project-a/report.txt", "absent.txt"], confirmed=True)
        observed = {item["relative_path"]: item["observation"] for item in result["items"]}
        self.assertEqual(observed, {changed: "metadata_changed", missing: "observed_path_missing",
                                   "new.txt": "unlisted_path_present",
                                   "engineering/project-a/report.txt": "metadata_matches",
                                   "absent.txt": "unlisted_path_absent"})
        self.assertFalse(result["unlisted_paths_verified"])
        self.assertFalse(result["inventory_published"])
        self.assertTrue(result["full_scan_required_for_complete_inventory"])
        self.assertEqual(result["status"], "partial")
        self.assertEqual(report(self.cfg)["scan_id"], base)
        self.assertEqual(hashlib.sha256(state.read_bytes()).hexdigest(), before)

    def test_invalid_confirmation_and_paths_before_access(self) -> None:
        base = scan(self.cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "explicit_change_inspection_required"):
            inspect_changes(self.cfg, base, ["new.txt"])
        for paths in (["../outside"], ["/root"], ["a//b"], ["a:b"], ["a\\b"],
                      ["."], ["new.txt", "new.txt"], ["a"] * 129):
            with self.assertRaises(AuditError):
                inspect_changes(self.cfg, base, paths, confirmed=True)

    def test_read_denial_precedes_path_observation(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n')
        cfg = load_config(self.path)
        base = scan(cfg)["scan_id"]
        with patch("docrefactor.changeset.verified_path", side_effect=AssertionError("restricted access")):
            result = inspect_changes(cfg, base, ["engineering/project-a/notes.md"], confirmed=True)
        self.assertEqual(result["items"][0]["reason"], "restricted")

    def test_new_parent_and_replaced_parent_are_unknown(self) -> None:
        base = scan(self.cfg)["scan_id"]
        new = self.root / "new-folder"
        new.mkdir()
        (new / "item.txt").write_bytes(b"fictional")
        parent = self.root / "engineering/project-a"
        parent.rename(self.root / "old-parent")
        parent.mkdir()
        (parent / "notes.md").write_bytes(b"fictional replacement")
        result = inspect_changes(self.cfg, base, ["new-folder/item.txt", "engineering/project-a/notes.md"],
                                 confirmed=True)
        self.assertEqual(result["counts"], {"unknown": 2})

    def test_root_replacement_and_stale_baseline_rejected(self) -> None:
        base = scan(self.cfg)["scan_id"]
        newer = scan(self.cfg)["scan_id"]
        with self.assertRaisesRegex(AuditError, "stale_change_baseline"):
            inspect_changes(self.cfg, base, ["new.txt"], confirmed=True)
        self.root.rename(self.workspace / "old-copy")
        self.root.mkdir()
        with self.assertRaisesRegex(AuditError, "change_root_identity_changed"):
            inspect_changes(self.cfg, newer, ["new.txt"], confirmed=True)

    def test_matching_metadata_is_not_content_equality(self) -> None:
        base = scan(self.cfg)["scan_id"]
        relative = "engineering/project-a/report.txt"
        path = self.root / relative
        info = path.stat()
        path.write_bytes(b"x" * info.st_size)
        os.utime(path, ns=(info.st_atime_ns, info.st_mtime_ns))
        result = inspect_changes(self.cfg, base, [relative], confirmed=True)
        self.assertEqual(result["items"][0]["observation"], "metadata_matches")
        self.assertFalse(result["content_equality_verified"])

"""Exact equality is sibling-scoped, bounded and never authorizes removal."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.duplicates import duplicates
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

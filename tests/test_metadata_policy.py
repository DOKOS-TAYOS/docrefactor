"""File-size restrictions use observed evidence, not inferred permissions."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import ask
from docrefactor.changeset import inspect_changes
from docrefactor.core import AuditError, Restriction, load_config, parse_restrictions
from docrefactor.demo import CONFIG, initialize
from docrefactor.diagnostics import issues
from docrefactor.duplicates import duplicates
from docrefactor.extraction import extract
from docrefactor.inventory import report, scan
from docrefactor.permissions import permissions
from docrefactor.policy import approve, preview
from docrefactor.query import page


class MetadataPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.root = self.workspace / "copy"
        (self.root / "folder").mkdir()
        for name, value in (("small.txt", b"a"), ("large.txt", b"01234"),
                            ("copy.txt", b"01234"), ("empty.txt", b"")):
            (self.root / "folder" / name).write_bytes(value)

    def test_thresholds_and_unknown(self) -> None:
        for pattern, expected in (("size>=5", [False, False, True]),
                                  ("size<=1", [True, True, False])):
            rule = Restriction("metadata", pattern)
            self.assertEqual([rule.matches("x", directory=False, size=size)
                              for size in (0, 1, 5)], expected)
            self.assertFalse(rule.matches("folder", directory=True))
            for invalid in (None, -1, True, 2**63):
                self.assertTrue(rule.matches("x", directory=False, size=invalid))

    def test_invalid_syntax_rejected(self) -> None:
        for pattern in ("size>0", "size>=-1", "size>=01", "size>=1.5", "size>=１",
                        "size>=9223372036854775808", "mtime>=0", "size>= 2"):
            with self.subTest(pattern=pattern), self.assertRaises(AuditError):
                parse_restrictions([{"kind": "metadata", "pattern": pattern}])

    def test_scan_restriction_and_redacted_diagnostics(self) -> None:
        self.path.write_text(CONFIG + '\n[[exclude]]\nkind="metadata"\npattern="size>=5"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        result = scan(cfg)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["issues"], {"restricted": 2})
        self.assertEqual(result["counts"], {"directory": 2, "file": 2})
        self.assertEqual(result["logical_file_bytes"], 1)
        self.assertEqual({x["relative_path"] for x in page(cfg, 0, parent="folder")["items"]},
                         {"folder/small.txt", "folder/empty.txt"})
        detail = issues(cfg, parent="folder")
        self.assertEqual(len(detail["items"]), 2)
        self.assertTrue(all(x["path_redacted"] for x in detail["items"]))
        self.assertEqual((self.root / "folder/large.txt").read_bytes(), b"01234")

    def test_approval_scope_read_paths_and_missing_evidence(self) -> None:
        cfg = load_config(self.path)
        old = scan(cfg)["scan_id"]
        raw = {"operation": "read", "kind": "metadata", "pattern": "size>=5", "root_index": 0}
        proposal = preview(cfg, raw)
        self.assertEqual(proposal["counts"], {"files": 2, "directories": 0, "other": 0})
        self.assertEqual(proposal["unknown_size_denied"], 0)
        approve(cfg, raw, proposal["approval_digest"], confirmed=True)
        cfg = load_config(self.path)
        with self.assertRaises(AuditError):
            report(cfg, old)
        current = scan(cfg)["scan_id"]
        self.assertTrue(cfg.allows("read", 0, "folder/small.txt", directory=False, size=1))
        self.assertFalse(cfg.allows("read", 0, "folder/small.txt", directory=False))
        with patch("docrefactor.duplicates.verified_open") as open_file:
            result = duplicates(cfg, confirm_read=True)
        open_file.assert_not_called()
        self.assertEqual(result["issues"]["read_restricted"], 2)
        items = page(cfg, 0, parent="folder")["items"]
        large = next(x for x in items if x["relative_path"] == "folder/large.txt")
        small = next(x for x in items if x["relative_path"] == "folder/small.txt")
        with patch("docrefactor.extraction.verified_open") as open_file:
            with self.assertRaisesRegex(AuditError, "read_restricted"):
                extract(cfg, large["item_id"], confirm_read=True)
        open_file.assert_not_called()
        # A previously allowed size must not permit reading a changed file.
        (self.root / "folder/small.txt").write_bytes(b"012345")
        with self.assertRaisesRegex(AuditError, "file_revision_changed"):
            extract(cfg, small["item_id"], confirm_read=True)
        with patch("docrefactor.permissions.inspect_entry", return_value={"status": "observed"}) as native:
            observations = permissions(cfg, confirm_inspect=True, limit=50)
        denied = [x for x in observations["items"] if x["path"] in ("folder/large.txt", "folder/copy.txt")]
        self.assertEqual(len(denied), 2)
        self.assertTrue(all(x["observation"]["reason"] == "read_restricted" for x in denied))
        self.assertEqual(native.call_count, 4)
        self.assertEqual(ask(cfg, "search: large")["items"], [])
        with patch("docrefactor.changeset.verified_path") as verified:
            hints = inspect_changes(cfg, current, ["folder/small.txt"], confirmed=True)
        verified.assert_not_called()
        self.assertEqual(hints["items"][0]["reason"], "restricted")

    def test_ai_size_denial_does_not_enable_ai(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="ai"\nkind="metadata"\npattern="size>=5"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        scan(cfg)
        self.assertTrue(cfg.allows("read", 0, "folder/large.txt", directory=False, size=5))
        self.assertFalse(cfg.allows("ai", 0, "folder/large.txt", directory=False, size=5))
        self.assertEqual(ask(cfg, "search: large")["items"], [])

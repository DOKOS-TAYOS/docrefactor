"""Synthetic-only tests for baseline safety and inventory behavior."""

from __future__ import annotations

import io
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path

from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import report, scan


class AuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.workspace = Path(self.temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.config = self.workspace / "docrefactor.toml"
        self.root = self.workspace / "copy"

    def snapshot(self) -> dict[str, bytes]:
        return {
            p.relative_to(self.root).as_posix(): p.read_bytes()
            for p in self.root.rglob("*") if p.is_file()
        }

    def test_manifest_and_no_source_changes(self) -> None:
        before = self.snapshot()
        manifest = json.loads((self.workspace / "manifest.json").read_text())
        result = scan(load_config(self.config))
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["counts"], {
            "file": len(manifest["files"]),
            "directory": len(manifest["directories"]),
        })
        self.assertEqual(result["logical_file_bytes"], manifest["expected_file_bytes"])
        self.assertEqual(before, self.snapshot())
        self.assertEqual(result["acl_coverage"], "not_scanned")

    def test_scan_history_and_stable_path_identity(self) -> None:
        cfg = load_config(self.config)
        first = scan(cfg)
        target = self.root / "engineering/project-a/report.txt"
        target.write_bytes(b"synthetic revision")
        second = scan(cfg)
        self.assertNotEqual(first["scan_id"], second["scan_id"])
        self.assertEqual(report(cfg)["scan_id"], second["scan_id"])
        with closing(sqlite3.connect(cfg.state / "inventory.sqlite3")) as db:
            rows = db.execute(
                "SELECT DISTINCT item_id FROM entries WHERE relative_path=?",
                ("engineering/project-a/report.txt",),
            ).fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM scans").fetchone()[0], 2)

    def test_cloud_and_writes_cannot_be_enabled(self) -> None:
        for flag in ("cloud_enabled", "source_writes_enabled"):
            with self.subTest(flag=flag):
                self.config.write_text(CONFIG.replace(flag + " = false", flag + " = true"))
                with self.assertRaises(AuditError):
                    load_config(self.config)

    def test_overlap_rejected(self) -> None:
        self.config.write_text(CONFIG.replace(
            'roots = ["./copy"]', 'roots = ["./copy", "./copy/engineering"]',
        ))
        with self.assertRaisesRegex(AuditError, "overlapping_roots"):
            load_config(self.config)

    def test_state_inside_source_rejected(self) -> None:
        self.config.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["."]'))
        with self.assertRaisesRegex(AuditError, "state_or_config_inside_source"):
            load_config(self.config)

    def test_config_parent_traversal_cannot_hide_state_overlap(self) -> None:
        other = self.workspace / "other"
        other.mkdir()
        alias = other / ".." / self.config.name
        canonical = load_config(self.config)
        self.assertEqual(load_config(alias), canonical)
        state = self.workspace / ".docrefactor"
        state.mkdir()
        self.config.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["./.docrefactor"]'))
        with self.assertRaisesRegex(AuditError, "state_or_config_inside_source"):
            load_config(alias)
        self.assertEqual(list(state.iterdir()), [])

    def test_config_parent_traversal_does_not_hide_link(self) -> None:
        other = self.workspace / "other"
        other.mkdir()
        link = self.workspace / "alias"
        try:
            link.symlink_to(other, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlink unavailable")
        with self.assertRaisesRegex(AuditError, "unsafe_directory"):
            load_config(link / ".." / self.config.name)

    @unittest.skipUnless(os.name == "posix", "native byte filenames")
    def test_unsupported_filename_encoding_consumes_entry_budget(self) -> None:
        from docrefactor.jobs import job_status

        root = self.workspace / "invalid-names"
        root.mkdir()
        for index in range(5):
            name = os.fsencode(root) + b"/fictional-" + str(index).encode() + b"\xff"
            with open(name, "xb") as stream:
                stream.write(b"synthetic")
        self.config.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["./invalid-names"]')
                               .replace("max_entries = 100000", "max_entries = 2"))
        cfg = load_config(self.config)
        result = scan(cfg)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["counts"], {"directory": 1})
        self.assertEqual(result["issues"]["unsupported_filename_encoding"], 1)
        self.assertEqual(result["issues"]["entry_limit"], 1)
        self.assertEqual(job_status(cfg, result["scan_id"])["attempted"], 2)

    def test_entry_limit_is_partial(self) -> None:
        self.config.write_text(CONFIG.replace("max_entries = 100000", "max_entries = 2"))
        result = scan(load_config(self.config))
        self.assertEqual(result["status"], "partial")
        self.assertEqual(sum(result["counts"].values()), 2)
        self.assertEqual(result["issues"]["entry_limit"], 1)

    def test_symlink_not_followed(self) -> None:
        outside = self.workspace / "outside"
        outside.mkdir()
        (outside / "not_in_scope.txt").write_text("fictional")
        try:
            (self.root / "escape").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlink creation unavailable")
        cfg = load_config(self.config)
        result = scan(cfg)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["issues"]["not_followed_link"], 1)
        with closing(sqlite3.connect(cfg.state / "inventory.sqlite3")) as db:
            self.assertEqual(db.execute(
                "SELECT COUNT(*) FROM entries WHERE relative_path LIKE 'escape/%'"
            ).fetchone()[0], 0)

    def test_hardlinks_remain_distinct(self) -> None:
        try:
            os.link(self.root / "administration/registro.txt", self.root / "alias.txt")
        except OSError:
            self.skipTest("hardlinks unavailable")
        cfg = load_config(self.config)
        scan(cfg)
        with closing(sqlite3.connect(cfg.state / "inventory.sqlite3")) as db:
            rows = db.execute(
                "SELECT item_id, inode, nlink FROM entries "
                "WHERE relative_path IN ('alias.txt','administration/registro.txt')"
            ).fetchall()
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0][0], rows[1][0])
        self.assertEqual(rows[0][1], rows[1][1])
        self.assertGreaterEqual(rows[0][2], 2)

    def test_demo_cannot_overwrite(self) -> None:
        with self.assertRaises(FileExistsError):
            initialize(self.workspace, synthetic=True)

    def test_cli_smoke_and_safe_failure(self) -> None:
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["check", str(self.config)]), 0)
        self.assertFalse(json.loads(output.getvalue())["capabilities"]["cloud_egress"])
        with redirect_stderr(io.StringIO()) as error:
            self.assertEqual(main(["report", str(self.config)]), 1)
        self.assertNotIn(str(self.workspace), error.getvalue())

    def test_unknown_config_key_is_rejected(self) -> None:
        self.config.write_text(CONFIG + "\nunknown = true\n")
        with self.assertRaises(AuditError):
            load_config(self.config)

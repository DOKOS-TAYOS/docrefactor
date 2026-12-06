"""Native path ground truth on temporary synthetic trees; no privileged mounts."""

from __future__ import annotations

import errno
import os
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from docrefactor.changeset import inspect_changes
from docrefactor.core import load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.query import page


class NativePathTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.root = self.workspace / "copy"
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)

    def entries(self, scan_id: str) -> list[dict[str, object]]:
        with closing(sqlite3.connect(self.cfg.state / "inventory.sqlite3")) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                "SELECT * FROM entries WHERE scan_id=? ORDER BY relative_path",
                (scan_id,),
            )]

    def assert_distinct_names(self, first: str, second: str) -> None:
        (self.root / first).write_bytes(b"first")
        try:
            with (self.root / second).open("xb") as stream:
                stream.write(b"second")
        except FileExistsError:
            self.skipTest("native filesystem does not distinguish these spellings")
        # Ground truth comes from the actual directory, not the requested spelling.
        names = {path.name for path in self.root.iterdir()}
        self.assertEqual(names, {first, second})
        result = scan(self.cfg)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["counts"], {"directory": 1, "file": 2})
        self.assertEqual(result["logical_file_bytes"], 11)
        rows = page(self.cfg, 0, limit=1)
        self.assertIsNotNone(rows["next_after"])
        next_page = page(self.cfg, 0, limit=1, after=rows["next_after"],
                         scan_id=result["scan_id"])
        items = rows["items"] + next_page["items"]
        self.assertEqual({row["relative_path"] for row in items}, names)
        self.assertEqual(len({row["item_id"] for row in items}), 2)
        second_scan = scan(self.cfg)
        self.assertEqual(
            {row["relative_path"]: row["item_id"] for row in self.entries(result["scan_id"])},
            {row["relative_path"]: row["item_id"] for row in self.entries(second_scan["scan_id"])},
        )
        self.assertEqual((self.root / first).read_bytes(), b"first")
        self.assertEqual((self.root / second).read_bytes(), b"second")

    def test_unicode_composition_preserves_distinct_observed_paths(self) -> None:
        self.assert_distinct_names("caf\u00e9.txt", "cafe\u0301.txt")

    def test_case_distinct_native_names(self) -> None:
        self.assert_distinct_names("Report.txt", "report.txt")

    @unittest.skipUnless(os.name == "nt", "Windows native spelling")
    def test_windows_alternate_case_hint_abstains(self) -> None:
        (self.root / "Report.txt").write_bytes(b"synthetic")
        if not (self.root / "report.txt").exists():
            self.skipTest("case-sensitive Windows directory")
        result = scan(self.cfg)
        observed = inspect_changes(self.cfg, result["scan_id"], ["report.txt"], confirmed=True)
        self.assertEqual(observed["items"][0]["observation"], "unknown", observed)
        self.assertEqual(observed["items"][0]["reason"], "ambiguous_windows_change_path")
        self.assertFalse(observed["inventory_published"])

    def test_long_path_inventory_and_targeted_metadata(self) -> None:
        parent = self.root
        for index in range(6):
            parent = parent / (str(index) + "x" * 49)
        target = parent / "synthetic.txt"
        try:
            parent.mkdir(parents=True)
            target.write_bytes(b"long path")
        except OSError as exc:
            self.skipTest("native long path fixture unavailable: " + str(exc.errno))
        relative = target.relative_to(self.root).as_posix()
        self.assertGreater(len(relative), 260)
        result = scan(self.cfg)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["counts"], {"directory": 7, "file": 1})
        rows = page(self.cfg, 0, parent=parent.relative_to(self.root).as_posix())
        self.assertEqual([row["relative_path"] for row in rows["items"]], [relative])
        observed = inspect_changes(self.cfg, result["scan_id"], [relative], confirmed=True)
        self.assertEqual(observed["items"][0]["observation"], "metadata_matches", observed)
        self.assertEqual(target.read_bytes(), b"long path")

    @unittest.skipUnless(os.name == "nt", "Windows junction fixture")
    def test_native_junction_is_not_traversed(self) -> None:
        outside = self.workspace / "outside"
        outside.mkdir()
        (outside / "sentinel.txt").write_bytes(b"outside source")
        junction = self.root / "junction"
        result = subprocess.run(
            ["cmd.exe", "/d", "/c", "mklink", "/J", str(junction), str(outside)],
            capture_output=True, timeout=15, check=False,
        )
        if result.returncode:
            self.skipTest("native junction creation unavailable")
        self.addCleanup(junction.rmdir)
        inventory = scan(self.cfg)
        self.assertEqual(inventory["status"], "partial", inventory)
        self.assertEqual(inventory["issues"], {"not_followed_link": 1})
        self.assertEqual(
            [(row["relative_path"], row["kind"]) for row in self.entries(inventory["scan_id"])],
            [(".", "directory"), ("junction", "link")],
        )
        self.assertEqual((outside / "sentinel.txt").read_bytes(), b"outside source")

    def test_unavailable_file_metadata_is_not_absence(self) -> None:
        target = self.root / "restricted.txt"
        target.write_bytes(b"synthetic")
        original_lstat = Path.lstat

        def observe(path: Path, *args: object, **kwargs: object) -> os.stat_result:
            if path == target:
                raise PermissionError(errno.EACCES, "synthetic metadata denial")
            return original_lstat(path, *args, **kwargs)

        with patch.object(Path, "lstat", autospec=True, side_effect=observe):
            result = scan(self.cfg)
        self.assertEqual(result["status"], "partial", result)
        self.assertEqual(result["issues"], {"metadata_unavailable": 1})
        self.assertEqual(result["counts"], {"directory": 1})
        self.assertEqual(target.read_bytes(), b"synthetic")
        recovered = scan(self.cfg)
        self.assertEqual(recovered["status"], "completed")
        self.assertEqual(recovered["counts"]["file"], 1)

    def test_directory_enumeration_interruption_preserves_partial_coverage(self) -> None:
        folder = self.root / "folder"
        folder.mkdir()
        (folder / "child.txt").write_bytes(b"synthetic")
        original_scandir = os.scandir

        def enumerate_path(path: Path) -> object:
            if path == folder:
                raise OSError(errno.EIO, "synthetic interrupted enumeration")
            return original_scandir(path)

        with patch("docrefactor.jobs.os.scandir", side_effect=enumerate_path):
            result = scan(self.cfg)
        self.assertEqual(result["status"], "partial", result)
        self.assertEqual(result["issues"], {"directory_unavailable": 1})
        self.assertEqual(result["counts"], {"directory": 2})
        self.assertEqual(page(self.cfg, 0, parent="folder")["items"], [])
        recovered = scan(self.cfg)
        self.assertEqual(recovered["status"], "completed")
        self.assertEqual(recovered["counts"], {"directory": 2, "file": 1})
        self.assertEqual((folder / "child.txt").read_bytes(), b"synthetic")

    def test_cross_root_hardlinks_are_distinct_logical_entries(self) -> None:
        second = self.workspace / "second"
        second.mkdir()
        original = self.root / "original.txt"
        original.write_bytes(b"synthetic")
        alias = second / "alias.txt"
        try:
            os.link(original, alias)
        except OSError:
            self.skipTest("native hardlink creation unavailable")
        self.path.write_text(CONFIG.replace('roots = ["./copy"]', 'roots = ["./copy", "./second"]'),
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        result = scan(self.cfg)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(result["counts"], {"directory": 2, "file": 2})
        self.assertEqual(result["logical_file_bytes"], 18)
        rows = [row for row in self.entries(result["scan_id"]) if row["kind"] == "file"]
        self.assertEqual(len({row["source_id"] for row in rows}), 2)
        self.assertEqual(len({row["item_id"] for row in rows}), 2)
        self.assertEqual(len({(row["device"], row["inode"]) for row in rows}), 1)
        self.assertTrue(all(row["nlink"] >= 2 for row in rows))
        self.assertEqual(original.read_bytes(), alias.read_bytes())

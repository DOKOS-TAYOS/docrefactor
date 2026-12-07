"""Fixed demo evidence checks, separate from the product fixture writer."""
from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest

from docrefactor.demo import initialize
from scripts.l1_demo_check import snapshot


class L1DemoCheckTests(unittest.TestCase):
    def make_demo(self, temp: str) -> Path:
        root = Path(temp).resolve() / "synthetic-demo"
        initialize(root, synthetic=True)
        return root

    def test_exact_demo_and_repeated_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_demo(temp)
            before = snapshot(root)
            self.assertEqual(before, snapshot(root))
            self.assertEqual((before["files"], before["directories"]), (5, 6))
            self.assertFalse(before["native_acl_verified"])
            self.assertFalse(before["os_readonly_verified"])

    def test_extra_missing_and_changed_content(self) -> None:
        for change in ("extra", "missing", "content"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temp:
                root = self.make_demo(temp)
                file = root / "copy/engineering/project-a/notes.md"
                if change == "extra":
                    (root / "copy/empty/extra.txt").write_bytes(b"fictional")
                elif change == "missing":
                    file.unlink()
                else:
                    file.write_bytes(b"# Changed fiction\n")
                with self.assertRaises(ValueError):
                    snapshot(root)

    def test_metadata_change_alters_fingerprint(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = self.make_demo(temp)
            before = snapshot(root)
            file = root / "copy/engineering/project-a/notes.md"
            info = file.stat()
            os.utime(file, ns=(info.st_atime_ns, info.st_mtime_ns - 2_000_000_000))
            after = snapshot(root)
            self.assertNotEqual(before["source_fingerprint"], after["source_fingerprint"])

    def test_manifest_config_and_hardlink_refusal(self) -> None:
        for change in ("manifest", "config", "hardlink"):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as temp:
                root = self.make_demo(temp)
                if change == "manifest":
                    (root / "manifest.json").write_text("{}", encoding="utf-8")
                elif change == "config":
                    (root / "docrefactor.toml").write_text("cloud_enabled = true", encoding="utf-8")
                else:
                    os.link(root / "copy/engineering/project-a/notes.md", root / "alias.txt")
                with self.assertRaises(ValueError):
                    snapshot(root)

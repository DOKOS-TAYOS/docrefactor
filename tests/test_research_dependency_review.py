"""Static research wheel inventory; no external dependencies."""
from __future__ import annotations

import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


class ResearchDependencyReviewTests(unittest.TestCase):
    def setUp(self) -> None:
        location = Path(__file__).resolve().parents[1] / "research/dependency_review/inventory.py"
        spec = importlib.util.spec_from_file_location("research_dependency_review", location)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)

    def wheel(self, name: str, version: str, *, extra: dict[str, str] | None = None) -> Path:
        prefix = name.replace("-", "_") + "-" + version + ".dist-info/"
        path = self.path / (name + "-" + version + "-py3-none-any.whl")
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr(prefix + "METADATA", f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\nLicense-Expression: MIT\nRequires-Dist: example-dependency>=1\n\n")
            archive.writestr(prefix + "licenses/LICENSE", "Fictional test notice.")
            for key, value in (extra or {}).items():
                archive.writestr(key, value)
        return path

    def test_hash_lock_and_review_is_not_approval(self) -> None:
        root = self.wheel("markitdown", "0.1.10")
        self.wheel("example-dependency", "1.0")
        expected = dict(self.module.PROFILES["markitdown"], sha256=self.module.digest_file(root))
        with patch.dict(self.module.PROFILES, {"markitdown": expected}):
            report = self.module.review("markitdown", self.path)
        self.assertEqual(report["package_count"], 2)
        self.assertTrue(report["root_hash_verified"])
        self.assertFalse(report["approved_for_execution"])
        self.assertFalse(report["candidate_installed"])
        self.assertTrue(any(line.startswith("markitdown[docx,pdf,pptx,xlsx]==0.1.10 --hash=sha256:")
                            for line in report["proposed_lock"]))
        self.assertEqual(report["packages"][0]["license_expression"], "MIT")
        self.assertEqual(report["packages"][0]["notices"][0]["text"], "Fictional test notice.")
        with self.assertRaisesRegex(ValueError, "root_wheel_mismatch"):
            self.module.review("markitdown", self.path)

    def test_unsafe_zip_and_duplicate_distribution(self) -> None:
        unsafe = self.wheel("unsafe", "1", extra={"../outside": "fictional"})
        with self.assertRaisesRegex(ValueError, "wheel_unsafe_member"):
            self.module.inspect(unsafe)
        unsafe.unlink()
        self.wheel("markitdown", "0.1.10")
        self.wheel("markitdown", "0.1.9")
        with self.assertRaisesRegex(ValueError, "duplicate_wheel_distribution"):
            self.module.review("markitdown", self.path)

    def test_nonwheel_and_member_bounds(self) -> None:
        path = self.wheel("markitdown", "0.1.10")
        with patch.object(self.module, "MAX_METADATA_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "wheel_member_size_limit"):
                self.module.inspect(path)
        (self.path / "not-a-wheel.txt").write_text("fictional")
        with self.assertRaisesRegex(ValueError, "wheel_file_required"):
            self.module.review("markitdown", self.path)

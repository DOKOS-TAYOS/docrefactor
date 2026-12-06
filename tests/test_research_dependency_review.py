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

    def test_notice_outside_dist_info_and_snapshot_identity(self) -> None:
        root = self.wheel("markitdown", "0.1.10", extra={
            "markitdown/THIRD_PARTY_NOTICES.txt": "Fictional third-party notice.",
        })
        expected = dict(self.module.PROFILES["markitdown"], sha256=self.module.digest_file(root))
        with patch.dict(self.module.PROFILES, {"markitdown": expected}):
            report = self.module.review("markitdown", self.path)
        notices = report["packages"][0]["notices"]
        self.assertIn("markitdown/THIRD_PARTY_NOTICES.txt", [n["path"] for n in notices])
        snapshot = {**report, "review_state": "observed_not_approved"}
        self.module.verify_observed("markitdown", report, snapshot)
        changed = {**report, "wheel_bytes": report["wheel_bytes"] + 1}
        with self.assertRaisesRegex(ValueError, "observed_wheel_identity_mismatch"):
            self.module.verify_observed("markitdown", changed, snapshot)

    def test_committed_observed_closures_are_not_approval(self) -> None:
        import json
        directory = Path(__file__).resolve().parents[1] / "research/dependency_review"
        location = directory / "advisory.py"
        spec = importlib.util.spec_from_file_location("research_advisory", location)
        advisory = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(advisory)
        for profile, expected_count in (("markitdown", 35), ("presidio", 51)):
            snapshot = json.loads((directory / f"observed-{profile}.json").read_text(encoding="utf-8"))
            pins = advisory.observed_pins(snapshot, profile)
            self.assertEqual(len(pins), expected_count)
            lock = (directory / f"observed-{profile}.txt").read_text(encoding="utf-8")
            self.assertEqual([line for line in lock.splitlines() if not line.startswith("#")],
                             snapshot["proposed_lock"])
            self.assertTrue(snapshot["artifact_identity_agreed"])
            self.assertFalse(snapshot["approved_for_execution"])
            with self.assertRaisesRegex(ValueError, "invalid_observed_snapshot"):
                advisory.observed_pins({**snapshot, "approved_for_execution": True}, profile)

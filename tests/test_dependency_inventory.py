"""Synthetic dependency pin grammar and closure checks."""

from __future__ import annotations

import base64
import hashlib
import tempfile
import unittest
from importlib.metadata import PathDistribution
from pathlib import Path

from scripts.dependency_inventory import compare_versions, expected, notice_path, verify_record


class DependencyInventoryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.project = {
            "name": "example-app", "version": "0.1.0", "dependencies": [],
            "optional-dependencies": {
                "server": ["example_a==1.2", "example-b==2.0; sys_platform == 'win32'"],
                "pdf": ["example_pdf==3.1; sys_platform == 'linux'"],
            },
        }

    def test_exact_pins_and_platform_markers(self) -> None:
        self.assertEqual(expected(self.project, ["server", "pdf"], "linux"),
                         {"example-app": "0.1.0", "example-a": "1.2", "example-pdf": "3.1"})
        self.assertEqual(expected(self.project, ["server", "pdf"], "win32"),
                         {"example-app": "0.1.0", "example-a": "1.2", "example-b": "2.0"})

    def test_unexpected_and_missing_dependencies(self) -> None:
        pins = expected(self.project, ["server"], "linux")
        issues = compare_versions(pins, {"example-app": "0.2", "unexpected": "1", "pip": "25"})
        self.assertEqual(issues, [
            {"package": "example-a", "issue": "missing"},
            {"package": "example-app", "issue": "version_mismatch"},
            {"package": "unexpected", "issue": "unexpected"},
        ])
        self.assertEqual(compare_versions(pins, {**pins, "pip": "25"}), [])

    def test_rejects_non_exact_or_conflicting_pins(self) -> None:
        for dependencies in (["example>=1"], ["example==1; python_version < '3.12'"],
                             ["example==1", "example==2"]):
            self.project["dependencies"] = dependencies
            with self.assertRaises(ValueError):
                expected(self.project, [], "linux")

    def test_notice_files_are_dist_info_relative(self) -> None:
        for value in ("example-1.dist-info/licenses/LICENSE.txt", "example-1.dist-info/NOTICE"):
            self.assertTrue(notice_path(value))
        for value in ("../LICENSE", "/tmp/example.dist-info/LICENSE", "example/LICENSE",
                      "example.dist-info/../../LICENSE", "example.dist-info/METADATA"):
            self.assertFalse(notice_path(value))

    def fixture_distribution(self, prefix: Path, *, path: str = "example.py",
                             raw: bytes = b"synthetic module", digest: str | None = None,
                             size: int | None = None) -> PathDistribution:
        site = prefix / "site"
        site.mkdir(exist_ok=True)
        info = site / "example-1.dist-info"
        info.mkdir(exist_ok=True)
        (site / "example.py").write_bytes(raw)
        digest = digest or base64.urlsafe_b64encode(hashlib.sha256(raw).digest()).decode().rstrip("=")
        (info / "RECORD").write_text(
            f"{path},sha256={digest},{len(raw) if size is None else size}\n"
            "example-1.dist-info/RECORD,,\n", encoding="utf-8")
        return PathDistribution(info)

    def test_digest_bearing_record_entries_and_unhashed_count(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp).resolve()
            dist = self.fixture_distribution(prefix)
            report = verify_record(dist, prefix)
            self.assertEqual(report["record_hashed_files_verified"], 1)
            self.assertEqual(report["record_unhashed_entries"], 1)
            self.assertFalse(report["record_all_files_verified"])
            self.assertTrue(report["record_all_digest_bearing_entries_verified"])

    def test_modified_bytes_and_size_fail_verification(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp).resolve()
            dist = self.fixture_distribution(prefix)
            (prefix / "site/example.py").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "installed_record_mismatch"):
                verify_record(dist, prefix)
            dist = self.fixture_distribution(prefix, size=1)
            with self.assertRaisesRegex(ValueError, "installed_record_mismatch"):
                verify_record(dist, prefix)

    def test_outside_environment_record_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            prefix = Path(temp).resolve() / "environment"
            prefix.mkdir()
            (prefix.parent / "outside.txt").write_bytes(b"synthetic outside")
            dist = self.fixture_distribution(prefix, path="../../outside.txt")
            with self.assertRaisesRegex(ValueError, "record_path_outside_environment"):
                verify_record(dist, prefix)

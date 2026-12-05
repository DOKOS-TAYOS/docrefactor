"""Synthetic dependency pin grammar and closure checks."""

from __future__ import annotations

import unittest

from scripts.dependency_inventory import compare_versions, expected, notice_path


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

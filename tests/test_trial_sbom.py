"""Synthetic wheel-profile SBOM regressions; no installs or network."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.trial_sbom import dependency, generate, marker_active

ENV = {"extra": "server", "python_version": "3.12", "sys_platform": "linux",
       "platform_system": "Linux", "platform_python_implementation": "CPython"}


class TrialSbomTests(unittest.TestCase):
    def test_marker_and_version_subset(self) -> None:
        self.assertTrue(marker_active('python_version < "3.13" and extra == "server"', ENV))
        self.assertFalse(marker_active('extra == "pdf" or sys_platform == "win32"', ENV))
        self.assertTrue(marker_active('(sys_platform != "win32" and python_version >= "3.9")', ENV))
        self.assertEqual(dependency('Example>=1.2,<2; extra == "server"', ENV, {"example": "1.3"}), "example")
        self.assertIsNone(dependency('missing; extra == "pdf"', ENV, {}))
        for req, code in [('missing', 'sbom_dependency_missing'),
                          ('example>=2', 'sbom_dependency_version_mismatch'),
                          ('example[extra]', 'sbom_requirement_unsupported'),
                          ('example; extra == "pdf" and unknown == "x"', 'sbom_marker_unsupported'),
                          ('example @ https://example.invalid/a.whl', 'sbom_requirement_unsupported')]:
            with self.subTest(req=req), self.assertRaisesRegex(ValueError, code):
                dependency(req, ENV, {"example": "1.3"})

    def fixture(self, path: Path) -> tuple[dict, dict]:
        wheels, inventory = [], []
        for name, version, requirements in (
            ("docrefactor", "0.1.0a1", ['example==1.3; extra == "server"', 'missing; extra == "pdf"']),
            ("example", "1.3", []),
        ):
            filename = f"{name}-{version}-py3-none-any.whl"
            wheel = path / filename
            metadata = f"Metadata-Version: 2.4\nName: {name}\nVersion: {version}\n"
            metadata += "".join(f"Requires-Dist: {req}\n" for req in requirements)
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr(f"{name}-{version}.dist-info/METADATA", metadata + "\n")
                if name == "example":
                    archive.writestr("example/native.so", b"fictional binary")
            wheels.append({"name": name, "version": version, "wheel": filename,
                           "sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()})
            inventory.append({"name": name, "version": version,
                              "license_expression": None, "license_classifiers": ["BSD"]})
        return ({"status": "verified", "platform": "linux", "wheels": wheels},
                {"status": "verified", "platform": "linux", "python": "3.12.16",
                 "profiles": ["server"], "distributions": inventory})

    def test_exact_profile_and_native_member(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            evidence, inventory = self.fixture(path)
            sbom = generate(path, evidence, inventory, "a" * 40)
            self.assertEqual(sbom["specVersion"], "1.6")
            self.assertEqual(sbom["metadata"]["component"]["name"], "docrefactor")
            self.assertEqual(sbom["dependencies"], [
                {"ref": "pkg:pypi/docrefactor@0.1.0a1", "dependsOn": ["pkg:pypi/example@1.3"]},
                {"ref": "pkg:pypi/example@1.3", "dependsOn": []}])
            self.assertEqual(sbom["compositions"][0]["aggregate"], "incomplete")
            component = sbom["components"][0]
            self.assertNotIn("licenses", component)
            self.assertEqual(component["hashes"][0]["content"], evidence["wheels"][1]["sha256"])
            self.assertEqual(component["components"][0]["hashes"][0]["content"],
                             hashlib.sha256(b"fictional binary").hexdigest())

    def test_missing_and_changed_wheel_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            evidence, inventory = self.fixture(path)
            wheel = path / evidence["wheels"][1]["wheel"]
            wheel.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "sbom_wheel_hash_mismatch"):
                generate(path, evidence, inventory, "a" * 40)
            wheel.unlink()
            with self.assertRaisesRegex(ValueError, "sbom_closure_mismatch"):
                generate(path, evidence, inventory, "a" * 40)

    def test_wrong_profile_and_metadata_identity_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            evidence, inventory = self.fixture(path)
            inventory["python"] = "3.13.1"
            with self.assertRaisesRegex(ValueError, "sbom_profile_unsupported"):
                generate(path, evidence, inventory, "a" * 40)
            inventory["python"] = "3.12.16"
            row = evidence["wheels"][1]
            wheel = path / row["wheel"]
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("example-1.3.dist-info/METADATA", "Name: other\nVersion: 1.3\n\n")
            row["sha256"] = hashlib.sha256(wheel.read_bytes()).hexdigest()
            with self.assertRaisesRegex(ValueError, "sbom_metadata_identity_mismatch"):
                generate(path, evidence, inventory, "a" * 40)

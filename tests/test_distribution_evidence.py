"""Fictional wheel/report regressions; no installation or network."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts.distribution_evidence import bind_wheelhouse, verify_payload, wheel_notices


class DistributionEvidenceTests(unittest.TestCase):
    def make_report(self, wheel: Path, name: str = "example", version: str = "1.0") -> dict:
        return {"version": "1", "install": [{
            "is_yanked": False, "metadata": {"name": name, "version": version},
            "download_info": {"url": wheel.as_uri(), "archive_info": {
                "hashes": {"sha256": hashlib.sha256(wheel.read_bytes()).hexdigest()}}}}]}

    def test_exact_local_report_and_hash(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            wheel = root / "example-1.0-py3-none-any.whl"
            wheel.write_bytes(b"synthetic archive bytes")
            report = self.make_report(wheel)
            evidence = bind_wheelhouse([report], root, {"example": "1.0"})
            self.assertEqual(evidence[0]["wheel"], wheel.name)
            self.assertEqual(evidence[0]["sha256"], hashlib.sha256(wheel.read_bytes()).hexdigest())
            wheel.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "wheel_hash_mismatch"):
                bind_wheelhouse([report], root, {"example": "1.0"})

    def test_wrong_location_duplicate_and_missing_pins(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            wheelhouse = root / "wheelhouse"
            wheelhouse.mkdir()
            outside = root / "example-1.0-py3-none-any.whl"
            outside.write_bytes(b"fictional")
            with self.assertRaisesRegex(ValueError, "wheel_outside_wheelhouse"):
                bind_wheelhouse([self.make_report(outside)], wheelhouse, {"example": "1.0"})
            wheel = wheelhouse / outside.name
            wheel.write_bytes(outside.read_bytes())
            report = self.make_report(wheel)
            with self.assertRaisesRegex(ValueError, "wheel_pin_or_duplicate_mismatch"):
                bind_wheelhouse([report, report], wheelhouse, {"example": "1.0"})
            with self.assertRaisesRegex(ValueError, "wheel_pin_closure_incomplete"):
                bind_wheelhouse([report], wheelhouse, {"example": "1.0", "other": "1.0"})
            report["install"][0]["download_info"]["url"] = "https://example.invalid/a.whl"
            with self.assertRaisesRegex(ValueError, "nonlocal_wheel_report"):
                bind_wheelhouse([report], wheelhouse, {"example": "1.0"})

    def package_fixture(self, root: Path) -> tuple[Path, Path, Path]:
        source, installed, wheel = root / "source", root / "installed", root / "preview.whl"
        for folder in (source, installed):
            (folder / "web").mkdir(parents=True)
            (folder / "__init__.py").write_bytes(b"# fictional package\n")
            (folder / "web/index.html").write_bytes(b"<p>fictional</p>")
        with zipfile.ZipFile(wheel, "w") as archive:
            for path in source.rglob("*"):
                if path.is_file():
                    archive.write(path, "docrefactor/" + path.relative_to(source).as_posix())
        return source, installed, wheel

    def test_exact_package_bytes_and_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            source, installed, wheel = self.package_fixture(Path(temp))
            self.assertEqual(verify_payload(wheel, source, installed)["web_assets"], 1)
            (installed / "web/index.html").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "wheel_package_bytes_mismatch"):
                verify_payload(wheel, source, installed)

    def test_extra_and_ambiguous_wheel_members(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            source, installed, wheel = self.package_fixture(Path(temp))
            with zipfile.ZipFile(wheel, "a") as archive:
                archive.writestr("docrefactor/extra.py", b"# unexpected")
            with self.assertRaisesRegex(ValueError, "wheel_package_file_set_mismatch"):
                verify_payload(wheel, source, installed)
            with zipfile.ZipFile(wheel, "a") as archive:
                archive.writestr("docrefactor/../escape", b"fictional")
            with self.assertRaisesRegex(ValueError, "wheel_member_unsupported"):
                verify_payload(wheel, source, installed)



class WheelNoticeTests(unittest.TestCase):
    def fixture(self, root: Path) -> tuple[Path, dict, bytes]:
        wheel = root / "example-1.0-py3-none-any.whl"
        member = "example-1.0.dist-info/licenses/LICENSE"
        raw = b"Fictional notice bytes\r\n"
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr(member, raw)
            archive.writestr("example/__init__.py", b"# synthetic")
        row = {"name": "example", "notice_files": [{
            "path": member, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "record_sha256_matches": True}]}
        return wheel, row, raw

    def test_exact_notice_copy_and_portable_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            wheel, row, raw = self.fixture(Path(temp))
            result = wheel_notices(wheel, row)
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0][1], raw)
            self.assertEqual(result[0][0]["bundle_path"], "LICENSE_NOTICES/example/01.txt")
            self.assertEqual(result[0][0]["sha256"], hashlib.sha256(raw).hexdigest())

    def test_wrong_digest_and_unverified_notice(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            wheel, row, _ = self.fixture(Path(temp))
            row["notice_files"][0]["sha256"] = "0" * 64
            with self.assertRaisesRegex(ValueError, "wheel_notice_hash_mismatch"):
                wheel_notices(wheel, row)
            row["notice_files"][0]["record_sha256_matches"] = None
            with self.assertRaisesRegex(ValueError, "invalid_notice_inventory"):
                wheel_notices(wheel, row)

    def test_extra_notice_and_unsafe_member(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            wheel, row, _ = self.fixture(Path(temp))
            with zipfile.ZipFile(wheel, "a") as archive:
                archive.writestr("example-1.0.dist-info/NOTICE", b"unrecorded")
            with self.assertRaisesRegex(ValueError, "wheel_notice_set_mismatch"):
                wheel_notices(wheel, row)
            with zipfile.ZipFile(wheel, "a") as archive:
                archive.writestr("example/../escape", b"fictional")
            with self.assertRaisesRegex(ValueError, "wheel_member_unsupported"):
                wheel_notices(wheel, row)

    def test_missing_and_foreign_component_notice(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            wheel, row, _ = self.fixture(Path(temp))
            row["notice_files"][0]["path"] = "example-1.0.dist-info/NOTICE"
            with self.assertRaisesRegex(ValueError, "wheel_notice_set_mismatch"):
                wheel_notices(wheel, row)
            row["name"] = "other"
            with self.assertRaisesRegex(ValueError, "invalid_notice_inventory"):
                wheel_notices(wheel, row)

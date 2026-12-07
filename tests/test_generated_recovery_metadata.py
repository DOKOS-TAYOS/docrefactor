"""Generated-only metadata codec and Linux descriptor observations."""
from __future__ import annotations

import os
import struct
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from docrefactor.generated_recovery_metadata import (
    ACL_NAME, LinuxRecoveryMetadata, observe_linux_metadata, validate_access_acl,
)


def acl(entries: tuple[tuple[int, int, int], ...]) -> bytes:
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *entry) for entry in entries)


UNDEFINED = 0xFFFFFFFF
NAMED_ACL = acl(((1, 6, UNDEFINED), (2, 4, 12345), (4, 0, UNDEFINED),
                 (16, 4, UNDEFINED), (32, 0, UNDEFINED)))


class GeneratedMetadataTests(unittest.TestCase):
    def test_exact_reconstructable_representation(self) -> None:
        metadata = LinuxRecoveryMetadata(1000, 1000, 0o640, 123456789, NAMED_ACL)
        self.assertEqual(metadata.access_acl, NAMED_ACL)
        self.assertNotEqual(metadata.digest, replace(metadata, access_acl=None).digest)
        self.assertNotEqual(metadata.digest, replace(metadata, mtime_ns=123456790).digest)
        self.assertNotEqual(metadata.digest, replace(metadata, gid=1001).digest)
        self.assertNotIn("12345", repr(metadata))
        for mode in (0o4640, 0o7777, -1):
            with self.assertRaises(ValueError):
                LinuxRecoveryMetadata(1000, 1000, mode, 123456789, None)

    def test_acl_refuses_malformed_noncanonical_or_mode_mismatch(self) -> None:
        validate_access_acl(NAMED_ACL, 0o640)
        for raw in (b"", NAMED_ACL[:-1], b"\x01" + NAMED_ACL[1:],
                    acl(((1, 6, UNDEFINED), (2, 4, 12345), (4, 0, UNDEFINED),
                         (32, 0, UNDEFINED))),
                    acl(((1, 6, UNDEFINED), (2, 4, 12345), (2, 4, 12345),
                         (4, 0, UNDEFINED), (16, 4, UNDEFINED), (32, 0, UNDEFINED)))):
            with self.assertRaises(ValueError):
                validate_access_acl(raw, 0o640)
        with self.assertRaisesRegex(ValueError, "access_acl_mode_mismatch"):
            validate_access_acl(NAMED_ACL, 0o600)

    def test_unavailable_platform_or_descriptor(self) -> None:
        observed = observe_linux_metadata(-1)
        self.assertIsNone(observed.metadata)
        self.assertTrue(observed.blockers)

    @unittest.skipUnless(sys.platform == "linux", "Linux metadata observations only")
    def test_native_generated_acl_and_revision(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional.txt"
            path.write_bytes(b"fictional bytes")
            path.chmod(0o600)
            os.utime(path, ns=(1234567890000000000, 1234567890123456789))
            fd = os.open(path, os.O_RDONLY)
            try:
                # Native flag support is required for a positive observation.
                observed = observe_linux_metadata(fd)
                if observed.metadata is None:
                    self.skipTest("native metadata profile unsupported on fixture volume")
                expected = path.stat()
                self.assertEqual(observed.metadata, LinuxRecoveryMetadata(
                    expected.st_uid, expected.st_gid, 0o600, expected.st_mtime_ns, None))
                try:
                    os.setxattr(path, ACL_NAME, NAMED_ACL)
                except OSError:
                    self.skipTest("native named access ACL fixture unsupported")
                actual = observe_linux_metadata(fd)
                self.assertIsNotNone(actual.metadata)
                self.assertEqual(actual.metadata.access_acl, NAMED_ACL)
                self.assertEqual(actual.metadata.mode, 0o640)
                self.assertEqual(path.read_bytes(), b"fictional bytes")
            finally:
                os.close(fd)

    @unittest.skipUnless(sys.platform == "linux", "Linux metadata observations only")
    def test_unsupported_flags_xattrs_and_changed_acl_fail_closed(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional.txt"
            path.write_bytes(b"")
            path.chmod(0o640)
            fd = os.open(path, os.O_RDONLY)
            try:
                target = "docrefactor.generated_recovery_metadata"
                with patch(target + "._file_flags", return_value=0x10):
                    self.assertEqual(observe_linux_metadata(fd).blockers,
                                     ("metadata_file_flags_unsupported",))
                with patch(target + "._file_flags", return_value=0), patch(
                    target + ".os.listxattr", return_value=["user.fictional"]
                ):
                    self.assertIsNone(observe_linux_metadata(fd).metadata)
                with patch(target + "._file_flags", return_value=0), patch(
                    target + "._read_access_acl", side_effect=[NAMED_ACL, None]
                ):
                    self.assertEqual(observe_linux_metadata(fd).blockers,
                                     ("native_metadata_changed",))
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()

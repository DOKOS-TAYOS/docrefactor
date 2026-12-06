"""Synthetic native permission observation and conservative failure handling."""

from __future__ import annotations

import errno
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.permissions import linux_acl, parse_linux_acl, permissions


def acl_bytes(entries: list[tuple[int, int, int]]) -> bytes:
    return struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *entry) for entry in entries)


class PermissionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def test_native_observation_and_pagination(self) -> None:
        result = scan(self.cfg)
        observed = permissions(self.cfg, confirm_inspect=True, limit=2)
        paths = []
        while True:
            paths.extend(observed["items"])
            if observed["next_after"] is None:
                break
            observed = permissions(self.cfg, confirm_inspect=True, limit=2,
                                   after=observed["next_after"], scan_id=result["scan_id"])
        self.assertEqual(len(paths), sum(result["counts"].values()))
        self.assertEqual(len(paths), len({item["path"] for item in paths}))
        root = next(item for item in paths if item["path"] == ".")["observation"]
        if os.name == "nt":
            self.assertEqual(root["scheme"], "windows_dacl", root)
            self.assertEqual(root["status"], "observed", root)
            self.assertIn("D:", root["sddl"])
        elif sys.platform == "linux":
            self.assertEqual(root["scheme"], "linux_posix_acl", root)
            self.assertEqual(root["uid"], self.root.stat().st_uid)
            self.assertEqual(root["gid"], self.root.stat().st_gid)
        self.assertEqual(observed["effective_access"], "not_evaluated")
        self.assertFalse(observed["eligible_for_removal"])

    def test_requires_confirmation_and_bounds(self) -> None:
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "explicit_permission_inspection_required"):
            permissions(self.cfg)
        with self.assertRaises(AuditError):
            permissions(self.cfg, confirm_inspect=True, limit=51)

    def test_denied_metadata_inspection_never_calls_native(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="glob"\npattern="*"\n')
        cfg = load_config(self.path)
        scan(cfg)
        # Root itself is never matched by a policy; skip it explicitly.
        with patch("docrefactor.permissions.native_observation") as native:
            result = permissions(cfg, confirm_inspect=True, after=".", limit=50)
        native.assert_not_called()
        self.assertTrue(result["items"])
        self.assertTrue(all(x["observation"]["reason"] == "read_restricted" for x in result["items"]))

    def test_changed_item_abstains(self) -> None:
        scan(self.cfg)
        (self.root / "administration/registro.txt").write_text("different synthetic content size")
        result = permissions(self.cfg, confirm_inspect=True, limit=50)
        row = next(item for item in result["items"] if item["path"] == "administration/registro.txt")
        self.assertEqual(row["observation"]["reason"], "permission_snapshot_mismatch")
        self.assertEqual(result["status"], "partial")

    def test_native_change_between_reads_abstains(self) -> None:
        scan(self.cfg)
        with patch("docrefactor.permissions.native_observation",
                   side_effect=[{"status": "observed", "value": 1}, {"status": "observed", "value": 2}]):
            result = permissions(self.cfg, confirm_inspect=True, limit=1)
        self.assertEqual(result["items"][0]["observation"]["reason"], "permission_revision_changed")

    def test_linux_acl_parser(self) -> None:
        undefined = 0xFFFFFFFF
        raw = acl_bytes([(1, 7, undefined), (2, 4, 1001), (4, 5, undefined),
                         (16, 5, undefined), (32, 0, undefined)])
        entries = parse_linux_acl(raw)
        self.assertEqual(entries[1], {"tag": "user", "id": 1001, "permissions": 4})
        for malformed in (raw[:-1], b"bad", acl_bytes([(1, 8, undefined)]),
                          acl_bytes([(1, 7, 42)]), struct.pack("<I", 3)):
            with self.assertRaises(AuditError):
                parse_linux_acl(malformed)

    @unittest.skipUnless(sys.platform == "linux", "Linux ACL xattrs")
    def test_linux_acl_absent_unsupported_and_native_named_entry(self) -> None:
        target = self.root / "administration/registro.txt"
        with patch("docrefactor.permissions.os.getxattr", side_effect=OSError(errno.ENODATA, "")):
            self.assertEqual(linux_acl(target, "system.posix_acl_access")["status"], "not_present")
        with patch("docrefactor.permissions.os.getxattr", side_effect=OSError(errno.ENOTSUP, "")):
            self.assertEqual(linux_acl(target, "system.posix_acl_access")["status"], "unsupported")
        undefined = 0xFFFFFFFF
        uid = 12345 if os.getuid() != 12345 else 12346
        raw = acl_bytes([(1, 6, undefined), (2, 4, uid), (4, 4, undefined),
                         (16, 4, undefined), (32, 0, undefined)])
        try:
            os.setxattr(target, "system.posix_acl_access", raw)
        except OSError as exc:
            self.skipTest("synthetic filesystem cannot set POSIX ACL: " + str(exc.errno))
        scan(self.cfg)
        result = permissions(self.cfg, confirm_inspect=True, limit=50)
        value = next(x["observation"] for x in result["items"] if x["path"] == "administration/registro.txt")
        self.assertIn({"tag": "user", "id": uid, "permissions": 4}, value["access_acl"]["entries"])

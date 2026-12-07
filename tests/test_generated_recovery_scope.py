"""Fixed generated workspace scope and capacity regression tests."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from pathlib import Path

from docrefactor.generated_recovery import (
    BINDINGS, GeneratedEntry, build_manifest, directory_identity_digest, source_revision_digest,
)
from docrefactor.generated_recovery_scope import minimum_copy_space, observe_generated_workspace


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


class GeneratedRecoveryScopeTests(unittest.TestCase):
    def test_capacity_covers_both_copies_and_rounding(self) -> None:
        self.assertEqual(minimum_copy_space(64 * 1024 * 1024, 32, 4096),
                         2 * (64 * 1024 * 1024 + 32 * 4095 + 1024 * 1024))
        for args in ((-1, 1, 4096), (64 * 1024 * 1024 + 1, 1, 4096),
                     (1, 0, 4096), (1, 33, 4096), (1, 1, 0), (True, 1, 4096)):
            with self.assertRaises(ValueError):
                minimum_copy_space(*args)

    def test_invalid_binding_and_unsupported_platform(self) -> None:
        bound = {key: digest(key.encode("ascii")) for key in BINDINGS}
        entry = GeneratedEntry("fictional.txt", 0, digest(b""), digest(b"revision"))
        manifest = build_manifest((entry,), bound)
        self.assertEqual(observe_generated_workspace(-1, manifest, digest(b"wrong")).blockers,
                         ("generated_manifest_binding_invalid",))
        observation = observe_generated_workspace(-1, manifest, manifest.digest)
        self.assertFalse(observation.executable)
        if sys.platform == "linux":
            self.assertIn("native_workspace_observation_unavailable", observation.blockers)
        else:
            self.assertEqual(observation.blockers, ("native_workspace_profile_unsupported",))

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor observations only")
    def test_fixed_scope_rejects_writable_mount_alias_and_existing_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            source = workspace / "source"
            source.mkdir()
            folder = source / "docs"
            folder.mkdir()
            item = folder / "fictional.txt"
            fixture = b"fictional independent fixture"
            item.write_bytes(fixture)
            bound = {key: digest(key.encode("ascii")) for key in BINDINGS}
            identity = directory_identity_digest(workspace.stat())
            bound.update(backup_parent=identity, restore_parent=identity,
                         source_root=directory_identity_digest(source.stat()))
            entry = GeneratedEntry("docs/fictional.txt", len(fixture), digest(fixture),
                                   source_revision_digest(item.stat()))
            manifest = build_manifest((entry,), bound)
            fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY)
            try:
                obs = observe_generated_workspace(fd, manifest, manifest.digest)
                self.assertFalse(obs.executable)
                self.assertIn("source_not_separate_mount", obs.blockers)
                self.assertIn("source_mount_not_read_only", obs.blockers)
                self.assertIn("capacity_reservation_unverified", obs.blockers)
                self.assertNotIn("source_revision_changed", obs.blockers)
                self.assertNotIn("source_scoped_open_unavailable", obs.blockers)
                self.assertFalse((workspace / "backup").exists())
                self.assertFalse((workspace / "restore").exists())
                folder.rename(source / "actual")
                folder.symlink_to(source / "actual", target_is_directory=True)
                self.assertIn("source_scoped_open_unavailable",
                              observe_generated_workspace(fd, manifest, manifest.digest).blockers)
                folder.unlink()
                (source / "actual").rename(folder)
                (workspace / "backup").write_bytes(b"existing")
                self.assertIn("destination_already_exists",
                              observe_generated_workspace(fd, manifest, manifest.digest).blockers)
                self.assertEqual((workspace / "backup").read_bytes(), b"existing")
                self.assertEqual(item.read_bytes(), fixture)
                (workspace / "state").mkdir()
                self.assertEqual(observe_generated_workspace(fd, manifest, manifest.digest).blockers,
                                 ("generated_workspace_state_present",))
            finally:
                os.close(fd)

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor observations only")
    def test_replaced_source_and_stale_parent_binding(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp)
            source = workspace / "source"
            source.mkdir()
            item = source / "fictional.txt"
            item.write_bytes(b"")
            bound = {key: digest(key.encode("ascii")) for key in BINDINGS}
            identity = directory_identity_digest(workspace.stat())
            bound.update(backup_parent=identity, restore_parent=identity,
                         source_root=directory_identity_digest(source.stat()))
            entry = GeneratedEntry("fictional.txt", 0, digest(b""), source_revision_digest(item.stat()))
            manifest = build_manifest((entry,), bound)
            fd = os.open(workspace, os.O_RDONLY | os.O_DIRECTORY)
            try:
                source.rename(workspace / "old-source")
                source.mkdir()
                self.assertEqual(observe_generated_workspace(fd, manifest, manifest.digest).blockers,
                                 ("generated_source_binding_changed",))
                workspace.chmod(0o755)
                self.assertEqual(observe_generated_workspace(fd, manifest, manifest.digest).blockers,
                                 ("generated_workspace_binding_changed",))
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()

"""Generated L2b manifest and actual descriptor prerequisite regressions."""
from __future__ import annotations

import hashlib
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from docrefactor.generated_recovery import (
    BINDINGS, MAX_FILE_BYTES, GeneratedEntry, build_manifest,
    check_manifest_binding, directory_identity_digest, observe_destination_parent,
    observe_source_handle, source_revision_digest,
)


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def bindings() -> dict[str, str]:
    return {key: digest(key.encode("ascii")) for key in BINDINGS}


def entry(path: str = "fictional/a.txt", size: int = 0) -> GeneratedEntry:
    return GeneratedEntry(path, size, digest(b""), digest(b"synthetic-revision"))


class GeneratedRecoveryTests(unittest.TestCase):
    def test_exact_binding_and_canonical_order(self) -> None:
        first, second = entry(), entry("fictional/b.txt")
        manifest = build_manifest((first, second), bindings())
        self.assertEqual(manifest, build_manifest((second, first), bindings()))
        self.assertTrue(check_manifest_binding(manifest, manifest.digest))
        self.assertFalse(check_manifest_binding(manifest, digest(b"wrong")))
        for key in BINDINGS:
            updated = bindings()
            updated[key] = digest(b"changed")
            self.assertNotEqual(manifest.digest, build_manifest((first, second), updated).digest)
        for field, value in (("relative_path", "other.txt"), ("size", 1),
                             ("expected_sha256", digest(b"x")), ("source_revision", digest(b"x"))):
            changed = build_manifest((replace(first, **{field: value}), second), bindings())
            self.assertNotEqual(manifest.digest, changed.digest)
            self.assertFalse(check_manifest_binding(changed, manifest.digest))
        self.assertFalse(check_manifest_binding(replace(manifest, total_bytes=1), manifest.digest))
        self.assertFalse(check_manifest_binding(
            replace(manifest, bindings=manifest.bindings + manifest.bindings[:1]), manifest.digest))

    def test_count_size_and_binding_limits(self) -> None:
        maximum = tuple(entry(f"f{i}.txt", MAX_FILE_BYTES) for i in range(4))
        self.assertEqual(build_manifest(maximum, bindings()).total_bytes, 64 * 1024 * 1024)
        self.assertEqual(len(build_manifest(tuple(entry(f"f{i}") for i in range(32)), bindings()).entries), 32)
        for selection in ((), maximum + (entry("extra", 1),),
                          tuple(entry(f"f{i}") for i in range(33)),
                          (entry(size=MAX_FILE_BYTES + 1),), (entry(size=-1),), (entry(size=True),)):
            with self.subTest(count=len(selection)):
                with self.assertRaises(ValueError):
                    build_manifest(selection, bindings())
        for key in BINDINGS:
            missing = bindings()
            del missing[key]
            with self.assertRaisesRegex(ValueError, "invalid_generated_binding"):
                build_manifest((entry(),), missing)
        with self.assertRaises(ValueError):
            build_manifest((entry(),), {**bindings(), "unexpected": digest(b"extra")})
        with self.assertRaises(ValueError):
            build_manifest((replace(entry(), expected_sha256="not-a-digest"),), bindings())

    def test_portable_paths_refuse_aliases_and_escapes(self) -> None:
        for path in ("", ".", "../x", "/x", "a//b", "a/../b", "a\\b", "C:x", "a:stream",
                     "NUL.txt", "com1", "x.", "x ", "a/b/c/d/e/f/g/h/i", "é.txt", "a" * 121):
            with self.subTest(path=path):
                with self.assertRaisesRegex(ValueError, "invalid_generated_path"):
                    build_manifest((entry(path),), bindings())
        for first, second in (("a", "A"), ("a", "a/b"), ("a/B", "A/b"), ("a/x", "A/y"), ("x/y", "x/y")):
            with self.assertRaisesRegex(ValueError, "ambiguous_generated_path"):
                build_manifest((entry(first), entry(second)), bindings())

    def test_unsupported_platform_does_not_admit(self) -> None:
        if sys.platform == "linux":
            self.assertFalse(observe_source_handle(-1, entry()).executable)
            self.assertIn("native_source_observation_unavailable", observe_source_handle(-1, entry()).blockers)
        else:
            self.assertEqual(observe_source_handle(-1, entry()).blockers,
                             ("native_source_profile_unsupported",))
            self.assertEqual(observe_destination_parent(-1, digest(b"parent"), "backup").blockers,
                             ("native_destination_profile_unsupported",))

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor observations only")
    def test_actual_generated_source_is_not_admitted_on_writable_mount(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional.txt"
            fixture = b"independent fictional bytes"
            path.write_bytes(fixture)
            expected = GeneratedEntry("fictional.txt", len(fixture), digest(fixture),
                                      source_revision_digest(path.stat()))
            fd = os.open(path, os.O_RDONLY)
            try:
                observation = observe_source_handle(fd, expected)
                self.assertFalse(observation.executable)
                self.assertIn("source_mount_not_read_only", observation.blockers)
                self.assertNotIn("source_revision_changed", observation.blockers)
                self.assertNotIn("source_handle_not_read_only", observation.blockers)
                self.assertIn("source_path_provenance_unverified", observation.blockers)
                self.assertIn("source_revision_changed",
                              observe_source_handle(fd, replace(expected, size=1)).blockers)
                os.link(path, Path(temp) / "alias.txt")
                self.assertIn("source_not_single_link_regular", observe_source_handle(fd, expected).blockers)
                self.assertEqual(path.read_bytes(), fixture)
            finally:
                os.close(fd)
            fd = os.open(path, os.O_RDWR)
            try:
                self.assertIn("source_handle_not_read_only", observe_source_handle(fd, expected).blockers)
            finally:
                os.close(fd)

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor observations only")
    def test_actual_destination_checks_never_create_or_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            parent = Path(temp)
            parent.chmod(0o700)
            fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                identity = directory_identity_digest(os.fstat(fd))
                observation = observe_destination_parent(fd, identity, "backup")
                self.assertFalse(observation.executable)
                self.assertNotIn("destination_already_exists", observation.blockers)
                self.assertNotIn("destination_identity_changed", observation.blockers)
                self.assertFalse((parent / "backup").exists())
                self.assertIn("destination_overlap_unverified", observation.blockers)
                (parent / "backup").symlink_to(parent / "missing")
                self.assertIn("destination_already_exists",
                              observe_destination_parent(fd, identity, "backup").blockers)
                self.assertTrue((parent / "backup").is_symlink())
                parent.chmod(0o755)
                changed = observe_destination_parent(fd, identity, "restore")
                self.assertIn("destination_identity_changed", changed.blockers)
                self.assertIn("destination_parent_not_private", changed.blockers)
                self.assertFalse((parent / "restore").exists())
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()

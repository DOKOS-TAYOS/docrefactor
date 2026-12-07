"""Shared generated recovery integrity bindings, with no filesystem writes."""
import unittest

from docrefactor.generated_recovery_record import (
    decode_verified_record, digest, encode, generated_fixture_files, manifest_from_payload, manifest_payload,
    restore_confirmation, sha,
)


class RecoveryRecordTests(unittest.TestCase):
    def test_exact_canonical_external_anchor(self) -> None:
        value = {"version": 2, "files": [{"path": "nested/file.txt", "size": 0}]}
        raw = encode(value)
        self.assertEqual(decode_verified_record(raw, digest(value)), value)
        for changed in (raw + b" ", raw.replace(b"size", b"kind"), b"[]"):
            with self.assertRaises(ValueError):
                decode_verified_record(changed, digest(value))
        with self.assertRaises(ValueError):
            decode_verified_record(raw + b" ", sha(raw + b" "))

    def test_restore_confirmation_binds_all_fields(self) -> None:
        fields = ["a" * 64, "workspace", "backup", "b" * 64]
        expected = restore_confirmation(*fields)
        for index in range(len(fields)):
            updated = list(fields)
            updated[index] += "changed"
            self.assertNotEqual(restore_confirmation(*updated), expected)

    def test_record_limit_and_nonfinite(self) -> None:
        with self.assertRaises(ValueError):
            encode({"value": "a" * (1024 * 1024)})
        with self.assertRaises(ValueError):
            encode({"value": float("nan")})

    def test_persisted_manifest_reconstruction_and_refusal(self) -> None:
        from docrefactor.generated_recovery import BINDINGS, GeneratedEntry, build_manifest
        original = build_manifest((GeneratedEntry('a.txt', 0, 'a' * 64, 'b' * 64),),
                                  {key: 'c' * 64 for key in BINDINGS})
        raw = manifest_payload(original)
        self.assertEqual(manifest_from_payload(raw), original)
        for changed in ({**raw, 'approval': 'd' * 64}, {**raw, 'entries': []},
                        {**raw, 'entries': [['a.txt', 0]]}):
            with self.assertRaises(ValueError):
                manifest_from_payload(changed)

    def test_exact_boundary_fixture(self) -> None:
        from docrefactor.generated_recovery import MAX_COMPONENTS, MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES
        files = generated_fixture_files(b'fictional', boundary=True)
        self.assertEqual(len(files), MAX_FILES)
        self.assertEqual(sum(map(len, files.values())), MAX_TOTAL_BYTES)
        self.assertEqual(max(map(len, files.values())), MAX_FILE_BYTES)
        self.assertEqual(max(len(path.split('/')) for path in files), MAX_COMPONENTS)
        self.assertEqual(len({sha(data) for data in files.values() if data}), 4)

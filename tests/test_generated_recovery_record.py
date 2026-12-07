"""Shared generated recovery integrity bindings, with no filesystem writes."""
import unittest

from docrefactor.generated_recovery_record import (
    decode_verified_record, digest, encode, restore_confirmation, sha,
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

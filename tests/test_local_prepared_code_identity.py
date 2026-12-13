"""Checkout fingerprints are observations, never recovery authorization."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_prepared_code_identity as identity


class CodeIdentityTests(unittest.TestCase):
    def test_exact_executor_digests(self):
        actual = identity.inspect()
        self.assertEqual(actual["status"], "observed")
        self.assertEqual(actual["code_digests"], {
            "recovery": identity.recovery._code_digest(),
            "movement": identity.movement._code_digest(),
        })
        self.assertNotEqual(actual["code_digests"]["recovery"],
                            actual["code_digests"]["movement"])
        matched = identity.inspect(
            expected_recovery=actual["code_digests"]["recovery"],
            expected_movement=actual["code_digests"]["movement"])
        self.assertEqual(matched["status"], "matches_expected")
        self.assertEqual(matched["matches_expected"], {
            "recovery": True, "movement": True})
        for flag in ("workspace_read", "recovery_verified", "execution_authorized",
                     "source_writes"):
            self.assertIs(matched[flag], False)

    def test_mismatch_and_malformed_fail_closed(self):
        with patch.object(identity.recovery, "_code_digest", return_value="a" * 64) as recovery, \
                patch.object(identity.movement, "_code_digest", return_value="b" * 64) as movement:
            malformed = identity.inspect(expected_recovery="not-a-digest")
            self.assertEqual(malformed["reason"], "invalid_expected_code_digest")
            recovery.assert_not_called()
            movement.assert_not_called()
            mismatch = identity.inspect(expected_recovery="a" * 64,
                                        expected_movement="c" * 64)
            self.assertEqual(mismatch["status"], "blocked")
            self.assertEqual(mismatch["reason"], "code_identity_mismatch")
            self.assertEqual(mismatch["matches_expected"], {
                "recovery": True, "movement": False})
            self.assertFalse(mismatch["execution_authorized"])

    def test_code_observation_failure_suppresses_partial_result(self):
        with patch.object(identity.recovery, "_code_digest", return_value="a" * 64), \
                patch.object(identity.movement, "_code_digest", side_effect=OSError("private path")):
            report = identity.inspect()
        self.assertEqual(report["status"], "blocked")
        self.assertEqual(report["reason"], "code_identity_unconfirmed")
        self.assertEqual(report["code_digests"], {})
        self.assertNotIn("private path", str(report))


if __name__ == "__main__":
    unittest.main()

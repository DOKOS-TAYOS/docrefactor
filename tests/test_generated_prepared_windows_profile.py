"""Generated Windows prepared fixture selection; no privileges or real documents."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import generated_recovery_windows_roundtrip as recovery


class PreparedWindowsProfileTests(unittest.TestCase):
    def hosted(self, seed: str) -> dict[str, str]:
        return {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted",
                "DOCREFACTOR_L2_OBSERVE": "1", "DOCREFACTOR_L2_BOUNDARY": "0",
                "DOCREFACTOR_L3_REPLICA": "0", recovery.PREPARED_SEED: seed}

    def test_seed_controls_exact_generated_fixture_and_two_moves(self) -> None:
        seed = "a123456789ab"
        with patch.dict(os.environ, self.hosted(seed), clear=True):
            fixture = recovery.fixture()
            self.assertEqual(fixture, recovery.fixture())
            selection = recovery.prepared_selection(seed)
            self.assertEqual(len(fixture), 3)
            self.assertEqual(len(selection), 2)
            for source, target in selection:
                self.assertIn(source, fixture)
                self.assertNotIn(target, fixture)
        with patch.dict(os.environ, self.hosted("b123456789ab"), clear=True):
            self.assertTrue(set(fixture).isdisjoint(recovery.fixture()))

    def test_prepared_profile_rejects_nonhosted_and_malformed_seed(self) -> None:
        for overrides in ({recovery.PREPARED_SEED: "../bad"},
                          {"RUNNER_ENVIRONMENT": "self-hosted"},
                          {"DOCREFACTOR_L2_OBSERVE": "0"},
                          {"DOCREFACTOR_L2_BOUNDARY": "1"},
                          {"DOCREFACTOR_L3_REPLICA": "1"}):
            with self.subTest(overrides=overrides), patch.dict(
                    os.environ, {**self.hosted("a123456789ab"), **overrides}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "prepared_fixture_profile_invalid"):
                    recovery.fixture()

    def test_privileged_observation_refuses_unregistered_workspace(self) -> None:
        with patch.dict(os.environ, self.hosted("a123456789ab"), clear=True), \
                patch.object(recovery, "fixed_workspace"), \
                patch.object(recovery, "_PREPARED_CONTROLLER", None), \
                patch.object(recovery, "controller_security_privilege") as privilege:
            with self.assertRaisesRegex(RuntimeError, "prepared_sacl_controller_scope_invalid"):
                recovery.observe_fixture_sacl(None, Path("fictional"), "source",
                                              "notes-a123456789ab.txt", 0)
            privilege.assert_not_called()


if __name__ == "__main__":
    unittest.main()

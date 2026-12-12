"""Generated-only local recovery controller admission and sequencing."""
from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import local_generated_recovery as controller
import generated_recovery_roundtrip as worker

from docrefactor import local_namespace


class LocalGeneratedRecoveryTests(unittest.TestCase):
    def test_preview_is_stable_and_never_grants_authority(self) -> None:
        first = controller.preview()
        self.assertEqual(first, controller.preview())
        self.assertRegex(first["scenario_digest"], r"^[0-9a-f]{64}$")
        for field in ("execution_authorized", "source_writes", "existing_source_accepted",
                      "egress_authorized", "plan_bound", "move_verified"):
            self.assertIs(first[field], False)
        with patch.object(controller.namespace, "check") as check:
            for confirmed, expected in ((False, first["scenario_digest"]), (True, "0" * 64)):
                with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                    controller.execute(expected, confirmed=confirmed)
            check.assert_not_called()

    def test_missing_trace_refuses_before_creating_recovery_scratch(self) -> None:
        preview = controller.preview()
        with patch.object(controller.namespace, "check", return_value={
            "namespace_witness_verified": True, "namespace_trace_calibrated": False,
            "namespace_worker_trace_verified": False,
        }), patch.object(controller.tempfile, "TemporaryDirectory") as scratch:
            result = controller.execute(preview["scenario_digest"], confirmed=True)
        scratch.assert_not_called()
        self.assertEqual(result["status"], "blocked")
        self.assertFalse(result["recovery_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["synthetic_fixture_writes"])

    def test_exact_native_phase_order_and_fail_closed_progression(self) -> None:
        events = []
        approval, anchor, restore = "a" * 64, "b" * 64, "c" * 64

        def phase(command, *args):
            events.append((command, *args))
            return {"preview": approval, "backup": anchor,
                    "restore-preview": restore}.get(command, "")

        readonly = lambda: events.append(("readonly",))
        offline = lambda: events.append(("offline",))
        controller._sequence(phase, readonly, offline)
        self.assertEqual(events, [
            ("prepare",), ("readonly",), ("preview",), ("backup", approval),
            ("verify-backup", anchor), ("offline",), ("verify-backup", anchor),
            ("restore-preview", anchor), ("restore", anchor, restore),
            ("check-restored", anchor, restore), ("check-offline-source",),
            ("verify-backup", anchor),
        ])
        for failing in ("prepare", "preview", "backup", "verify-backup", "restore-preview", "restore"):
            with self.subTest(failing=failing):
                events.clear()

                def failed(command, *args):
                    result = phase(command, *args)
                    if command == failing:
                        raise RuntimeError("trace_unconfirmed")
                    return result

                with self.assertRaisesRegex(RuntimeError, "trace_unconfirmed"):
                    controller._sequence(failed, readonly, offline)
                self.assertEqual(events[-1][0], failing)

    def test_no_external_source_cli(self) -> None:
        result = subprocess.run([sys.executable, str(controller.SCRIPT), "existing-source"],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2)

    @unittest.skipUnless(sys.platform == "linux", "Linux native metadata only")
    def test_local_profile_is_distinct_and_never_enables_l3(self) -> None:
        old = worker.record_profile()
        hosted = worker.fixture()
        token = worker._LOCAL_ROOT.set(Path("/tmp/docrefactor-local-recovery-test"))
        try:
            self.assertNotEqual(worker.record_profile(), old)
            with patch.dict(os.environ, {"DOCREFACTOR_L3_REPLICA": "0",
                                        "DOCREFACTOR_L2_BOUNDARY": "0"}, clear=True):
                local = worker.fixture()
                self.assertEqual({p: d for p, (d, _) in local.items()},
                                 {p: d for p, (d, _) in hosted.items()})
                self.assertNotEqual(local["fictional.txt"][1].access_acl,
                                    hosted["fictional.txt"][1].access_acl)
                self.assertFalse(worker.l3_profile())
            with patch.dict(os.environ, {"DOCREFACTOR_L3_REPLICA": "1",
                                        "GITHUB_ACTIONS": "true",
                                        "RUNNER_ENVIRONMENT": "github-hosted"}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "local_replica_unsupported"):
                    worker.l3_profile()
        finally:
            worker._LOCAL_ROOT.reset(token)
        self.assertEqual(worker.record_profile(), old)

    @unittest.skipUnless(sys.platform == "linux", "Linux local native recovery only")
    def test_native_roundtrip_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; no native success claimed")
        preview = controller.preview()
        result = controller.execute(preview["scenario_digest"], confirmed=True)
        self.assertEqual(result["status"], "verified_generated_recovery", result)
        self.assertTrue(result["recovery_verified"])
        self.assertTrue(result["independent_recovery_worker_observation_verified"])
        self.assertTrue(result["source_offline_restoration_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["plan_bound"])
        self.assertFalse(result["move_verified"])


if __name__ == "__main__":
    unittest.main()

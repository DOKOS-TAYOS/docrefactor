"""Local isolation feasibility never constitutes execution admission."""
from __future__ import annotations

import io
import json
import unittest
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from docrefactor import local_namespace
from docrefactor.cli import main


class LocalNamespaceTests(unittest.TestCase):
    def test_fixed_environment_has_no_inherited_home(self) -> None:
        with patch.dict("os.environ", {"HOME": "/fictional-personal-home",
                                       "PYTHONPATH": "/fictional-import-path"}):
            self.assertEqual(local_namespace.ENV, {
                "PATH": "/usr/bin:/bin", "LC_ALL": "C", "HOME": "/nonexistent",
            })

    def assert_blocked_authority(self, result: dict) -> None:
        for field in ("execution_authorized", "existing_source_accepted", "source_writes",
                      "egress_authorized", "recovery_verified",
                      "independent_worker_observation_verified"):
            self.assertIs(result[field], False)
        self.assertIn("local_recovery_contract_unverified", result["blockers"])
        self.assertIn("independent_worker_observation_unverified", result["blockers"])

    def test_unsupported_platform_does_not_probe(self) -> None:
        with patch.object(local_namespace.sys, "platform", "win32"), \
                patch.object(local_namespace, "_probe") as probe:
            result = local_namespace.check()
        probe.assert_not_called()
        self.assertEqual(result["status"], "blocked")
        self.assertIn("local_native_profile_unsupported", result["blockers"])
        self.assert_blocked_authority(result)

    def test_privileged_process_and_missing_tools_do_not_probe(self) -> None:
        with patch.object(local_namespace.sys, "platform", "linux"), \
                patch.object(local_namespace, "_trusted_tool", return_value=True), \
                patch.object(local_namespace, "_unprivileged", return_value=False), \
                patch.object(local_namespace, "_probe") as probe:
            result = local_namespace.check()
        probe.assert_not_called()
        self.assertIn("non_elevated_linux_required", result["blockers"])
        self.assert_blocked_authority(result)
        with patch.object(local_namespace.sys, "platform", "linux"), \
                patch.object(local_namespace, "_trusted_tool", return_value=False), \
                patch.object(local_namespace, "_unprivileged", return_value=True), \
                patch.object(local_namespace, "_probe") as probe:
            result = local_namespace.check()
        probe.assert_not_called()
        self.assertIn("namespace_tools_unavailable", result["blockers"])
        self.assertIn("trace_tool_unavailable", result["blockers"])
        self.assert_blocked_authority(result)

    def test_namespace_success_is_partial_and_failure_is_blocked(self) -> None:
        for observed in (False, True):
            with self.subTest(observed=observed), \
                    patch.object(local_namespace.sys, "platform", "linux"), \
                    patch.object(local_namespace, "_trusted_tool",
                                 side_effect=lambda path: path in local_namespace.TOOLS), \
                    patch.object(local_namespace, "_unprivileged", return_value=True), \
                    patch.object(local_namespace, "_probe", return_value=observed):
                result = local_namespace.check()
            self.assertEqual(result["status"], "partial" if observed else "blocked")
            for field in ("namespace_witness_verified", "readonly_write_open_denied",
                          "worker_capabilities_dropped", "worker_no_new_privileges",
                          "network_namespace_separated"):
                self.assertIs(result[field], observed)
            self.assertIn("trace_tool_unavailable", result["blockers"])
            self.assert_blocked_authority(result)

    def test_trace_witness_never_grants_recovery_authority(self) -> None:
        for verified in (False, True):
            with self.subTest(verified=verified), \
                    patch.object(local_namespace.sys, "platform", "linux"), \
                    patch.object(local_namespace, "_trusted_tool", return_value=True), \
                    patch.object(local_namespace, "_unprivileged", return_value=True), \
                    patch.object(local_namespace, "_probe", side_effect=[True, verified]) as probe:
                result = local_namespace.check()
            self.assertEqual(result["status"], "partial")
            self.assertEqual(probe.call_count, 2)
            self.assertIs(probe.call_args_list[1].kwargs["trace"], True)
            self.assertIs(probe.call_args_list[1].kwargs["diagnostics"], result["blockers"])
            self.assertIs(result["namespace_worker_trace_verified"], verified)
            self.assertIs(result["namespace_trace_calibrated"], verified)
            self.assertEqual("namespace_worker_trace_unconfirmed" in result["blockers"], not verified)
            self.assert_blocked_authority(result)

    def test_probe_failure_reports_only_fixed_stages(self) -> None:
        for trace in (False, True):
            reasons = ["namespace_controller_launch_unconfirmed",
                       "namespace_controller_checks_unconfirmed",
                       "namespace_readonly_mount_unconfirmed"]
            if trace:
                reasons.append("namespace_trace_calibration_unconfirmed")
            reasons.extend(("namespace_worker_checks_unconfirmed", "namespace_probe_exit_unconfirmed"))
            lines = local_namespace._probe_transcript(trace)
            self.assertEqual(len(reasons), len(lines) + 1)
            for count, reason in enumerate(reasons):
                with self.subTest(trace=trace, count=count):
                    prefix = b"".join(line + b"\n" for line in lines[:count])
                    self.assertEqual(local_namespace._probe_failure(prefix, trace=trace), reason)
                    self.assertEqual(local_namespace._probe_failure(prefix + b"/private/path\n", trace=trace),
                                     "namespace_probe_transcript_invalid")
            self.assertEqual(local_namespace._probe_failure(lines[0], trace=trace),
                             "namespace_probe_transcript_invalid")

    def test_probe_diagnostic_never_grants_authority(self) -> None:
        def fail(*, diagnostics, trace=False):
            diagnostics.append("namespace_readonly_mount_unconfirmed")
            return False

        with patch.object(local_namespace.sys, "platform", "linux"), \
                patch.object(local_namespace, "_trusted_tool", return_value=True), \
                patch.object(local_namespace, "_unprivileged", return_value=True), \
                patch.object(local_namespace, "_probe", side_effect=fail):
            result = local_namespace.check()
        self.assertIn("namespace_readonly_mount_unconfirmed", result["blockers"])
        self.assertIn("namespace_witness_unconfirmed", result["blockers"])
        self.assertFalse(result["namespace_witness_verified"])
        self.assert_blocked_authority(result)

    def test_cli_no_paths_and_no_authority(self) -> None:
        with patch.object(local_namespace, "_probe") as probe, redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as error:
                main(["generated-local-check", "existing-source"])
        self.assertEqual(error.exception.code, 2)
        probe.assert_not_called()
        # Real feasibility is environment-dependent. A negative observation
        # must not be interpreted as positive native isolation evidence.
        output = io.StringIO()
        with redirect_stdout(output):
            exit_code = main(["generated-local-check"])
        result = json.loads(output.getvalue())
        self.assertIn(result["status"], {"partial", "blocked"})
        self.assertEqual(exit_code, 3 if result["status"] == "partial" else 0)
        self.assertIs(result["namespace_witness_verified"], result["status"] == "partial")
        self.assert_blocked_authority(result)

    def test_cli_partial_and_blocked_exit_codes(self) -> None:
        # Exercise both real check() result paths without depending on the
        # test runner's ability to launch a native namespace.
        for observed, expected_status, expected_exit in (
            (False, "blocked", 0), (True, "partial", 3),
        ):
            with self.subTest(status=expected_status), \
                    patch.object(local_namespace.sys, "platform", "linux"), \
                    patch.object(local_namespace, "_trusted_tool", return_value=True), \
                    patch.object(local_namespace, "_unprivileged", return_value=True), \
                    patch.object(local_namespace, "_probe", return_value=observed), \
                    redirect_stdout(io.StringIO()) as output:
                self.assertEqual(main(["generated-local-check"]), expected_exit)
                result = json.loads(output.getvalue())
                self.assertEqual(result["status"], expected_status)
                self.assertIs(result["namespace_witness_verified"], observed)
                self.assert_blocked_authority(result)


if __name__ == "__main__":
    unittest.main()

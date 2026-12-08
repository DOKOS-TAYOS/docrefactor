"""Observer parser regressions; native calibration remains mandatory in CI."""
import json
import unittest

from scripts.recovery_ci_linux_observation import verify_trace
from scripts.recovery_ci_windows_observation import AUDIT_GUID, parse_audit_setting


class RecoveryObservationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.args = ["/fixed/python", "/fixed/generated_recovery_roundtrip.py",
                     "backup", "/fixed/docrefactor-l2b-fixture", "a" * 64]

    def exec_line(self, args: list[str], pid: int = 42) -> str:
        return (f"{pid} execve({json.dumps(args[0])}, {json.dumps(args)}, "
                "0x1234 /* 12 vars */) = 0\n")

    def test_exact_arguments_and_signals(self) -> None:
        raw = self.exec_line(self.args) + "42 +++ killed by SIGKILL +++\n"
        self.assertEqual(verify_trace(raw, self.args, 137), 1)

    def test_network_and_changed_or_missing_arguments_refused(self) -> None:
        for raw in (self.exec_line(self.args) + "42 socket(0x2, 0x1, 0) = 3\n",
                    self.exec_line([*self.args[:-1], "b" * 64]),
                    "",
                    self.exec_line(self.args) + "42 execveat(0x0, 0x1, 0x2, 0x3, 0x4) = 0\n"):
            with self.subTest(raw=raw):
                with self.assertRaises(RuntimeError):
                    verify_trace(raw, self.args, 0)

    def test_only_exact_expected_child(self) -> None:
        args = [*self.args[:2], "watchdog-backup", *self.args[3:]]
        child = [*args[:2], "stall-backup", *args[3:]]
        raw = (self.exec_line(args) + self.exec_line(child, 43)
               + "43 +++ killed by SIGKILL +++\n42 +++ exited with 0 +++\n")
        self.assertEqual(verify_trace(raw, args, 0), 2)
        for unexpected in (self.exec_line(args), raw + self.exec_line(child, 44),
                           self.exec_line(args) + self.exec_line(self.args, 43)):
            with self.assertRaises(RuntimeError):
                verify_trace(unexpected, args, 0)


class WindowsAuditReportTests(unittest.TestCase):
    header = ("Machine Name,Policy Target,Subcategory,Subcategory GUID,"
              "Inclusion Setting,Exclusion Setting")

    def report(self, setting: str, suffix: str = "") -> str:
        return (self.header + (",Setting Value" if suffix else "") + "\r\n"
                + f"FIXTURE,System,Filtering Platform Connection,{AUDIT_GUID},{setting},{suffix}\r\n")

    def test_six_column_get_and_consistent_numeric_report(self) -> None:
        for value, label in enumerate(("No Auditing", "Success", "Failure", "Success and Failure")):
            with self.subTest(value=value):
                self.assertEqual(parse_audit_setting(self.report(label)), value)
                self.assertEqual(parse_audit_setting(self.report(label, "," + str(value))), value)

    def test_ambiguous_or_unrecognized_report_refused(self) -> None:
        valid = self.report("Success")
        for report in ("", self.report("Unknown"), self.report("Success", ",2"),
                       valid.replace("System,", "User,"),
                       valid.replace(AUDIT_GUID, "{00000000-0000-0000-0000-000000000000}"),
                       valid.replace("Success,", "Success,Failure"),
                       valid + valid.splitlines()[1] + "\n"):
            with self.subTest(report=report):
                with self.assertRaises(RuntimeError):
                    parse_audit_setting(report)


if __name__ == "__main__":
    unittest.main()

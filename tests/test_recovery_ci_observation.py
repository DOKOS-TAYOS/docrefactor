"""Observer parser regressions; native calibration remains mandatory in CI."""
import json
import ctypes as c
import io
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import Mock
from unittest.mock import patch

from scripts.generated_recovery_windows_probe import Native as WindowsProbeNative
from scripts.generated_recovery_windows_probe import Process as WindowsProbeProcess
from scripts.recovery_ci_linux_observation import verify_trace
from scripts.recovery_ci_windows_observation import (
    AUDIT_GUID, JobAccounting, Observer, log_anchor, parse_audit_setting, parse_event_id, parse_log_anchor,
    require_same_anchor, event_filetime, worker_event_diagnostic,
    RecordVariant, record_id, worker_queries,
)


class WindowsJobAccountingTests(unittest.TestCase):
    def observer(self, snapshots: list[tuple[int, int]]) -> Observer:
        values = iter(snapshots)
        observer = Observer.__new__(Observer)

        def account(job: int, info_class: int, buffer: int, size: int,
                    returned: object) -> bool:
            total, active = next(values)
            data = c.cast(buffer, c.POINTER(JobAccounting)).contents
            data.total, data.active = total, active
            return True

        observer.account = Mock(side_effect=account)
        observer.kill_job = Mock(return_value=True)
        observer.close = Mock(return_value=True)
        return observer

    def test_finish_accepts_only_one_inactive_process(self) -> None:
        observer = self.observer([(1, 0)])
        observer.finish(11)
        self.assertEqual(observer.account.call_count, 1)

    def test_finish_distinguishes_total_count_from_active_count(self) -> None:
        for counts, error in (((2, 0), "total_processes:2"),
                              ((1, 1), "active_processes:1")):
            observer = self.observer([counts])
            with self.assertRaisesRegex(RuntimeError, error):
                observer.finish(12)

    def test_native_launch_preserves_worker_error_if_observer_cleanup_also_fails(
        self,
    ) -> None:
        class FakeObserver:
            def before_launch(self) -> None:
                return None

            def start(self, process: WindowsProbeProcess, argv: list[str]) -> int:
                return 13

            def finish(self, job: int) -> None:
                raise RuntimeError("unexpected_worker_active_processes:1")

        native = WindowsProbeNative.__new__(WindowsProbeNative)
        native.observer = FakeObserver()

        def create_process(*args: object) -> bool:
            process = c.cast(args[-1], c.POINTER(WindowsProbeProcess)).contents
            process.process, process.thread, process.pid, process.tid = 11, 12, 21, 22
            return True

        def exit_code(handle: int, result: object) -> bool:
            c.cast(result, c.POINTER(c.c_uint32)).contents.value = 1
            return True

        native.create_process = create_process
        native.wait = lambda handle, timeout: 0
        native.exit_code = exit_code
        native.close = Mock(return_value=True)
        error_output = io.StringIO()
        with redirect_stderr(error_output), self.assertRaisesRegex(
            RuntimeError, "restricted_worker_failed"
        ) as raised:
            native.launch(None, "probe", Path("synthetic-workspace"))
        self.assertIn("Worker cleanup also failed:", raised.exception.__notes__[0])
        self.assertIn("worker cleanup also failed:", error_output.getvalue())
        self.assertEqual(native.close.call_count, 2)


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


class WindowsEventReportTests(unittest.TestCase):
    def event(self, event_id: int = 5156, record: int = 102,
              pid: str = "42", channel: str = "Security") -> str:
        return (f'<Events><Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">'
                f'<System><EventID>{event_id}</EventID><EventRecordID>{record}</EventRecordID>'
                f'<Channel>{channel}</Channel></System><EventData>'
                f'<Data Name="ProcessID">{pid}</Data></EventData></Event></Events>')

    def test_empty_container_and_matching_event(self) -> None:
        self.assertIsNone(parse_event_id("<Events />", 100, (5156,), (42,)))
        self.assertEqual(parse_event_id(self.event(), 100, (5156,), (42,)), 5156)
        self.assertEqual(parse_event_id(self.event(pid="0x2a"), 100, (5156,), (42,)), 5156)
        self.assertEqual(parse_event_id(self.event(event_id=1101), 100, (1101,)), 1101)

    def test_unexpected_report_is_not_absence(self) -> None:
        for report in ("", "error", "<Unexpected />", self.event(record=99),
                       self.event(pid="43"), self.event(event_id=5158),
                       self.event(channel="System"), self.event(pid="bad")):
            with self.subTest(report=report):
                with self.assertRaises(RuntimeError):
                    parse_event_id(report, 100, (5156,), (42,))


class WindowsLogAnchorTests(unittest.TestCase):
    def test_numeric_system_metadata_only(self) -> None:
        self.assertEqual(parse_log_anchor("9001,638000000000000000,1102\r\n"),
                         (9001, 638000000000000000, 1102))
        for report in ("", "0,1,1", "1,0,1", "1,1,65536", "1,1,1,extra",
                       "1,1,1\n2,2,2", "1,1,1 account"):
            with self.subTest(report=report):
                with self.assertRaises(RuntimeError):
                    parse_log_anchor(report)

    @patch("scripts.recovery_ci_windows_observation.system_command")
    def test_exact_record_rechecked(self, command) -> None:
        command.return_value = "9001,638000000000000000,1102"
        self.assertEqual(log_anchor(), (9001, 638000000000000000, 1102))
        self.assertEqual(log_anchor(9001), (9001, 638000000000000000, 1102))
        self.assertIn("EventRecordID=9001", command.call_args.args[-1])
        with self.assertRaises(RuntimeError):
            log_anchor(9002)

    @patch("scripts.recovery_ci_windows_observation.log_anchor")
    @patch("scripts.recovery_ci_windows_observation.oldest_record")
    def test_lost_or_reused_anchor_refused(self, oldest, lookup) -> None:
        anchor = (9001, 638000000000000000, 1102)
        oldest.return_value = 8000
        lookup.return_value = anchor
        require_same_anchor(anchor)
        lookup.return_value = (9001, anchor[1] + 1, 1102)
        with self.assertRaises(RuntimeError):
            require_same_anchor(anchor)
        oldest.return_value = 9002
        lookup.return_value = anchor
        with self.assertRaises(RuntimeError):
            require_same_anchor(anchor)


class WindowsWorkerDiagnosticTests(unittest.TestCase):
    def test_exact_timestamp_precision(self) -> None:
        self.assertEqual(event_filetime("1601-01-01T00:00:01.0000001Z"), 10_000_001)
        with self.assertRaises(RuntimeError):
            event_filetime("not-a-time")

    def test_sanitized_categories_never_expose_raw_event(self) -> None:
        stamp = "2026-12-08T12:00:00.1234567Z"
        ticks = event_filetime(stamp)
        report = ('<Events><Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event">'
                  '<System><EventID>5156</EventID><EventRecordID>102</EventRecordID>'
                  f'<TimeCreated SystemTime="{stamp}"/><Channel>Security</Channel></System>'
                  '<EventData><Data Name="ProcessID">42</Data>'
                  '<Data Name="Application">private-fixture.exe</Data>'
                  '<Data Name="SourceAddress">127.0.0.1</Data>'
                  '<Data Name="DestAddress">192.0.2.1</Data></EventData></Event></Events>')
        for start, end, expected in ((ticks + 1, ticks + 2, "before-creation"),
                                     (ticks - 1, ticks + 1, "during-lifetime"),
                                     (ticks - 2, ticks - 1, "after-exit")):
            result = worker_event_diagnostic(report, 100, (42,), {42: (start, end, "backup")})
            self.assertEqual(result, f"event=5156 mode=backup time={expected} image=other-or-unknown"
                                     " source=loopback destination=non-loopback")
        self.assertIsNone(worker_event_diagnostic("<Events/>", 100, (42,), {}))
        with self.assertRaises(RuntimeError):
            worker_event_diagnostic(report, 100, (42,), {})


class WindowsLaunchAnchorTests(unittest.TestCase):
    def test_native_record_variant_is_strict(self) -> None:
        self.assertEqual(record_id(RecordVariant(500, 0, 10), 16, 1), 500)
        for value, size, count in ((RecordVariant(0, 0, 10), 16, 1),
                                   (RecordVariant(500, 1, 10), 16, 1),
                                   (RecordVariant(500, 0, 9), 16, 1),
                                   (RecordVariant(500, 0, 10), 8, 1),
                                   (RecordVariant(500, 0, 10), 16, 2)):
            with self.assertRaises(RuntimeError):
                record_id(value, size, count)

    def test_each_pid_uses_its_own_prelaunch_record(self) -> None:
        records = {1: 100, 2: 105, 3: 105, 4: 105, 5: 105, 6: 200}
        self.assertEqual(worker_queries(set(records), records, 100),
                         [(100, (1,)), (105, (2, 3, 4)), (105, (5,)), (200, (6,))])
        for invalid in ({1: 99}, {}):
            with self.assertRaises(RuntimeError):
                worker_queries({1}, invalid, 100)
        event = WindowsEventReportTests().event(record=102, pid="42")
        self.assertEqual(parse_event_id(event, 100, (5156,), (42,)), 5156)
        with self.assertRaises(RuntimeError):
            parse_event_id(event, 105, (5156,), (42,))


if __name__ == "__main__":
    unittest.main()

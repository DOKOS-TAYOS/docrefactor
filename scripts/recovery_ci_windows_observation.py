"""Independent Windows recovery-worker observation on disposable hosted CI.

The existing controller observes OS command lines and process accounting before
resuming each restricted worker. WFP connection auditing is scoped in time;
only queries for the recorded worker PIDs are issued, and only counts leave the
observer. No packet capture, payload, external connection or product authority.
"""
from __future__ import annotations

from contextlib import ExitStack
import csv
from datetime import datetime
import ipaddress
import ctypes as c
from ctypes import wintypes as w
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

AUDIT_GUID = "{0CCE9226-69AE-11D9-BED3-505054503030}"
SUBCATEGORY = "/subcategory:" + AUDIT_GUID
SCRIPT = Path(__file__).with_name("generated_recovery_windows_roundtrip.py").resolve()
CONTROL = Path(__file__).resolve()
MAX_PROCESSES = 512
EVENTS = (5154, 5155, 5156, 5157, 5158, 5159)
LOSS_EVENTS = (1101, 1102, 1104, 1108)
EVENT_NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"


def require(condition: bool, code: str) -> None:
    if not condition:
        raise RuntimeError(code)


def hosted_ci() -> None:
    require(sys.platform == "win32" and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("RUNNER_ENVIRONMENT") == "github-hosted"
            and os.environ.get("DOCREFACTOR_L2_OBSERVE") == "1", "observer_hosted_ci_only")


def system_command(name: str, *args: str) -> str:
    exe = Path(os.environ["SystemRoot"]) / "System32" / (name + ".exe")
    try:
        result = subprocess.run([str(exe), *args], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        raise RuntimeError("native_observer_command_failed") from None
    require(result.returncode == 0 and len(result.stdout) <= 1024 * 1024,
            "native_observer_command_failed")
    return result.stdout.decode("utf-8-sig", errors="replace")


def parse_audit_setting(report: str) -> int:
    # auditpol /get /r normally has six columns, unlike the policy backup
    # CSV. Only accept the known English system-policy report on hosted CI.
    rows = list(csv.reader(io.StringIO(report)))
    header = ["Machine Name", "Policy Target", "Subcategory", "Subcategory GUID",
              "Inclusion Setting", "Exclusion Setting"]
    require(len(rows) == 2 and rows[0] in (header, header + ["Setting Value"]),
            "audit_setting_unconfirmed")
    row = rows[1]
    require(len(row) == len(rows[0]) and row[1] == "System"
            and row[3].strip().lower() == AUDIT_GUID.lower() and not row[5].strip(),
            "audit_setting_unconfirmed")
    values = {"No Auditing": 0, "Success": 1, "Failure": 2, "Success and Failure": 3}
    require(row[4] in values, "audit_setting_unconfirmed")
    value = values[row[4]]
    require(len(row) == 6 or row[6] == str(value), "audit_setting_unconfirmed")
    return value


def audit_setting() -> int:
    return parse_audit_setting(system_command("auditpol", "/get", SUBCATEGORY, "/r"))


def set_audit(value: int) -> None:
    system_command("auditpol", "/set", SUBCATEGORY,
                   "/success:" + ("enable" if value & 1 else "disable"),
                   "/failure:" + ("enable" if value & 2 else "disable"))
    require(audit_setting() == value, "audit_setting_changed")


def oldest_record() -> int:
    text = system_command("wevtutil", "gli", "Security")
    oldest = re.search(r"(?mi)^\s*oldestRecordNumber:\s*(\d+)\s*$", text)
    count = re.search(r"(?mi)^\s*numberOfLogRecords:\s*(\d+)\s*$", text)
    require(oldest is not None and count is not None
            and int(oldest[1]) > 0 and int(count[1]) > 0, "audit_log_bounds_unconfirmed")
    return int(oldest[1])


def parse_log_anchor(report: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"([0-9]{1,20}),([0-9]{1,19}),([0-9]{1,5})", report.strip())
    require(match is not None, "audit_log_anchor_invalid")
    record, ticks, event_id = (int(value) for value in match.groups())
    require(0 < record < 2**64 and 0 < ticks <= 3155378975999999999
            and 0 <= event_id <= 65535, "audit_log_anchor_invalid")
    return record, ticks, event_id


def log_anchor(record: int | None = None) -> tuple[int, int, int]:
    # The number of retained records is not a reliable last-record ID.
    # Get only system metadata, never render the unrelated event message,
    # account identifiers, or payload. No query accepts caller-supplied text.
    require(record is None or 0 < record < 2**64, "audit_log_anchor_invalid")
    filter_arg = "" if record is None else f" -FilterXPath '*[System[EventRecordID={record}]]'"
    command = ("$ErrorActionPreference='Stop'; "
               "$event=Get-WinEvent -LogName Security -MaxEvents 1" + filter_arg
               + "; if ($null -eq $event.RecordId -or $null -eq $event.TimeCreated) "
               "{ throw 'audit_log_anchor_invalid' }; "
               "'{0},{1},{2}' -f $event.RecordId,$event.TimeCreated.ToUniversalTime().Ticks,$event.Id")
    result = parse_log_anchor(system_command("WindowsPowerShell/v1.0/powershell",
                                             "-NoLogo", "-NoProfile", "-NonInteractive",
                                             "-Command", command))
    require(record is None or result[0] == record, "audit_log_anchor_invalid")
    return result


def require_same_anchor(anchor: tuple[int, int, int]) -> None:
    require(oldest_record() <= anchor[0] and log_anchor(anchor[0]) == anchor,
            "audit_log_anchor_lost_or_changed")


def parse_event_id(report: str, after: int, events: tuple[int, ...],
                   pids: tuple[int, ...] = ()) -> int | None:
    # Parse only the bounded one-record result from wevtutil /e:Events.
    # An empty XML container is not an event; malformed or unexpected
    # responses are not proof of absence. Never print raw event contents.
    try:
        root = ET.fromstring(report)
        require(root.tag == "Events" and not (root.text or "").strip()
                and len(root) <= 1, "audit_query_response_invalid")
        if not len(root):
            return None
        event = root[0]
        require(event.tag == EVENT_NS + "Event"
                and not (event.tail or "").strip(), "audit_query_response_invalid")
        system = event.find(EVENT_NS + "System")
        require(system is not None, "audit_query_response_invalid")
        event_id = int(system.findtext(EVENT_NS + "EventID", ""))
        record = int(system.findtext(EVENT_NS + "EventRecordID", ""))
        require(event_id in events and record > after
                and system.findtext(EVENT_NS + "Channel") == "Security",
                "audit_query_response_invalid")
        if pids:
            data = event.find(EVENT_NS + "EventData")
            require(data is not None, "audit_query_response_invalid")
            observed = [int(value.text, 16 if value.text.lower().startswith("0x") else 10)
                        for value in data.findall(EVENT_NS + "Data")
                        if value.get("Name") in ("ProcessID", "ProcessId") and value.text]
            require(len(observed) == 1 and observed[0] in pids,
                    "audit_query_response_invalid")
        return event_id
    except (ET.ParseError, ValueError, TypeError):
        raise RuntimeError("audit_query_response_invalid") from None


def event_report(after: int, events: tuple[int, ...], pids: tuple[int, ...] = ()) -> str:
    require(len(pids) <= 3 and all(0 < pid < 2**32 for pid in pids), "audit_query_limit")
    ids = " or ".join("EventID=" + str(event) for event in events)
    query = f"*[System[({ids}) and EventRecordID>{after}]"
    if pids:
        values = []
        for pid in pids:
            for field in ("ProcessID", "ProcessId"):
                for value in (str(pid), hex(pid)):
                    values.append(f"Data[@Name='{field}']='{value}'")
        query += " and EventData[" + " or ".join(values) + "]"
    query += "]"
    return system_command("wevtutil", "qe", "Security", "/q:" + query,
                          "/c:1", "/rd:true", "/f:xml", "/e:Events", "/uni:false")


def matching_event(after: int, events: tuple[int, ...], pids: tuple[int, ...] = ()) -> int | None:
    return parse_event_id(event_report(after, events, pids), after, events, pids)


def event_filetime(value: str) -> int:
    # Preserve 100-ns precision; datetime alone truncates the seventh digit.
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,7}))?Z", value)
    require(match is not None, "audit_event_time_invalid")
    try:
        delta = datetime.fromisoformat(match[1]) - datetime(1601, 1, 1)
    except ValueError:
        raise RuntimeError("audit_event_time_invalid") from None
    ticks = (delta.days * 86400 + delta.seconds) * 10_000_000 + int((match[2] or "").ljust(7, "0"))
    require(ticks > 0, "audit_event_time_invalid")
    return ticks


def address_class(value: str) -> str:
    # Report only a coarse category; never emit the address or port.
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return "absent-or-unknown"
    if address.is_loopback:
        return "loopback"
    if address.is_unspecified:
        return "unspecified"
    return "non-loopback"


def worker_event_diagnostic(report: str, after: int, pids: tuple[int, ...],
                            lifetimes: dict[int, tuple[int, int, str]]) -> str | None:
    event_id = parse_event_id(report, after, EVENTS, pids)
    if event_id is None:
        return None
    event = ET.fromstring(report)[0]
    system = event.find(EVENT_NS + "System")
    created = system.find(EVENT_NS + "TimeCreated")
    require(created is not None, "audit_event_time_invalid")
    timestamp = event_filetime(created.get("SystemTime", ""))
    fields = {item.get("Name"): item.text or "" for item in
              event.find(EVENT_NS + "EventData").findall(EVENT_NS + "Data")}
    value = fields.get("ProcessID", fields.get("ProcessId", ""))
    pid = int(value, 16 if value.lower().startswith("0x") else 10)
    require(pid in lifetimes, "audit_event_process_unconfirmed")
    start, end, mode = lifetimes[pid]
    require(0 < start <= end and re.fullmatch(r"[a-z][a-z-]{0,63}", mode) is not None,
            "audit_event_process_unconfirmed")
    relation = "before-creation" if timestamp < start else (
        "after-exit" if timestamp > end else "during-lifetime")
    image = fields.get("Application", "").replace("/", "\\").rsplit("\\", 1)[-1]
    image_class = ("python-name-match" if image.casefold() == Path(sys.executable).name.casefold()
                   else "other-or-unknown")
    source = address_class(fields.get("SourceAddress", ""))
    destination = address_class(fields.get("DestAddress", ""))
    return (f"event={event_id} mode={mode} time={relation} image={image_class}"
            f" source={source} destination={destination}")


def has_event(after: int, events: tuple[int, ...], pids: tuple[int, ...] = ()) -> bool:
    return matching_event(after, events, pids) is not None


def require_loss_free(after: int) -> None:
    event = matching_event(after, LOSS_EVENTS)
    require(event is None, "audit_loss_or_reset_observed_" + str(event))


class UnicodeString(c.Structure):
    _fields_ = [("length", w.USHORT), ("maximum_length", w.USHORT), ("buffer", c.c_void_p)]


class JobAccounting(c.Structure):
    _fields_ = [(name, c.c_longlong) for name in
                ("user", "kernel", "period_user", "period_kernel")] + [
                    (name, w.DWORD) for name in ("faults", "total", "active", "terminated")]


def bind(lib, name, args, result=w.BOOL):
    fn = getattr(lib, name)
    fn.argtypes, fn.restype = args, result
    return fn


class RecordVariant(c.Structure):
    # EVT_VARIANT union (8 bytes), Count, Type. Only UInt64 is admitted.
    _fields_ = [("value", c.c_uint64), ("count", c.c_uint32), ("kind", c.c_uint32)]


def record_id(value: RecordVariant, used: int, properties: int) -> int:
    require(used == c.sizeof(RecordVariant) and properties == 1
            and value.kind == 10 and value.count == 0 and value.value > 0,
            "audit_launch_anchor_invalid")
    return value.value


class NativeRecordReader:
    """Read only EventRecordID of the latest actual Security record."""

    def __init__(self) -> None:
        api = c.WinDLL("wevtapi", use_last_error=True)
        handle, pointer = w.HANDLE, c.c_void_p
        self.query = bind(api, "EvtQuery", [handle, w.LPCWSTR, w.LPCWSTR, w.DWORD], handle)
        self.next = bind(api, "EvtNext", [handle, w.DWORD, c.POINTER(handle), w.DWORD,
                                        w.DWORD, c.POINTER(w.DWORD)])
        self.context = bind(api, "EvtCreateRenderContext",
                            [w.DWORD, c.POINTER(w.LPCWSTR), w.DWORD], handle)
        self.render = bind(api, "EvtRender", [handle, handle, w.DWORD, w.DWORD, pointer,
                                            c.POINTER(w.DWORD), c.POINTER(w.DWORD)])
        self.close = bind(api, "EvtClose", [handle])

    def release(self, handle: int) -> None:
        require(bool(self.close(handle)), "audit_launch_anchor_close_failed")

    def latest(self) -> int:
        with ExitStack() as stack:
            # EvtQueryChannelPath | EvtQueryReverseDirection; no event XML
            # or unrelated event data is rendered or retained.
            query = self.query(None, "Security", "*", 0x201)
            require(bool(query), "audit_launch_anchor_unavailable")
            stack.callback(self.release, query)
            event, count = w.HANDLE(), w.DWORD()
            require(bool(self.next(query, 1, c.byref(event), 2000, 0, c.byref(count)))
                    and count.value == 1 and bool(event.value),
                    "audit_launch_anchor_unavailable")
            stack.callback(self.release, event)
            paths = (w.LPCWSTR * 1)("Event/System/EventRecordID")
            context = self.context(1, paths, 0)  # EvtRenderContextValues
            require(bool(context), "audit_launch_anchor_unavailable")
            stack.callback(self.release, context)
            value, used, properties = RecordVariant(), w.DWORD(), w.DWORD()
            require(bool(self.render(context, event, 0, c.sizeof(value), c.byref(value),
                                     c.byref(used), c.byref(properties))),
                    "audit_launch_anchor_unavailable")
            return record_id(value, used.value, properties.value)


def worker_queries(pids: set[int], records: dict[int, int],
                   start: int) -> list[tuple[int, tuple[int, ...]]]:
    require(pids <= records.keys() and all(start <= records[pid] < 2**64 for pid in pids),
            "audit_launch_anchor_invalid")
    groups: dict[int, list[int]] = {}
    for pid in sorted(pids):
        groups.setdefault(records[pid], []).append(pid)
    return [(after, tuple(group[offset:offset + 3]))
            for after, group in sorted(groups.items()) for offset in range(0, len(group), 3)]


class Observer:
    def __init__(self) -> None:
        hosted_ci()
        kernel, nt = c.WinDLL("kernel32", use_last_error=True), c.WinDLL("ntdll")
        pointer = c.c_void_p
        self.query = bind(nt, "NtQueryInformationProcess",
                          [w.HANDLE, w.ULONG, pointer, w.ULONG, c.POINTER(w.ULONG)], c.c_long)
        self.create_job = bind(kernel, "CreateJobObjectW", [pointer, w.LPCWSTR], w.HANDLE)
        self.assign = bind(kernel, "AssignProcessToJobObject", [w.HANDLE, w.HANDLE])
        self.account = bind(kernel, "QueryInformationJobObject",
                            [w.HANDLE, c.c_int, pointer, w.DWORD, c.POINTER(w.DWORD)])
        self.kill_job = bind(kernel, "TerminateJobObject", [w.HANDLE, w.UINT])
        self.close = bind(kernel, "CloseHandle", [w.HANDLE])
        self.current_process = bind(kernel, "GetCurrentProcess", [], w.HANDLE)
        self.duplicate = bind(kernel, "DuplicateHandle",
                              [w.HANDLE, w.HANDLE, w.HANDLE, c.POINTER(w.HANDLE),
                               w.DWORD, w.BOOL, w.DWORD])
        self.process_handles: list[int] = []
        self.worker_handles: dict[int, tuple[int, str]] = {}
        self.process_times = bind(kernel, "GetProcessTimes",
                                  [w.HANDLE, *([c.POINTER(w.FILETIME)] * 4)])
        self.resume = bind(kernel, "ResumeThread", [w.HANDLE], w.DWORD)
        self.pids: set[int] = set()
        self.controls: set[int] = set()
        self.launches = 0
        self.record_reader = NativeRecordReader()
        self.launch_records: dict[int, int] = {}
        self.pending_record: int | None = None

    def __enter__(self):
        # The existing hosted-runner controller alone may change this one
        # audit subcategory. No privilege is enabled or assigned by this code.
        self.prior = audit_setting()
        try:
            if self.prior != 3:
                set_audit(3)
            self.anchor = log_anchor()
            self.start_record = self.anchor[0]
            self.last_launch_record = self.start_record
            require_same_anchor(self.anchor)
        except BaseException:
            if self.prior != 3:
                set_audit(self.prior)
            raise
        return self

    def command_line(self, process: int) -> str:
        needed = w.ULONG()
        # ProcessCommandLineInformation is checked for availability on this
        # native runner. Unsupported query semantics are a blocker.
        self.query(process, 60, None, 0, c.byref(needed))
        require(c.sizeof(UnicodeString) <= needed.value <= 65536, "command_line_size")
        raw = c.create_string_buffer(needed.value)
        require(self.query(process, 60, raw, len(raw), c.byref(needed)) == 0,
                "command_line_unavailable")
        value = c.cast(raw, c.POINTER(UnicodeString)).contents
        start = c.addressof(raw)
        require(value.buffer is not None and value.length > 0 and value.length % 2 == 0
                and value.length <= value.maximum_length
                and start <= value.buffer <= start + len(raw) - value.length,
                "command_line_bounds")
        return c.wstring_at(value.buffer, value.length // 2)

    def before_launch(self) -> None:
        # Called immediately BEFORE CreateProcessAsUser. Never use a record
        # captured after creation, which could exclude early worker events.
        require(self.pending_record is None, "audit_launch_anchor_pending")
        record = self.record_reader.latest()
        require(self.last_launch_record <= record < 2**64, "audit_launch_anchor_invalid")
        self.last_launch_record = record
        self.pending_record = record

    def start(self, process, argv: list[str]) -> int:
        require(self.pending_record is not None, "audit_launch_anchor_missing")
        launch_record = self.pending_record
        self.pending_record = None
        require(4 <= len(argv) <= 6 and argv[0] == sys.executable
                and all(re.fullmatch(r"[0-9a-f]{64}", arg) for arg in argv[4:])
                and re.fullmatch(r"[a-z][a-z-]{0,63}", argv[2]) is not None,
                "observed_arguments_invalid")
        script = Path(argv[1]).resolve()
        workspace = Path(argv[3])
        require(workspace.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
                and workspace.name.startswith("docrefactor-l2b-win-"), "observed_workspace_invalid")
        control = script == CONTROL and argv[2] == "loopback-control" and len(argv) == 4
        require(control or script == SCRIPT, "observed_script_invalid")
        require(self.command_line(process.process) == subprocess.list2cmdline(argv),
                "observed_command_line_mismatch")
        pid = process.pid
        require(self.launches < MAX_PROCESSES, "observed_process_limit")
        require(pid > 0 and pid not in self.pids and pid not in self.controls,
                "observed_process_identity_ambiguous")
        job = self.create_job(None, None)
        require(bool(job), "observer_job_unavailable")
        try:
            require(bool(self.assign(job, process.process)), "observer_job_assignment_failed")
            # Retain a non-inheritable duplicate until the last PID-filtered
            # audit query. Windows may reuse a PID once the process object
            # is freed; the launcher closes its own handle after each exit.
            # PROCESS_QUERY_LIMITED_INFORMATION only, no extra privileges.
            retained = w.HANDLE()
            current = self.current_process()
            require(bool(self.duplicate(current, process.process, current,
                                        c.byref(retained), 0x1000, False, 0))
                    and bool(retained.value), "observer_process_handle_unavailable")
            self.process_handles.append(retained.value)
            if not control:
                self.worker_handles[pid] = (retained.value, argv[2])
            (self.controls if control else self.pids).add(pid)
            self.launch_records[pid] = launch_record
            self.launches += 1
            require(self.resume(process.thread) == 1, "observed_worker_resume_failed")
            return job
        except BaseException:
            self.kill_job(job, 90)
            self.close(job)
            raise

    def job_accounting(self, job: int) -> JobAccounting:
        data = JobAccounting()
        require(bool(self.account(job, 1, c.byref(data), c.sizeof(data), None)),
                "observer_job_accounting_failed")
        return data

    def finish(self, job: int) -> None:
        try:
            data = self.job_accounting(job)
            if data.total != 1:
                raise RuntimeError(f"unexpected_worker_total_processes:{data.total}")
            if data.active != 0:
                raise RuntimeError(f"unexpected_worker_active_processes:{data.active}")
        finally:
            # Only the unnamed job created for this observed worker.
            self.kill_job(job, 90)
            self.close(job)

    def worker_lifetimes(self) -> dict[int, tuple[int, int, str]]:
        require(set(self.worker_handles) == self.pids, "audit_event_process_unconfirmed")
        result = {}
        for pid, (handle, mode) in self.worker_handles.items():
            created, exited, kernel, user = (w.FILETIME() for _ in range(4))
            require(bool(self.process_times(handle, c.byref(created), c.byref(exited),
                                            c.byref(kernel), c.byref(user))),
                    "audit_event_process_unconfirmed")
            start = (created.dwHighDateTime << 32) | created.dwLowDateTime
            end = (exited.dwHighDateTime << 32) | exited.dwLowDateTime
            require(0 < start <= end, "audit_event_process_unconfirmed")
            result[pid] = (start, end, mode)
        return result

    def verify(self) -> None:
        require(self.pids and len(self.controls) == 2
                and len(self.process_handles) == self.launches == len(self.pids) + len(self.controls)
                and set(self.launch_records) == self.pids | self.controls
                and self.pending_record is None
                and all(self.start_record <= record <= self.last_launch_record
                        for record in self.launch_records.values())
                and audit_setting() == 3,
                "audit_control_unconfirmed")
        # Both endpoints of the observation window have a local positive
        # control; allow bounded delivery delay without exposing records.
        for pid in sorted(self.controls):
            after = self.launch_records[pid]
            for _ in range(10):
                if has_event(after, (5156,), (pid,)):
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("audit_connection_control_missing")
            require(has_event(after, (5158,), (pid,)), "audit_bind_control_missing")
        require_same_anchor(self.anchor)
        require_loss_free(self.start_record)
        pids = sorted(self.pids)
        for after, selected in worker_queries(self.pids, self.launch_records, self.start_record):
            report = event_report(after, EVENTS, selected)
            if parse_event_id(report, after, EVENTS, selected) is not None:
                diagnostic = worker_event_diagnostic(report, after, selected,
                                                     self.worker_lifetimes())
                print("L2b Windows WFP refusal category: " + str(diagnostic), file=sys.stderr)
                # No event is waived, even if its timestamp is outside the
                # observed process lifetime. Attribution must be investigated.
                raise RuntimeError("worker_network_event_observed")
        require(audit_setting() == 3, "audit_window_changed")
        require_loss_free(self.start_record)
        require_same_anchor(self.anchor)
        print("L2b Windows independent command lines and process accounting verified: " + str(len(pids)))
        print("L2b Windows independent WFP connection observation calibrated; no worker events observed")

    def __exit__(self, kind, value, traceback):
        try:
            if kind is None:
                self.verify()
        finally:
            try:
                if self.prior != 3:
                    set_audit(self.prior)
                else:
                    require(audit_setting() == self.prior, "audit_setting_changed")
            finally:
                closed = [bool(self.close(handle)) for handle in self.process_handles]
                self.process_handles.clear()
                require(all(closed), "observer_process_handle_close_failed")
            print("L2b Windows prior audit setting restored and verified")
        return False


def loopback_control() -> int:
    hosted_ci()
    require(len(sys.argv) == 3 and sys.argv[1] == "loopback-control",
            "control_invocation_invalid")
    root = Path(sys.argv[2])
    require(root.parent == Path(os.environ["RUNNER_TEMP"]).resolve()
            and root.name.startswith("docrefactor-l2b-win-"), "control_scope_invalid")
    # Positive control only. No bytes sent, no external addresses or DNS.
    import socket

    with socket.socket() as server, socket.socket() as client:
        server.settimeout(3)
        client.settimeout(3)
        server.bind(("127.0.0.1", 0))
        server.listen(1)
        client.connect(server.getsockname())
        accepted, _ = server.accept()
        accepted.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(loopback_control())
    except (OSError, ValueError, RuntimeError, KeyError):
        print("L2b Windows loopback observation control refused", file=sys.stderr)
        raise SystemExit(90) from None

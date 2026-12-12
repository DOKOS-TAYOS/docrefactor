"""Local trace evidence tests, including a native observer calibration."""
from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docrefactor import local_namespace as namespace, local_observation as observation


def quoted(value: str) -> str:
    return '"' + "".join("\\x%02x" % byte for byte in os.fsencode(value)) + '"'


def trace(argv: list[str], *, control: str = "") -> bytes:
    arguments = ", ".join(quoted(arg) for arg in argv)
    return (f"123 execve({quoted(argv[0])}, [{arguments}], "
            "0x1234 /* 2 vars */) = 0\n"
            + control + "123 +++ exited with 0 +++\n").encode("ascii")


class LocalObservationTests(unittest.TestCase):
    def test_exact_arguments_pid_and_exit(self) -> None:
        argv = ["/usr/bin/python3", "-I", "-S", "-c", "pass\n# fictional"]
        raw = trace(argv)
        self.assertTrue(observation.verify_trace(raw, argv))
        for changed in (
            raw[:-1], raw.replace(b"123 +++", b"124 +++"),
            raw.replace(b"exited with 0", b"exited with 1"),
            raw.replace(b"execve(", b"execveat("),
            raw.replace(b" = 0", b" = -1", 1),
            raw + b"123 +++ exited with 0 +++\n",
            raw.replace(b"\\x70\\x61\\x73\\x73", b"\\x70\\x61..."),
            b"x" * (observation.MAX_TRACE + 1),
        ):
            with self.subTest(changed=changed[:100]):
                self.assertFalse(observation.verify_trace(changed, argv))
        self.assertFalse(observation.verify_trace(raw, [*argv, "extra"]))

    def test_exact_sigkill_is_a_separate_fault_witness(self) -> None:
        argv = ["/usr/bin/python3", "-c", "pass"]
        raw = trace(argv).replace(b"exited with 0", b"killed by SIGKILL")
        self.assertTrue(observation.verify_trace(raw, argv, interrupted=True))
        self.assertFalse(observation.verify_trace(raw, argv))
        self.assertFalse(observation.verify_trace(trace(argv), argv, interrupted=True))
        self.assertFalse(observation.verify_trace(raw, argv, calibration=True, interrupted=True))
        for changed in (
            raw[:-1], raw.replace(b"SIGKILL", b"SIGTERM"),
            raw.replace(b"123 +++", b"124 +++"),
            raw.replace(b"123 +++", b"123 socket(0x1, 0x1, 0) = 0x3\n123 +++"),
        ):
            self.assertFalse(observation.verify_trace(changed, argv, interrupted=True))
        self.assertFalse(observation.verify_trace(raw, [*argv, "extra"], interrupted=True))

    def test_calibration_rejects_network_and_other_calls_in_worker(self) -> None:
        argv = ["/usr/bin/python3", "-c", observation.CONTROL]
        control = "123 socket(0x1, 0x80001, 0) = 0x3\n"
        raw = trace(argv, control=control)
        self.assertTrue(observation.verify_trace(raw, argv, calibration=True))
        self.assertFalse(observation.verify_trace(raw, argv))
        for call in (
            "", control.replace("0x1,", "0x2,"), control.replace("0x3", "-1"),
            control.replace("123 socket", "124 socket"),
            control + "123 connect(0x3, 0x1234, 0x10) = 0\n",
            control + "123 sendto(0x3, 0x1234, 0x1, 0, 0, 0) = 0x1\n",
        ):
            self.assertFalse(observation.verify_trace(trace(argv, control=call), argv,
                                                      calibration=True))

    @unittest.skipUnless(sys.platform == "linux", "Linux descriptor witness only")
    def test_private_trace_identity_and_bounds(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trace"
            path.write_bytes(b"fictional trace\n")
            path.chmod(0o600)
            expected = path.stat()
            self.assertEqual(observation.read_trace(path, expected), b"fictional trace\n")
            path.chmod(0o644)
            with self.assertRaises(ValueError):
                observation.read_trace(path, expected)
            path.chmod(0o600)
            other = path.with_name("other")
            other.write_bytes(b"fictional trace\n")
            other.chmod(0o600)
            os.replace(other, path)
            with self.assertRaises(ValueError):
                observation.read_trace(path, expected)

    @unittest.skipUnless(sys.platform == "linux", "Linux strace only")
    def test_native_sigkill_observation(self) -> None:
        if not namespace._trusted_tool(namespace.STRACE) or not namespace._unprivileged():
            self.skipTest("trusted strace or non-elevated caller unavailable")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "trace"
            path.touch(mode=0o600, exist_ok=False)
            path.chmod(0o600)
            expected = path.stat()
            argv = [sys.executable, "-I", "-S", "-c",
                    "import os,signal; os.kill(os.getpid(),signal.SIGKILL)"]
            result = subprocess.run(
                [namespace.STRACE, *observation.TRACE_FLAGS, "-o", str(path), *argv],
                env=namespace.ENV, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, timeout=15)
            self.assertEqual(result.returncode, -signal.SIGKILL)
            raw = observation.read_trace(path, expected)
            self.assertTrue(observation.verify_trace(raw, argv, interrupted=True))
            self.assertFalse(observation.verify_trace(raw, argv))

    @unittest.skipUnless(sys.platform == "linux", "Linux strace only")
    def test_native_observer_calibration_and_negative_control(self) -> None:
        if not namespace._trusted_tool(namespace.STRACE) or not namespace._unprivileged():
            self.skipTest("trusted strace or non-elevated caller unavailable")
        with tempfile.TemporaryDirectory() as temp:
            # ctypes can import sysconfig and consult NSS if HOME is absent.
            # Exercise the real import under the same fixed environment as
            # the recovery worker, without accepting any extra syscalls.
            cases = (("pass", False), ("import ctypes", False),
                     (observation.CONTROL, True))
            for index, (code, calibration) in enumerate(cases):
                with self.subTest(code=code):
                    path = Path(temp) / f"trace-{index}"
                    path.touch(mode=0o600, exist_ok=False)
                    path.chmod(0o600)
                    expected = path.stat()
                    argv = [sys.executable, "-I", "-S", "-c", code]
                    result = subprocess.run(
                        [namespace.STRACE, *observation.TRACE_FLAGS, "-o", str(path), *argv],
                        env=namespace.ENV, stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
                    )
                    self.assertEqual(result.returncode, 0)
                    raw = observation.read_trace(path, expected)
                    self.assertTrue(observation.verify_trace(raw, argv, calibration=calibration))
                    self.assertFalse(observation.verify_trace(raw, argv, calibration=not calibration))


if __name__ == "__main__":
    unittest.main()

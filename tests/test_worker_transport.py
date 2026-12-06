"""Real synthetic child-process pipe, output and deadline regression tests."""

from __future__ import annotations

import os
import sys
import time
import unittest

from docrefactor.core import AuditError
from docrefactor.worker_transport import bounded_worker


class WorkerTransportTests(unittest.TestCase):
    def child(self, script: str, raw: bytes = b"", *, cap: int = 1024**2,
              timeout: float = 10) -> bytes:
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")
               if key in os.environ}
        return bounded_worker([sys.executable, "-I", "-B", "-c", script], raw, env,
                              max_output=cap, timeout=timeout)

    def test_full_duplex_and_exact_output_limit(self) -> None:
        data = b"x" * (1024**2)
        # Fill stdout first, then consume stdin. A sequential pipe driver
        # deadlocks; the bounded full-duplex transport must finish.
        script = ("import sys; sys.stdout.buffer.write(b'y'*1048576); "
                  "sys.stdout.buffer.flush(); assert len(sys.stdin.buffer.read())==1048576")
        self.assertEqual(self.child(script, data), b"y" * len(data))
        self.assertEqual(self.child("import sys; sys.stdin.buffer.read()", cap=0), b"")

    def test_excess_output_is_rejected_without_waiting_for_child(self) -> None:
        script = ("import sys,time; sys.stdout.buffer.write(b'x'*1048576); "
                  "sys.stdout.buffer.flush(); time.sleep(20)")
        start = time.monotonic()
        with self.assertRaisesRegex(AuditError, "^extraction_worker_failed$"):
            self.child(script, cap=4096, timeout=10)
        self.assertLess(time.monotonic() - start, 10)

    def test_blocked_input_and_silent_child_timeout(self) -> None:
        start = time.monotonic()
        with self.assertRaisesRegex(AuditError, "^extraction_timeout$"):
            self.child("import time; time.sleep(20)", b"x" * 1024**2, timeout=0.5)
        self.assertLess(time.monotonic() - start, 8)

    def test_nonzero_exit_and_incomplete_input(self) -> None:
        with self.assertRaisesRegex(AuditError, "^extraction_worker_failed$"):
            self.child("raise SystemExit(7)")
        with self.assertRaisesRegex(AuditError, "^extraction_worker_failed$"):
            self.child("pass", b"x" * 1024**2)

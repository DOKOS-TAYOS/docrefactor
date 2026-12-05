"""Synthetic kernel isolation admission and actual Linux syscall probes."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.extraction import run_worker
from docrefactor.linux_text_isolation import PROFILE, platform_supported


class IsolationAdmissionTests(unittest.TestCase):
    def test_explicit_profile_no_fallback(self) -> None:
        with patch("docrefactor.extraction.bounded_worker") as child:
            for adapter, profile in (("pdf", PROFILE), ("text", "unknown")):
                with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                    run_worker(b"synthetic", adapter, isolation=profile)
            with patch("docrefactor.extraction.platform_supported", return_value=False):
                with self.assertRaisesRegex(AuditError, "text_isolation_platform_unsupported"):
                    run_worker(b"synthetic", "text", isolation=PROFILE)
            child.assert_not_called()
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.bounded_worker", side_effect=AuditError("extraction_worker_failed")) as child:
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                run_worker(b"synthetic", "text", isolation=PROFILE)
            self.assertEqual(child.call_count, 1)
            self.assertIn("docrefactor.isolated_text_worker", child.call_args.args[0])


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_ISOLATION") == "1",
                     "explicit mandatory Linux isolation CI profile")
class LinuxKernelIsolationTests(unittest.TestCase):
    def test_actual_worker_matches_baseline(self) -> None:
        self.assertTrue(platform_supported())
        self.assertNotEqual(os.geteuid(), 0)
        for adapter, raw in (
            ("text", b"\xef\xbb\xbfpassword=fictional\nsynthetic@example.invalid"),
            ("markdown", b"[fixture](a.txt)\n" * 130),
            ("text", "Contraseña: ficción".encode()),
            ("text", b""),
        ):
            with self.subTest(adapter=adapter, length=len(raw)):
                self.assertEqual(run_worker(raw, adapter, isolation=PROFILE), run_worker(raw, adapter))
        for raw in (b"\xff", b"\x00"):
            with self.assertRaisesRegex(AuditError, "unsupported_"):
                run_worker(raw, "text", isolation=PROFILE)

    def test_kernel_denies_files_sockets_processes_without_audit_hook(self) -> None:
        # Probe a temporary synthetic canary. No live source is provided.
        script = """
import errno, os, socket, sys
from docrefactor.linux_text_isolation import confine
from docrefactor.text_worker import restrict_resources
path = sys.argv[1]
assert open(path, 'rb').read() == b'fictional'
restrict_resources()
abi = confine()
assert abi >= 3
def blocked(operation):
    try:
        operation()
    except OSError as exc:
        assert exc.errno in (errno.EPERM, errno.EACCES), exc.errno
        return
    raise AssertionError('kernel_operation_not_blocked')
blocked(lambda: os.open(path, os.O_RDONLY))
blocked(lambda: os.open(path, os.O_WRONLY))
blocked(lambda: os.stat(path))
blocked(lambda: os.listdir('.'))
blocked(lambda: socket.socket())
blocked(lambda: os.kill(os.getpid(), 0))
def fork():
    pid = os.fork()
    if pid == 0:
        os._exit(8)
    os.waitpid(pid, 0)
blocked(fork)
print('kernel_isolation_probe_passed abi=' + str(abi))
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional-canary.txt"
            path.write_bytes(b"fictional")
            proc = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(path)],
                                  input=b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  check=False, timeout=15, env={})
            self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))
            self.assertIn(b"kernel_isolation_probe_passed abi=", proc.stdout)
            self.assertEqual(path.read_bytes(), b"fictional")

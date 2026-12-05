"""Bounded stdin/stdout transport for the trusted local parser worker.

This limits parent-side memory and direct child lifetime. It is not a
sandbox, a process-tree containment mechanism or a native-code trust boundary.
"""

from __future__ import annotations

import subprocess
import threading
import time

from .core import AuditError

CHUNK = 64 * 1024
CLEANUP_SECONDS = 2


def bounded_worker(command: list[str], raw: bytes, env: dict[str, str], *,
                   max_output: int, timeout: float) -> bytes:
    """Drain stdout while sending input, retaining at most max_output+1 bytes."""
    deadline = time.monotonic() + timeout
    try:
        process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=env, bufsize=0,
        )
    except OSError as exc:
        raise AuditError("extraction_worker_failed") from exc
    assert process.stdin is not None and process.stdout is not None
    stdin, stdout = process.stdin, process.stdout
    output = bytearray()
    errors: list[str] = []
    ready = threading.Event()

    def write_input() -> None:
        try:
            with stdin:
                remaining = memoryview(raw)
                while remaining:
                    written = stdin.write(remaining[:CHUNK])
                    if not written:
                        raise OSError("worker_input_incomplete")
                    remaining = remaining[written:]
        except (OSError, ValueError):
            errors.append("input")
            ready.set()

    def read_output() -> None:
        try:
            with stdout:
                while len(output) <= max_output:
                    block = stdout.read(min(CHUNK, max_output + 1 - len(output)))
                    if not block:
                        break
                    output.extend(block)
                    if len(output) > max_output:
                        break
        except (OSError, ValueError):
            errors.append("output")
        finally:
            ready.set()

    reader = threading.Thread(target=read_output, name="parser-output", daemon=True)
    writer = threading.Thread(target=write_input, name="parser-input", daemon=True)
    started: list[threading.Thread] = []
    try:
        for thread in (reader, writer):
            thread.start()
            started.append(thread)
        if not ready.wait(max(0.0, deadline - time.monotonic())):
            raise AuditError("extraction_timeout")
        if len(output) > max_output or errors:
            raise AuditError("extraction_worker_failed")
        try:
            code = process.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired as exc:
            raise AuditError("extraction_timeout") from exc
        for thread in started:
            thread.join(timeout=max(0.0, deadline - time.monotonic()))
        if any(thread.is_alive() for thread in started):
            raise AuditError("extraction_timeout")
        if code != 0 or errors or len(output) > max_output:
            raise AuditError("extraction_worker_failed")
        return bytes(output)
    finally:
        # Kill before joining: an unread stdin or a full stdout pipe must
        # not keep a timed-out child alive. Do not block on thread-owned
        # pipe handles before those threads have stopped.
        if process.poll() is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            try:
                process.wait(timeout=CLEANUP_SECONDS)
            except subprocess.TimeoutExpired as exc:
                raise AuditError("extraction_worker_cleanup_failed") from exc
        cleanup_deadline = time.monotonic() + CLEANUP_SECONDS
        for thread in started:
            thread.join(timeout=max(0.0, cleanup_deadline - time.monotonic()))
        if reader not in started:
            stdout.close()
        if writer not in started:
            stdin.close()
        if any(thread.is_alive() for thread in started):
            raise AuditError("extraction_worker_cleanup_failed")

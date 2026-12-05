"""Experimental kernel-confined text worker. No user-controlled paths."""
from __future__ import annotations

import codecs
import json
import sys

from .core import AuditError
from .linux_text_isolation import confine
from .text_worker import MAX_BYTES, analyze_bytes, restrict_resources


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"text", "markdown"}:
        return 2
    try:
        # Warm the fixed codecs and deterministic code paths before the
        # sandbox. No document bytes are received until confinement succeeds.
        codecs.lookup("utf-8-sig")
        json.dumps(analyze_bytes(b"[fixture](file.txt)", True), ensure_ascii=True)
        restrict_resources()
        confine()
    except (AuditError, OSError):
        # No fallback, no document read, no raw system exception text.
        return 3
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    result = analyze_bytes(raw, sys.argv[1] == "markdown")
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

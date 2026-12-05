"""Bounded local text adapter worker.

No source paths, database, external resources, shell, model or credentials are
provided. Process separation and a deadline are not an OS security sandbox.
This adapter is intentionally not a complete Markdown or DLP parser.
"""

from __future__ import annotations

import json
import re
import sys

MAX_BYTES = 1024 * 1024
MAX_LINKS = 128
LINK = re.compile(r"\[[^\]\n]{0,512}\]\(([^\s()]{1,2048})\)")
EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}\b")
CREDENTIAL = re.compile(r"(?im)\b(?:password|passwd|api[_ -]?key|secret|token|contrase(?:ñ|n)a)\s*[:=][ \t]*\S")
PRIVATE_KEY = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----")


def analyze_bytes(raw: bytes, markdown: bool) -> dict[str, object]:
    if len(raw) > MAX_BYTES:
        return {"error": "file_size_limit"}
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        return {"error": "unsupported_text_encoding"}
    if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
        return {"error": "unsupported_control_characters"}
    signals = {
        "email_pattern": sum(1 for _ in EMAIL.finditer(text)),
        "credential_assignment": sum(1 for _ in CREDENTIAL.finditer(text)),
        "private_key_marker": sum(1 for _ in PRIVATE_KEY.finditer(text)),
    }
    refs = []
    truncated = False
    if markdown:
        for index, line in enumerate(text.splitlines(), start=1):
            for match in LINK.finditer(line):
                if len(refs) >= MAX_LINKS:
                    truncated = True
                    break
                refs.append({"line": index, "target": match.group(1)})
            if truncated:
                break
    return {
        "characters": len(text), "lines": len(text.splitlines()),
        "signals": signals, "references": refs, "references_truncated": truncated,
    }


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"text", "markdown"}:
        return 2
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    result = analyze_bytes(raw, sys.argv[1] == "markdown")
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

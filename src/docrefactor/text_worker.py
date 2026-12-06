"""Bounded local text adapter worker.

No source paths, database, external resources, shell, model or credentials are
provided. Process separation and a deadline are not an OS security sandbox.
This adapter is intentionally not a complete Markdown or DLP parser.
"""

from __future__ import annotations

import json
import os
import re
import sys

MAX_BYTES = 1024 * 1024
MAX_LINKS = 128
LINK = re.compile(r"\[[^\]\n]{0,512}\]\(([^\s()]{1,2048})\)")
EMAIL = re.compile(r"(?<![\w.+-])[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9.-]{1,253}\.[A-Za-z]{2,24}\b")
CREDENTIAL = re.compile(r"(?im)\b(?:password|passwd|api[_ -]?key|secret|token|contrase(?:ñ|n)a)\s*[:=][ \t]*\S")
# Bounded additive rules, evaluated on the fixed bilingual text corpus.
# Keep the original detector unchanged; no suppression of baseline signals.
ADDITIONAL_CREDENTIAL = re.compile(
    r"(?im)\b(?:clave de acceso|passphrase)[ \t]{0,128}[:=][ \t]{0,128}\S"
    r"|\b(?:clave de acceso|contrase(?:ñ|n)a)[ \t]{1,128}es[ \t]{1,128}"
    r"(?=[^\s]{1,128}(?:\s|$))(?=[^\s]{0,127}[0-9_-])[^\s]{1,128}"
)
PRIVATE_KEY = re.compile(r"-----BEGIN (?:[A-Z0-9]+ )?PRIVATE KEY-----")


def analyze_bytes(raw: bytes, markdown: bool, *, legacy: bool = False) -> dict[str, object]:
    if len(raw) > MAX_BYTES:
        return {"error": "file_size_limit"}
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        return {"error": "unsupported_text_encoding"}
    return analyze_text(text, markdown, expanded_credentials=not legacy)


def credential_count(text: str, *, expanded: bool) -> int:
    count = sum(1 for _ in CREDENTIAL.finditer(text))
    if not expanded:
        return count
    # Merge observations without double-counting an overlapping original hit.
    original = iter(CREDENTIAL.finditer(text))
    current = next(original, None)
    for extra in ADDITIONAL_CREDENTIAL.finditer(text):
        while current is not None and current.end() <= extra.start():
            current = next(original, None)
        if current is None or current.start() >= extra.end():
            count += 1
    return count


def analyze_text(text: str, markdown: bool, *, expanded_credentials: bool = False) -> dict[str, object]:
    if len(text) > MAX_BYTES:
        return {"error": "extracted_text_limit"}
    if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
        return {"error": "unsupported_control_characters"}
    signals = {
        "email_pattern": sum(1 for _ in EMAIL.finditer(text)),
        "credential_assignment": credential_count(text, expanded=expanded_credentials),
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


def restrict_resources() -> None:
    """Apply the existing Linux process resource ceilings."""
    if sys.platform == "linux":
        import resource

        for kind, requested in (
            (resource.RLIMIT_AS, 512 * 1024**2),
            (resource.RLIMIT_CPU, 8),
            (resource.RLIMIT_NOFILE, 64),
            (resource.RLIMIT_CORE, 0),
            (resource.RLIMIT_FSIZE, 0),
        ):
            soft, hard = resource.getrlimit(kind)
            ceiling = min(requested, *(x for x in (soft, hard) if x != resource.RLIM_INFINITY)) if (
                soft != resource.RLIM_INFINITY or hard != resource.RLIM_INFINITY
            ) else requested
            resource.setrlimit(kind, (ceiling, ceiling))



def restrict_worker() -> None:
    """Defense in depth, not a sandbox for arbitrary native code."""
    restrict_resources()

    def guard(event: str, args: tuple[object, ...]) -> None:
        if (event.startswith(("socket.", "subprocess.", "ctypes."))
                or event in {"os.system", "os.exec", "os.spawn", "os.posix_spawn", "os.fork",
                             "os.forkpty", "os.remove", "os.rename", "os.mkdir", "os.rmdir",
                             "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate",
                             "os.utime", "os.setxattr", "os.removexattr"}):
            raise PermissionError("parser_operation_blocked")
        if event == "open":
            flags = args[2]
            if not isinstance(flags, int) or flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            ):
                raise PermissionError("parser_write_blocked")

    sys.addaudithook(guard)


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"text", "markdown", "docx", "xlsx", "pptx", "pdf"}:
        return 2
    restrict_worker()
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    if sys.argv[1] in {"text", "markdown"}:
        result = analyze_bytes(raw, sys.argv[1] == "markdown")
    else:
        from .format_worker import analyze_format

        result = analyze_format(raw, sys.argv[1])
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

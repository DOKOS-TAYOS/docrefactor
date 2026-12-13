"""Narrow experimental Linux PDF profile with the original text allowlist.

The pinned pypdf parser is warmed only on fixed fictional byte strings
before confinement. No input-controlled library loading or filesystem access.
PDF observations remain partial: text layer and limited direct GoToR links.
"""
from __future__ import annotations

import codecs
import json
import sys
import zlib

from .core import AuditError
from .format_worker import analyze_format
from .gold_corpus import pdf, pdf_objects
from .linux_text_isolation import confine
from .text_worker import MAX_BYTES, analyze_bytes, restrict_resources

ADAPTERS = frozenset({"text", "markdown", "pdf"})


def compressed_fixture() -> bytes:
    stream = zlib.compress(b"BT /F1 12 Tf 40 100 Td (token=fictional-pdf) Tj ET")
    return pdf_objects([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Filter /FlateDecode /Length " + str(len(stream)).encode() + b" >>\nstream\n"
        + stream + b"\nendstream",
    ])


def remote_link_fixture(targets: tuple[bytes, ...] = (b"(fixture.pdf)",)) -> bytes:
    """Independent fictional PDF, no external access or evaluated actions."""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Annots ["
        + b" ".join(f"{i} 0 R".encode() for i in range(4, 4 + len(targets))) + b"] >>",
    ]
    objects.extend(
        b"<< /Type /Annot /Subtype /Link /Rect [20 20 40 40] "
        b"/A << /S /GoToR /F " + target + b" /D [0 /Fit] >> >>"
        for target in targets
    )
    return pdf_objects(objects)


def warmup() -> tuple[tuple[bytes, dict[str, object]], ...]:
    for encoding in ("utf-8-sig", "ascii", "latin-1", "utf-16-be", "utf-16-le", "cp1252"):
        codecs.lookup(encoding)
    json.dumps(analyze_bytes(b"[fixture](file.txt)", True), ensure_ascii=True)
    fixtures = []
    for raw, expected_count in ((pdf(visible=True), 1), (pdf(visible=False), 0),
                                (compressed_fixture(), 1), (remote_link_fixture(), 0)):
        result = analyze_format(raw, "pdf")
        if ("error" in result or result["signals"]["credential_assignment"] != expected_count
                or result["format_details"]["units_seen"] != 1):
            raise AuditError("pdf_isolation_warmup_failed")
        fixtures.append((raw, result))
    if fixtures[-1][1]["references"] != [{"line": 0, "target": "fixture.pdf"}]:
        raise AuditError("pdf_isolation_warmup_failed")
    return tuple(fixtures)


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ADAPTERS:
        return 2
    try:
        restrict_resources()
        fixtures = warmup()
        confine()
        for raw, expected in fixtures:
            if analyze_format(raw, "pdf") != expected:
                raise AuditError("pdf_isolation_selftest_failed")
    except (AuditError, OSError, MemoryError):
        return 3
    adapter = sys.argv[1]
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    result = (analyze_format(raw, "pdf") if adapter == "pdf"
              else analyze_bytes(raw, adapter == "markdown"))
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

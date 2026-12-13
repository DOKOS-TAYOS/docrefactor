"""Experimental confined text/OOXML worker using the existing kernel profile.

Only fixed synthetic parser initialization occurs before confinement.
The syscall allowlist is identical to the text-only profile. No PDF,
relationship traversal, archive extraction, or candidate library imports.
"""
from __future__ import annotations

import codecs
import io
import json
import sys
import zipfile

from .core import AuditError
from .format_worker import A, CT, MAIN, REL, S, W, analyze_format
from .linux_text_isolation import confine
from .text_worker import MAX_BYTES, analyze_bytes, restrict_resources

OFFICE_ADAPTERS = frozenset(MAIN)
ADAPTERS = OFFICE_ADAPTERS | {"text", "markdown"}


def synthetic_archives() -> tuple[tuple[str, bytes], ...]:
    """Fixed in-memory deflate fixtures; no document-specific initialization."""
    texts = {
        "docx": ("word/document.xml", f'<w:p xmlns:w="{W}"><w:r><w:t>password=fictional</w:t></w:r></w:p>'),
        "xlsx": ("xl/sharedStrings.xml", f'<sst xmlns="{S}"><si><t>password=fictional</t></si></sst>'),
        "pptx": ("ppt/slides/slide1.xml", f'<a:p xmlns:a="{A}"><a:r><a:t>password=fictional</a:t></a:r></a:p>'),
    }
    result = []
    for adapter in sorted(OFFICE_ADAPTERS):
        main, mime = MAIN[adapter]
        text_part, text = texts[adapter]
        entries = {
            "[Content_Types].xml": f'<Types xmlns="{CT}"><Override PartName="/{main}" ContentType="{mime}"/></Types>',
            main: "<root/>", text_part: text,
            "_rels/.rels": f'<Relationships xmlns="{REL}"><Relationship Id="r1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" TargetMode="External" Target="fixture.txt"/></Relationships>',
        }
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, "w") as archive:
            for name, value in entries.items():
                info = zipfile.ZipInfo(name)
                info.compress_type = zipfile.ZIP_DEFLATED
                archive.writestr(info, value.encode("utf-8"))
        result.append((adapter, stream.getvalue()))
    return tuple(result)


def warmup() -> tuple[tuple[str, bytes, dict[str, object]], ...]:
    # ZIP filenames without the UTF-8 flag use CP437. Never allow a late
    # filesystem codec import merely to process a supplied document.
    codecs.lookup("cp437")
    codecs.lookup("utf-8-sig")
    json.dumps(analyze_bytes(b"[fixture](file.txt)", True), ensure_ascii=True)
    fixtures = []
    for adapter, raw in synthetic_archives():
        result = analyze_format(raw, adapter)
        if ("error" in result or result["signals"]["credential_assignment"] != 1
                or result["format_details"]["external_relationships"] != 1
                or result["references"] != [{"line": 0, "target": "fixture.txt"}]):
            raise AuditError("office_isolation_warmup_failed")
        fixtures.append((adapter, raw, result))
    return tuple(fixtures)


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in ADAPTERS:
        return 2
    try:
        # Limits apply to fixed initialization as well as document parsing.
        restrict_resources()
        fixtures = warmup()
        confine()
        # Verify ZIP/expat and the expected semantic output under the actual
        # kernel restrictions before consuming any bytes from stdin.
        for adapter, raw, expected in fixtures:
            if analyze_format(raw, adapter) != expected:
                raise AuditError("office_isolation_selftest_failed")
    except (AuditError, OSError, MemoryError):
        return 3
    adapter = sys.argv[1]
    raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    result = (analyze_format(raw, adapter) if adapter in OFFICE_ADAPTERS
              else analyze_bytes(raw, adapter == "markdown"))
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

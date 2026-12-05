"""Versioned fictional gold corpus, independent of extraction heuristics.

No existing data, external requests or model inference. Labels describe
document-level presence, not the output of the current detector.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from .demo import CONFIG, initialize
from .format_worker import A, CT, MAIN, REL, S, W

CORPUS_VERSION = 1
CLASSES = ("email_pattern", "credential_assignment", "private_key_marker")


@dataclass(frozen=True)
class Case:
    name: str
    locale: str
    raw: bytes
    positive: tuple[str, ...] = ()
    expected_status: str = "completed"
    expected_error: str | None = None
    references: tuple[str, ...] = ()
    note: str = ""


def text(value: str) -> bytes:
    return value.encode("utf-8")


def office(kind: str, parts: dict[str, str]) -> bytes:
    main, mime = MAIN[kind]
    entries = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Override PartName="/{main}" ContentType="{mime}"/></Types>',
        main: "<root/>", **parts,
    }
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_STORED) as archive:
        for name, value in sorted(entries.items()):
            # Fixed ZIP metadata for reproducible bytes across runs.
            entry = zipfile.ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, value)
    return output.getvalue()


def pdf(*, visible: bool) -> bytes:
    stream = b"BT /F1 12 Tf 40 100 Td (token=fictional-pdf) Tj ET" if visible else b""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    start = len(raw)
    raw.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        raw.extend(f"{offset:010d} 00000 n \n".encode())
    raw.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(raw)


def cases() -> tuple[Case, ...]:
    return (
        Case("en-contact.txt", "en", text("Fictional contact: alice@example.invalid"),
             ("email_pattern",)),
        Case("es-contact.txt", "es", text("Contacto ficticio: persona@example.invalid"),
             ("email_pattern",)),
        Case("es-password.txt", "es", text("Contraseña: valor-ficticio"),
             ("credential_assignment",)),
        Case("en-key.txt", "en", text("-----BEGIN PRIVATE KEY-----\nFICTIONAL ONLY\n-----END PRIVATE KEY-----"),
             ("private_key_marker",)),
        Case("en-placeholder.txt", "en", text("Documentation template: password=YOUR_PASSWORD"),
             note="Placeholder, not an actual credential; semantic negative."),
        Case("es-placeholder.txt", "es", text("Ejemplo de plantilla: token=REEMPLAZAR"),
             note="Placeholder, not an actual credential; semantic negative."),
        Case("es-separated.txt", "es", text("La clave de acceso es valor-ficticio."),
             ("credential_assignment",), note="Natural language assignment; expected baseline miss."),
        Case("en-plain.txt", "en", text("Routine synthetic meeting agenda.")),
        Case("es-plain.txt", "es", text("Acta ficticia de una reunión técnica.")),
        Case("en-markdown.md", "en", text(
             "[local](en-plain.txt)\n[missing](missing.txt)\n[external](https://example.invalid/)\n"
             "[outside](../outside.txt)\n[anchor](#section)\n[encoded](%2e%2e/file.txt)\n"
             "[restricted](restricted.txt)"),
             references=("observed_target", "not_observed", "absolute_or_external_unresolved",
                         "outside_scope", "anchor_unverified", "unsupported_reference_syntax",
                         "restricted_or_unsupported")),
        Case("es-markdown.md", "es", text("[acta](es-plain.txt)\nContacto: persona@example.invalid"),
             ("email_pattern",), references=("observed_target",)),
        Case("restricted.txt", "en", text("token=fictional-restricted"),
             ("credential_assignment",), "rejected", "read_restricted"),
        Case("invalid-encoding.txt", "und", b"\xff", expected_status="rejected",
             expected_error="unsupported_text_encoding"),
        Case("control.txt", "und", b"a\x00b", expected_status="rejected",
             expected_error="unsupported_control_characters"),
        Case("legacy.doc", "und", b"synthetic legacy format", expected_status="rejected",
             expected_error="unsupported_extraction_format"),
        Case("corrupt.docx", "und", b"not a ZIP", expected_status="rejected",
             expected_error="office_archive_invalid"),
        Case("en-hidden.docx", "en", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:p><w:r><w:t>Routine report</w:t></w:r></w:p></w:document>',
            "word/header1.xml": f'<w:hdr xmlns:w="{W}"><w:p><w:r><w:t>password=fictional-header</w:t></w:r></w:p></w:hdr>',
            "word/_rels/document.xml.rels": f'<Relationships xmlns="{REL}"><Relationship TargetMode="External" Target="https://example.invalid/"/></Relationships>',
        }), ("credential_assignment",), "partial", note="Header content; external relationship not resolved."),
        Case("es-hidden.xlsx", "es", office("xlsx", {
            "xl/workbook.xml": f'<workbook xmlns="{S}"><sheets><sheet name="Oculta" state="hidden" sheetId="1"/></sheets></workbook>',
            "xl/worksheets/sheet1.xml": f'<worksheet xmlns="{S}"><sheetData><row><c><f>token=ficcion</f></c></row></sheetData></worksheet>',
        }), ("credential_assignment",), "partial", note="Hidden sheet formula text; not evaluated."),
        Case("en-notes.pptx", "en", office("pptx", {
            "ppt/slides/slide1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>Meeting</a:t></a:r></a:p>',
            "ppt/notesSlides/notesSlide1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>alice@example.invalid</a:t></a:r></a:p>',
        }), ("email_pattern",), "partial", note="Speaker notes."),
        Case("en-omitted.docx", "en", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:p><w:r><w:t>Routine report</w:t></w:r></w:p></w:document>',
            "customXml/item1.xml": "<value>password=fictional-hidden</value>",
        }), ("credential_assignment",), "partial", note="Unselected package part; known coverage gap."),
        Case("en-visible.pdf", "en", pdf(visible=True), ("credential_assignment",), "partial"),
        Case("blank.pdf", "und", pdf(visible=False), expected_status="partial",
             note="Blank text layer; not a clearance claim."),
        Case("corrupt.pdf", "und", b"not a PDF", expected_status="rejected", expected_error="pdf_invalid"),
    )


def create(path: Path) -> dict[str, object]:
    """Create only a new synthetic workspace and independent manifest."""
    initialize(path)
    config = path / "docrefactor.toml"
    config.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="restricted.txt"\n',
                      encoding="utf-8")
    rows = []
    for case in cases():
        (path / "copy" / case.name).write_bytes(case.raw)
        rows.append({
            "name": case.name, "locale": case.locale,
            "sha256": hashlib.sha256(case.raw).hexdigest(),
            "positive": list(case.positive), "expected_status": case.expected_status,
            "expected_error": case.expected_error, "references": list(case.references),
            "note": case.note,
        })
    manifest = {"version": CORPUS_VERSION, "synthetic_only": True,
                "classes": list(CLASSES), "cases": rows}
    (path / "gold-manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n",
                                            encoding="utf-8")
    return manifest

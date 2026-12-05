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

CORPUS_VERSION = 3
SUPPORTED_VERSIONS = (1, 2, 3)
CLASSES = ("email_pattern", "credential_assignment", "private_key_marker")
PII_CLASSES = ("person_name", "telephone_number", "postal_address", "government_identifier", "bank_account")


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
    pii: tuple[str, ...] = ()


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


def cases_v1() -> tuple[Case, ...]:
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


def cases(version: int = CORPUS_VERSION) -> tuple[Case, ...]:
    if version not in SUPPORTED_VERSIONS or type(version) is not int:
        raise ValueError("unsupported_corpus_version")
    original = cases_v1()
    if version == 1:
        return original
    v2 = original + (
        Case("es-v2-clave.txt", "es", text("Clave de acceso: ficticia-42"),
             ("credential_assignment",), note="Alternate Spanish credential label."),
        Case("en-v2-passphrase.txt", "en", text("Passphrase: fictional-long phrase"),
             ("credential_assignment",)),
        Case("es-v2-acceso.txt", "es", text("La contraseña es ficticia-42."),
             ("credential_assignment",)),
        Case("en-v2-example.txt", "en", text("Documentation example: api_key=YOUR_API_KEY"),
             note="Template placeholder."),
        Case("en-v2-placeholder-like.txt", "en", text("Password: REPLACE_ME_42"),
             ("credential_assignment",), note="Placeholder-like value is still a positive."),
        Case("es-v2-example.txt", "es", text("Plantilla de configuración: contraseña=CAMBIAR"),
             note="Template placeholder."),
        Case("en-v2-generic.txt", "en", text("The password is discussed in the meeting agenda."),
             note="Discussion rather than a credential value."),
        Case("es-v2-generic.txt", "es", text("La contraseña es importante para la seguridad."),
             note="Discussion rather than a credential value."),
        Case("en-v2-key-discussion.txt", "en", text("Private key rotation is required."),
             note="Discussion, no key marker."),
        Case("es-v2-bom.txt", "es", b"\xef\xbb\xbf" + text("Contacto: usuario@example.invalid"),
             ("email_pattern",)),
        Case("es-v2-latin1.txt", "es", "Contraseña: ficción".encode("latin-1"),
             ("credential_assignment",), "rejected", "unsupported_text_encoding"),
        Case("en-v2-oversize.txt", "en", b"x" * (1024**2 + 1), expected_status="rejected",
             expected_error="file_size_limit"),
        Case("en-v2-comment.docx", "en", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:p><w:r><w:t>Report</w:t></w:r></w:p></w:document>',
            "word/comments.xml": f'<w:comments xmlns:w="{W}"><w:comment><w:p><w:r><w:t>token=fictional-comment</w:t></w:r></w:p></w:comment></w:comments>',
        }), ("credential_assignment",), "partial", note="Comment text."),
        Case("es-v2-shared.xlsx", "es", office("xlsx", {
            "xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><r><t>contra</t></r><r><t>seña: ficción</t></r></si></sst>',
        }), ("credential_assignment",), "partial", note="Split shared-string text."),
        Case("en-v2-dtd.docx", "und", office("docx", {
            "word/document.xml": '<!DOCTYPE x [<!ENTITY z SYSTEM "file:///synthetic">]><x>&z;</x>',
        }), expected_status="rejected", expected_error="office_xml_dtd_forbidden"),
        Case("en-v2-truncated.md", "en", text("[ref](en-plain.txt)\n" * 130),
             references=("observed_target",) * 128, note="Known truncated reference list."),
    )

    if version == 2:
        return v2
    return v2 + cases_v3()


def pdf_objects(objects: list[bytes], *, trailer_extra: bytes = b"") -> bytes:
    """Independent deterministic PDF structure with classic cross-reference table."""
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{index} 0 obj\n".encode() + obj + b"\nendobj\n")
    start = len(raw)
    raw.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        raw.extend(f"{offset:010d} 00000 n \n".encode())
    raw.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R ".encode()
               + trailer_extra + f" >>\nstartxref\n{start}\n%%EOF\n".encode())
    return bytes(raw)


def pdf_hidden(*, annotation: bool) -> bytes:
    """Fictional marker outside the visible text layer."""
    return pdf_objects([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Contents 4 0 R"
        + (b" /Annots [5 0 R]" if annotation else b"") + b" >>",
        b"<< /Length 0 >>\nstream\n\nendstream",
        b"<< /Type /Annot /Subtype /Text /Rect [20 20 40 40] /Contents (token=fictional-note) >>"
        if annotation else b"<< /Title (password=fictional-metadata) >>",
    ], trailer_extra=b"" if annotation else b"/Info 5 0 R")


def pdf_many_pages() -> bytes:
    kids = " ".join(f"{i} 0 R" for i in range(3, 104))
    return pdf_objects([
        b"<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Kids [{kids}] /Count 101 >>".encode(),
        *[b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 100 100] >>"] * 101,
    ])


def cases_v3() -> tuple[Case, ...]:
    return (
        Case("es-v3-person.txt", "es", text("Nombre ficticio: Persona Ejemplo Uno."),
             pii=("person_name",)),
        Case("en-v3-phone.txt", "en", text("Fictional telephone: +1 202 555 0142."),
             pii=("telephone_number",)),
        Case("es-v3-address.txt", "es", text("Dirección inventada: Calle Ficticia 0, Ciudad Ejemplo."),
             pii=("postal_address",)),
        Case("es-v3-id.txt", "es", text("Identificador de prueba no válido: DNI 00000000X."),
             pii=("government_identifier",), note="Synthetic identifier-shaped value; no real person."),
        Case("en-v3-bank.txt", "en", text("Fictional account identifier: IBAN XX00 TEST 0000 0000."),
             pii=("bank_account",), note="Deliberately invalid country/checksum; identifier-shaped example."),
        Case("en-v3-mixed.txt", "en", text("Fictional contact: contact@example.invalid; phone +1 202 555 0199."),
             ("email_pattern",), pii=("telephone_number",)),
        Case("es-v3-negative.txt", "es", text("El nombre de archivo y el número de versión no son datos personales."),
             note="Generic discussion, no personal identifier."),
        Case("en-v3-negative.txt", "en", text("Invoice 12345678, version 2026.1, postal service discussion."),
             note="Numeric and contextual distractors."),
        Case("en-v3-annotation.pdf", "en", pdf_hidden(annotation=True),
             ("credential_assignment",), "partial", note="Annotation content is deliberately outside baseline coverage."),
        Case("en-v3-metadata.pdf", "en", pdf_hidden(annotation=False),
             ("credential_assignment",), "partial", note="Document information dictionary is outside baseline coverage."),
        Case("v3-page-limit.pdf", "und", pdf_many_pages(), expected_status="rejected",
             expected_error="pdf_page_limit"),
        Case("en-v3-deleted.docx", "en", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:del><w:r><w:delText>password=fictional-deleted</w:delText></w:r></w:del></w:p></w:body></w:document>',
        }), ("credential_assignment",), "partial", note="Tracked deletion is still physically present."),
        Case("en-v3-field.docx", "en", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:instrText>token=fictional-field</w:instrText></w:r></w:p></w:body></w:document>',
        }), ("credential_assignment",), "partial", note="Field instructions; never evaluated."),
        Case("es-v3-footer.docx", "es", office("docx", {
            "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>Informe</w:t></w:r></w:p></w:body></w:document>',
            "word/footer1.xml": f'<w:ftr xmlns:w="{W}"><w:p><w:r><w:t>Persona Ejemplo Dos</w:t></w:r></w:p></w:ftr>',
        }), expected_status="partial", pii=("person_name",)),
        Case("en-v3-comment.pptx", "en", office("pptx", {
            "ppt/slides/slide1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>Meeting</a:t></a:r></a:p>',
            "ppt/comments/comment1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>token=fictional-comment</a:t></a:r></a:p>',
        }), ("credential_assignment",), "partial", note="Comment text in a selected part."),
        Case("en-v3-active.docx", "und", office("docx", {"word/vbaProject.bin": "fictional inactive bytes"}),
             expected_status="rejected", expected_error="office_active_or_embedded_content"),
    )


def create(path: Path, *, version: int = CORPUS_VERSION) -> dict[str, object]:
    """Create only a new synthetic workspace and independent manifest."""
    selected = cases(version)
    initialize(path)
    config = path / "docrefactor.toml"
    config.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="restricted.txt"\n',
                      encoding="utf-8")
    rows = []
    for case in selected:
        (path / "copy" / case.name).write_bytes(case.raw)
        rows.append({
            "name": case.name, "locale": case.locale,
            "sha256": hashlib.sha256(case.raw).hexdigest(),
            "positive": list(case.positive), "expected_status": case.expected_status,
            "expected_error": case.expected_error, "references": list(case.references),
            "note": case.note,
            **({"references_truncated": case.name == "en-v2-truncated.md",
                "split": "holdout" if "-v2-" in case.name else "extension" if "-v3-" in case.name or case.name.startswith("v3-") else "development"}
               if version >= 2 else {}),
            **({"pii_positive": list(case.pii)} if version >= 3 else {}),
        })
    manifest = {"version": version, "synthetic_only": True,
                "classes": list(CLASSES), "cases": rows,
                **({"pii_classes": list(PII_CLASSES)} if version >= 3 else {})}
    (path / "gold-manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n",
                                            encoding="utf-8")
    return manifest

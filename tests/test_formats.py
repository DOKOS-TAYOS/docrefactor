"""Synthetic partial Office/PDF adapters and hostile input rejection."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record, review
from docrefactor.extraction import extract, extraction_capabilities, run_worker
from docrefactor.format_worker import MAIN, W, S, A, REL, CT
from docrefactor.inventory import scan
from docrefactor.query import page


def office_bytes(kind: str, parts: dict[str, str | bytes], *, extra: dict[str, str | bytes] | None = None) -> bytes:
    main, mime = MAIN[kind]
    stream = io.BytesIO()
    entries = {
        "[Content_Types].xml": f'<Types xmlns="{CT}"><Override PartName="/{main}" ContentType="{mime}"/></Types>',
        main: "<root/>", **parts, **(extra or {}),
    }
    with zipfile.ZipFile(stream, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, value in entries.items():
            archive.writestr(name, value)
    return stream.getvalue()


def sample_docx() -> bytes:
    return office_bytes("docx", {
        "word/document.xml": f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>pass</w:t></w:r><w:r><w:t>word=fictional-secret</w:t></w:r></w:p></w:body></w:document>',
        "word/header1.xml": f'<w:hdr xmlns:w="{W}"><w:p><w:r><w:t>test@example.invalid</w:t></w:r></w:p></w:hdr>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{REL}"><Relationship Id="r1" TargetMode="External" Target="https://example.invalid/?token=fictional-link"/></Relationships>',
        "word/styles.xml": "<styles/>",
    })


def sample_pdf(*, text: bool = True) -> bytes:
    content = b"BT /F1 12 Tf 40 100 Td (password=fictional-secret) Tj ET" if text else b""
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 300 200] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(content)).encode() + b" >>\nstream\n" + content + b"\nendstream",
    ]
    raw = bytearray(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, 1):
        offsets.append(len(raw))
        raw.extend(f"{i} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(raw)
    raw.extend(b"xref\n0 6\n0000000000 65535 f \n")
    for offset in offsets:
        raw.extend(f"{offset:010d} 00000 n \n".encode())
    raw.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(raw)


class FormatTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def prepare(self, name: str, data: bytes) -> str:
        (self.root / name).write_bytes(data)
        scan(self.cfg)
        return next(x["item_id"] for x in page(self.cfg, 0, term=name)["items"]
                    if x["relative_path"] == name)

    def test_docx_hidden_parts_split_runs_and_external_relationship(self) -> None:
        raw = sample_docx()
        item = self.prepare("synthetic.docx", raw)
        result = extract(self.cfg, item, confirm_read=True)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["signals"]["credential_assignment"], 1)
        self.assertEqual(result["signals"]["email_pattern"], 1)
        self.assertEqual(result["format_details"], {"units_seen": 2, "units_with_text": 2,
                                                    "external_relationships": 1, "omitted_parts": 1})
        self.assertEqual(result["references"], [])
        self.assertEqual(result["reference_coverage"], "not_evaluated")
        self.assertFalse(result["egress_authorized"])
        self.assertNotIn("fictional", json.dumps(result))
        self.assertEqual((self.root / "synthetic.docx").read_bytes(), raw)

    def test_xlsx_hidden_sheet_formulas_and_pptx_notes(self) -> None:
        xlsx = office_bytes("xlsx", {
            "xl/sharedStrings.xml": f'<sst xmlns="{S}"><si><t>a@example.invalid</t></si></sst>',
            "xl/worksheets/sheet2.xml": f'<worksheet xmlns="{S}"><sheetData><row><c><f>token=fictional</f></c></row></sheetData></worksheet>',
        })
        pptx = office_bytes("pptx", {
            "ppt/slides/slide1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>pass</a:t></a:r><a:r><a:t>word=fictional</a:t></a:r></a:p>',
            "ppt/notesSlides/notesSlide1.xml": f'<a:p xmlns:a="{A}"><a:r><a:t>b@example.invalid</a:t></a:r></a:p>',
        })
        for kind, raw in (("xlsx", xlsx), ("pptx", pptx)):
            result = run_worker(raw, kind)
            self.assertEqual(result["signals"]["credential_assignment"], 1)
            self.assertEqual(result["signals"]["email_pattern"], 1)
            self.assertEqual(result["format_details"]["units_seen"], 2)

    def test_archive_rejects_traversal_active_duplicate_and_expansion(self) -> None:
        for extra, error in (
            ({"../outside.xml": "<x/>"}, "office_archive_path_forbidden"),
            ({"word/vbaProject.bin": b"fictional"}, "office_active_or_embedded_content"),
            ({"WORD/DOCUMENT.XML": "<x/>"}, "office_archive_duplicate_part"),
            ({"word/huge.xml": b"x" * (3 * 1024**2)}, "office_archive_expansion_limit"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(AuditError, error):
                run_worker(office_bytes("docx", {}, extra=extra), "docx")

    def test_xml_dtd_depth_and_wrong_format(self) -> None:
        for content, error in (
            ('<!DOCTYPE x [<!ENTITY z SYSTEM "file:///synthetic">]><x>&z;</x>', "office_xml_dtd_forbidden"),
            ("<x>" * 65 + "</x>" * 65, "office_xml_structure_limit"),
            ("<unclosed>", "office_xml_invalid"),
        ):
            with self.subTest(error=error), self.assertRaisesRegex(AuditError, error):
                run_worker(office_bytes("docx", {"word/document.xml": content}), "docx")
        with self.assertRaisesRegex(AuditError, "office_package_type_mismatch"):
            run_worker(sample_docx(), "xlsx")
        with self.assertRaisesRegex(AuditError, "office_archive_invalid"):
            run_worker(b"not a zip", "docx")

    def test_persist_partial_and_review_no_clearance(self) -> None:
        item = self.prepare("synthetic.docx", sample_docx())
        result = record(self.cfg, item, confirmed=True)
        self.assertEqual(result["observation"]["status"], "partial")
        with self.assertRaisesRegex(AuditError, "unsupported_sensitivity_label"):
            review(self.cfg, item, result["evidence_digest"], "S1", confirmed=True)
        reviewed = review(self.cfg, item, result["evidence_digest"], "S3", confirmed=True)
        self.assertEqual(reviewed["review"]["label"], "S3")
        self.assertFalse(reviewed["egress_authorized"])

    def test_restricted_office_never_opened(self) -> None:
        item = self.prepare("synthetic.docx", sample_docx())
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".docx"\n')
        cfg = load_config(self.path)
        scan(cfg)
        with patch("docrefactor.extraction.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "read_restricted"):
                extract(cfg, item, confirm_read=True)
        reader.assert_not_called()

    def test_pdf_unavailable_is_rejected_before_read(self) -> None:
        item = self.prepare("synthetic.pdf", sample_pdf())
        with patch("docrefactor.extraction.sys.platform", "win32"), patch("docrefactor.extraction.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "pdf_platform_unsupported"):
                extract(self.cfg, item, confirm_read=True)
        reader.assert_not_called()
        with patch("docrefactor.extraction.sys.platform", "linux"), patch("docrefactor.extraction.importlib.util.find_spec", return_value=None), patch("docrefactor.extraction.verified_open") as reader:
            with self.assertRaisesRegex(AuditError, "pdf_extra_required"):
                extract(self.cfg, item, confirm_read=True)
        reader.assert_not_called()

    def test_format_availability_and_version_mismatch_before_read(self) -> None:
        item = self.prepare("synthetic.pdf", sample_pdf())
        with patch("docrefactor.extraction.sys.platform", "linux"), patch("docrefactor.extraction.importlib.util.find_spec", return_value=object()), patch("docrefactor.extraction.importlib.metadata.version", return_value="0.0"), patch("docrefactor.extraction.verified_open") as reader:
            self.assertNotIn(".pdf", extraction_capabilities()["available_extensions"])
            with self.assertRaisesRegex(AuditError, "pdf_adapter_version_mismatch"):
                extract(self.cfg, item, confirm_read=True)
        reader.assert_not_called()
        self.assertIn(".docx", extraction_capabilities()["available_extensions"])

    @unittest.skipUnless(sys.platform == "linux" and importlib.util.find_spec("pypdf"), "optional Linux PDF extra")
    def test_pdf_text_blank_and_corrupt(self) -> None:
        item = self.prepare("synthetic.pdf", sample_pdf())
        result = extract(self.cfg, item, confirm_read=True)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["format_details"]["units_seen"], 1)
        self.assertEqual(result["signals"]["credential_assignment"], 1)
        self.assertNotIn("fictional", json.dumps(result))
        blank = run_worker(sample_pdf(text=False), "pdf")
        self.assertEqual(blank["format_details"]["units_with_text"], 0)
        with self.assertRaisesRegex(AuditError, "pdf_invalid"):
            run_worker(b"not a pdf", "pdf")

    @unittest.skipUnless(sys.platform == "linux" and importlib.util.find_spec("pypdf"), "optional Linux PDF extra")
    def test_encrypted_pdf_rejected(self) -> None:
        from pypdf import PdfWriter

        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("synthetic-password")
        stream = io.BytesIO()
        writer.write(stream)
        with self.assertRaisesRegex(AuditError, "pdf_encrypted"):
            run_worker(stream.getvalue(), "pdf")

    def test_worker_side_effect_guards_and_linux_resource_limits(self) -> None:
        probe = self.workspace / "synthetic-probe.txt"
        script = """
import socket
import subprocess
import sys
from docrefactor.text_worker import restrict_worker

restrict_worker()
if sys.platform == "linux":
    import resource
    assert resource.getrlimit(resource.RLIMIT_AS)[0] <= 512 * 1024**2
    assert resource.getrlimit(resource.RLIMIT_CPU)[0] <= 8
    assert resource.getrlimit(resource.RLIMIT_FSIZE)[0] == 0

def blocked(operation):
    try:
        operation()
    except PermissionError:
        return
    raise AssertionError("side effect was not blocked")

blocked(lambda: open(sys.argv[1], "w"))
blocked(lambda: socket.socket())
blocked(lambda: subprocess.run([sys.executable, "-c", "pass"], check=True))
"""
        process = subprocess.run(
            [sys.executable, "-I", "-B", "-c", script, str(probe)],
            capture_output=True, timeout=15, check=False,
        )
        self.assertEqual(process.returncode, 0, process.stderr.decode(errors="replace"))
        self.assertFalse(probe.exists())

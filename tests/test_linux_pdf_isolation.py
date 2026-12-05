"""Synthetic PDF kernel profile admission and mandatory optional-package CI."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import extraction_batch as batch
from docrefactor.core import AuditError, load_config, OFFICE_ISOLATION_PROFILE, PDF_ISOLATION_PROFILE
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import get_evidence
from docrefactor.extraction import extract, extraction_capabilities, pdf_availability, run_worker
from docrefactor.gold_corpus import cases, pdf
from docrefactor.inventory import scan
from docrefactor.linux_text_isolation import PROFILE, platform_supported
from docrefactor.query import page


class PdfPolicyFixture(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.root = self.workspace / "copy"
        (self.root / "sample.pdf").write_bytes(pdf(visible=True))
        (self.root / "sample.docx").write_bytes(b"fictional")
        (self.root / "sample.txt").write_bytes(b"fictional")
        self.default = load_config(self.path)
        self.path.write_text(CONFIG + f'extraction_isolation = "{PDF_ISOLATION_PROFILE}"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.items = {row["relative_path"]: row["item_id"] for row in page(self.cfg, 0)["items"]}


class PdfIsolationPolicyTests(PdfPolicyFixture):
    def test_scope_and_optional_dependency_admission(self) -> None:
        self.assertNotEqual(self.cfg.scope_digest, self.default.scope_digest)
        for profile in (PROFILE, OFFICE_ISOLATION_PROFILE):
            self.path.write_text(CONFIG + f'extraction_isolation = "{profile}"\n', encoding="utf-8")
            self.assertNotEqual(self.cfg.scope_digest, load_config(self.path).scope_digest)
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.pdf_availability", return_value="pdf_extra_required"), \
                patch("docrefactor.extraction.verified_open") as reader, \
                patch("docrefactor.extraction.bounded_worker") as child:
            self.assertEqual(extraction_capabilities(self.cfg)["available_extensions"], [])
            for name in ("sample.pdf", "sample.txt"):
                with self.assertRaisesRegex(AuditError, "pdf_extra_required"):
                    extract(self.cfg, self.items[name], confirm_read=True)
            with self.assertRaisesRegex(AuditError, "pdf_extra_required"):
                run_worker(b"", "text", isolation=PDF_ISOLATION_PROFILE)
            with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                run_worker(b"", "docx", isolation=PDF_ISOLATION_PROFILE)
            reader.assert_not_called()
            child.assert_not_called()

    def test_profile_preflight_is_before_open_and_preview_reads_no_content(self) -> None:
        item = self.items["sample.pdf"]
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.pdf_availability", return_value="available"), \
                patch("docrefactor.extraction_batch.pdf_availability", return_value="available"), \
                patch("docrefactor.extraction.verified_open") as reader, \
                patch("docrefactor.extraction.run_worker", side_effect=AuditError("extraction_worker_failed")) as worker:
            proposal = batch.preview(self.cfg, self.scan_id, [item, self.items["sample.docx"]])
            self.assertEqual(proposal["required_extraction_isolation"], PDF_ISOLATION_PROFILE)
            self.assertEqual(proposal["items"][0]["status"], "pending")
            self.assertEqual(proposal["items"][1]["reason"], "unsupported_extraction_isolation_profile")
            worker.assert_not_called()
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                extract(self.cfg, item, confirm_read=True)
            worker.assert_called_once_with(b"", "text", isolation=PDF_ISOLATION_PROFILE)
            reader.assert_not_called()
        self.assertEqual(get_evidence(self.cfg, item)["status"], "not_observed")


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_PDF_ISOLATION") == "1",
                     "explicit mandatory Linux PDF isolation CI profile")
class LinuxPdfIsolationTests(PdfPolicyFixture):
    def test_all_gold_pdf_fixtures_and_encrypted_rejection(self) -> None:
        from pypdf import PdfWriter
        from docrefactor.isolated_pdf_worker import compressed_fixture
        self.assertTrue(platform_supported())
        self.assertEqual(pdf_availability(), "available")
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("synthetic-password")
        stream = io.BytesIO()
        writer.write(stream)
        fixtures = [(case.name, case.raw) for case in cases(3) if case.name.endswith(".pdf")]
        fixtures += [("compressed", compressed_fixture()), ("encrypted", stream.getvalue())]
        self.assertEqual(len(fixtures), 8)
        observed = rejected = 0
        for name, raw in fixtures:
            with self.subTest(case=name):
                try:
                    expected = run_worker(raw, "pdf")
                except AuditError as exc:
                    rejected += 1
                    with self.assertRaises(AuditError) as actual:
                        run_worker(raw, "pdf", isolation=PDF_ISOLATION_PROFILE)
                    self.assertEqual(str(actual.exception), str(exc))
                    if name == "encrypted":
                        self.assertEqual(str(exc), "pdf_encrypted")
                else:
                    observed += 1
                    self.assertNotEqual(name, "encrypted")
                    self.assertEqual(run_worker(raw, "pdf", isolation=PDF_ISOLATION_PROFILE), expected)
        self.assertEqual((observed, rejected), (5, 3))
        self.assertEqual(run_worker(b"", "text", isolation=PDF_ISOLATION_PROFILE), run_worker(b"", "text"))

    def test_actual_pdf_batch_preserves_partial_coverage(self) -> None:
        item = self.items["sample.pdf"]
        selected = [item, self.items["sample.docx"]]
        proposal = batch.preview(self.cfg, self.scan_id, selected)
        job = batch.start(self.cfg, self.scan_id, selected, proposal["approval_digest"], confirmed=True)
        result = batch.step(self.cfg, job["batch_id"], confirmed=True, expected_ordinal=0)
        self.assertEqual(result["counts"], {"pending": 0, "completed": 0, "partial": 1, "rejected": 1})
        evidence = get_evidence(self.cfg, item)["observation"]
        self.assertEqual(evidence["extraction_isolation"], PDF_ISOLATION_PROFILE)
        self.assertEqual(evidence["content_coverage"], "partial_pdf_text")
        self.assertEqual(evidence["signals"]["credential_assignment"], 1)
        self.assertIn("annotations_forms", evidence["coverage_gaps"])
        self.assertFalse(evidence["egress_authorized"])

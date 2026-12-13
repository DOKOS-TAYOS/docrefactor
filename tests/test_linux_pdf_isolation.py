"""Synthetic PDF kernel profile admission and mandatory optional-package CI."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import extraction_batch as batch
from docrefactor.core import (AuditError, load_config, OFFICE_ISOLATION_PROFILE,
                               PDF_ISOLATION_PROFILE, COMBINED_ISOLATION_PROFILE)
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import get_evidence
from docrefactor.extraction import extract, extraction_capabilities, pdf_availability, run_worker, effective_isolation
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

    def test_remote_link_observation_under_native_isolation(self) -> None:
        from docrefactor.isolated_pdf_worker import remote_link_fixture

        raw = remote_link_fixture((b"(linked.pdf)", b"(../missing.pdf)",
                                   b"<< /F (unsupported.pdf) >>"))
        expected = run_worker(raw, "pdf")
        self.assertEqual(expected["references"], [
            {"line": 0, "target": "linked.pdf"},
            {"line": 0, "target": "../missing.pdf"},
            {"line": 0, "target": "?"},
        ])
        self.assertEqual(run_worker(raw, "pdf", isolation=PDF_ISOLATION_PROFILE), expected)
        capped = remote_link_fixture((b"(linked.pdf)",) * 129)
        result = run_worker(capped, "pdf", isolation=PDF_ISOLATION_PROFILE)
        self.assertEqual(len(result["references"]), 128)
        self.assertTrue(result["references_truncated"])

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


class CombinedIsolationPolicyTests(PdfPolicyFixture):
    def combined(self):
        self.path.write_text(CONFIG + f'extraction_isolation = "{COMBINED_ISOLATION_PROFILE}"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        self.assertNotEqual(cfg.scope_digest, self.cfg.scope_digest)
        return cfg

    def test_selects_minimal_worker_and_no_optional_pdf_fallback(self) -> None:
        cfg = self.combined()
        expected = {"text": PROFILE, "markdown": PROFILE, "docx": OFFICE_ISOLATION_PROFILE,
                    "xlsx": OFFICE_ISOLATION_PROFILE, "pptx": OFFICE_ISOLATION_PROFILE,
                    "pdf": PDF_ISOLATION_PROFILE}
        for adapter, profile in expected.items():
            self.assertEqual(effective_isolation(COMBINED_ISOLATION_PROFILE, adapter), profile)
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.pdf_availability", return_value="pdf_extra_required"), \
                patch("docrefactor.extraction.bounded_worker") as child:
            capabilities = extraction_capabilities(cfg)
            self.assertEqual(capabilities["available_extensions"],
                             [".docx", ".markdown", ".md", ".pptx", ".txt", ".xlsx"])
            self.assertEqual(capabilities["configured_worker_profiles"][".txt"], PROFILE)
            self.assertNotIn(".pdf", capabilities["configured_worker_profiles"])
            with self.assertRaisesRegex(AuditError, "pdf_extra_required"):
                run_worker(b"", "pdf", isolation=COMBINED_ISOLATION_PROFILE)
            child.assert_not_called()
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.pdf_availability", return_value="available"), \
                patch("docrefactor.extraction.bounded_worker", side_effect=AuditError("extraction_worker_failed")) as child:
            for adapter, module in (("text", "isolated_text_worker"), ("docx", "isolated_office_worker"),
                                    ("pdf", "isolated_pdf_worker")):
                with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                    run_worker(b"", adapter, isolation=COMBINED_ISOLATION_PROFILE)
                self.assertIn("docrefactor." + module, child.call_args.args[0])
            self.assertEqual(child.call_count, 3)


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_PDF_ISOLATION") == "1",
                     "explicit mandatory Linux PDF isolation CI profile")
class LinuxCombinedIsolationTests(PdfPolicyFixture):
    combined = CombinedIsolationPolicyTests.combined

    def test_mixed_batch_records_exact_worker_and_scope(self) -> None:
        from docrefactor.isolated_office_worker import synthetic_archives
        from docrefactor.evidence import review
        cfg = self.combined()
        for adapter, raw in synthetic_archives():
            (self.root / f"sample.{adapter}").write_bytes(raw)
        (self.root / "sample.md").write_bytes(b"[ref](sample.txt)")
        scan_id = scan(cfg)["scan_id"]
        items = {row["relative_path"]: row["item_id"] for row in page(cfg, 0)["items"]}
        names = ("sample.txt", "sample.md", "sample.docx", "sample.xlsx", "sample.pptx", "sample.pdf")
        profiles = (PROFILE, PROFILE, OFFICE_ISOLATION_PROFILE, OFFICE_ISOLATION_PROFILE,
                    OFFICE_ISOLATION_PROFILE, PDF_ISOLATION_PROFILE)
        selected = [items[name] for name in names]
        proposal = batch.preview(cfg, scan_id, selected)
        self.assertEqual(proposal["required_extraction_isolation"], COMBINED_ISOLATION_PROFILE)
        self.assertTrue(all(row["status"] == "pending" for row in proposal["items"]))
        job = batch.start(cfg, scan_id, selected, proposal["approval_digest"], confirmed=True)
        for ordinal, (item, expected) in enumerate(zip(selected, profiles, strict=True)):
            job = batch.step(cfg, job["batch_id"], confirmed=True, expected_ordinal=ordinal)
            result = get_evidence(cfg, item)
            observation = result["observation"]
            self.assertEqual(observation["extraction_isolation"], COMBINED_ISOLATION_PROFILE)
            self.assertEqual(observation["extraction_worker_profile"], expected)
            self.assertEqual(observation["status"], "completed" if ordinal < 2 else "partial")
            self.assertFalse(result["egress_authorized"])
            if ordinal == 5:
                reviewed = review(cfg, item, result["evidence_digest"], "S3", confirmed=True)
                self.assertEqual(reviewed["review"]["label"], "S3")
        self.assertEqual(job["counts"], {"pending": 0, "completed": 2, "partial": 4, "rejected": 0})
        self.assertFalse(job["eligible_for_removal"])

"""Synthetic exact-selection explanation tests."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.conversation import ask
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import item_id, scan, source_id
from docrefactor.structured_results import ask_structured, validate_presentation
from test_formats import sample_docx


class EvidenceExplanationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]
        self.name = "engineering/project-a/report.txt"

    def identity(self, name):
        return item_id(source_id(self.cfg.roots[0]), name)

    def test_exact_revision_and_no_read(self):
        ident = self.identity(self.name)
        evidence = record(self.cfg, ident, confirmed=True)
        review(self.cfg, ident, evidence["evidence_digest"], "S3", confirmed=True)
        db = self.cfg.state / "inventory.sqlite3"
        source = self.cfg.roots[0] / self.name
        before = (db.read_bytes(), source.read_bytes())
        q = "explain evidence: " + self.name
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            answer = ask(self.cfg, q, scan_id=self.scan)
            self.assertEqual(answer, ask(self.cfg, "explicar evidencia: " + self.name))
            fields = answer["explanation"]
            self.assertEqual(fields["evidence_id"], str(evidence["evidence_id"]))
            self.assertEqual(fields["evidence_digest"], evidence["evidence_digest"])
            self.assertEqual(fields["review_state"], "S3")
            self.assertIsNotNone(fields["review_id"])
            self.assertEqual(fields["observation_status"], "completed")
            self.assertFalse(answer["clearance_verified"])
            self.assertFalse(answer["source_content_read"])
            self.assertFalse(answer["state_modified"])
            self.assertNotIn("Fictional engineering", json.dumps(answer))
            table = ask_structured(self.cfg, q, format_name="table")
            self.assertEqual(dict(table["presentation"]["rows"]), fields)
            validate_presentation(answer, "table", table)
            self.assertIsNone(ask_structured(self.cfg, q, format_name="chart")["presentation"])
            reader.assert_not_called()
        self.assertEqual(before, (db.read_bytes(), source.read_bytes()))

    def test_partial_and_unobserved(self):
        q = "explain evidence: " + self.name
        fields = ask(self.cfg, q)["explanation"]
        self.assertEqual(fields["observation_status"], "not_observed")
        self.assertIsNone(fields["evidence_id"])
        (self.cfg.roots[0] / "fiction.docx").write_bytes(sample_docx())
        scan(self.cfg)
        record(self.cfg, self.identity("fiction.docx"), confirmed=True)
        fields = ask(self.cfg, "explain evidence: fiction.docx")["explanation"]
        self.assertEqual(fields["observation_status"], "partial")
        self.assertEqual(fields["review_state"], "awaiting_review")
        self.assertIn("images_ocr", fields["coverage_gaps"])

    def test_denial_unknown_and_stale(self):
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        for path in ("missing.txt", "engineering/project-a/notes.md", "administration/registro.txt", "engineering"):
            with self.subTest(path=path), self.assertRaisesRegex(AuditError, "^unknown_explanation_document$"):
                ask(self.cfg, "explain evidence: " + path)
        for path in ("../report.txt", "/report.txt", "engineering//report.txt", ".", ""):
            with self.subTest(path=path), self.assertRaises(AuditError):
                ask(self.cfg, "explain evidence: " + path)
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            ask(self.cfg, "explain evidence: " + self.name, scan_id=self.scan)
        with self.assertRaises(AuditError):
            ask(self.cfg, "explain evidence: " + self.name, root_index=True)

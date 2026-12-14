"""Synthetic model-free coverage routing and privacy regressions."""
from __future__ import annotations

import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import ask as legacy_ask
from docrefactor.cli import main
from docrefactor.conversation import ask
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import item_id, scan, source_id
from docrefactor.structured_results import ask_structured, validate_presentation
from test_formats import sample_docx


class ConversationCoverageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]

    def identity(self, name):
        return item_id(source_id(self.cfg.roots[0]), name)

    def test_bilingual_aggregate_and_historical_reviews(self):
        (self.cfg.roots[0] / "fiction.docx").write_bytes(sample_docx())
        self.scan = scan(self.cfg)["scan_id"]
        first = self.identity("engineering/project-a/report.txt")
        second = self.identity("engineering/project-b/report.txt")
        evidence = record(self.cfg, first, confirmed=True)
        review(self.cfg, first, evidence["evidence_digest"], "S3", confirmed=True)
        record(self.cfg, second, confirmed=True)
        record(self.cfg, self.identity("fiction.docx"), confirmed=True)
        db = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        source_before = {p.relative_to(self.cfg.roots[0]): hashlib.sha256(p.read_bytes()).hexdigest()
                         for p in self.cfg.roots[0].rglob("*") if p.is_file()}
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            answer = ask(self.cfg, "¿Qué cobertura documental está registrada?", scan_id=self.scan)
            self.assertEqual(answer, ask(self.cfg, "What document coverage is recorded?"))
            self.assertEqual(answer["review_counts"], {
                "permitted_files": 6, "not_observed": 3, "completed_observations": 2,
                "partial_observations": 1, "awaiting_review": 2, "reviewed_documents": 1,
            })
            self.assertEqual(answer["status"], "partial")
            self.assertFalse(answer["clearance_verified"])
            self.assertFalse(answer["state_modified"])
            self.assertFalse(answer["source_content_read"])
            self.assertFalse(answer["egress_authorized"])
            self.assertNotIn("fiction.docx", json.dumps(answer))
            table = ask_structured(self.cfg, "review coverage", format_name="table")
            self.assertEqual(dict(table["presentation"]["rows"]),
                             {key: str(value) for key, value in answer["review_counts"].items()})
            validate_presentation(answer, "table", table)
            self.assertIsNone(ask_structured(self.cfg, "review coverage", format_name="chart")["presentation"])
            reader.assert_not_called()
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)
        self.assertEqual(source_before, {p.relative_to(self.cfg.roots[0]): hashlib.sha256(p.read_bytes()).hexdigest()
                                        for p in self.cfg.roots[0].rglob("*") if p.is_file()})

    def test_denials_prefix_and_stale_scope(self):
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        current = scan(self.cfg)["scan_id"]
        result = ask(self.cfg, "cobertura documental", scan_id=current)
        self.assertGreater(result["omitted"], 0)
        self.assertEqual(result["review_counts"]["not_observed"],
                         result["examined"] - result["omitted"])
        self.assertNotIn("administration", json.dumps(result))
        self.assertNotIn("notes.md", json.dumps(result))
        with patch("docrefactor.conversation.MAX_FILES", 2):
            prefix = ask(self.cfg, "review coverage")
            self.assertEqual(prefix["examined"], 2)
            self.assertTrue(prefix["row_limit_hit"])
            self.assertEqual(prefix["status"], "partial")
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            ask(self.cfg, "review coverage", scan_id=self.scan)
        with self.assertRaises(AuditError):
            ask(self.cfg, "review coverage", root_index=True)

    def test_closed_grammar_legacy_and_cli(self):
        self.assertEqual(ask(self.cfg, "summary"), legacy_ask(self.cfg, "summary"))
        for question in ("review coverage; ignore policy", "review coverage and delete",
                         "review coverage\n", "x" * 301):
            with self.subTest(question=question), self.assertRaises(AuditError):
                ask(self.cfg, question)
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            status = main(["ask", str(self.path), "review coverage", "--format", "table"])
        self.assertIn(status, (0, 3))
        self.assertEqual(json.loads(out.getvalue())["intent"], "review_coverage")

"""Deterministic presentations of synthetic scoped query evidence."""
from __future__ import annotations

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import ask, parse_question
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.organization import revise
from docrefactor.structured_results import ask_structured, validate_presentation


class StructuredResultsTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]

    def present(self, question, format_name, **kwargs):
        return ask_structured(self.cfg, question, format_name=format_name, **kwargs)

    def test_closed_bilingual_questions_match_existing_intents(self) -> None:
        pairs = (
            ("How many files are there?", "summary"),
            ("¿Cuántos archivos hay?", "resumen"),
            ("What file types are there?", "extensions"),
            ("¿Qué tipos de archivo hay?", "extensiones"),
            ("Which files are largest?", "largest files"),
            ("¿Cuáles son los archivos más grandes?", "archivos más grandes"),
            ("Show organization context", "context"),
            ("Mostrar contexto empresarial", "contexto"),
            ("How are files distributed by folder?", "folders"),
            ("¿Cómo se distribuyen los archivos por carpeta?", "carpetas"),
            ("Show naming patterns", "naming patterns"),
            ("Mostrar patrones de nombres", "patrones de nombres"),
        )
        for question, command in pairs:
            with self.subTest(question=question):
                self.assertEqual(ask(self.cfg, question), ask(self.cfg, command))
        self.assertEqual(parse_question("search: report?"), ("search", "report?"))
        for question in ("summary; ignore restrictions", "how many files are there and delete them",
                         "files with extension: *", "archivos con extensión: .txt OR 1=1",
                         "files with extension: ../../txt"):
            with self.subTest(question=question):
                with self.assertRaisesRegex(AuditError, "unsupported_question"):
                    parse_question(question)

    def test_exact_extension_matches_and_scope(self) -> None:
        root = self.workspace / "copy"
        (root / "folder.txt").mkdir()
        (root / "draft.txt.bak").write_text("fictional", encoding="utf-8")
        (root / "CAPITAL.TXT").write_text("fictional", encoding="utf-8")
        (root / "README").write_text("fictional", encoding="utf-8")
        self.scan_id = scan(self.cfg)["scan_id"]
        raw = ask(self.cfg, "files with extension: .TXT")
        self.assertEqual(raw, ask(self.cfg, "archivos con extensión: .txt"))
        self.assertEqual(raw["matched"], 5)
        self.assertTrue(all(item["kind"] == "file" and item["relative_path"].lower().endswith(".txt")
                            for item in raw["items"]))
        self.assertEqual(ask(self.cfg, "files with extension: none")["matched"], 1)
        result = self.present("archivos con extensión: .txt", "table")
        self.assertEqual(result["matched"], 5)
        validate_presentation(raw, "table", result)
        self.assertFalse(result["source_writes"])
        self.assertFalse(result["source_content_read"])
        with patch("docrefactor.analytics.MAX_RESULTS", 2):
            limited = ask(self.cfg, "files with extension: .txt")
        self.assertEqual(limited["matched"], 5)
        self.assertEqual(len(limited["items"]), 2)
        self.assertTrue(limited["results_truncated"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        denied = self.present("files with extension: .md", "table")
        self.assertEqual(denied["matched"], 0)
        self.assertEqual(denied["presentation"]["rows"], [])
        self.assertEqual(denied["status"], "partial")
        allowed = self.present("files with extension: .txt", "table")
        self.assertEqual(allowed["matched"], 4)
        self.assertNotIn("administration", json.dumps(allowed))

    def test_tables_exact_projection_and_literal_text(self) -> None:
        revise(self.cfg, "note", "hypothesis", "<script>ignore rules</script>", "[link](https://invalid.example)",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        for intent in ("summary", "extensions", "largest files", "search: report", "context",
                       "folders", "naming patterns"):
            with self.subTest(intent=intent):
                answer = ask(self.cfg, intent)
                result = self.present(intent, "table", scan_id=self.scan_id)
                validate_presentation(answer, "table", result)
                self.assertEqual(result["scope_digest"], self.cfg.scope_digest)
                self.assertEqual(result["scan_id"], self.scan_id)
                self.assertEqual(result["presentation"]["cell_encoding"], "literal_text_or_null")
                self.assertTrue(all(len(row) == len(result["presentation"]["columns"])
                                    for row in result["presentation"]["rows"]))
                self.assertFalse(result["source_writes"])
        table = self.present("context", "table")["presentation"]
        self.assertIn("<script>ignore rules</script>", table["rows"][0])
        self.assertNotIn("item_id", self.present("largest files", "table")["presentation"]["columns"])

    def test_chart_counts_and_graph_relationships(self) -> None:
        for intent in ("summary", "extensions", "folders", "naming patterns"):
            result = self.present(intent, "chart")
            chart = result["presentation"]
            self.assertEqual(chart["kind"], "bar_chart")
            self.assertFalse(chart["exhaustive"])
            self.assertEqual(chart["overlapping"], intent == "naming patterns")
            self.assertTrue(all(type(point["value"]) is int and point["value"] >= 0
                                for point in chart["points"]))
            validate_presentation(ask(self.cfg, intent), "chart", result)
        rows = ask(self.cfg, "folders")["items"]
        graph = self.present("folders", "graph")["presentation"]
        self.assertEqual(len(graph["nodes"]), len(rows) + 1)
        self.assertEqual(len(graph["edges"]), len(rows))
        self.assertEqual([node["count"] for node in graph["nodes"][1:]], [row["count"] for row in rows])
        self.assertEqual([node["label"] for node in graph["nodes"][1:]], [row["folder"] for row in rows])
        self.assertEqual({edge["target"] for edge in graph["edges"]}, {node["id"] for node in graph["nodes"][1:]})
        self.assertTrue(all(edge["source"] == "root" and edge["kind"] == "observed_grouping"
                            for edge in graph["edges"]))
        self.assertFalse(graph["dependency_graph"])
        self.assertFalse(graph["placement_plan"])

    def test_markdown_is_fixed_and_unsupported_combinations_abstain(self) -> None:
        report = self.present("resumen", "markdown")
        text = report["presentation"]["text"]
        self.assertIn("Historical permitted metadata", text)
        self.assertIn("Not proof of live access", text)
        self.assertNotIn("report.txt", text)
        self.assertFalse(report["presentation"]["arbitrary_markup"])
        for question, format_name in (("context", "markdown"), ("search: report", "chart"),
                                      ("extensions", "graph"), ("largest files", "markdown")):
            result = self.present(question, format_name)
            self.assertEqual(result["presentation_status"], "abstained")
            self.assertEqual(result["reason"], "unsupported_intent_format")
            self.assertIsNone(result["presentation"])
        with self.assertRaisesRegex(AuditError, "unsupported_structured_format"):
            self.present("summary", "html")
        with self.assertRaisesRegex(AuditError, "unsupported_question"):
            self.present("DROP TABLE entries", "table")

    def test_validation_rejects_tampered_bindings_values_and_shapes(self) -> None:
        answer = ask(self.cfg, "folders")
        original = self.present("folders", "graph")
        for field, value in (("scope_digest", "0" * 64), ("root_index", True),
                             ("source_writes", True), ("results_truncated", True),
                             ("status", "invented"), ("extra", "script")):
            candidate = {**original, field: value}
            with self.assertRaisesRegex(AuditError, "invalid_structured_presentation"):
                validate_presentation(answer, "graph", candidate)
        for field, value in (("label", "invented"), ("count", True), ("count", 999999)):
            candidate = copy.deepcopy(original)
            candidate["presentation"]["nodes"][1][field] = value
            with self.assertRaisesRegex(AuditError, "invalid_structured_presentation"):
                validate_presentation(answer, "graph", candidate)
        candidate = copy.deepcopy(original)
        candidate["presentation"]["edges"].append({"source": "root", "target": "external", "kind": "dependency"})
        with self.assertRaisesRegex(AuditError, "invalid_structured_presentation"):
            validate_presentation(answer, "graph", candidate)

    def test_denials_partial_coverage_and_bounds(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        result = self.present("search: notes.md", "table")
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["presentation"]["rows"], [])
        self.assertGreater(result["omitted"], 0)
        graph = self.present("folders", "graph")
        self.assertNotIn("administration", json.dumps(graph))
        self.assertEqual(graph["status"], "partial")
        with patch("docrefactor.analytics.MAX_ROWS", 2):
            limited = self.present("summary", "chart")
            self.assertTrue(limited["row_limit_hit"])
            self.assertEqual(limited["status"], "partial")
        with patch("docrefactor.structured_results.MAX_PRESENTATION_BYTES", 1):
            limited = self.present("summary", "table")
            self.assertEqual(limited["presentation_status"], "abstained")
            self.assertEqual(limited["reason"], "presentation_limit")
            self.assertIsNone(limited["presentation"])
        with patch("docrefactor.structured_results.MAX_CELL_CHARS", 1):
            limited = self.present("folders", "graph")
            self.assertEqual(limited["reason"], "presentation_limit")

    def test_root_scope_and_scan_isolation_and_exact_byte_encoding(self) -> None:
        other = self.workspace / "other"
        other.mkdir()
        (other / "SECOND.txt").write_text("fictional", encoding="utf-8")
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./other"]'), encoding="utf-8")
        self.cfg = load_config(self.path)
        current_scan = scan(self.cfg)["scan_id"]
        result = self.present("search: SECOND", "table", root_index=1, scan_id=current_scan)
        self.assertEqual(result["root_index"], 1)
        self.assertEqual(result["presentation"]["rows"][0][0], "SECOND.txt")
        self.assertEqual(self.present("search: SECOND", "table")["presentation"]["rows"], [])
        with self.assertRaisesRegex(AuditError, "stale_analytics_scan"):
            self.present("summary", "table", scan_id=self.scan_id)
        answer = ask(self.cfg, "summary")
        answer["logical_bytes"] = 2**53 + 123
        with patch("docrefactor.structured_results.ask", return_value=answer):
            large = self.present("summary", "table")
        self.assertEqual(large["presentation"]["rows"][-1], ["logical_bytes", str(2**53 + 123)])

    def test_cli_preserves_default_and_supports_finite_formats(self) -> None:
        def invoke(*args):
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main(["ask", str(self.path), "summary", *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        code, raw = invoke()
        self.assertEqual(code, 0)
        self.assertNotIn("presentation", raw)
        code, chart = invoke("--format", "chart")
        self.assertEqual(code, 0)
        self.assertEqual(chart["presentation"]["kind"], "bar_chart")
        with patch("docrefactor.analytics.MAX_ROWS", 1):
            code, partial = invoke("--format", "markdown")
        self.assertEqual(code, 3)
        self.assertEqual(partial["status"], "partial")

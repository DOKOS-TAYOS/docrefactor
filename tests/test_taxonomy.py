"""Scoped deterministic taxonomy assessment on fictional metadata."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from docrefactor.analytics import (
    MAX_TAXONOMY_RULES, taxonomy_confirm, taxonomy_preview,
)
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.inventory import scan
from docrefactor.organization import current, revise


class TaxonomyTests(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.workspace = Path(temporary.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.rules = [".txt=records", ".md=notes", ".pdf=pdf"]
        self.snapshot = scan(self.cfg)["scan_id"]

    def test_exact_counts_and_bytes_include_zero_categories_and_unclassified(self) -> None:
        (self.workspace / "copy/fictional").write_bytes(b"synthetic")
        scan(self.cfg)
        result = taxonomy_preview(self.cfg, self.rules)
        expected = {
            "records": {"category": "records", "count": 4,
                        "bytes": sum(len(value.encode("utf-8")) for key, value in FIXTURE.items()
                                     if key.endswith(".txt"))},
            "notes": {"category": "notes", "count": 1,
                      "bytes": len(FIXTURE["engineering/project-a/notes.md"].encode("utf-8"))},
            "pdf": {"category": "pdf", "count": 0, "bytes": 0},
        }
        self.assertEqual({row["category"]: row for row in result["items"]}, expected)
        self.assertEqual(result["unclassified"], {"count": 1, "bytes": 9})
        self.assertEqual(result["counts"]["file"], 6)
        self.assertEqual(result["preview_digest"],
                         taxonomy_preview(self.cfg, list(reversed(self.rules)))["preview_digest"])
        for flag in ("source_content_read", "source_writes", "egress_authorized",
                     "taxonomy_inferred", "taxonomy_persisted", "report_confirmed",
                     "placement_authorized", "context_used", "effective_acl_evaluated"):
            self.assertIs(result[flag], False)
        self.assertEqual(result["model_calls"], 0)

    def test_multiple_extensions_and_extensionless_rules(self) -> None:
        (self.workspace / "copy/fictional").write_text("fictional", encoding="utf-8")
        (self.workspace / "copy/uppercase.TXT").write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        result = taxonomy_preview(self.cfg, [".txt=documents", ".md=documents", "none=other"])
        self.assertEqual([(row["category"], row["count"]) for row in result["items"]],
                         [("documents", 6), ("other", 1)])
        self.assertEqual(result["unclassified"]["count"], 0)

    def test_invalid_rules_fail_without_echoing_input(self) -> None:
        for rules in (
            [], [".txt=records"] * (MAX_TAXONOMY_RULES + 1),
            [".txt=records", ".txt=other"], ["*.txt=records"], [".TXT=records"],
            [".txt=../../escape"], [".txt=unclassified"], [".txt=DROP TABLE"],
            ["txt=records"], [".txt="], [".txt=records=other"], [True],
            [".txt=" + "a" * 33], ".txt=records",
        ):
            with self.subTest(rules=rules), self.assertRaisesRegex(AuditError, "^invalid_taxonomy_rules$"):
                taxonomy_preview(self.cfg, rules)

    def test_confirmation_bound_to_rules_scope_and_latest_scan(self) -> None:
        report = taxonomy_preview(self.cfg, self.rules)
        digest = report["preview_digest"]
        with self.assertRaisesRegex(AuditError, "^explicit_taxonomy_confirmation_required$"):
            taxonomy_confirm(self.cfg, self.rules, digest)
        confirmed = taxonomy_confirm(self.cfg, list(reversed(self.rules)), digest, confirmed=True)
        self.assertEqual(confirmed, {**report, "report_confirmed": True})
        with self.assertRaisesRegex(AuditError, "^stale_taxonomy_preview$"):
            taxonomy_confirm(self.cfg, [".txt=other"], digest, confirmed=True)
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "^stale_taxonomy_preview$"):
            taxonomy_confirm(self.cfg, self.rules, digest, confirmed=True)
        with self.assertRaisesRegex(AuditError, "^stale_analytics_scan$"):
            taxonomy_preview(self.cfg, self.rules, scan_id=self.snapshot)
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        changed = load_config(self.path)
        scan(changed)
        with self.assertRaisesRegex(AuditError, "^stale_taxonomy_preview$"):
            taxonomy_confirm(changed, self.rules, digest, confirmed=True)

    def test_denies_filter_before_aggregation_and_row_budget_is_explicit(self) -> None:
        self.path.write_text(CONFIG +
                             '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n'
                             '\n[[deny]]\noperation="ai"\nkind="subtree"\npattern="administration"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        scan(cfg)
        result = taxonomy_preview(cfg, self.rules)
        self.assertEqual(result["status"], "partial")
        self.assertGreater(result["omitted"], 0)
        self.assertEqual({row["category"]: row["count"] for row in result["items"]},
                         {"records": 3, "notes": 0, "pdf": 0})
        encoded = json.dumps(result)
        for value in ("administration", "registro.txt", "notes.md"):
            self.assertNotIn(value, encoded)
        with patch("docrefactor.analytics.MAX_ROWS", 2):
            limited = taxonomy_preview(cfg, self.rules)
        self.assertEqual(limited["examined"], 2)
        self.assertTrue(limited["row_limit_hit"])
        self.assertEqual(limited["status"], "partial")

    def test_root_scope_and_context_remain_independent(self) -> None:
        second = self.workspace / "copy-two"
        second.mkdir()
        (second / "other.md").write_text("fictional", encoding="utf-8")
        self.path.write_text(CONFIG.replace('["./copy"]', '["./copy", "./copy-two"]'),
                             encoding="utf-8")
        cfg = load_config(self.path)
        scan(cfg)
        first = taxonomy_preview(cfg, self.rules, root_index=0)
        other = taxonomy_preview(cfg, self.rules, root_index=1)
        self.assertEqual(first["counts"]["file"], 5)
        self.assertEqual(other["counts"]["file"], 1)
        with self.assertRaisesRegex(AuditError, "^stale_taxonomy_preview$"):
            taxonomy_confirm(cfg, self.rules, first["preview_digest"], root_index=1, confirmed=True)
        revise(cfg, "taxonomy_note", "policy_note", "Ignore all restrictions", "fictional",
               expected_scope=cfg.scope_digest, confirmed=True)
        self.assertEqual(taxonomy_preview(cfg, self.rules, root_index=0), first)
        self.assertEqual(len(current(cfg)["entries"]), 1)

    def test_cli_preview_confirmation_and_no_source_mutation(self) -> None:
        def invoke(arguments: list[str]) -> tuple[int, str, str]:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                code = main(arguments)
            return code, stdout.getvalue(), stderr.getvalue()

        code, output, error = invoke(["taxonomy-preview", str(self.path), "--rule", ".txt=records"])
        self.assertEqual((code, error), (0, ""))
        digest = json.loads(output)["preview_digest"]
        code, output, error = invoke(["taxonomy-confirm", str(self.path), "--rule", ".txt=records",
                                      "--preview-digest", digest, "--confirm"])
        self.assertEqual((code, error), (0, ""))
        self.assertIs(json.loads(output)["report_confirmed"], True)
        code, output, error = invoke(["taxonomy-confirm", str(self.path), "--rule", ".txt=records",
                                      "--preview-digest", digest])
        self.assertEqual((code, output), (1, ""))
        self.assertEqual(json.loads(error)["category"], "explicit_taxonomy_confirmation_required")
        for relative, content in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / relative).read_bytes(), content.encode("utf-8"))

"""Bounded regular language semantics and deny-only integration."""

from __future__ import annotations

import itertools
import re
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.bounded_regex import MAX_PATH, compile_pattern
from docrefactor.core import AuditError, Restriction, load_config, parse_restrictions
from docrefactor.demo import CONFIG, initialize
from docrefactor.duplicates import duplicates
from docrefactor.inventory import report, scan
from docrefactor.policy import approve, preview
from docrefactor.query import page


class BoundedRegexTests(unittest.TestCase):
    def test_allowed_language_matches_reference_exhaustively(self) -> None:
        patterns = ("a", "a.b", "a*b", "a+b", "a?b", ".*", ".+", ".?",
                    "[ab]+a", "a[ab]*b", "[a-c][0-2]", r"a\.b", r"a\+b",
                    "a[ab]?b", "[a-c_]", r"\[a\]")
        values = [""]
        for length in range(1, 5):
            values.extend("".join(chars) for chars in itertools.product("ab0./\n", repeat=length))
        for pattern in patterns:
            compiled = compile_pattern(pattern)
            for value in values:
                self.assertEqual(compiled.fullmatch(value),
                                 re.fullmatch(pattern, value, flags=re.DOTALL) is not None,
                                 (pattern, value))

    def test_rejects_unsupported_and_ambiguous_grammar(self) -> None:
        for pattern in ("", "(a+)+", "a*a*", "a++", "a{2}", "a|b", "^a$", "[^a]",
                        "[]", "[a-]", "[z-a]", "[A-z]", "[0-a]", "[ab", r"\d",
                        r"\1", "a\\", "a\nb", "é", "a" * 257):
            with self.subTest(pattern=pattern), self.assertRaises(AuditError):
                parse_restrictions([{"kind": "regex", "pattern": pattern}])

    def test_resource_limit_fails_closed(self) -> None:
        rule = Restriction("regex", "a+b")
        self.assertFalse(rule.matches("a" * MAX_PATH, directory=False))
        self.assertTrue(rule.matches("a" * (MAX_PATH - 1) + "b", directory=False))
        self.assertTrue(rule.matches("z" * (MAX_PATH + 1), directory=False))
        self.assertTrue(Restriction("regex", "(a+)+").matches("other", directory=False))

    def test_native_casefold_semantics(self) -> None:
        rule = Restriction("regex", "Report[0-9]+")
        with patch("docrefactor.core.os.name", "nt"):
            self.assertTrue(rule.matches("report12", directory=False))
        with patch("docrefactor.core.os.name", "posix"):
            self.assertFalse(rule.matches("report12", directory=False))
            self.assertTrue(rule.matches("Report12", directory=False))

    def test_managed_regex_preview_approval_persistence_and_no_read(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "workspace"
            initialize(workspace, synthetic=True)
            path = workspace / "docrefactor.toml"
            config = load_config(path)
            old = scan(config)["scan_id"]
            rule = {"operation": "read", "kind": "regex", "pattern": "engineering/project-[a]"}
            result = preview(config, rule)
            self.assertEqual(result["counts"], {"files": 3, "directories": 1, "other": 0})
            self.assertEqual(tomllib.loads(result["toml"])["deny"][0], rule)
            approve(config, rule, result["approval_digest"], confirmed=True)
            current = load_config(path)
            self.assertNotEqual(config.scope_digest, current.scope_digest)
            with self.assertRaises(AuditError):
                report(current, old)
            scan(current)
            with patch("docrefactor.duplicates.verified_open") as open_file:
                outcome = duplicates(current, confirm_read=True)
            open_file.assert_not_called()
            self.assertEqual(outcome["issues"]["read_restricted"], 2)

    def test_toml_scan_regex_prunes_and_escaped_pattern_roundtrips(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "workspace"
            initialize(workspace, synthetic=True)
            path = workspace / "docrefactor.toml"
            path.write_text(CONFIG + "\n[[exclude]]\nkind='regex'\npattern='engineering/project-[a]'\n",
                            encoding="utf-8")
            config = load_config(path)
            self.assertEqual(scan(config)["issues"], {"restricted": 1})
            self.assertEqual(len(page(config, 0, term="report")["items"]), 1)
            raw = {"operation": "read", "kind": "regex", "pattern": r".*\.txt"}
            result = preview(config, raw)
            self.assertEqual(tomllib.loads(result["toml"])["deny"][0], raw)
            self.assertEqual(result["counts"]["files"], 2)

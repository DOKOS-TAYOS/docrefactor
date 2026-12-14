"""Artificial response boundary tests; never invoke or acquire a model."""
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


class SemanticResponseResearchTests(unittest.TestCase):
    def setUp(self) -> None:
        path = Path(__file__).resolve().parents[1] / "research/local_model/semantic_response.py"
        spec = importlib.util.spec_from_file_location("semantic_response", path)
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)

    def decode(self, raw: bytes, **overrides: object) -> tuple[dict[str, object], str]:
        flags = {"reasoning": b"", "framing_verified": True, "completed": True,
                 "truncated": False, "exit_code": 0}
        return self.module.decode(raw, **{**flags, **overrides})

    def test_exact_categories_and_explicit_abstention(self) -> None:
        for raw, category in ((b"records", "records"), (b"finance", "finance")):
            with self.subTest(raw=raw):
                self.assertEqual(self.decode(raw), (
                    {"status": "predicted", "category": category, "dispatched": True},
                    "exact_category"))
        self.assertEqual(self.decode(b"abstain"), (
            {"status": "abstained", "category": None, "dispatched": True},
            "explicit_abstention"))

    def test_no_transcript_rescue_or_extra_tokens(self) -> None:
        for raw in (b"", b"records\n", b" finance", b"Records", b"records records",
                    b"User: finance\nAssistant: records", b"<think>finance</think>records",
                    b"record", b"finance\x00", b"\xff", b"records\nDone", b"x" * 33,
                    b'{"category":"records"}', b"null", b"yes"):
            with self.subTest(raw=raw):
                result, reason = self.decode(raw)
                self.assertEqual(result, {"status": "invalid", "category": None, "dispatched": True})
                self.assertIn(reason, {"response_size_invalid", "response_category_invalid"})

    def test_valid_word_is_insufficient_without_completion_and_framing(self) -> None:
        cases = (({"framing_verified": False}, "response_framing_unverified"),
                 ({"completed": False}, "response_incomplete"),
                 ({"truncated": True}, "response_incomplete"),
                 ({"reasoning": b"fictional reasoning"}, "unexpected_reasoning"),
                 ({"exit_code": 7}, "runtime_failed"),
                 ({"exit_code": False}, "response_boundary_invalid"),
                 ({"completed": 1}, "response_boundary_invalid"),
                 ({"framing_verified": "yes"}, "response_boundary_invalid"),
                 ({"truncated": None}, "response_boundary_invalid"),
                 ({"reasoning": ""}, "response_boundary_invalid"))
        for flags, expected in cases:
            with self.subTest(flags=flags):
                result, reason = self.decode(b"records", **flags)
                self.assertEqual(result, {"status": "error" if expected == "runtime_failed" else "invalid",
                                          "category": None, "dispatched": True})
                self.assertEqual(reason, expected)
        self.assertEqual(self.decode("records")[1], "response_boundary_invalid")

    def test_closed_diagnostics_do_not_echo_raw_output(self) -> None:
        result, reason = self.decode(b"fictional-sensitive-text")
        self.assertNotIn("fictional-sensitive-text", str((result, reason)))
        self.assertEqual(set(result), {"status", "category", "dispatched"})

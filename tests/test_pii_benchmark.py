"""Synthetic span truth, context tradeoffs and explicit abstentions."""
from __future__ import annotations

import json
import unittest

from docrefactor.pii_benchmark import detect, evaluate, fixtures, truth


class PiiBenchmarkTests(unittest.TestCase):
    def test_exact_span_annotations_and_offsets(self) -> None:
        for fixture in fixtures():
            for label, start, end in truth(fixture):
                self.assertIn((label, fixture.text[start:end]), fixture.annotations)
        fixture = next(row for row in fixtures() if row.name == "phone-repeat")
        self.assertEqual(len(truth(fixture)), 2)
        self.assertEqual(detect(fixture.text, contextual=True), truth(fixture))

    def test_context_is_subset_not_clearance(self) -> None:
        for fixture in fixtures():
            self.assertLessEqual(detect(fixture.text, contextual=True),
                                 detect(fixture.text, contextual=False))
        result = evaluate()
        shape = result["methods"]["shape"]["span_metrics"]
        contextual = result["methods"]["contextual"]["span_metrics"]
        for label in ("telephone_number", "government_identifier", "bank_account"):
            self.assertGreater(shape[label]["fp"], contextual[label]["fp"])
            self.assertGreater(shape[label]["tp"], contextual[label]["tp"])
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["clearance_authorized"])

    def test_gold_and_unsupported_classes(self) -> None:
        result = evaluate()
        self.assertEqual(result["span_fixtures"], 20)
        self.assertEqual(result["gold_documents"], 55)
        for method in result["methods"].values():
            for label in ("person_name", "postal_address"):
                self.assertEqual(method["span_metrics"][label]["status"], "not_evaluated")
                self.assertIsNone(method["gold_v3_document_metrics"][label]["recall_all_positives"])
            self.assertEqual(method["gold_v3_document_metrics"]["telephone_number"]["positive_documents"], 2)
            self.assertTrue(any(row["status"] == "not_evaluated" for row in method["gold_v3_rows"]))
        serialized = json.dumps(result)
        for raw in ("+1 202 555 0142", "00000000X", "XX00 TEST 0000 0000"):
            self.assertNotIn(raw, serialized)

    def test_reproducibility_and_bound(self) -> None:
        first, second = evaluate(), evaluate()
        for result in (first, second):
            for method in result["methods"].values():
                method.pop("seconds")
        self.assertEqual(first, second)
        with self.assertRaisesRegex(ValueError, "research_text_limit"):
            detect("x" * (1024**2 + 1), contextual=True)

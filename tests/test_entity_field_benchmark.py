"""Explicit-field research labels, bounded recognition and abstentions."""
from __future__ import annotations

import json
import unittest

from docrefactor.entity_field_benchmark import detect_fields, evaluate, extension, MAX_FIELDS
from docrefactor.pii_benchmark import truth
from docrefactor.text_worker import MAX_BYTES


class EntityFieldBenchmarkTests(unittest.TestCase):
    def test_exact_spans_and_constrained_subset(self) -> None:
        for doc in extension():
            for label, start, end in truth(doc):
                self.assertIn((label, doc.text[start:end]), doc.annotations)
            self.assertLessEqual(detect_fields(doc.text, constrained=True),
                                 detect_fields(doc.text, constrained=False))
        doc = next(d for d in extension() if d.name == "mixed-fields")
        self.assertEqual(detect_fields(doc.text, constrained=True), truth(doc))

    def test_metrics_and_gold_abstention(self) -> None:
        report = evaluate()
        self.assertEqual(report["span_fixtures"], 38)
        self.assertEqual(report["gold_documents"], 55)
        self.assertFalse(report["general_ner_evaluated"])
        self.assertFalse(report["clearance_authorized"])
        self.assertFalse(report["candidate_adopted"])
        for label in ("person_name", "postal_address"):
            broad = report["methods"]["field_only"]["span_metrics"][label]
            constrained = report["methods"]["constrained"]["span_metrics"][label]
            self.assertGreater(broad["fp"], constrained["fp"])
            self.assertGreater(broad["tp"], constrained["tp"])
        self.assertEqual(report["methods"]["constrained"]["gold_metrics"]["person_name"]["abstained_positive"], 1)
        self.assertNotIn("Áurea Ejemplo Ficticia", json.dumps(report, ensure_ascii=False))

    def test_bounds_and_no_cross_line_match(self) -> None:
        self.assertEqual(detect_fields("Name:\nFictional Person", constrained=False), set())
        with self.assertRaisesRegex(ValueError, "research_field_limit"):
            detect_fields("Name: Fictional Person\n" * (MAX_FIELDS+1), constrained=True)
        with self.assertRaisesRegex(ValueError, "research_text_limit"):
            detect_fields("x" * (MAX_BYTES+1), constrained=True)

    def test_reproducibility(self) -> None:
        first, second = evaluate(), evaluate()
        for result in (first, second):
            for method in result["methods"].values():
                method.pop("seconds")
        self.assertEqual(first, second)

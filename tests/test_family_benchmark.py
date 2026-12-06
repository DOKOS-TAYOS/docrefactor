"""Independent labels, conservative scoring and family ambiguity."""
from __future__ import annotations

import unittest

from docrefactor.family_benchmark import evaluate, fixtures, lexical_name, metric


class FamilyBenchmarkTests(unittest.TestCase):
    def test_pair_labels_and_ambiguity(self) -> None:
        result = evaluate()
        self.assertEqual(result["documents"], 24)
        self.assertEqual(result["pairs"], 276)
        rows = {(row["left"], row["right"]): row for row in result["rows"]}
        false_candidate = rows[("engineering/design_v1.txt", "engineering/design_v9.txt")]
        self.assertTrue(false_candidate["baseline"])
        self.assertFalse(false_candidate["same_family"])
        renamed = rows[("engineering/design_v1.txt", "engineering/assembly redesign.txt")]
        self.assertFalse(renamed["baseline"])
        self.assertTrue(renamed["same_family"])
        cross_folder = rows[("engineering/design_v1.txt", "archive/design_rev3.txt")]
        self.assertTrue(cross_folder["same_family"])
        self.assertTrue(cross_folder["byte_equal"])
        self.assertFalse(cross_folder["baseline"])
        unknown = rows[("engineering/design_v1.txt", "es/acta 2026.md")]
        self.assertIsNone(unknown["same_family"])
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["threshold_selected"])
        self.assertFalse(result["automatic_current"])
        self.assertFalse(result["eligible_for_removal"])

    def test_symmetric_name_scores_and_abstention(self) -> None:
        docs = fixtures()
        self.assertEqual(lexical_name(docs[0], docs[2]), lexical_name(docs[2], docs[0]))
        self.assertIsNone(lexical_name(docs[0], docs[3]))
        result = evaluate()
        rows = {(row["left"], row["right"]): row for row in result["rows"]}
        self.assertEqual(rows[("short/plan_v1.txt", "short/plan_v2.txt")]["content_status"],
                         "insufficient_text_tokens")
        self.assertEqual(rows[("bad/invalid_v1.txt", "bad/invalid_v2.txt")]["content_status"],
                         "unsupported_text_encoding")
        for score in result["content_similarity_all"].values():
            self.assertGreaterEqual(score["abstained_positive"], 2)
            self.assertGreater(score["unknown_truth"], 0)

    def test_metrics_keep_unknown_and_abstention_distinct(self) -> None:
        rows = [{"same_family": value} for value in (True, True, False, False, None)]
        result = metric(rows, [True, None, True, None, True])
        self.assertEqual(result["tp"], 1)
        self.assertEqual(result["fp"], 1)
        self.assertEqual(result["abstained_positive"], 1)
        self.assertEqual(result["abstained_negative"], 1)
        self.assertEqual(result["unknown_truth"], 1)
        self.assertEqual(result["recall_observed"], 1)
        self.assertEqual(result["recall_all_positives"], 0.5)

    def test_candidate_is_additive_and_reproducible(self) -> None:
        first, second = evaluate(), evaluate()
        first.pop("seconds")
        second.pop("seconds")
        self.assertEqual(first, second)
        baseline = first["baseline_all"]
        for candidate in first["name_candidate_all"].values():
            self.assertGreaterEqual(candidate["tp"], baseline["tp"])
            self.assertGreaterEqual(candidate["fp"], baseline["fp"])

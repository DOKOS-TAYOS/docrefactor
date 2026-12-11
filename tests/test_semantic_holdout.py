"""Synthetic tests of the model-free holdout protocol, not a held-out corpus."""
from __future__ import annotations

import unittest
from copy import deepcopy
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.semantic_holdout import freeze_cases, freeze_labels, run_baselines, score_baselines


def fictional_cases() -> list[dict]:
    # Deliberately visible test cases. Never interpret these as independent.
    return [
        {"key": "c001", "organization": "org-001", "family": "family-001", "locale": "en",
         "content": "Fictional council recorded a decision.", "supporters": ["work/agenda.txt", "work/protocol.txt"],
         "links": ["agenda.txt", "protocol.txt"], "restricted": False},
        {"key": "c002", "organization": "org-002", "family": "family-002", "locale": "es",
         "content": "El saldo ficticio refleja ingresos y pagos.", "supporters": ["ledger/cost.csv", "ledger/revenue.csv"],
         "links": ["../ledger/cost.csv", "../ledger/revenue.csv"], "restricted": False},
        {"key": "c003", "organization": "org-003", "family": "family-003", "locale": "en",
         "content": "An unclear fictional note.", "supporters": ["work/agenda.txt"],
         "links": None, "restricted": False},
        {"key": "c004", "organization": "org-004", "family": "family-004", "locale": "es",
         "content": "Se registró una resolución ficticia.", "supporters": ["work/agenda.txt", "work/protocol.txt"],
         "links": ["agenda.txt", "protocol.txt"], "restricted": True},
    ]


class SemanticHoldoutTests(unittest.TestCase):
    def test_freeze_is_canonical_and_separates_labels(self) -> None:
        cases = fictional_cases()
        packet = freeze_cases(cases)
        self.assertEqual(packet, freeze_cases(list(reversed(cases))))
        self.assertNotIn("labels", packet["manifest"])
        cases[0]["supporters"].clear()
        self.assertNotEqual(packet, freeze_cases(cases))
        self.assertEqual(len(packet["manifest"]["cases"][0]["supporters"]), 2)

    def test_refuse_unbounded_paths_groups_and_input(self) -> None:
        for edit in (
            lambda c: c[0].update(key="../x"),
            lambda c: c[0].update(organization=c[1]["organization"]),
            lambda c: c[0].update(family=c[1]["family"]),
            lambda c: c[0].update(content=c[1]["content"]),
            lambda c: c[0].update(content="a" * 2049),
            lambda c: c[0].update(content="hidden [link](../../other)"),
            lambda c: c[0].update(supporters=["../outside.txt"]),
            lambda c: c[0].update(links=["https://example.invalid"]),
            lambda c: c[0].update(restricted=1),
            lambda c: c[0].update(truth="records"),
        ):
            with self.subTest(edit=edit):
                cases = fictional_cases()
                edit(cases)
                with self.assertRaises(AuditError):
                    freeze_cases(cases)

    def test_actual_baselines_without_labels_and_commitment_validation(self) -> None:
        packet = freeze_cases(fictional_cases())
        digest = packet["manifest_sha256"]
        labels = freeze_labels(packet, digest, {"c001": "records", "c002": "finance",
                                               "c003": None, "c004": "records"})
        report = run_baselines(packet, digest)
        result = score_baselines(packet, digest, labels, labels["annotation_sha256"],
                                 report, report["report_sha256"])
        self.assertFalse(result["independent_holdout_verified"])
        self.assertFalse(result["human_review_time_measured"])
        self.assertFalse(result["candidate_adopted"])
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(result["restricted_cases"], 1)
        self.assertEqual(result["metrics_admissible"]["reference"]["known_truth"], 2)
        self.assertEqual(result["metrics_admissible"]["reference"]["correct"], 2)
        self.assertEqual(result["metrics_admissible"]["folder"]["correct"], 1)
        self.assertEqual(result["metrics_admissible"]["folder"]["abstained"], 1)
        self.assertEqual(result["abstention_reasons_known_admissible"],
                         {"folder": {"insufficient_support": 1}, "reference": {}})
        self.assertEqual(result["abstention_reasons_unknown_admissible"],
                         {"folder": {"insufficient_support": 1},
                          "reference": {"reference_not_observed": 1}})
        self.assertEqual(result["abstention_reasons_restricted"],
                         {"folder": {"partial_coverage": 1}, "reference": {"partial_coverage": 1}})
        self.assertEqual(result["abstention_reasons_by_locale_known_admissible"]["es"],
                         {"folder": {"insufficient_support": 1}, "reference": {}})
        self.assertNotIn("content", report["report"]["rows"][0])
        self.assertNotIn("truth", report["report"]["rows"][0])
        for method in ("folder", "reference"):
            self.assertIsNone(report["report"]["rows"][3][method]["suggested_category"])
        changed = deepcopy(labels)
        changed["annotation"]["labels"]["c001"] = "finance"
        with self.assertRaises(AuditError):
            score_baselines(packet, digest, changed, labels["annotation_sha256"],
                            report, report["report_sha256"])
        changed = deepcopy(report)
        changed["report"]["rows"][3]["reference"]["suggested_category"] = "records"
        with self.assertRaisesRegex(AuditError, "holdout_restricted_suggestion"):
            score_baselines(packet, digest, labels, labels["annotation_sha256"],
                            changed, report["report_sha256"])

    def test_candidate_report_is_opt_in_and_preserves_old_commitments(self) -> None:
        cases = fictional_cases()
        cases[0].update(supporters=["work/agenda.txt", "archive/protocol.txt"],
                        links=["../archive/protocol.txt"])
        packet = freeze_cases(cases)
        digest = packet["manifest_sha256"]
        labels = freeze_labels(packet, digest, {"c001": "records", "c002": "finance",
                                               "c003": None, "c004": "records"})
        old = run_baselines(packet, digest)
        new = run_baselines(packet, digest, include_candidate=True)
        self.assertEqual(old["report"]["version"], 1)
        self.assertEqual(new["report"]["version"], 2)
        for previous, current in zip(old["report"]["rows"], new["report"]["rows"]):
            self.assertEqual({k: v for k, v in previous.items() if k != "elapsed_ns"},
                             {k: v for k, v in current.items() if k not in ("elapsed_ns", "corroborated")})

        def evaluate(report: dict) -> dict:
            return score_baselines(packet, digest, labels, labels["annotation_sha256"],
                                   report, report["report_sha256"])

        prior, comparison = evaluate(old), evaluate(new)
        self.assertNotIn("corroborated", prior["metrics_admissible"])
        self.assertEqual(comparison["metrics_admissible"]["corroborated"]["correct"], 2)
        self.assertEqual(comparison["candidate_paired_known_admissible"]["reference"]["correct_gains"], 1)
        self.assertEqual(comparison["abstention_reasons_restricted"]["corroborated"], {"partial_coverage": 1})
        self.assertFalse(comparison["candidate_adopted"])
        changed = deepcopy(new)
        changed["report"]["rows"][3]["corroborated"]["suggested_category"] = "records"
        with self.assertRaisesRegex(AuditError, "holdout_restricted_suggestion"):
            evaluate(changed)
        changed = deepcopy(new)
        changed["report"]["version"] = 1
        with self.assertRaisesRegex(AuditError, "holdout_report_mismatch"):
            evaluate(changed)
        changed = deepcopy(new)
        changed["report"]["rows"][0]["corroborated"]["suggested_category"] = "finance"
        with self.assertRaisesRegex(AuditError, "holdout_report_mismatch"):
            evaluate(changed)

    def test_content_concepts_and_conservative_abstention(self) -> None:
        from docrefactor.semantic_holdout import _content_suggestion

        for text, expected, reason in (
            ("Meeting minutes describe the vote.", "records", "content_lexical_suggestion"),
            ("La factura incluye pagos e impuestos.", "finance", "content_lexical_suggestion"),
            ("El acta de la reunio\u0301n.", "records", "content_lexical_suggestion"),
            ("Invoice invoices factura facturas.", None, "content_insufficient_signals"),
            ("Meeting minutes mention the budget.", None, "content_mixed_signals"),
            ("A note about an unknown matter.", None, "content_insufficient_signals"),
            ("Preinvoice unpaidness.", None, "content_insufficient_signals"),
        ):
            with self.subTest(text=text):
                self.assertEqual(_content_suggestion(text),
                                 {"suggested_category": expected, "reason": reason,
                                  "status": "completed", "evaluated": True})

    def test_content_report_without_metadata_support_and_denied_dispatch(self) -> None:
        from docrefactor.semantic_holdout import _content_suggestion

        cases = fictional_cases()
        cases[0].update(content="Meeting minutes describe the vote.", supporters=[], links=["missing.txt"])
        cases[1].update(content="La factura contiene impuestos.", supporters=[], links=None)
        cases[3].update(content="Acta de reunión con votación.")
        packet = freeze_cases(cases)
        digest = packet["manifest_sha256"]
        labels = freeze_labels(packet, digest, {"c001": "records", "c002": "finance",
                                               "c003": None, "c004": "records"})
        with patch("docrefactor.semantic_holdout._content_suggestion", wraps=_content_suggestion) as classify:
            report = run_baselines(packet, digest, include_content=True)
            self.assertEqual(classify.call_count, 3)
            self.assertNotIn(cases[3]["content"], [call.args[0] for call in classify.call_args_list])
        self.assertEqual(report["report"]["version"], 3)
        rows = report["report"]["rows"]
        self.assertEqual(rows[3]["content_lexical"],
                         {"suggested_category": None, "reason": "partial_coverage",
                          "status": "partial", "evaluated": False})
        self.assertNotIn("content", rows[0])
        self.assertNotIn("truth", rows[0])

        def evaluate(value: dict) -> dict:
            return score_baselines(packet, digest, labels, labels["annotation_sha256"],
                                   value, value["report_sha256"])

        metrics = evaluate(report)
        self.assertEqual(metrics["metrics_admissible"]["content_lexical"]["correct"], 2)
        self.assertEqual(metrics["metrics_admissible"]["reference"]["correct"], 0)
        self.assertEqual(metrics["content_candidate_paired_known_admissible"]["reference"]["correct_gains"], 2)
        self.assertEqual(metrics["content_evaluated_cases"], 3)
        self.assertFalse(metrics["candidate_adopted"])
        changed = deepcopy(report)
        changed["report"]["rows"][3]["content_lexical"]["evaluated"] = True
        with self.assertRaisesRegex(AuditError, "holdout_content_admission_mismatch"):
            evaluate(changed)
        changed = deepcopy(report)
        changed["report"]["rows"][0]["content_lexical"]["reason"] = "content_mixed_signals"
        with self.assertRaisesRegex(AuditError, "holdout_content_result_mismatch"):
            evaluate(changed)
        with self.assertRaisesRegex(AuditError, "holdout_candidate_option_invalid"):
            run_baselines(packet, digest, include_content=True, include_candidate=True)

    def test_abstention_summary_never_echoes_unknown_reason(self) -> None:
        from docrefactor.semantic_holdout import _abstention_reasons

        rows = [{"folder": {"suggested_category": None, "reason": "unrecognized private diagnostic"},
                 "reference": {"suggested_category": "records", "reason": "unanimous_reference_heuristic"}}]
        self.assertEqual(_abstention_reasons(rows), {"folder": {"other": 1}, "reference": {}})

    def test_manifest_tamper_refuses_before_baseline(self) -> None:
        packet = freeze_cases(fictional_cases())
        digest = packet["manifest_sha256"]
        packet["manifest"]["cases"][0]["content"] = "Different fictional document."
        with patch("docrefactor.semantic_holdout._run_case") as run:
            with self.assertRaisesRegex(AuditError, "holdout_manifest_mismatch"):
                run_baselines(packet, digest)
            run.assert_not_called()

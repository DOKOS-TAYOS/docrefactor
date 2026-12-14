"""Historical review queue: scope, latest evidence, corrections and limits."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import extraction_batch, review_queue
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import item_id, scan, source_id


class ReviewQueueTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan = scan(self.cfg)["scan_id"]
        self.first = self.identity("engineering/project-a/report.txt")
        self.second = self.identity("engineering/project-b/report.txt")

    def identity(self, path: str) -> str:
        return item_id(source_id(self.cfg.roots[0]), path)

    def test_latest_observation_and_correction(self) -> None:
        first = record(self.cfg, self.first, confirmed=True)
        record(self.cfg, self.second, confirmed=True)
        initial = review(self.cfg, self.first, first["evidence_digest"], "S3",
                         confirmed=True, tags={"credentials": "suspected"})
        revised = review(self.cfg, self.first, first["evidence_digest"], "S4",
                         confirmed=True, previous_review_id=initial["review"]["review_id"],
                         tags={"credentials": "present"})
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            result = review_queue.query(self.cfg, filter_by="S4", tag="credentials", tag_state="present")
            self.assertEqual(result["counts"], {
                "read_or_ai_denied": 0, "not_observed": 3, "awaiting_review": 1,
                "S2": 0, "S3": 0, "S4": 1,
            })
            self.assertEqual(result["tag_summary"]["reviewed_documents"], 1)
            self.assertEqual(result["tag_summary"]["documents_with_positive_tags"], 1)
            self.assertEqual(result["tag_summary"]["counts"]["credentials"], {"present": 1, "suspected": 0})
            self.assertEqual(len(result["items"]), 1)
            self.assertEqual(result["items"][0]["review_id"], revised["review"]["review_id"])
            self.assertEqual(result["items"][0]["tags"], {"credentials": "present"})
            self.assertFalse(result["clearance_verified"])
            self.assertFalse(result["source_contents_read"])
            self.assertFalse(result["state_modified"])
            self.assertFalse(result["egress_authorized"])
            self.assertNotIn("Fictional engineering report", json.dumps(result))
            self.assertEqual(review_queue.query(self.cfg, tag="credentials", tag_state="suspected")["items"], [])
            reader.assert_not_called()
        record(self.cfg, self.first, confirmed=True)
        result = review_queue.query(self.cfg, filter_by="awaiting_review")
        self.assertEqual(result["matched_in_examined"], 2)
        self.assertEqual(result["tag_summary"]["reviewed_documents"], 0)
        self.assertEqual(result["tag_summary"]["counts"]["credentials"], {"present": 0, "suspected": 0})
        self.assertTrue(all(item["review_id"] is None and item["tags"] == {} for item in result["items"]))

    def test_guided_candidates_exclude_blockers_denials_and_prior_rejections(self) -> None:
        from test_formats import sample_docx

        folder = self.cfg.roots[0] / "guided"
        folder.mkdir()
        for name, raw in (("bad.txt", b"\xff"), ("good.txt", b"synthetic"),
                          ("sample.docx", sample_docx()), ("legacy.doc", b"unsupported"),
                          ("private.txt", b"denied"), ("ai-only.txt", b"denied")):
            (folder / name).write_bytes(raw)
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="guided/private.txt"\n'
                             '[[deny]]\noperation="ai"\nkind="exact"\n'
                             'pattern="guided/ai-only.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        current = scan(self.cfg)["scan_id"]
        db = self.cfg.state / "inventory.sqlite3"
        before = hashlib.sha256(db.read_bytes()).hexdigest()
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            queue = review_queue.query(self.cfg, parent="guided", filter_by="extraction_candidate")
            self.assertEqual(queue["unobserved_extraction"], {
                "candidate": 3, "blocked": 1, "previously_rejected": 0,
                "blocked_by_reason": {"unsupported_extraction_format": 1}})
            self.assertEqual(queue["counts"]["read_or_ai_denied"], 2)
            self.assertEqual([row["relative_path"] for row in queue["items"]],
                             ["guided/bad.txt", "guided/good.txt", "guided/sample.docx"])
            selected = [row["item_id"] for row in queue["items"]]
            proposal = extraction_batch.preview(self.cfg, current, selected)
            self.assertTrue(all(row["status"] == "pending" for row in proposal["items"]))
            self.assertEqual(sum(row["extraction_readiness"]["approved_bytes"] for row in queue["items"]),
                             proposal["approved_bytes"])
            unobserved = review_queue.query(self.cfg, parent="guided", filter_by="not_observed")
            blocked = next(row for row in unobserved["items"] if row["relative_path"].endswith("legacy.doc"))
            self.assertFalse(blocked["extraction_readiness"]["candidate"])
            self.assertNotIn("guided/private.txt", json.dumps(unobserved))
            self.assertNotIn("guided/ai-only.txt", json.dumps(unobserved))
            limited = review_queue.query(self.cfg, parent="guided", filter_by="extraction_candidate", limit=1)
            self.assertTrue(limited["result_limit_reached"])
            self.assertEqual(limited["unobserved_extraction"], queue["unobserved_extraction"])
            reader.assert_not_called()
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), before)
        job = extraction_batch.start(self.cfg, current, selected, proposal["approval_digest"], confirmed=True)
        for ordinal in range(3):
            job = extraction_batch.step(self.cfg, job["batch_id"], confirmed=True, expected_ordinal=ordinal)
        self.assertEqual(job["counts"], {"pending": 0, "completed": 1, "partial": 1, "rejected": 1})
        remaining = review_queue.query(self.cfg, parent="guided", filter_by="extraction_candidate")
        self.assertEqual(remaining["items"], [])
        self.assertEqual(remaining["counts"]["awaiting_review"], 2)
        self.assertEqual(remaining["unobserved_extraction"], {
            "candidate": 0, "blocked": 1, "previously_rejected": 1,
            "blocked_by_reason": {"unsupported_extraction_format": 1}})
        all_unobserved = review_queue.query(self.cfg, parent="guided", filter_by="not_observed")
        self.assertTrue(all_unobserved["items"][0]["extraction_readiness"]["previously_rejected"])
        self.assertTrue(all_unobserved["items"][0]["extraction_readiness"]["candidate"])
        # A new scan does not inherit rejection history from the old scan.
        scan(self.cfg)
        fresh = review_queue.query(self.cfg, parent="guided", filter_by="extraction_candidate")
        self.assertEqual(fresh["unobserved_extraction"]["candidate"], 3)
        self.assertEqual(fresh["unobserved_extraction"]["previously_rejected"], 0)

    def test_format_coverage_and_partial_filter_preserve_review_and_scope(self) -> None:
        from docrefactor.extraction import pdf_availability
        from docrefactor.gold_corpus import cases

        folder = self.cfg.roots[0] / "coverage"
        folder.mkdir()
        names = {"en-contact.txt", "en-hidden.docx", "es-hidden.xlsx",
                 "en-notes.pptx", "en-v3-annotation.pdf"}
        for case in cases(3):
            if case.name in names:
                (folder / case.name).write_bytes(case.raw)
        (folder / "denied.bin").write_bytes(b"fictional denied file")
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="coverage/denied.bin"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        current = scan(self.cfg)["scan_id"]
        before = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.iterdir()}
        initial = review_queue.query(self.cfg, parent="coverage")
        self.assertEqual(initial["counts"]["read_or_ai_denied"], 1)
        self.assertNotIn("other", initial["coverage_summary"]["by_format"])
        self.assertEqual(initial["coverage_summary"]["recorded_gap_counts"], {})
        self.assertEqual(sum(sum(row.values()) for row in
                             initial["coverage_summary"]["by_format"].values()), 5)
        pdf_enabled = pdf_availability() == "available"
        for name in sorted(names):
            if name.endswith(".pdf") and not pdf_enabled:
                continue
            identity = self.identity("coverage/" + name)
            saved = record(self.cfg, identity, confirmed=True)
            if name.endswith(".docx"):
                review(self.cfg, identity, saved["evidence_digest"], "S3", confirmed=True,
                       tags={"credentials": "suspected"})
        db = self.cfg.state / "inventory.sqlite3"
        digest = hashlib.sha256(db.read_bytes()).hexdigest()
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            result = review_queue.query(self.cfg, parent="coverage", filter_by="partial_observation")
            summary = result["coverage_summary"]
            self.assertEqual(summary["scope"], "examined_permitted_files_before_result_filters")
            self.assertEqual(summary["by_format"], {
                "docx": {"not_observed": 0, "completed": 0, "partial": 1},
                "pdf": {"not_observed": int(not pdf_enabled), "completed": 0,
                        "partial": int(pdf_enabled)},
                "pptx": {"not_observed": 0, "completed": 0, "partial": 1},
                "text": {"not_observed": 0, "completed": 1, "partial": 0},
                "xlsx": {"not_observed": 0, "completed": 0, "partial": 1},
            })
            gaps = {code: 3 for code in ("images_ocr", "unselected_parts",
                                         "relationships_unresolved", "format_semantics_hidden_content")}
            if pdf_enabled:
                gaps.update({code: 1 for code in ("ocr_images", "annotations_forms", "attachments",
                                                 "actions_links", "hidden_layers_metadata")})
            self.assertEqual(summary["recorded_gap_counts"], gaps)
            self.assertEqual(summary["partial_without_gap_details"], 0)
            self.assertEqual(result["partial_content_observations"], 3 + int(pdf_enabled))
            self.assertEqual(result["matched_in_examined"], 3 + int(pdf_enabled))
            self.assertIn("S3", {row["review_state"] for row in result["items"]})
            self.assertEqual(review_queue.query(self.cfg, parent="coverage", limit=1,
                                                filter_by="S3")["coverage_summary"], summary)
            filtered = review_queue.query(self.cfg, parent="coverage", filter_by="partial_observation",
                                          tag="credentials", tag_state="suspected")
            self.assertEqual(filtered["matched_in_examined"], 1)
            self.assertEqual(filtered["coverage_summary"], summary)
            self.assertNotIn("denied.bin", json.dumps(result))
            self.assertFalse(result["clearance_verified"])
            self.assertFalse(result["source_contents_read"])
            self.assertFalse(result["state_modified"])
            self.assertEqual(review_queue.query(self.cfg, parent="coverage", file_limit=1)
                             ["examined_files"], 1)

            original = review_queue._latest
            target = self.identity("coverage/en-hidden.docx")

            def unknown_gap(db, scan_id, source, item):
                row = original(db, scan_id, source, item)
                if item == target and row is not None:
                    row = dict(row)
                    payload = json.loads(row["payload_json"])
                    payload["coverage_gaps"] = ["unrecognized-private-value"]
                    row["payload_json"] = json.dumps(payload)
                return row

            with patch("docrefactor.review_queue._latest", side_effect=unknown_gap):
                uncertain = review_queue.query(self.cfg, parent="coverage")
            self.assertEqual(uncertain["coverage_summary"]["partial_without_gap_details"], 1)
            self.assertEqual(uncertain["coverage_summary"]["recorded_gap_counts"]["images_ocr"], 2)
            self.assertNotIn("unrecognized-private-value", json.dumps(uncertain))
            reader.assert_not_called()
        self.assertEqual(hashlib.sha256(db.read_bytes()).hexdigest(), digest)
        self.assertEqual({p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                          for p in folder.iterdir()}, before)
        scan(self.cfg)
        self.assertEqual(review_queue.query(self.cfg, parent="coverage",
                                            filter_by="partial_observation")["items"], [])
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            review_queue.query(self.cfg, scan_id=current)

    def test_unknown_coverage_codes_never_become_recorded_gaps(self) -> None:
        self.assertEqual(review_queue._recorded_gaps({"coverage_gaps": ["ocr_images"]}),
                         ("ocr_images",))
        for gaps in (None, [], ["unexpected"], ["ocr_images", "ocr_images"],
                     ["ocr_images", {}], "ocr_images"):
            with self.subTest(gaps=gaps):
                self.assertIsNone(review_queue._recorded_gaps({"coverage_gaps": gaps}))

    def test_bounds_and_stale_scan(self) -> None:
        result = review_queue.query(self.cfg, file_limit=2, limit=1)
        self.assertEqual(result["examined_files"], 2)
        self.assertFalse(result["examined_all_observed_files"])
        self.assertTrue(result["result_limit_reached"])
        self.assertEqual(result["matched_in_examined"], 2)
        self.assertEqual(len(result["items"]), 1)
        for kwargs in ({"limit": 0}, {"file_limit": True}, {"filter_by": "cleared"},
                       {"tag": "credentials", "tag_state": "absent"},
                       {"tag_state": "present"}, {"root_index": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaisesRegex(AuditError, "invalid_review_queue_request"):
                review_queue.query(self.cfg, **kwargs)
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_evidence_scan"):
            review_queue.query(self.cfg, scan_id=self.scan)

    def test_read_and_ai_denied_before_evidence_lookup(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="engineering/project-a/report.txt"\n'
                             '[[deny]]\noperation="ai"\nkind="exact"\n'
                             'pattern="engineering/project-b/report.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        denied = record(self.cfg, self.second, confirmed=True)
        review(self.cfg, self.second, denied["evidence_digest"], "S4", confirmed=True,
               tags={"credentials": "present"})
        with patch("docrefactor.review_queue._latest", wraps=review_queue._latest) as lookup:
            result = review_queue.query(self.cfg)
        self.assertEqual(result["counts"]["read_or_ai_denied"], 2)
        self.assertEqual(result["tag_summary"]["counts"]["credentials"], {"present": 0, "suspected": 0})
        self.assertEqual(result["tag_summary"]["reviewed_documents"], 0)
        self.assertEqual(result["examined_files"], 5)
        self.assertEqual(len(result["items"]), 3)
        self.assertNotIn(self.first, json.dumps(result))
        self.assertNotIn(self.second, json.dumps(result))
        self.assertNotIn("engineering/project-a/report.txt", json.dumps(result))
        self.assertNotIn("engineering/project-b/report.txt", json.dumps(result))
        self.assertNotIn(self.first, [call.args[-1] for call in lookup.call_args_list])
        self.assertNotIn(self.second, [call.args[-1] for call in lookup.call_args_list])

    def test_literal_subtree_limits_and_invalid_parents(self) -> None:
        for directory in ("later_%", "later_%/nested", "later_X", "later_%_sibling"):
            (self.cfg.roots[0] / directory).mkdir(exist_ok=True)
        for relative in ("later_%/a.txt", "later_%/nested/b.txt",
                         "later_X/c.txt", "later_%_sibling/d.txt"):
            (self.cfg.roots[0] / relative).write_text("fictional", encoding="utf-8")
        scan(self.cfg)
        result = review_queue.query(self.cfg, parent="later_%", file_limit=2, limit=1)
        self.assertEqual(result["parent"], "later_%")
        self.assertEqual(result["examined_files"], 2)
        self.assertTrue(result["examined_all_observed_files"])
        self.assertTrue(result["result_limit_reached"])
        self.assertEqual(result["matched_in_examined"], 2)
        self.assertEqual(result["items"][0]["relative_path"], "later_%/a.txt")
        nested = review_queue.query(self.cfg, parent="later_%/nested")
        self.assertEqual([item["relative_path"] for item in nested["items"]],
                         ["later_%/nested/b.txt"])
        self.assertEqual(review_queue.query(self.cfg, parent="empty")["items"], [])
        for parent in ("missing", "later_%/a.txt"):
            with self.subTest(parent=parent), self.assertRaisesRegex(
                    AuditError, "unknown_review_queue_directory"):
                review_queue.query(self.cfg, parent=parent)
        for parent in ("", "../later_%", "/later_%", "later_%/", "./later_%", True):
            with self.subTest(parent=parent), self.assertRaisesRegex(
                    AuditError, "invalid_relative_path"):
                review_queue.query(self.cfg, parent=parent)

    def test_restricted_directory_refuses_without_lookup(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="engineering/project-a"\n'
                             '[[deny]]\noperation="ai"\nkind="exact"\n'
                             'pattern="engineering/project-b"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        with patch("docrefactor.review_queue._latest") as lookup:
            for parent in ("engineering/project-a", "engineering/project-b", "missing"):
                with self.subTest(parent=parent), self.assertRaisesRegex(
                        AuditError, "unknown_review_queue_directory"):
                    review_queue.query(self.cfg, parent=parent)
            lookup.assert_not_called()
        result = review_queue.query(self.cfg, parent="engineering")
        self.assertGreater(result["counts"]["read_or_ai_denied"], 0)
        self.assertEqual(result["items"], [])

    def test_tag_summary_scope_overlap_and_result_filters(self) -> None:
        first = record(self.cfg, self.first, confirmed=True)
        second = record(self.cfg, self.second, confirmed=True)
        review(self.cfg, self.first, first["evidence_digest"], "S3", confirmed=True,
               tags={"credentials": "suspected", "personal_data": "present"})
        review(self.cfg, self.second, second["evidence_digest"], "S4", confirmed=True,
               tags={"credentials": "present"})
        with patch("docrefactor.evidence.extract_in_snapshot") as reader:
            summary = review_queue.query(self.cfg, filter_by="S2", limit=1)["tag_summary"]
            self.assertEqual(summary["scope"], "examined_permitted_files_before_result_filters")
            self.assertEqual(summary["reviewed_documents"], 2)
            self.assertEqual(summary["documents_with_positive_tags"], 2)
            self.assertEqual(summary["counts"]["credentials"], {"present": 1, "suspected": 1})
            self.assertEqual(summary["counts"]["personal_data"], {"present": 1, "suspected": 0})
            self.assertEqual(set(summary["counts"]), review_queue.TAG_CODES)
            self.assertEqual(summary, review_queue.query(self.cfg, tag="credentials", limit=1)["tag_summary"])
            scoped = review_queue.query(self.cfg, parent="engineering/project-a")["tag_summary"]
            self.assertEqual(scoped["reviewed_documents"], 1)
            self.assertEqual(scoped["counts"]["credentials"], {"present": 0, "suspected": 1})
            limited = review_queue.query(self.cfg, parent="engineering/project-a", file_limit=1)["tag_summary"]
            self.assertEqual(limited["reviewed_documents"], 0)  # notes.md precedes report.txt
            reader.assert_not_called()

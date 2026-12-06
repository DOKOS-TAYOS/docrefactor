"""Real scoped synthetic inventory and evidence; no retrieval or export."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
import uuid
from contextlib import redirect_stdout
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from docrefactor import collections as c
from docrefactor.cli import main
from docrefactor.core import AuditError, PolicyRule, Restriction, load_config
from docrefactor.demo import initialize
from docrefactor.evidence import record, review
from docrefactor.inventory import scan
from docrefactor.policy import approve, preview
from docrefactor.query import page


class CollectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.item = next(row["item_id"] for row in page(self.cfg, 0, term="notes.md")["items"]
                         if row["relative_path"].endswith("project-a/notes.md"))
        self.other = next(row["item_id"] for row in page(self.cfg, 0, term="report.txt")["items"]
                          if row["relative_path"].endswith("project-a/report.txt"))

    def assess(self, items=None, **kwargs):
        return c.preview(self.cfg, [self.item] if items is None else items,
                         **({"purpose": "local_retrieval", "scan_id": self.scan_id,
                             "expected_scope": self.cfg.scope_digest} | kwargs))

    def test_exact_selection_and_purpose(self):
        a = self.assess([self.item, self.other])
        b = self.assess([self.other, self.item], expected_preview=a["assessment_digest"])
        self.assertTrue(b["historical_match"])
        self.assertEqual(a["assessment_digest"], b["assessment_digest"])
        self.assertEqual(a["exclusions"], {"no_derived_evidence": 2})
        self.assertEqual(a["eligible_count"], 0)
        self.assertEqual(a["excluded_count"], 2)
        for purpose in ("model_training", "external_retrieval"):
            external = self.assess([self.item, self.other], purpose=purpose)
            self.assertNotEqual(a["assessment_digest"], external["assessment_digest"])
            self.assertIn("separate_export_approval_unavailable", external["blockers"])
            with self.assertRaisesRegex(AuditError, "stale_collection_preview"):
                self.assess([self.item, self.other], purpose=purpose,
                            expected_preview=a["assessment_digest"])
        for flag in ("collection_persisted", "retrieval_authorized", "training_authorized",
                     "manifest_export_authorized", "egress_authorized", "source_content_read", "source_writes"):
            self.assertFalse(a[flag])
        self.assertNotIn(self.item, json.dumps(a))
        self.assertNotIn("notes.md", json.dumps(a))

    def test_evidence_and_review_invalidate_assessment(self):
        first = self.assess()
        observation = record(self.cfg, self.item, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_collection_preview"):
            self.assess(expected_preview=first["assessment_digest"])
        second = self.assess()
        self.assertEqual(second["exclusions"], {"unclassified_evidence": 1})
        review(self.cfg, self.item, observation["evidence_digest"], "S3", confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_collection_preview"):
            self.assess(expected_preview=second["assessment_digest"])
        third = self.assess()
        self.assertEqual(third["exclusions"], {"reviewed_indeterminate_or_restricted": 1})
        self.assertNotIn(observation["evidence_digest"], json.dumps(third))
        self.assertEqual(third["eligible_count"], 0)

    def test_denial_and_unknown_do_not_read_evidence(self):
        rule = {"operation": "read", "kind": "extension", "pattern": ".md"}
        decision = preview(self.cfg, rule)
        approve(self.cfg, rule, decision["approval_digest"], confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_policy_revision"):
            self.assess()
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        with patch("docrefactor.collections.evidence._latest") as read:
            denied = self.assess([self.item, str(uuid.uuid4())])
        read.assert_not_called()
        self.assertEqual(denied["exclusions"], {"unavailable_or_restricted": 2})

    def test_purpose_rules_and_current_scan(self):
        old = self.scan_id
        self.cfg = replace(self.cfg, policies=self.cfg.policies + (
            PolicyRule("export", Restriction("extension", ".md")),))
        self.scan_id = scan(self.cfg)["scan_id"]
        self.item = next(row["item_id"] for row in page(self.cfg, 0, term="notes.md")["items"]
                         if row["relative_path"].endswith("project-a/notes.md"))
        self.assertEqual(self.assess()["exclusions"], {"no_derived_evidence": 1})
        with patch("docrefactor.collections.evidence._latest") as read:
            result = self.assess(purpose="external_retrieval")
        read.assert_not_called()
        self.assertEqual(result["exclusions"], {"unavailable_or_restricted": 1})
        with self.assertRaisesRegex(AuditError, "stale_collection_scan"):
            self.assess(scan_id=old)
        with self.assertRaisesRegex(AuditError, "stale_collection_scope"):
            self.assess(expected_scope="wrong")

    def test_invalid_inputs_and_cli(self):
        for items in ([], [self.item, self.item], ["not-id"], [self.item] * 129):
            with self.assertRaisesRegex(AuditError, "invalid_collection_selection"):
                self.assess(items)
        with self.assertRaisesRegex(AuditError, "invalid_collection_purpose"):
            self.assess(purpose="arbitrary")
        with self.assertRaisesRegex(AuditError, "invalid_collection_preview_digest"):
            self.assess(expected_preview="bad")
        out = io.StringIO()
        with redirect_stdout(out):
            rc = main(["collection-preview", str(self.path), self.scan_id, "--scope-digest",
                       self.cfg.scope_digest, "--purpose", "local_retrieval", "--item", self.item])
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out.getvalue())["assessment_digest"], self.assess()["assessment_digest"])
        self.assertFalse(c.capabilities()["manifest_export_enabled"])

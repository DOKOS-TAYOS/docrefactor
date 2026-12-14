"""Specification-led evaluation of alternative blocked historical drafts."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor import plans
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.evidence import record
from docrefactor.inventory import item_id, scan, source_id

INDEX = "project/index.md"
REPORT = "project/report.md"
OPAQUE = "project/unobserved.txt"
OCCUPIED = "archive/occupied.md"
FIXTURE = {
    INDEX: "[Report](report.md)\n[Missing](missing.md)\n",
    REPORT: "# Fictional report\n",
    OPAQUE: "Fictional unobserved note\n",
    OCCUPIED: "# Fictional occupied destination\n",
}
POLICY = """
[[deny]]
operation = "move"
kind = "subtree"
pattern = "sealed"
"""


class PlanQualityEvaluationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.path.write_text(CONFIG + POLICY, encoding="utf-8")
        self.cfg = load_config(self.path)
        self.root = self.cfg.roots[0]
        for relative, content in FIXTURE.items():
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
        (self.root / "sealed").mkdir()
        self.scan = scan(self.cfg)["scan_id"]
        # The latest observation, not every historical observation, is counted.
        record(self.cfg, self.ident(INDEX), confirmed=True)
        record(self.cfg, self.ident(INDEX), confirmed=True)
        record(self.cfg, self.ident(REPORT), confirmed=True)
        self.previous = None
        self.original = self.source_state()

    def ident(self, path):
        return item_id(source_id(self.root), path)

    def source_state(self):
        return {
            p.relative_to(self.root).as_posix():
            hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "directory"
            for p in self.root.rglob("*")
        }

    def state(self):
        return hashlib.sha256((self.cfg.state / "inventory.sqlite3").read_bytes()).hexdigest()

    def draft(self, mapping):
        binding = dict(expected_scope=self.cfg.scope_digest, scan_id=self.scan,
                       previous_id=self.previous,
                       manual_moves=[self.ident(a) + "=" + b for a, b in mapping.items()])
        before = self.state()
        proposal = plans.preview(self.cfg, [], **binding)
        self.assertEqual(self.state(), before)
        self.assertFalse(proposal["plan_persisted"])
        self.assertEqual(proposal["validation"]["selected_count"], len(mapping))
        self.assertEqual(proposal["validation"]["actionable_count"], 0)
        self.assertEqual(proposal["validation"]["blocked_count"], len(mapping))
        self.assertEqual({c["source_path"]: c["target_path"]
                          for c in proposal["placement"]["candidates"]}, mapping)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **binding)
        self.assertEqual(saved["previous_id"], self.previous)
        self.previous = saved["id"]
        self.assertEqual(self.source_state(), self.original)
        return saved

    def inspect(self, saved):
        before = self.state()
        with (patch("docrefactor.evidence.extract_in_snapshot",
                    side_effect=AssertionError("unexpected extraction")),
              patch("docrefactor.extraction.run_worker",
                    side_effect=AssertionError("unexpected worker")),
              patch("docrefactor.extraction.verified_open",
                    side_effect=AssertionError("unexpected content open"))):
            result = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.source_state(), self.original)
        self.assertEqual(result["scope_digest"], self.cfg.scope_digest)
        self.assertEqual(result["scan_id"], self.scan)
        self.assertEqual(result["revision_digest"], saved["revision_digest"])
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["actionable_count"], 0)
        self.assertEqual(result["model_calls"], 0)
        for key in ("plan_approved", "execution_authorized", "source_writes",
                    "source_content_read", "egress_authorized", "dry_run_complete",
                    "complete_dependencies_verified", "effective_rights_verified",
                    "storage_verified", "recovery_verified", "live_identity_verified"):
            self.assertIs(result[key], False, key)
        self.assertIs(result["historical_move_graph"]["execution_authorized"], False)
        self.assertEqual(result["selected_count"], len(result["operations"]))
        self.assertNotIn("missing.md", json.dumps(result))
        self.assertTrue(all(op["status"] == "blocked" for op in result["operations"]))
        return result, {op["source_path"]: op for op in result["operations"]}

    def test_relative_reference_tradeoff(self):
        # The fixture specifies one observed edge index -> report plus one
        # unresolved outgoing edge. Moving both unchanged basenames preserves
        # that relation; moving index alone or renaming report changes it.
        first = self.draft({INDEX: "archive/index.md"})
        _, one = self.inspect(first)
        self.assertEqual(one[INDEX]["dependency_impact"]["outgoing_resolved_edges"], 1)
        self.assertEqual(one[INDEX]["dependency_impact"]["outgoing_relation_changes"], 1)
        self.assertEqual(one[INDEX]["dependency_impact"]["outgoing_unresolved_edges"], 1)
        self.assertIn("historical_reference_relation_changed", one[INDEX]["blockers"])
        pair = self.draft({INDEX: "archive/index.md", REPORT: "archive/report.md"})
        _, both = self.inspect(pair)
        self.assertEqual(both[INDEX]["dependency_impact"]["outgoing_resolved_edges"], 1)
        self.assertEqual(both[INDEX]["dependency_impact"]["outgoing_relation_changes"], 0)
        self.assertEqual(both[INDEX]["dependency_impact"]["outgoing_unresolved_edges"], 1)
        self.assertEqual(both[REPORT]["dependency_impact"]["incoming_edges"], 1)
        self.assertEqual(both[REPORT]["dependency_impact"]["incoming_relation_changes"], 0)
        self.assertNotIn("historical_reference_relation_changed", both[INDEX]["blockers"])
        self.assertIn("historical_outgoing_reference_unresolved", both[INDEX]["blockers"])
        self.assertEqual(both[REPORT]["dependency_impact"]["outgoing_coverage"],
                         "limited_reference_observed")
        self.assertEqual(both[REPORT]["dependency_impact"]["outgoing_unresolved_edges"], 0)
        renamed = self.draft({INDEX: "archive/index.md", REPORT: "archive/renamed.md"})
        _, changed = self.inspect(renamed)
        self.assertEqual(changed[INDEX]["dependency_impact"]["outgoing_relation_changes"], 1)
        self.assertEqual(changed[REPORT]["dependency_impact"]["incoming_relation_changes"], 1)
        self.assertIn("historical_reference_relation_changed", changed[REPORT]["blockers"])
        # One edge appears from both endpoints, not two distinct references.
        self.assertNotEqual(first["revision_digest"], pair["revision_digest"])
        self.assertNotEqual(pair["revision_digest"], renamed["revision_digest"])
        with self.assertRaisesRegex(AuditError, "^stale_plan_revision$"):
            plans.preflight(self.cfg, pair["revision_digest"], confirmed=True)

    def test_occupancy_and_cycle_are_not_execution_orders(self):
        occupied = self.draft({REPORT: OCCUPIED})
        result, rows = self.inspect(occupied)
        self.assertIn("observed_target_collision", rows[REPORT]["blockers"])
        self.assertEqual(result["historical_move_graph"]["status"], "structural_conflict")
        collision = self.draft({INDEX: "archive/same.md", REPORT: "archive/same.md"})
        result, rows = self.inspect(collision)
        self.assertTrue(all("candidate_target_collision" in op["blockers"] for op in rows.values()))
        self.assertEqual(result["historical_move_graph"]["status"], "structural_conflict")
        swap = self.draft({INDEX: REPORT, REPORT: INDEX})
        result, rows = self.inspect(swap)
        graph = result["historical_move_graph"]
        self.assertEqual(graph["status"], "cycle")
        self.assertEqual(graph["cycle_count"], 2)
        self.assertEqual(graph["layers"], [])
        self.assertTrue(all("observed_target_collision" in op["blockers"] for op in rows.values()))

    def test_denial_and_unknown_remain_blocked(self):
        denied = self.draft({REPORT: "sealed/report.md"})
        with patch("docrefactor.plans.verified_path", side_effect=AssertionError("denied path probe")):
            result, rows = self.inspect(denied)
        self.assertIn("explicit_operation_denial", rows[REPORT]["blockers"])
        self.assertEqual(rows[REPORT]["dependency_impact"], {"status": "not_evaluated"})
        self.assertFalse(result["live_metadata_read"])
        unknown = self.draft({OPAQUE: "archive/unobserved.txt"})
        _, rows = self.inspect(unknown)
        self.assertEqual(rows[OPAQUE]["dependency_impact"]["outgoing_coverage"], "not_observed")
        self.assertIn("historical_outgoing_not_observed", rows[OPAQUE]["blockers"])
        with patch("docrefactor.plans.DEPENDENCY_SECONDS", 0):
            _, rows = self.inspect(unknown)
        self.assertEqual(rows[OPAQUE]["dependency_impact"], {"status": "limit"})

    def test_stale_scan_refuses_previous_draft(self):
        saved = self.draft({INDEX: "archive/index.md"})
        self.inspect(saved)
        scan(self.cfg)
        before = self.state()
        current = plans.current(self.cfg)
        self.assertEqual(current["status"], "stale")
        self.assertIsNone(current["revision"])
        with self.assertRaisesRegex(AuditError, "^stale_plan_revision$"):
            plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertEqual(self.state(), before)
        self.assertEqual(self.source_state(), self.original)

"""Immutable blocked draft revisions and current-evidence revalidation."""
from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
from unittest.mock import patch

from docrefactor import plans
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, FIXTURE, initialize
from docrefactor.evidence import record
from docrefactor.inventory import scan
from docrefactor.organization import revise
from docrefactor.recovery import backup, rehearse
from docrefactor.retention import preview as retention_preview
from docrefactor.storage import database
from docrefactor.taxonomy import approve_revision, preview_revision


class PlanTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.approve()
        self.targets = ["records=empty"]

    def approve(self) -> None:
        proposal = preview_revision(self.cfg, [".txt=records"], [])
        approve_revision(self.cfg, [".txt=records"], [], proposal["approval_digest"], confirmed=True)

    def draft(self, **kwargs):
        return plans.preview(self.cfg, self.targets, expected_scope=self.cfg.scope_digest, **kwargs)

    def save(self, proposal, **kwargs):
        return plans.save(self.cfg, self.targets, proposal["revision_digest"],
                          expected_scope=self.cfg.scope_digest, confirmed=True, **kwargs)

    def test_manual_revision_chain_and_read_only_projection(self) -> None:
        first = self.save(self.draft())
        item = first["placement"]["candidates"][0]["item_id"]
        moves = [item + "=empty/manual.txt"]
        binding = {"expected_scope": self.cfg.scope_digest, "previous_id": first["id"],
                   "scan_id": self.scan_id, "manual_moves": moves}
        proposal = plans.preview(self.cfg, [], **binding)
        self.assertIsNone(proposal["taxonomy_revision_id"])
        self.assertEqual(proposal["placement"]["planning_mode"], "manual")
        self.assertFalse(proposal["plan_persisted"])
        with self.assertRaisesRegex(AuditError, "explicit_plan_draft_confirmation_required"):
            plans.save(self.cfg, [], proposal["revision_digest"], **binding)
        changed = {**binding, "manual_moves": [item + "=empty/changed.txt"]}
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **changed)
        saved = plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **binding)
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        self.assertFalse(saved["execution_authorized"])
        self.assertFalse(saved["source_writes"])
        with self.assertRaisesRegex(AuditError, "stale_plan_predecessor"):
            plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **binding)
        projected = plans.tree(self.cfg, saved["revision_digest"], parent="empty")
        self.assertEqual([entry["relative_path"] for entry in projected["after"]], ["empty/manual.txt"])
        checked = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertEqual(checked["selected_count"], 1)
        self.assertFalse(checked["execution_authorized"])
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            rows = db.execute("SELECT id,previous_id,taxonomy_revision_id FROM plan_revisions ORDER BY id").fetchall()
            self.assertEqual([tuple(row) for row in rows], [
                (first["id"], None, first["taxonomy_revision_id"]),
                (saved["id"], first["id"], None)])
        # Taxonomy changes alone do not invalidate an explicitly selected move.
        self.approve()
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        third = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        self.assertEqual(plans.current(self.cfg)["revision"], third)
        for path, data in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / path).read_bytes(), data.encode("utf-8"))

    def test_manual_cli_without_taxonomy_and_stale_scan(self) -> None:
        workspace = self.workspace.parent / "manual-workspace"
        initialize(workspace, synthetic=True)
        cfg = load_config(workspace / "docrefactor.toml")
        scan_id = scan(cfg)["scan_id"]
        with database(cfg.state, create=False, config=cfg) as db:
            item = db.execute("SELECT item_id FROM entries WHERE scan_id=? AND relative_path=?",
                              (scan_id, "engineering/project-a/notes.md")).fetchone()[0]
        args = [str(workspace / "docrefactor.toml"), "--expected-scope", cfg.scope_digest,
                "--scan-id", scan_id, "--move", item + "=empty/notes.md"]
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["plan-preview", *args]), 0)
        proposal = json.loads(output.getvalue())
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["plan-save", *args, "--revision-digest",
                                   proposal["revision_digest"], "--confirm"]), 0)
        saved = json.loads(output.getvalue())
        self.assertEqual(plans.current(cfg)["revision"], saved)
        self.assertIsNone(saved["taxonomy_revision_id"])
        scan(cfg)
        current = plans.current(cfg)
        self.assertEqual(current["status"], "stale")
        self.assertIsNone(current["revision"])
        with self.assertRaisesRegex(AuditError, "stale_plan_revision"):
            plans.tree(cfg, saved["revision_digest"])

    def test_exact_save_replay_and_append_only(self) -> None:
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")
        first = self.draft()
        self.assertFalse(first["plan_persisted"])
        self.assertFalse(first["validation"]["dry_run_complete"])
        self.assertEqual(first["validation"]["actionable_count"], 0)
        with self.assertRaisesRegex(AuditError, "explicit_plan_draft_confirmation_required"):
            plans.save(self.cfg, self.targets, first["revision_digest"], expected_scope=self.cfg.scope_digest)
        saved = self.save(first)
        self.assertFalse(saved["execution_authorized"])
        self.assertFalse(saved["plan_approved"])
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        with self.assertRaisesRegex(AuditError, "stale_plan_predecessor"):
            self.save(first)
        self.targets = ["records=administration"]
        second = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        self.assertEqual(second["previous_id"], saved["id"])
        self.assertNotEqual(second["revision_digest"], saved["revision_digest"])
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            rows = db.execute("SELECT id,previous_id,revision_digest FROM plan_revisions ORDER BY id").fetchall()
            self.assertEqual([tuple(row) for row in rows], [
                (saved["id"], None, saved["revision_digest"]),
                (second["id"], saved["id"], second["revision_digest"])])
        for path, value in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / path).read_bytes(), value.encode("utf-8"))

    def test_context_and_taxonomy_invalidation(self) -> None:
        first = self.draft()
        revise(self.cfg, "goals", "preference", "fictional change", "synthetic",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(first)
        saved = self.save(self.draft())
        revise(self.cfg, "constraints", "policy_note", "fictional note", "synthetic",
               expected_scope=self.cfg.scope_digest, confirmed=True)
        current = plans.current(self.cfg)
        self.assertEqual(current["status"], "stale")
        self.assertIsNone(current["revision"])
        self.assertEqual(current["id"], saved["id"])
        second = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        proposal = preview_revision(self.cfg, [".txt=records"], ["no_whitespace"])
        approve_revision(self.cfg, [".txt=records"], ["no_whitespace"], proposal["approval_digest"], confirmed=True)
        self.assertEqual(plans.current(self.cfg)["status"], "stale")
        self.assertIsNone(plans.current(self.cfg)["revision"])
        self.assertNotEqual(second["revision_digest"], saved["revision_digest"])

    def test_scan_scope_and_target_changes(self) -> None:
        first = self.draft()
        self.targets = ["records=administration"]
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(first)
        self.save(self.draft())
        scan(self.cfg)
        self.assertEqual(plans.current(self.cfg)["status"], "stale")
        self.assertIsNone(plans.current(self.cfg)["revision"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")
        self.assertIsNone(plans.current(self.cfg)["id"])

    def test_exclusions_bind_exact_revision_and_validation(self) -> None:
        initial = self.draft()
        item = initial["placement"]["candidates"][0]["item_id"]
        excluded = self.draft(excluded_item_ids=[item])
        self.assertNotEqual(initial["revision_digest"], excluded["revision_digest"])
        self.assertEqual(excluded["validation"]["selected_count"], 3)
        self.assertEqual(excluded["validation"]["excluded_count"], 1)
        self.assertEqual(excluded["validation"]["blocker_counts"]["effective_rights_unknown"], 3)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(excluded)
        saved = self.save(excluded, excluded_item_ids=[item])
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        for invalid in ([item, item], ["unknown"]):
            with self.assertRaisesRegex(AuditError, "invalid_plan_exclusions"):
                self.draft(previous_id=saved["id"], excluded_item_ids=invalid)

    def test_candidate_rename_roundtrip_and_collision_recomputation(self) -> None:
        original = self.draft()
        self.assertEqual(self.draft(renames=[]), original)
        self.assertNotIn("renames", original["placement"])
        # A previously saved ordinary v1 draft must still reconstruct exactly.
        old = self.save(original)
        self.assertEqual(plans.current(self.cfg)["revision"], old)
        candidates = {c["source_path"]: c for c in original["placement"]["candidates"]}
        a = candidates["engineering/project-a/report.txt"]
        b = candidates["engineering/project-b/report.txt"]
        self.assertIn("candidate_target_collision", a["blockers"])
        edits = [b["item_id"] + "=project-b-report.txt"]
        renamed = self.draft(previous_id=old["id"], renames=edits)
        by_id = {c["item_id"]: c for c in renamed["placement"]["candidates"]}
        self.assertEqual(by_id[b["item_id"]]["target_path"], "empty/project-b-report.txt")
        self.assertNotIn("candidate_target_collision", by_id[a["item_id"]]["blockers"])
        self.assertNotIn("candidate_target_collision", by_id[b["item_id"]]["blockers"])
        self.assertEqual(renamed["validation"]["actionable_count"], 0)
        self.assertFalse(renamed["execution_authorized"])
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(renamed, previous_id=old["id"])
        collision = self.draft(previous_id=old["id"], renames=[b["item_id"]+"=report-copy.txt"])
        self.assertIn("candidate_target_collision", next(c for c in collision["placement"]["candidates"]
                      if c["item_id"] == b["item_id"])["blockers"])
        saved = self.save(renamed, previous_id=old["id"], renames=edits)
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        projection = plans.tree(self.cfg, saved["revision_digest"], parent="empty")
        self.assertIn("empty/project-b-report.txt", [item["relative_path"] for item in projection["after"]])
        check = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertIn("empty/project-b-report.txt", [item["target_path"] for item in check["operations"]])
        self.assertEqual(check["actionable_count"], 0)
        graph = check["historical_move_graph"]
        self.assertEqual(graph["status"], "hypothetical_order")
        self.assertEqual(len(graph["layers"]), 1)
        self.assertEqual(set(graph["layers"][0]), {op["item_id"] for op in check["operations"]})
        self.assertFalse(graph["execution_authorized"])
        self.assertEqual(list((self.workspace / "copy/empty").iterdir()), [])
        for path, value in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / path).read_bytes(), value.encode("utf-8"))

    def test_candidate_rename_validation_and_policy(self) -> None:
        candidate = self.draft()["placement"]["candidates"][0]
        item = candidate["item_id"]
        for invalid in (
            [item+"=../escape.txt"], [item+"=nested/name.txt"], [item+"=CON.txt"],
            [item+"=other.md"], [item+"=other.txt", item+"=new.txt"],
            [item+"="+candidate["source_path"].split("/")[-1]],
            ["00000000-0000-0000-0000-000000000000=other.txt"],
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(AuditError, "invalid_plan_renames"):
                    self.draft(renames=invalid)
        # A selected destination must obey the same historical visibility and
        # operation denials as a default placement. Never probe actual files.
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="empty/forbidden.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        with self.assertRaisesRegex(AuditError, "placement_preview_abstained"):
            self.draft(renames=[item+"=forbidden.txt"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="rename"\nkind="exact"\n'
                             'pattern="empty/forbidden.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        proposal = self.draft(renames=[item+"=forbidden.txt"])
        chosen = next(c for c in proposal["placement"]["candidates"] if c["item_id"] == item)
        self.assertIn("explicit_operation_denial", chosen["blockers"])
        saved = self.save(proposal, renames=[item+"=forbidden.txt"])
        inspection = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        chosen = next(c for c in inspection["operations"] if c["item_id"] == item)
        self.assertEqual(chosen["source_state"], "unverified")
        self.assertEqual(chosen["target_state"], "unverified")

    def test_individual_destination_roundtrip_and_collisions(self) -> None:
        original = self.draft()
        self.assertEqual(self.draft(destinations=[]), original)
        self.assertNotIn("destinations", original["placement"])
        old = self.save(original)
        candidates = {c["source_path"]: c for c in original["placement"]["candidates"]}
        a = candidates["engineering/project-a/report.txt"]
        b = candidates["engineering/project-b/report.txt"]
        edits = [b["item_id"] + "=administration"]
        names = [b["item_id"] + "=moved-report.txt"]
        changed = self.draft(previous_id=old["id"], destinations=edits, renames=names)
        by_id = {c["item_id"]: c for c in changed["placement"]["candidates"]}
        self.assertEqual(by_id[b["item_id"]]["target_path"], "administration/moved-report.txt")
        self.assertEqual(by_id[a["item_id"]]["target_path"], "empty/report.txt")
        self.assertNotIn("candidate_target_collision", by_id[a["item_id"]]["blockers"])
        self.assertNotIn("candidate_target_collision", by_id[b["item_id"]]["blockers"])
        self.assertEqual(changed["validation"]["actionable_count"], 0)
        self.assertFalse(changed["execution_authorized"])
        with self.assertRaisesRegex(AuditError, "stale_plan_revision_preview"):
            self.save(changed, previous_id=old["id"], renames=names)
        collision = self.draft(previous_id=old["id"], destinations=edits,
                               renames=[b["item_id"] + "=registro.txt"])
        self.assertIn("observed_target_collision", next(c for c in collision["placement"]["candidates"]
                      if c["item_id"] == b["item_id"])["blockers"])
        saved = self.save(changed, previous_id=old["id"], destinations=edits, renames=names)
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        projection = plans.tree(self.cfg, saved["revision_digest"], parent="administration")
        self.assertIn("administration/moved-report.txt", [item["relative_path"] for item in projection["after"]])
        check = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertIn("administration/moved-report.txt", [item["target_path"] for item in check["operations"]])
        self.assertEqual(check["actionable_count"], 0)
        for path, value in FIXTURE.items():
            self.assertEqual((self.workspace / "copy" / path).read_bytes(), value.encode("utf-8"))
        self.assertFalse((self.workspace / "copy/administration/moved-report.txt").exists())

    def test_individual_destination_validation_and_policy(self) -> None:
        original = self.draft()
        item = next(c["item_id"] for c in original["placement"]["candidates"]
                    if c["source_path"] == "engineering/project-a/report.txt")
        for invalid in (
            [item+"=../escape"], [item+"=CON"], [item+"=administration", item+"=empty"],
            [item+"=engineering/project-a"], ["00000000-0000-0000-0000-000000000000=empty"],
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(AuditError, "invalid_plan_destinations"):
                    self.draft(destinations=invalid)
        for unavailable in ("missing", "administration/registro.txt"):
            with self.subTest(unavailable=unavailable):
                with self.assertRaisesRegex(AuditError, "placement_preview_abstained"):
                    self.draft(destinations=[item+"="+unavailable])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
                             'pattern="administration/report.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        with self.assertRaisesRegex(AuditError, "placement_preview_abstained"):
            self.draft(destinations=[item+"=administration"])
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="move"\nkind="exact"\n'
                             'pattern="administration/report.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        proposal = self.draft(destinations=[item+"=administration"])
        chosen = next(c for c in proposal["placement"]["candidates"] if c["item_id"] == item)
        self.assertIn("explicit_operation_denial", chosen["blockers"])
        self.assertEqual(proposal["validation"]["actionable_count"], 0)

    def test_restricted_collection_blocks_plan_for_selected_permitted_document(self) -> None:
        initial = self.draft()
        selected = next(candidate["item_id"] for candidate in initial["placement"]["candidates"]
                        if candidate["source_path"] == "engineering/project-a/report.txt")
        self.path.write_text(
            CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\n'
            'pattern="engineering/project-b/report.txt"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        with self.assertRaisesRegex(AuditError, "placement_preview_abstained") as blocked:
            plans.preview(self.cfg, [], expected_scope=self.cfg.scope_digest,
                          manual_moves=[selected + "=empty/selected-report.txt"])
        self.assertNotIn("project-b/report.txt", str(blocked.exception))
        with self.assertRaisesRegex(AuditError, "placement_preview_abstained"):
            plans.save(self.cfg, [], "0" * 64, expected_scope=self.cfg.scope_digest,
                       confirmed=True,
                       manual_moves=[selected + "=empty/selected-report.txt"])
        self.assertEqual(plans.current(self.cfg)["status"], "not_configured")
        with database(self.cfg.state, create=False, config=self.cfg) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM plan_revisions").fetchone()[0], 0)

    def test_candidate_rename_cli_exact_binding(self) -> None:
        item = self.draft()["placement"]["candidates"][0]["item_id"]
        rename = item + "=fictional-renamed.txt"
        destination = item + "=engineering/project-b"

        def invoke(command, *extra):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main([command, str(self.path), "--expected-scope", self.cfg.scope_digest,
                             "--target", "records=empty", "--rename", rename,
                             "--destination", destination, *extra])
            return code, json.loads(out.getvalue() or err.getvalue())

        code, proposal = invoke("plan-preview")
        self.assertEqual(code, 0)
        self.assertEqual(proposal, self.draft(renames=[rename], destinations=[destination]))
        code, saved = invoke("plan-save", "--revision-digest", proposal["revision_digest"], "--confirm")
        self.assertEqual(code, 0)
        self.assertEqual(plans.current(self.cfg)["revision"], saved)
        self.assertFalse(saved["execution_authorized"])

    def test_corrupted_saved_placement_never_returned(self) -> None:
        saved = self.save(self.draft())
        with database(self.cfg.state, create=True) as db, db:
            row = db.execute("SELECT payload_json FROM plan_revisions WHERE id=?", (saved["id"],)).fetchone()
            payload = json.loads(row["payload_json"])
            payload["placement"]["candidates"][0]["target_path"] = "invented/private.txt"
            db.execute("UPDATE plan_revisions SET payload_json=? WHERE id=?", (json.dumps(payload), saved["id"]))
        with self.assertRaisesRegex(AuditError, "invalid_plan_state"):
            plans.current(self.cfg)

    def test_paired_tree_preserves_conflicts_and_excluded_files(self) -> None:
        draft = self.draft()
        excluded = next(item["item_id"] for item in draft["placement"]["candidates"]
                        if item["source_path"] == "administration/registro.txt")
        saved = self.save(self.draft(excluded_item_ids=[excluded]), excluded_item_ids=[excluded])
        digest = saved["revision_digest"]
        page = plans.tree(self.cfg, digest, parent="empty", limit=1)
        self.assertEqual(page["before_count"], 0)
        self.assertEqual(page["after_count"], 3)
        self.assertEqual(page["next_offset"], 1)
        all_items = plans.tree(self.cfg, digest, parent="empty")["after"]
        report = [item for item in all_items if item["relative_path"] == "empty/report.txt"]
        self.assertEqual(len(report), 2)
        self.assertNotEqual(report[0]["item_id"], report[1]["item_id"])
        self.assertTrue(all(item["collision"] for item in report))
        kept = plans.tree(self.cfg, digest, parent="administration")
        self.assertEqual(kept["before"], kept["after"])
        search = plans.tree(self.cfg, digest, term="notes.md")
        self.assertEqual(search["before"], search["after"])
        self.assertFalse(page["execution_authorized"])
        with self.assertRaisesRegex(AuditError, "plan_directory_unavailable"):
            plans.tree(self.cfg, digest, parent="missing")
        scan(self.cfg)
        with self.assertRaisesRegex(AuditError, "stale_plan_revision"):
            plans.tree(self.cfg, digest)

    def test_live_preflight_detects_source_change_and_target_conflict(self) -> None:
        saved = self.save(self.draft())
        digest = saved["revision_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_plan_inspection_required"):
            plans.preflight(self.cfg, digest)
        result = plans.preflight(self.cfg, digest, confirmed=True)
        self.assertEqual(result["selected_count"], 4)
        self.assertEqual(result["historical_move_graph"]["status"], "structural_conflict")
        self.assertEqual(result["historical_move_graph"]["layers"], [])
        self.assertTrue(all(item["source_state"] == "matches_observation" and
                            item["target_state"] == "not_observed" for item in result["operations"]))
        self.assertTrue(all(item["portable_target_observation"] == "not_observed"
                            for item in result["operations"]))
        self.assertFalse(result["dry_run_complete"])
        self.assertFalse(result["source_content_read"])
        self.assertEqual(result["actionable_count"], 0)
        root = self.workspace / "copy"
        (root / "administration/registro.txt").write_bytes(b"changed")
        (root / "empty/report.txt").write_bytes(b"conflict")
        changed = plans.preflight(self.cfg, digest, confirmed=True)
        self.assertNotEqual(result["inspection_digest"], changed["inspection_digest"])
        self.assertEqual(next(item for item in changed["operations"] if
                              item["source_path"] == "administration/registro.txt")["source_state"], "revision_changed")
        self.assertTrue(all(item["target_state"] == "occupied" for item in changed["operations"]
                            if item["target_path"] == "empty/report.txt"))
        self.assertEqual((root / "empty/report.txt").read_bytes(), b"conflict")
        self.assertFalse(changed["execution_authorized"])

    def test_portable_collision_after_scan_and_bounded_observation(self) -> None:
        saved = self.save(self.draft())
        digest = saved["revision_digest"]
        root = self.workspace / "copy"
        sibling = root / "empty/REPORT.TXT"
        sibling.write_bytes(b"synthetic new sibling")
        report = plans.preflight(self.cfg, digest, confirmed=True)
        affected = [op for op in report["operations"] if op["target_path"] == "empty/report.txt"]
        self.assertTrue(affected)
        for op in affected:
            expected = "occupied" if (root / op["target_path"]).exists() else "equivalent_name"
            self.assertEqual(op["portable_target_observation"], expected)
            self.assertEqual(op["process_access"]["status"], "not_evaluated")
        self.assertNotIn("REPORT.TXT", json.dumps(report))
        self.assertEqual(sibling.read_bytes(), b"synthetic new sibling")
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["actionable_count"], 0)
        with patch("docrefactor.plans.MAX_TARGET_SIBLINGS", 0):
            limited = plans.preflight(self.cfg, digest, confirmed=True)
        remaining = [op for op in limited["operations"] if op["target_state"] == "not_observed"]
        self.assertTrue(remaining)
        self.assertTrue(all(op["portable_target_observation"] == "limit" for op in remaining))
        with patch("docrefactor.plans.TARGET_COLLISION_SECONDS", 0):
            limited = plans.preflight(self.cfg, digest, confirmed=True)
        self.assertTrue(all(op["portable_target_observation"] == "limit"
                            for op in limited["operations"] if op["target_state"] == "not_observed"))

    def test_portable_observation_abstains_under_restrictions(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="empty/private.txt"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.approve()
        saved = self.save(self.draft())
        with patch("docrefactor.plans.os.scandir", side_effect=AssertionError("unexpected enumeration")):
            report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertTrue(all(op["portable_target_observation"] == "restricted"
                            for op in report["operations"]))
        self.assertEqual(report["actionable_count"], 0)

    def test_portable_observation_abstains_on_changed_parent(self) -> None:
        saved = self.save(self.draft())
        with patch("docrefactor.plans.fingerprint", side_effect=[(1,), (2,)] * 4):
            report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertTrue(all(op["portable_target_observation"] == "unavailable_or_changed"
                            for op in report["operations"]))
        self.assertTrue(all(op["process_access"]["status"] == "not_evaluated"
                            for op in report["operations"]))
        self.assertEqual(report["actionable_count"], 0)

    @unittest.skipUnless(sys.platform == "linux", "Linux effective-ID access observations")
    def test_native_process_access_on_synthetic_copy(self) -> None:
        if os.geteuid() == 0 or os.access not in os.supports_effective_ids or os.access not in os.supports_follow_symlinks:
            self.skipTest("nonprivileged effective-ID access unavailable")
        root = self.workspace / "copy"
        destination = root / "empty"
        original = root / "administration/registro.txt"
        self.addCleanup(destination.chmod, destination.stat().st_mode & 0o777)
        self.addCleanup(original.chmod, original.stat().st_mode & 0o777)
        original.chmod(0o000)
        destination.chmod(0o500)
        scan(self.cfg)
        self.approve()
        saved = self.save(self.draft())
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        chosen = next(op for op in report["operations"] if op["source_path"] == "administration/registro.txt")
        access = chosen["process_access"]
        self.assertEqual(access["status"], "observed")
        self.assertEqual(access["source_read"], "not_confirmed")
        self.assertEqual(access["source_parent_write_search"], "observed_allowed")
        self.assertEqual(access["target_parent_write_search"], "not_confirmed")
        self.assertFalse(report["effective_rights_verified"])
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["actionable_count"], 0)
        self.assertEqual(list(destination.iterdir()), [])
        original.chmod(0o600)
        destination.chmod(0o700)
        scan(self.cfg)
        self.approve()
        saved = self.save(self.draft(previous_id=saved["id"]), previous_id=saved["id"])
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        access = next(op["process_access"] for op in report["operations"]
                      if op["source_path"] == "administration/registro.txt")
        self.assertEqual(access["status"], "observed")
        self.assertEqual(access["source_read"], "observed_allowed")
        self.assertEqual(access["target_parent_write_search"], "observed_allowed")
        self.assertEqual(report["actionable_count"], 0)
        self.assertEqual(original.read_bytes(), FIXTURE["administration/registro.txt"].encode("utf-8"))

    @unittest.skipUnless(os.name == "nt", "Windows native DACL process-token observation")
    def test_windows_native_dacl_observation(self) -> None:
        saved = self.save(self.draft())
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        chosen = next(op for op in report["operations"] if op["source_path"] == "administration/registro.txt")
        access = chosen["process_access"]
        self.assertEqual(access["status"], "observed", access)
        self.assertEqual(access["scheme"], "windows_dacl")
        self.assertEqual(access["source_read"], "observed_allowed")
        self.assertEqual(access["target_parent_add_file"], "observed_allowed")
        self.assertEqual(set(access), {"status", "scheme", "source_read", "source_delete",
                                      "source_parent_delete_child", "source_parent_traverse",
                                      "target_parent_add_file", "target_parent_traverse"})
        self.assertFalse(report["effective_rights_verified"])
        self.assertFalse(report["execution_authorized"])
        self.assertEqual(report["actionable_count"], 0)
        root = self.workspace / "copy"
        self.assertEqual(list((root / "empty").iterdir()), [])
        for relative, value in FIXTURE.items():
            self.assertEqual((root / relative).read_bytes(), value.encode("utf-8"))

    @unittest.skipUnless(os.name == "nt", "Windows descriptor revision comparison")
    def test_windows_changed_descriptor_abstains(self) -> None:
        saved = self.save(self.draft())
        observed = {"status": "observed", "scheme": "windows_dacl"}
        # Every candidate receives two differing private descriptor fingerprints.
        values = [(observed, (b"first",)), (observed, (b"changed",))] * 4
        with patch("docrefactor.plans.windows_dacl_access", side_effect=values) as native:
            report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertEqual(native.call_count, 8)
        self.assertTrue(all(op["process_access"]["status"] == "unavailable_or_changed"
                            for op in report["operations"]))
        self.assertFalse(report["effective_rights_verified"])
        self.assertNotIn("changed", json.dumps(report).replace("unavailable_or_changed", ""))

    def test_process_access_not_attempted_for_unverified_source(self) -> None:
        saved = self.save(self.draft())
        for relative in FIXTURE:
            if relative.endswith(".txt"):
                (self.workspace / "copy" / relative).write_bytes(b"changed synthetic revision")
        with patch("docrefactor.plans._process_access", side_effect=AssertionError("unexpected access probe")):
            report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertTrue(all(op["process_access"]["status"] == "not_evaluated" for op in report["operations"]))
        self.assertFalse(report["effective_rights_verified"])

    def test_historical_dependency_impact_uses_latest_edges_and_exact_draft(self) -> None:
        root = self.workspace / "copy"
        notes = root / "engineering/project-a/notes.md"
        text = "[a](report.txt)\n[b](report-copy.txt)\n[c](missing.txt)\n"
        notes.write_text(text, encoding="utf-8")
        scan(self.cfg)
        rules = [".txt=records", ".md=records"]
        taxonomy = preview_revision(self.cfg, rules, [])
        approve_revision(self.cfg, rules, [], taxonomy["approval_digest"], confirmed=True)
        proposal = self.draft()
        candidates = {c["source_path"]: c["item_id"] for c in proposal["placement"]["candidates"]}
        note_id = candidates["engineering/project-a/notes.md"]
        report_id = candidates["engineering/project-a/report.txt"]
        first = record(self.cfg, note_id, confirmed=True)
        second = record(self.cfg, note_id, confirmed=True)
        self.assertNotEqual(first["evidence_id"], second["evidence_id"])
        saved = self.save(proposal)

        def inspect(revision):
            result = plans.preflight(self.cfg, revision["revision_digest"], confirmed=True)
            self.assertFalse(result["complete_dependencies_verified"])
            self.assertFalse(result["source_content_read"])
            self.assertFalse(result["execution_authorized"])
            self.assertEqual(result["actionable_count"], 0)
            return {op["item_id"]: op for op in result["operations"]}

        operations = inspect(saved)
        outgoing = operations[note_id]["dependency_impact"]
        self.assertEqual(outgoing["outgoing_resolved_edges"], 2)
        self.assertEqual(outgoing["outgoing_relation_changes"], 0)
        self.assertEqual(outgoing["outgoing_unresolved_edges"], 1)
        self.assertTrue(outgoing["outgoing_observed"])
        self.assertEqual(outgoing["outgoing_coverage"], "limited_reference_observed")
        self.assertEqual(operations[report_id]["dependency_impact"]["outgoing_coverage"], "not_observed")
        self.assertIn("historical_outgoing_not_observed", operations[report_id]["blockers"])
        self.assertEqual(operations[report_id]["dependency_impact"]["incoming_edges"], 1)
        self.assertEqual(operations[report_id]["dependency_impact"]["incoming_relation_changes"], 0)
        self.assertFalse(operations[report_id]["dependency_impact"]["outgoing_observed"])
        self.assertIn("historical_outgoing_reference_unresolved", operations[note_id]["blockers"])
        self.assertNotIn("missing.txt", json.dumps(operations))

        renamed = [report_id + "=renamed-report.txt"]
        next_saved = self.save(self.draft(previous_id=saved["id"], renames=renamed),
                               previous_id=saved["id"], renames=renamed)
        operations = inspect(next_saved)
        self.assertEqual(operations[note_id]["dependency_impact"]["outgoing_relation_changes"], 1)
        self.assertEqual(operations[report_id]["dependency_impact"]["incoming_relation_changes"], 1)
        self.assertIn("historical_reference_relation_changed", operations[report_id]["blockers"])

        exclusions = [note_id]
        last = self.save(self.draft(previous_id=next_saved["id"], excluded_item_ids=exclusions),
                         previous_id=next_saved["id"], excluded_item_ids=exclusions)
        operations = inspect(last)
        self.assertNotIn(note_id, operations)
        self.assertEqual(operations[report_id]["dependency_impact"]["incoming_relation_changes"], 1)
        self.assertEqual(notes.read_text(encoding="utf-8"), text)
        self.assertEqual(list((root / "empty").iterdir()), [])

        # Saved text evidence is not a reference coverage observation.
        record(self.cfg, report_id, confirmed=True)
        operations = inspect(last)
        self.assertEqual(operations[report_id]["dependency_impact"]["outgoing_coverage"],
                         "reference_not_evaluated")
        self.assertIn("historical_outgoing_reference_not_evaluated", operations[report_id]["blockers"])

        with patch("docrefactor.plans.DEPENDENCY_SECONDS", 0):
            limited = inspect(last)
        self.assertTrue(all(op["dependency_impact"] == {"status": "limit"} for op in limited.values()))
        with patch("docrefactor.plans.MAX_DEPENDENCY_EDGES", 0):
            limited = inspect(last)
        self.assertEqual(limited[report_id]["dependency_impact"], {"status": "limit"})

    def test_dependency_coverage_truncation_and_invalid_observation(self) -> None:
        rules = [".md=records"]
        taxonomy = preview_revision(self.cfg, rules, [])
        approve_revision(self.cfg, rules, [], taxonomy["approval_digest"], confirmed=True)
        proposal = self.draft()
        note_id = next(c["item_id"] for c in proposal["placement"]["candidates"]
                       if c["source_path"].endswith("notes.md"))
        saved = self.save(proposal)
        observation = record(self.cfg, note_id, confirmed=True)
        # Simulate stored coverage metadata in the synthetic database only.
        with database(self.cfg.state, create=True) as db, db:
            row = db.execute("SELECT payload_json FROM document_evidence WHERE id=?",
                             (observation["evidence_id"],)).fetchone()
            payload = json.loads(row["payload_json"])
            payload["references_truncated"] = True
            db.execute("UPDATE document_evidence SET payload_json=? WHERE id=?",
                       (json.dumps(payload), observation["evidence_id"]))
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        operation = next(op for op in report["operations"] if op["item_id"] == note_id)
        self.assertEqual(operation["dependency_impact"]["outgoing_coverage"], "reference_truncated")
        self.assertIn("historical_outgoing_reference_truncated", operation["blockers"])
        self.assertFalse(report["complete_dependencies_verified"])
        self.assertEqual(report["actionable_count"], 0)
        with database(self.cfg.state, create=True) as db, db:
            payload["references_truncated"] = "invalid"
            db.execute("UPDATE document_evidence SET payload_json=? WHERE id=?",
                       (json.dumps(payload), observation["evidence_id"]))
        report = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        operation = next(op for op in report["operations"] if op["item_id"] == note_id)
        self.assertEqual(operation["dependency_impact"], {"status": "unavailable"})
        self.assertFalse(report["complete_dependencies_verified"])
        self.assertEqual(report["actionable_count"], 0)

    def test_preflight_denial_never_probes_paths(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="move"\nkind="subtree"\npattern="empty"\n',
                             encoding="utf-8")
        self.cfg = load_config(self.path)
        scan(self.cfg)
        self.approve()
        saved = self.save(self.draft())
        with patch("docrefactor.plans.verified_path", side_effect=AssertionError("unexpected path probe")):
            result = plans.preflight(self.cfg, saved["revision_digest"], confirmed=True)
        self.assertTrue(all(item["source_state"] == "unverified" for item in result["operations"]))
        self.assertTrue(all(item["process_access"]["status"] == "not_evaluated" for item in result["operations"]))
        self.assertTrue(all(item["dependency_impact"]["status"] == "not_evaluated" for item in result["operations"]))
        self.assertEqual(result["actionable_count"], 0)

    def test_bounds_and_retention_and_backup(self) -> None:
        first = self.save(self.draft())
        with patch("docrefactor.plans.MAX_REVISIONS", 1):
            proposal = self.draft(previous_id=first["id"])
            with self.assertRaisesRegex(AuditError, "plan_revision_limit"):
                self.save(proposal, previous_id=first["id"])
        result = retention_preview(self.cfg, self.scan_id)
        self.assertEqual(result["related_record_counts"]["plan_revisions"], 1)
        self.assertIn("plan_revision_dependency", result["blockers"])
        directory = self.workspace / "backup-plans"
        saved = backup(self.cfg, directory, confirmed=True)
        active = (self.cfg.state / "inventory.sqlite3").read_bytes()
        restored = rehearse(self.cfg, directory, self.workspace / "recovery-plans",
                            saved["manifest_sha256"], confirmed=True)
        self.assertEqual(restored["preserved_table_counts"]["plan_revisions"], 1)
        self.assertFalse(restored["activated"])
        self.assertEqual((self.cfg.state / "inventory.sqlite3").read_bytes(), active)

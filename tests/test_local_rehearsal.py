"""Full fictional move/rollback with no user source input."""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout, redirect_stderr
from pathlib import Path
from unittest.mock import patch

from docrefactor import local_rehearsal as rehearsal
from docrefactor.cli import main
from docrefactor.core import AuditError, load_config
from docrefactor.demo import FIXTURE
from docrefactor.plans import current


class LocalRehearsalTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.workspace = self.parent / "fictional"

    def run_scenario(self, path=None):
        path = self.workspace if path is None else path
        return rehearsal.run(path, rehearsal.preview(path)["scenario_digest"], confirmed=True)

    def verify_restored(self, workspace):
        for path, content in FIXTURE.items():
            expected = content.encode("utf-8")
            self.assertEqual((workspace / "copy" / path).read_bytes(), expected)
            self.assertEqual((workspace / "rehearsal" / "copy" / path).read_bytes(), expected)
        self.assertFalse((workspace / "rehearsal" / "copy" / rehearsal.NEW).exists())
        self.assertEqual((workspace / "rehearsal-backup.bin").read_bytes(), rehearsal.DATA)
        events = [json.loads(line) for line in (workspace / "rehearsal-journal.jsonl").read_text().splitlines()]
        self.assertEqual(events[0]["phase"], "intent")
        self.assertEqual(events[-1]["phase"], "restored")
        return [event["phase"] for event in events]

    def test_exact_preview_and_full_move_rollback(self):
        preview = rehearsal.preview(self.workspace)
        self.assertFalse(self.workspace.exists())
        self.assertFalse(preview["execution_authorized"])
        result = self.run_scenario()
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["move_verified"])
        self.assertTrue(result["rollback_verified"])
        self.assertTrue(result["original_tree_unchanged"])
        self.assertFalse(result["source_writes"])
        self.assertFalse(result["plan_approved"])
        self.assertFalse(result["production_executor"])
        plan = current(load_config(self.workspace / "docrefactor.toml"))
        self.assertEqual(plan["status"], "current_blocked")
        self.assertEqual(plan["revision"]["revision_digest"], result["plan_revision_digest"])
        phases = self.verify_restored(self.workspace)
        self.assertEqual(phases, ["intent", "destination_linked", "source_removed", "move_verified",
                                  "rollback_intent", "rollback_linked", "rollback_target_removed", "restored"])

    def test_rejects_existing_workspace_and_wrong_confirmation(self):
        digest = rehearsal.preview(self.workspace)["scenario_digest"]
        with self.assertRaisesRegex(AuditError, "explicit_rehearsal_confirmation_required"):
            rehearsal.run(self.workspace, digest)
        with self.assertRaisesRegex(AuditError, "stale_rehearsal_scenario"):
            rehearsal.run(self.workspace, "0" * 64, confirmed=True)
        self.assertFalse(self.workspace.exists())
        self.workspace.mkdir()
        sentinel = self.workspace / "existing.txt"
        sentinel.write_bytes(b"untouched")
        with self.assertRaises(FileExistsError):
            self.run_scenario()
        self.assertEqual(list(self.workspace.iterdir()), [sentinel])
        self.assertEqual(sentinel.read_bytes(), b"untouched")

    def test_reconcile_after_each_move_and_rollback_boundary(self):
        for boundary in ("intent", "destination_linked", "source_removed", "move_verified",
                         "rollback_intent", "rollback_linked", "rollback_target_removed"):
            with self.subTest(boundary=boundary):
                workspace = self.parent / boundary
                fired = False

                def interrupt(phase):
                    nonlocal fired
                    if phase == boundary and not fired:
                        fired = True
                        raise OSError("fictional interruption")

                with patch("docrefactor.local_rehearsal._checkpoint", side_effect=interrupt):
                    result = self.run_scenario(workspace)
                self.assertTrue(fired)
                self.assertEqual(result["status"], "partial")
                self.assertTrue(result["rollback_verified"])
                self.assertIn("recovery_started", self.verify_restored(workspace))

    def test_destination_conflict_is_never_overwritten(self):
        def interfere(phase):
            if phase == "intent":
                target = self.workspace / "rehearsal" / "copy" / rehearsal.NEW
                target.write_bytes(b"intervening fictional file")
        with patch("docrefactor.local_rehearsal._checkpoint", side_effect=interfere):
            with self.assertRaisesRegex(AuditError, "rehearsal_recovery_conflict"):
                self.run_scenario()
        self.assertEqual((self.workspace / "rehearsal" / "copy" / rehearsal.NEW).read_bytes(),
                         b"intervening fictional file")
        self.assertEqual((self.workspace / "rehearsal" / "copy" / rehearsal.OLD).read_bytes(), rehearsal.DATA)
        self.assertEqual((self.workspace / "rehearsal-backup.bin").read_bytes(), rehearsal.DATA)
        events = [json.loads(line) for line in (self.workspace / "rehearsal-journal.jsonl").read_text().splitlines()]
        self.assertEqual(events[-1]["phase"], "recovery_conflict")

    def test_cli_preview_and_confirm(self):
        def invoke(*args):
            output, error = io.StringIO(), io.StringIO()
            with redirect_stdout(output), redirect_stderr(error):
                status = main(["local-rehearsal", str(self.workspace), *args])
            return status, json.loads(output.getvalue() or error.getvalue())

        code, proposal = invoke()
        self.assertEqual(code, 0)
        self.assertFalse(self.workspace.exists())
        code, result = invoke("--scenario-digest", proposal["scenario_digest"], "--confirm")
        self.assertEqual(code, 0)
        self.assertTrue(result["rollback_verified"])
        self.verify_restored(self.workspace)

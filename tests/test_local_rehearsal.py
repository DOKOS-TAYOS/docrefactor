"""Full fictional move/rollback with no user source input."""
from __future__ import annotations

import io
import json
import os
import stat
import struct
import subprocess
import sys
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

    def test_generated_selection_is_bound_to_saved_draft(self):
        from docrefactor.demo import initialize
        from docrefactor import plans

        initialize(self.workspace, synthetic=True)
        config = load_config(self.workspace / "docrefactor.toml")
        pair = ("engineering/project-a/report-copy.txt", "administration/reviewed-copy.txt")
        saved = rehearsal._save_selected_fixture_plan(config, pair)
        self.assertEqual(rehearsal._selected_fixture_plan(config, pair), saved)
        self.assertEqual(len(plans._selected(saved)), 1)
        self.assertTrue(saved["excluded_item_ids"])
        self.assertFalse(saved["execution_authorized"])
        self.assertEqual(plans._selected(saved)[0]["target_path"], pair[1])
        with self.assertRaisesRegex(AuditError, "replica_plan_changed"):
            rehearsal._selected_fixture_plan(config, (rehearsal.OLD, rehearsal.NEW))
        for bad in ((pair[0], "../escape.txt"), (pair[0], "administration/registro.txt"),
                    ("unknown.txt", pair[1]), (pair[0], "missing/file.txt"),
                    (pair[0], "administration/record.md")):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(AuditError, "invalid_generated_selection"):
                    rehearsal._validate_fixture_selection(bad)
        self.assertFalse((self.workspace / "copy" / pair[1]).exists())

    def test_operator_generated_preview_and_confirmation(self):
        pair = ("engineering/project-b/report.txt", "empty/report.txt")
        args = ["generated-move-preview", "--source", pair[0], "--target", pair[1]]
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(main(args), 0)
        proposal = json.loads(out.getvalue())
        self.assertEqual(proposal, rehearsal.preview_selection(*pair))
        self.assertFalse(proposal["execution_authorized"])
        self.assertFalse(self.workspace.exists())
        self.assertNotEqual(proposal["selection_digest"],
                            rehearsal.preview_selection(pair[0], "empty/other.txt")["selection_digest"])
        env = {"DOCREFACTOR_L3_SELECTION": "operator", "GITHUB_ACTIONS": "true",
               "RUNNER_ENVIRONMENT": "github-hosted", "DOCREFACTOR_L3_REPLICA": "1",
               "DOCREFACTOR_L3_OPERATOR_SOURCE": pair[0],
               "DOCREFACTOR_L3_OPERATOR_TARGET": pair[1],
               "DOCREFACTOR_L3_OPERATOR_DIGEST": proposal["selection_digest"]}
        with patch.dict(os.environ, env):
            self.assertEqual(rehearsal._hosted_selection(), pair)
            with patch.dict(os.environ, {"DOCREFACTOR_L3_OPERATOR_TARGET": "empty/other.txt"}):
                with self.assertRaisesRegex(AuditError, "stale_generated_selection"):
                    rehearsal._hosted_selection()
            with patch.dict(os.environ, {"RUNNER_ENVIRONMENT": "self-hosted"}):
                with self.assertRaisesRegex(AuditError, "generated_selection_hosted_only"):
                    rehearsal._hosted_selection()
        from docrefactor.demo import initialize
        from docrefactor import plans

        initialize(self.workspace, synthetic=True)
        config = load_config(self.workspace / "docrefactor.toml")
        saved = rehearsal._save_selected_fixture_plan(config, pair)
        self.assertEqual(rehearsal._selected_fixture_plan(config, pair), saved)
        self.assertEqual(plans._selected(saved)[0]["target_path"], pair[1])
        self.assertFalse((self.workspace / "copy" / pair[1]).exists())

    def test_exact_preview_and_full_move_rollback(self):
        preview = rehearsal.preview(self.workspace)
        self.assertFalse(self.workspace.exists())
        self.assertFalse(preview["execution_authorized"])
        result = self.run_scenario()
        self.assertEqual(result["status"], "completed")
        self.assertTrue(result["move_verified"])
        self.assertTrue(result["rollback_verified"])
        self.assertTrue(result["native_security_observations_preserved"])
        self.assertFalse(result["native_security_restoration_verified"])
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

    def terminate_at(self, workspace, phase, *, recovering=False):
        # Actual process death, not a catchable exception or a mock of exit.
        script = """
import os, sys
from pathlib import Path
from docrefactor import local_rehearsal as r

def checkpoint(phase):
    if phase == sys.argv[2]:
        os._exit(73)

r._checkpoint = checkpoint
workspace = Path(sys.argv[1])
operation = r.recover if sys.argv[3] == "recover" else r.run
operation(workspace, r.preview(workspace)["scenario_digest"], confirmed=True)
"""
        result = subprocess.run([sys.executable, "-c", script, str(workspace), phase,
                                 "recover" if recovering else "run"],
                                capture_output=True, timeout=60, check=False)
        self.assertEqual(result.returncode, 73, result.stderr.decode(errors="replace"))

    def recover_scenario(self, workspace):
        return rehearsal.recover(workspace, rehearsal.preview(workspace)["scenario_digest"], confirmed=True)

    def test_real_process_termination_and_idempotent_restart(self):
        for boundary in ("intent", "destination_linked_unrecorded", "destination_linked",
                         "source_removed_unrecorded", "source_removed", "move_verified",
                         "rollback_intent", "rollback_linked_unrecorded", "rollback_linked",
                         "rollback_target_removed_unrecorded", "rollback_target_removed"):
            with self.subTest(boundary=boundary):
                workspace = self.parent / boundary
                self.terminate_at(workspace, boundary)
                result = self.recover_scenario(workspace)
                self.assertTrue(result["restart_recovered"])
                self.assertTrue(result["native_security_observations_preserved"])
                self.assertTrue(result["rollback_verified"])
                self.assertFalse(result["execution_authorized"])
                self.assertIn("restart_recovery_started", self.verify_restored(workspace))
                journal = workspace / rehearsal.JOURNAL
                previous = journal.read_bytes()
                again = self.recover_scenario(workspace)
                self.assertTrue(again["already_restored"])
                self.assertFalse(again["synthetic_copy_writes"])
                self.assertEqual(journal.read_bytes(), previous)

    def test_restart_can_itself_be_interrupted(self):
        for phase in ("rollback_linked_unrecorded", "rollback_target_removed_unrecorded"):
            with self.subTest(phase=phase):
                workspace = self.parent / phase
                self.terminate_at(workspace, "source_removed")
                self.terminate_at(workspace, phase, recovering=True)
                result = self.recover_scenario(workspace)
                self.assertTrue(result["rollback_verified"])
                self.assertEqual(self.verify_restored(workspace).count("restart_recovery_started"), 2)

    def test_restart_refuses_corrupt_journal_and_changed_fixture(self):
        for conflict in ("journal", "unrelated_file", "backup", "config"):
            with self.subTest(conflict=conflict):
                workspace = self.parent / conflict
                self.terminate_at(workspace, "source_removed")
                journal = workspace / rehearsal.JOURNAL
                replica = workspace / "rehearsal" / "copy"
                if conflict == "journal":
                    with journal.open("ab") as stream:
                        stream.write(b'{"phase":')
                elif conflict == "unrelated_file":
                    (replica / "administration/registro.txt").write_bytes(b"intervening")
                elif conflict == "backup":
                    (workspace / rehearsal.BACKUP).write_bytes(b"corrupt")
                else:
                    with (workspace / "docrefactor.toml").open("a", encoding="utf-8") as stream:
                        stream.write("# changed config\n")
                before = journal.read_bytes()
                with self.assertRaises(AuditError):
                    self.recover_scenario(workspace)
                self.assertFalse((replica / rehearsal.OLD).exists())
                self.assertEqual((replica / rehearsal.NEW).read_bytes(), rehearsal.DATA)
                self.assertEqual(journal.read_bytes(), before)

    def change_native_acl(self, path):
        # Only generated fictional files. Add an explicit native ACL entry,
        # preserving bytes and the mode bits used by the original rehearsal.
        if sys.platform == "linux":
            mode = stat.S_IMODE(path.stat().st_mode)
            uid = 12345 if os.getuid() != 12345 else 12346
            undefined = 0xFFFFFFFF
            acl = [(1, (mode >> 6) & 7, undefined), (2, 4, uid),
                   (4, (mode >> 3) & 7, undefined), (16, (mode >> 3) & 7, undefined),
                   (32, mode & 7, undefined)]
            os.setxattr(path, "system.posix_acl_access",
                        struct.pack("<I", 2) + b"".join(struct.pack("<HHI", *entry) for entry in acl))
        elif os.name == "nt":
            subprocess.run(["icacls", str(path), "/grant:r", "*S-1-5-32-546:(R)"],
                           capture_output=True, timeout=15, check=True)
        else:
            self.skipTest("native ACL fixture unsupported")

    def test_native_acl_preserved_across_actual_move_and_inverse(self):
        initialize = rehearsal.initialize

        def setup(path, **kwargs):
            result = initialize(path, **kwargs)
            if path.name == "rehearsal":
                original = path / "copy" / rehearsal.OLD
                before = rehearsal._security_digest(original)
                self.change_native_acl(original)
                self.assertNotEqual(rehearsal._security_digest(original), before)
            return result

        with patch("docrefactor.local_rehearsal.initialize", side_effect=setup):
            result = self.run_scenario()
        self.assertTrue(result["move_verified"])
        self.assertTrue(result["native_security_observations_preserved"])
        self.assertFalse(result["native_security_restoration_verified"])
        intent = json.loads((self.workspace / rehearsal.JOURNAL).read_text().splitlines()[0])
        self.assertEqual(intent["intent_version"], 3)
        replica = self.workspace / "rehearsal" / "copy"
        self.assertEqual(rehearsal._security_digest(replica / rehearsal.OLD),
                         intent["replica_security"]["file"])
        self.verify_restored(self.workspace)

    def test_restart_refuses_changed_native_acl_with_unchanged_bytes(self):
        self.terminate_at(self.workspace, "source_removed")
        replica = self.workspace / "rehearsal" / "copy"
        target = replica / rehearsal.NEW
        identity = rehearsal._identity(target.stat())
        before = rehearsal._security_digest(target)
        self.change_native_acl(target)
        self.assertEqual(rehearsal._identity(target.stat()), identity)
        self.assertNotEqual(rehearsal._security_digest(target), before)
        journal = self.workspace / rehearsal.JOURNAL
        prior = journal.read_bytes()
        with self.assertRaisesRegex(AuditError, "rehearsal_security_conflict"):
            self.recover_scenario(self.workspace)
        self.assertEqual(journal.read_bytes(), prior)
        self.assertFalse((replica / rehearsal.OLD).exists())
        self.assertEqual(target.read_bytes(), rehearsal.DATA)
        self.assertEqual((self.workspace / rehearsal.BACKUP).read_bytes(), rehearsal.DATA)

    def test_running_process_excludes_restart(self):
        def probe(phase):
            if phase == "intent":
                digest = rehearsal.preview(self.workspace)["scenario_digest"]
                result = subprocess.run(
                    [sys.executable, "-m", "docrefactor.cli", "local-rehearsal", str(self.workspace),
                     "--recover", "--scenario-digest", digest, "--confirm"],
                    capture_output=True, timeout=60, check=False,
                )
                self.assertEqual(result.returncode, 1, result.stderr.decode(errors="replace"))
                self.assertEqual(json.loads(result.stderr)["category"], "rehearsal_busy")

        with patch("docrefactor.local_rehearsal._checkpoint", side_effect=probe):
            result = self.run_scenario()
        self.assertEqual(result["status"], "completed")
        self.verify_restored(self.workspace)

    def test_cli_restart_requires_confirmation(self):
        self.terminate_at(self.workspace, "source_removed_unrecorded")
        digest = rehearsal.preview(self.workspace)["scenario_digest"]
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = main(["local-rehearsal", str(self.workspace), "--recover", "--scenario-digest", digest])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(error.getvalue())["category"], "explicit_rehearsal_confirmation_required")
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["local-rehearsal", str(self.workspace), "--recover", "--scenario-digest", digest, "--confirm"])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output.getvalue())["rollback_verified"])
        self.verify_restored(self.workspace)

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

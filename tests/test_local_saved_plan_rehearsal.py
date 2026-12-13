"""User-saved fictional plan admission and native rehearsal integration."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_saved_plan_rehearsal as rehearsal
from docrefactor import generated_plan_binding as bridge, local_namespace, plans
from docrefactor.core import AuditError, load_config
from docrefactor.inventory import item_id, scan, source_id


class SavedPlanRehearsalTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "practice"
        rehearsal.prepare_workspace(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.old = "fictional.txt"
        self.new = "nested/operator-choice.txt"
        self.saved = self.save(self.new)

    def save(self, target: str, previous_id: int | None = None) -> dict:
        inputs = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan_id,
                  "previous_id": previous_id,
                  "manual_moves": [item_id(source_id(self.cfg.roots[0]), self.old) + "=" + target]}
        proposal = plans.preview(self.cfg, [], **inputs)
        return plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **inputs)

    def snapshot(self) -> dict:
        return {name: ((self.cfg.roots[0] / name).read_bytes(),
                       (self.cfg.roots[0] / name).stat().st_ino,
                       (self.cfg.roots[0] / name).stat().st_mtime_ns)
                for name in bridge._fixture()}

    def test_exact_saved_draft_confirmation_and_no_original_content_dispatch(self) -> None:
        revision = self.saved["revision_digest"]
        before = self.snapshot()
        selected = rehearsal.preview(self.path, revision)
        self.assertEqual(selected, rehearsal.preview(self.path, revision))
        selection = selected["scenario"]["selection"]
        self.assertEqual((selection["source_path"], selection["target_path"]), (self.old, self.new))
        self.assertRegex(selection["origin_plan_digest"], r"^[0-9a-f]{64}$")
        self.assertFalse(selected["original_source_content_read"])
        with patch.object(rehearsal.controller, "execute") as native:
            with self.assertRaisesRegex(AuditError, "saved_plan_rehearsal_confirmation_required"):
                rehearsal.execute(self.path, revision, "0" * 64, confirmed=True)
            native.assert_not_called()
            native.return_value = {"status": "blocked", "blockers": ["native_unavailable"]}
            result = rehearsal.execute(self.path, revision, selected["approval_digest"], confirmed=True)
            self.assertFalse(result["saved_plan_rehearsed"])
            native.assert_called_once_with(selected["scenario"]["scenario_digest"], confirmed=True,
                                           source=self.old, target=self.new, move=True,
                                           origin_plan_digest=selection["origin_plan_digest"])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.cfg.roots[0] / self.new).exists())
        self.assertEqual(plans.current(self.cfg)["revision"], self.saved)

    def test_revision_and_origin_changes_invalidate_confirmation(self) -> None:
        previous = rehearsal.preview(self.path, self.saved["revision_digest"])
        latest = self.save("nested/revised.txt", previous_id=self.saved["id"])
        with self.assertRaises(AuditError):
            rehearsal.preview(self.path, self.saved["revision_digest"])
        current = rehearsal.preview(self.path, latest["revision_digest"])
        self.assertNotEqual(current["approval_digest"], previous["approval_digest"])
        self.assertNotEqual(current["scenario"]["selection"]["origin_plan_digest"],
                            previous["scenario"]["selection"]["origin_plan_digest"])
        with patch.object(rehearsal.controller, "execute") as native:
            with self.assertRaises(AuditError):
                rehearsal.execute(self.path, latest["revision_digest"], previous["approval_digest"],
                                  confirmed=True)
            native.assert_not_called()

    def test_nonfictional_inventory_and_unsupported_directory_closure_refused(self) -> None:
        deep = next(name for name in bridge._fixture() if name.endswith(".bin"))
        with self.assertRaisesRegex(AuditError, "local_generated_directory_closure_changed"):
            bridge.selection_preview(deep, "nested/moved.bin", origin_plan_digest="a" * 64)
        with self.assertRaises(FileExistsError):
            rehearsal.prepare_workspace(self.workspace)
        (self.cfg.roots[0] / "extra.txt").write_bytes(b"fictional extra")
        self.scan_id = scan(self.cfg)["scan_id"]
        new = self.save(self.new, previous_id=self.saved["id"])
        with self.assertRaisesRegex(AuditError, "local_plan_fixture_changed"):
            rehearsal.preview(self.path, new["revision_digest"])

    @unittest.skipUnless(sys.platform == "linux", "Linux isolated generated rehearsal only")
    def test_native_user_saved_plan_rehearsal(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        before = self.snapshot()
        revision = self.saved["revision_digest"]
        selected = rehearsal.preview(self.path, revision)
        result = rehearsal.execute(self.path, revision, selected["approval_digest"], confirmed=True)
        self.assertEqual(result["status"], "verified_saved_plan_rehearsal", result)
        self.assertTrue(result["saved_plan_rehearsed"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["original_source_identity_verified"])
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(plans.current(self.cfg)["revision"], self.saved)


if __name__ == "__main__":
    unittest.main()

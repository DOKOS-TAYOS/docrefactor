"""Prepared-copy operator diagnostics on fictional layouts only."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import local_prepared_status as status


class PlatformTests(unittest.TestCase):
    def test_windows_refuses_without_opening_workspace(self) -> None:
        with patch.object(status.sys, "platform", "win32"), patch.object(status.recovery, "_workspace") as opened:
            result = status.inspect_workspace(Path("fictional"), "0" * 64)
        self.assertEqual(result["artifact_state"], "platform_unsupported")
        self.assertEqual(result["status"], "blocked")
        opened.assert_not_called()


@unittest.skipUnless(sys.platform == "linux", "prepared diagnostics require Linux")
class PreparedStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve()
        self.root = self.workspace / "prepared-recovery"

    def record(self, path: Path) -> None:
        path.write_bytes(b"fictional unverified record")
        path.chmod(0o600)

    def layout(self, *, restored: bool = False, journal: bool = False) -> None:
        self.root.mkdir(mode=0o700)
        (self.root / "backup").mkdir(mode=0o700)
        for name in ("record.json", "verified.json"):
            self.record(self.root / name)
        if restored:
            (self.root / "restore").mkdir(mode=0o700)
            self.record(self.root / "restored.json")
        if journal:
            (self.root / "move-journal").mkdir(mode=0o700)

    def snapshot(self) -> dict:
        return {p.relative_to(self.workspace).as_posix():
                (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.workspace.rglob("*")}

    def test_stage_markers_are_never_verification(self) -> None:
        self.assertEqual(status.inspect_workspace(self.workspace)["artifact_state"], "no_recovery_outputs")
        self.layout()
        first = status.inspect_workspace(self.workspace)
        self.assertEqual(first["artifact_state"], "backup_artifacts_present")
        (self.root / "restore").mkdir(mode=0o700)
        self.assertEqual(status.inspect_workspace(self.workspace)["status"], "blocked")
        self.record(self.root / "restored.json")
        before = self.snapshot()
        with patch.object(status.movement, "run") as dispatch:
            result = status.inspect_workspace(self.workspace)
        self.assertEqual(result["artifact_state"], "restore_artifacts_present")
        for field in ("recovery_verified", "rollback_preview_verified", "execution_authorized",
                      "source_writes", "persistent_writes", "egress_authorized"):
            self.assertFalse(result[field])
        dispatch.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_interrupted_journal_requires_external_approval(self) -> None:
        self.layout(restored=True, journal=True)
        journal = self.root / "move-journal"
        self.assertEqual(status.inspect_workspace(self.workspace)["artifact_state"], "journal_without_intent")
        self.record(journal / "intent.json")
        before = self.snapshot()
        with patch.object(status.movement, "run") as dispatch:
            result = status.inspect_workspace(self.workspace)
        self.assertEqual(result["artifact_state"], "intent_without_outcome")
        dispatch.assert_not_called()
        self.assertEqual(self.snapshot(), before)

    def test_unsafe_artifacts_fail_closed(self) -> None:
        self.layout()
        marker = self.root / "verified.json"
        marker.unlink()
        (self.workspace / "outside").write_bytes(b"unrelated fictional data")
        marker.symlink_to(self.workspace / "outside")
        self.assertEqual(status.inspect_workspace(self.workspace)["status"], "blocked")
        marker.unlink()
        self.record(marker)
        os.link(marker, self.workspace / "alias")
        self.assertEqual(status.inspect_workspace(self.workspace)["status"], "blocked")
        (self.workspace / "alias").unlink()
        (self.root / "unexpected").mkdir()
        result = status.inspect_workspace(self.workspace)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("unexpected", result["recovery_markers"])

    def test_preview_uses_only_existing_unconfirmed_path(self) -> None:
        self.layout(restored=True, journal=True)
        journal = self.root / "move-journal"
        self.record(journal / "intent.json")
        self.record(journal / "forward-verified.json")
        before = self.snapshot()
        request = {"action": "rollback"}
        anchor = "a" * 64
        with patch.object(status.movement, "rollback_request", return_value=request) as review, \
                patch.object(status.movement, "run", return_value={
                    "status": "preview", "action": "rollback", "approval_digest": "b" * 64}) as run:
            result = status.inspect_workspace(self.workspace, anchor)
        review.assert_called_once_with(self.workspace, anchor)
        run.assert_called_once_with(request)
        self.assertTrue(result["rollback_preview_verified"])
        self.assertEqual(result["rollback_approval_digest"], "b" * 64)
        self.assertFalse(result["execution_authorized"])
        with patch.object(status.movement, "run", side_effect=RuntimeError("refused")):
            result = status.inspect_workspace(self.workspace, anchor)
        self.assertEqual(result["status"], "blocked")
        self.assertNotIn("rollback_approval_digest", result)
        self.assertEqual(self.snapshot(), before)


if __name__ == "__main__":
    unittest.main()

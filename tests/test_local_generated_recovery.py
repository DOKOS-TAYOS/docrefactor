"""Generated-only local recovery controller admission and sequencing."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import local_generated_recovery as controller
import generated_recovery_roundtrip as worker

from docrefactor import local_namespace
from docrefactor.core import AuditError


class LocalGeneratedRecoveryTests(unittest.TestCase):
    def test_preview_is_stable_and_never_grants_authority(self) -> None:
        first = controller.preview()
        self.assertEqual(first, controller.preview())
        self.assertRegex(first["scenario_digest"], r"^[0-9a-f]{64}$")
        for field in ("execution_authorized", "source_writes", "existing_source_accepted",
                      "egress_authorized", "plan_bound", "move_verified"):
            self.assertIs(first[field], False)
        with patch.object(controller.namespace, "check") as check:
            for confirmed, expected in ((False, first["scenario_digest"]), (True, "0" * 64)):
                with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                    controller.execute(expected, confirmed=confirmed)
            check.assert_not_called()

    def test_code_revision_windows_cross_api_birthtime(self) -> None:
        fields = dict(st_dev=1, st_ino=2, st_mode=0o100644, st_nlink=1,
                      st_size=3, st_mtime_ns=4, st_birthtime_ns=5)
        path = SimpleNamespace(**fields, st_ctime_ns=5)
        handle = SimpleNamespace(**fields, st_ctime_ns=6)
        changed = SimpleNamespace(**fields, st_ctime_ns=7)
        with patch.object(controller.sys, "platform", "win32"):
            self.assertEqual(controller._code_revision(path, cross_api=True),
                             controller._code_revision(handle, cross_api=True))
            self.assertNotEqual(controller._code_revision(handle), controller._code_revision(changed))
            self.assertNotEqual(controller._code_revision(path), controller._code_revision(handle))
            replacement = SimpleNamespace(**{**fields, "st_ino": 8}, st_ctime_ns=6)
            self.assertNotEqual(controller._code_revision(path, cross_api=True),
                                controller._code_revision(replacement, cross_api=True))
        with patch.object(controller.sys, "platform", "linux"):
            self.assertNotEqual(controller._code_revision(path, cross_api=True),
                                controller._code_revision(handle, cross_api=True))

    def test_exact_capsule_rejects_extra_cached_or_changed_code(self) -> None:
        expected = controller.preview()["code_digest"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaisesRegex(RuntimeError, "local_code_confirmation_changed"):
                controller._stage_code(root, "0" * 64)
            self.assertFalse((root / controller.CAPSULE).exists())
            capsule = controller._stage_code(root, expected)
            self.assertEqual(controller._capsule_digest(capsule), expected)
            cache = capsule / "src/docrefactor/__pycache__"
            cache.mkdir()
            (cache / "unexpected.pyc").write_bytes(b"fictional cache")
            with self.assertRaisesRegex(RuntimeError, "local_code_extra_entry"):
                controller._capsule_digest(capsule)
            (cache / "unexpected.pyc").unlink()
            cache.rmdir()
            module = capsule / "src/docrefactor/core.py"
            original = module.read_bytes()
            module.write_bytes(original + b"\n# changed\n")
            self.assertNotEqual(controller._capsule_digest(capsule), expected)
            self.assertEqual(controller.preview()["code_digest"], expected)

    @unittest.skipUnless(sys.platform == "linux", "Linux recovery worker only")
    def test_capsule_import_has_no_unbound_project_dependencies(self) -> None:
        expected = controller.preview()["code_digest"]
        with tempfile.TemporaryDirectory() as temp:
            capsule = controller._stage_code(Path(temp), expected)
            code = (
                "import sys; from pathlib import Path; "
                "p=Path(sys.argv[1]); sys.path[:0]=[str(p/'src'),str(p/'scripts')]; "
                "import generated_recovery_roundtrip as worker; "
                "import local_generated_recovery as controller; "
                "assert controller._capsule_digest(p)==sys.argv[2]; "
                "assert len(worker.fixture())==4; "
                "assert not any(name in sys.modules for name in "
                "('docrefactor.local_rehearsal','docrefactor.plans','docrefactor.demo','docrefactor.storage')); "
                "assert all(str(p) in str(module.__file__) for name,module in sys.modules.items() "
                "if name=='docrefactor' or name.startswith('docrefactor.'))"
            )
            result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code,
                                     str(capsule), expected],
                                    cwd=temp, env=local_namespace.ENV,
                                    capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(controller._capsule_digest(capsule), expected)

    def test_plan_profile_confirmation_and_fixed_selection(self) -> None:
        source, target = "fictional.txt", "nested/fictional.txt"
        proposal = controller.preview(source=source, target=target)
        self.assertEqual(proposal["profile"], controller.PLAN_PROFILE)
        self.assertEqual(proposal, controller.preview(source=source, target=target))
        self.assertNotEqual(proposal["scenario_digest"], controller.preview()["scenario_digest"])
        self.assertNotEqual(proposal["code_digest"], controller.preview()["code_digest"])
        self.assertNotEqual(proposal["scenario_digest"],
                            controller.preview(source=source, target="nested/renamed.txt")["scenario_digest"])
        for flag in ("plan_bound", "move_verified", "execution_authorized", "source_writes"):
            self.assertFalse(proposal[flag])
        with patch.object(controller.namespace, "check") as check:
            with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                controller.execute(proposal["scenario_digest"], confirmed=True)
            with self.assertRaises(AuditError):
                controller.preview(source=source)
            with self.assertRaises(AuditError):
                controller.preview(source="/real/source.txt", target=target)
            check.assert_not_called()
        with patch.object(controller.namespace, "check", return_value={
            "namespace_witness_verified": False, "namespace_trace_calibrated": False,
            "namespace_worker_trace_verified": False, "blockers": ["namespace_controller_launch_unconfirmed"],
        }), patch.object(controller.tempfile, "TemporaryDirectory") as scratch:
            refused = controller.execute(proposal["scenario_digest"], confirmed=True,
                                         source=source, target=target)
        scratch.assert_not_called()
        self.assertEqual(refused["status"], "blocked")
        self.assertFalse(refused["plan_bound"])
        self.assertNotIn("plan_revision_digest", refused)

    def test_plan_sequence_prepares_only_after_readonly_and_aborts(self) -> None:
        events = []

        def phase(command, *args):
            events.append(command)
            if command == "prepare-plan":
                raise RuntimeError("local_plan_unconfirmed")
            return ""

        with self.assertRaisesRegex(RuntimeError, "local_plan_unconfirmed"):
            controller._sequence(phase, lambda: events.append("readonly"),
                                 lambda: events.append("offline"), planned=True)
        self.assertEqual(events, ["prepare", "readonly", "prepare-plan"])

        events.clear()

        def completed(command, *args):
            events.append((command, *args))
            return {"prepare-plan": "d" * 64, "preview": "a" * 64,
                    "backup": "b" * 64, "restore-preview": "c" * 64}.get(command, "")

        controller._sequence(completed, lambda: events.append(("readonly",)),
                             lambda: events.append(("offline",)), planned=True)
        self.assertEqual(events, [
            ("prepare",), ("readonly",), ("prepare-plan",), ("preview",),
            ("backup", "a" * 64), ("verify-backup", "b" * 64), ("offline",),
            ("verify-backup", "b" * 64), ("restore-preview", "b" * 64),
            ("restore", "b" * 64, "c" * 64), ("check-restored", "b" * 64, "c" * 64),
            ("check-offline-source",), ("verify-backup", "b" * 64),
        ])

    @unittest.skipUnless(sys.platform == "linux", "Linux isolated source closure only")
    def test_plan_capsule_runs_real_planning_and_offline_recheck(self) -> None:
        source, target = "fictional.txt", "nested/fictional.txt"
        expected = controller.preview(source=source, target=target)["code_digest"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            capsule = controller._stage_code(root, expected, planned=True)
            self.assertEqual(controller._capsule_digest(capsule, planned=True), expected)
            with self.assertRaisesRegex(RuntimeError, "local_code_extra_entry"):
                controller._capsule_digest(capsule)
            code = """
import hashlib, sys
from pathlib import Path
p, root = map(Path, sys.argv[1:3])
sys.path[:0] = [str(p/'src'), str(p/'scripts')]
import generated_recovery_roundtrip as worker
import local_generated_recovery as controller
from docrefactor import generated_plan_binding as bridge
from docrefactor.core import Config
from docrefactor.generated_recovery import BINDINGS, GeneratedEntry, build_manifest, source_revision_digest
from docrefactor.generated_recovery_record import digest
source, target = 'fictional.txt', 'nested/fictional.txt'
choice = bridge.selection_preview(source, target)
files = bridge._fixture()
fixture, planning = root/'source', root/'planning'
fixture.mkdir()
planning.mkdir(mode=0o700)
for name, data in files.items():
    path = fixture/name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
config = Config((fixture,), planning, 8, 64)
args = dict(source=source, target=target, selection_digest=choice['selection_digest'])
revision = bridge.prepare_manual_plan(config, **args)
manifest = build_manifest(tuple(GeneratedEntry(name, len(data), hashlib.sha256(data).hexdigest(),
    source_revision_digest((fixture/name).stat())) for name, data in files.items()),
    {key: digest([bridge.BASE_PROFILE, key]) for key in BINDINGS})
link = bridge.bind_current_manual_plan(config, manifest, **args,
    revision_digest=revision, manifest_digest=manifest.digest)
fixture.rename(root/'offline')
assert bridge.recheck_bound_manifest(config, link.manifest, **args, revision_digest=revision)
assert not bridge.recheck_bound_manifest(config, manifest, **args, revision_digest=revision)
assert not bridge.recheck_bound_manifest(config, link.manifest, **args, revision_digest='0'*64)
assert controller._capsule_digest(p, planned=True) == sys.argv[3]
assert all(str(p) in str(module.__file__) for name,module in sys.modules.items()
           if name=='docrefactor' or name.startswith('docrefactor.'))
"""
            result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code,
                                     str(capsule), temp, expected],
                                    cwd=temp, env=local_namespace.ENV,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(controller._capsule_digest(capsule, planned=True), expected)
            self.assertFalse((root / "source").exists())
            self.assertFalse((root / "offline" / target).exists())

    @unittest.skipUnless(sys.platform == "linux", "Linux local native recovery only")
    def test_native_plan_roundtrip_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        source, target = "fictional.txt", "nested/fictional.txt"
        preview = controller.preview(source=source, target=target)
        result = controller.execute(preview["scenario_digest"], confirmed=True,
                                    source=source, target=target)
        self.assertEqual(result["status"], "verified_generated_recovery", result)
        self.assertTrue(result["plan_bound"])
        self.assertRegex(result["plan_revision_digest"], r"^[0-9a-f]{64}$")
        self.assertTrue(result["recovery_verified"])
        self.assertTrue(result["source_offline_restoration_verified"])
        self.assertTrue(result["independent_recovery_worker_observation_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["move_verified"])

    def test_missing_trace_refuses_before_creating_recovery_scratch(self) -> None:
        preview = controller.preview()
        with patch.object(controller.namespace, "check", return_value={
            "namespace_witness_verified": True, "namespace_trace_calibrated": False,
            "namespace_worker_trace_verified": False, "blockers": ["trace_tool_unavailable"],
        }), patch.object(controller.tempfile, "TemporaryDirectory") as scratch:
            result = controller.execute(preview["scenario_digest"], confirmed=True)
        scratch.assert_not_called()
        self.assertEqual(result["status"], "blocked")
        self.assertEqual(result["namespace_blockers"], ["trace_tool_unavailable"])
        self.assertFalse(result["recovery_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["synthetic_fixture_writes"])

    def test_exact_native_phase_order_and_fail_closed_progression(self) -> None:
        events = []
        approval, anchor, restore = "a" * 64, "b" * 64, "c" * 64

        def phase(command, *args):
            events.append((command, *args))
            return {"preview": approval, "backup": anchor,
                    "restore-preview": restore}.get(command, "")

        readonly = lambda: events.append(("readonly",))
        offline = lambda: events.append(("offline",))
        controller._sequence(phase, readonly, offline)
        self.assertEqual(events, [
            ("prepare",), ("readonly",), ("preview",), ("backup", approval),
            ("verify-backup", anchor), ("offline",), ("verify-backup", anchor),
            ("restore-preview", anchor), ("restore", anchor, restore),
            ("check-restored", anchor, restore), ("check-offline-source",),
            ("verify-backup", anchor),
        ])
        for failing in ("prepare", "preview", "backup", "verify-backup", "restore-preview", "restore"):
            with self.subTest(failing=failing):
                events.clear()

                def failed(command, *args):
                    result = phase(command, *args)
                    if command == failing:
                        raise RuntimeError("trace_unconfirmed")
                    return result

                with self.assertRaisesRegex(RuntimeError, "trace_unconfirmed"):
                    controller._sequence(failed, readonly, offline)
                self.assertEqual(events[-1][0], failing)

    def test_no_external_source_cli(self) -> None:
        result = subprocess.run([sys.executable, str(controller.SCRIPT), "existing-source"],
                                capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2)

    @unittest.skipUnless(sys.platform == "linux", "Linux native metadata only")
    def test_local_profile_is_distinct_and_never_enables_l3(self) -> None:
        old = worker.record_profile()
        hosted = worker.fixture()
        token = worker._LOCAL_ROOT.set(Path("/tmp/docrefactor-local-recovery-test"))
        try:
            self.assertNotEqual(worker.record_profile(), old)
            with patch.dict(os.environ, {"DOCREFACTOR_L3_REPLICA": "0",
                                        "DOCREFACTOR_L2_BOUNDARY": "0"}, clear=True):
                local = worker.fixture()
                self.assertEqual({p: d for p, (d, _) in local.items()},
                                 {p: d for p, (d, _) in hosted.items()})
                self.assertNotEqual(local["fictional.txt"][1].access_acl,
                                    hosted["fictional.txt"][1].access_acl)
                self.assertFalse(worker.l3_profile())
            with patch.dict(os.environ, {"DOCREFACTOR_L3_REPLICA": "1",
                                        "GITHUB_ACTIONS": "true",
                                        "RUNNER_ENVIRONMENT": "github-hosted"}, clear=True):
                with self.assertRaisesRegex(RuntimeError, "local_replica_unsupported"):
                    worker.l3_profile()
        finally:
            worker._LOCAL_ROOT.reset(token)
        self.assertEqual(worker.record_profile(), old)

    @unittest.skipUnless(sys.platform == "linux", "Linux local native recovery only")
    def test_native_roundtrip_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        preview = controller.preview()
        result = controller.execute(preview["scenario_digest"], confirmed=True)
        self.assertEqual(result["status"], "verified_generated_recovery", result)
        self.assertTrue(result["recovery_verified"])
        self.assertTrue(result["independent_recovery_worker_observation_verified"])
        self.assertTrue(result["source_offline_restoration_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["plan_bound"])
        self.assertFalse(result["move_verified"])


if __name__ == "__main__":
    unittest.main()

"""Fixed local manual-plan recovery profile: deterministic and native gates."""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path, PurePosixPath
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import local_generated_recovery as controller
import local_generated_plan as profile

from docrefactor import generated_plan_binding as bridge, local_namespace
from docrefactor.core import AuditError, Config
from docrefactor.generated_recovery import (
    BINDINGS, GeneratedEntry, build_manifest, directory_identity_digest, source_revision_digest,
)
from docrefactor.generated_recovery_record import digest, generated_fixture_files

SOURCE, TARGET = "fictional.txt", "nested/fictional.txt"


class LocalGeneratedPlanProfileTests(unittest.TestCase):
    def test_exact_selection_and_distinct_code_capsule(self) -> None:
        selected = controller.preview(source=SOURCE, target=TARGET)
        self.assertEqual(selected, controller.preview(source=SOURCE, target=TARGET))
        self.assertNotEqual(selected["scenario_digest"], controller.preview()["scenario_digest"])
        self.assertNotEqual(selected["code_digest"], controller.preview()["code_digest"])
        changed = controller.preview(source=SOURCE, target="nested/renamed.txt")
        self.assertNotEqual(changed["scenario_digest"], selected["scenario_digest"])
        for field in ("plan_bound", "execution_authorized", "source_writes", "existing_source_accepted"):
            self.assertFalse(selected[field])
        for source, target in ((SOURCE, None), ("/tmp/file", TARGET), (SOURCE, "../other.txt")):
            with self.assertRaises(RuntimeError):
                controller.preview(source=source, target=target)
        with patch.object(controller.namespace, "check") as check:
            with self.assertRaisesRegex(RuntimeError, "local_exact_scenario_confirmation_required"):
                controller.execute(selected["scenario_digest"], confirmed=True,
                                   source=SOURCE, target="nested/renamed.txt")
            check.assert_not_called()
        with patch.object(controller.namespace, "check", return_value={
            "namespace_witness_verified": False, "namespace_trace_calibrated": False,
            "namespace_worker_trace_verified": False, "blockers": ["trace_tool_unavailable"],
        }), patch.object(controller.tempfile, "TemporaryDirectory") as scratch:
            result = controller.execute(selected["scenario_digest"], confirmed=True,
                                        source=SOURCE, target=TARGET)
        scratch.assert_not_called()
        self.assertFalse(result["recovery_verified"])
        self.assertFalse(result["plan_bound"])
        self.assertFalse(result["execution_authorized"])

    @unittest.skipUnless(sys.platform == "linux", "Linux recovery worker only")
    def test_plan_capsule_can_create_and_recheck_actual_draft(self) -> None:
        selected = controller.preview(source=SOURCE, target=TARGET)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            capsule = controller._stage_code(root, selected["code_digest"], controller.PLAN_CODE_FILES)
            code = (
                "import sys; from pathlib import Path; "
                "p=Path(sys.argv[1]); sys.path[:0]=[str(p/'src'),str(p/'scripts')]; "
                "import local_generated_recovery as c; import local_generated_plan as g; "
                "from docrefactor.core import Config; "
                "from docrefactor.generated_recovery_record import generated_fixture_files; "
                "assert c._capsule_digest(p,c.PLAN_CODE_FILES)==sys.argv[2]; "
                "root=p.parent/'source'; root.mkdir(); "
                "files=generated_fixture_files(c.DATA); "
                "[(root/name).parent.mkdir(parents=True,exist_ok=True) for name in files]; "
                "[(root/name).write_bytes(raw) for name,raw in files.items()]; "
                "cfg=Config((root,),p.parent/'planning',8,64); "
                "revision=g.create_draft(cfg,c._selection('fictional.txt','nested/fictional.txt')); "
                "assert len(revision)==64; "
                "assert all(str(p) in str(m.__file__) for n,m in sys.modules.items() "
                "if n=='docrefactor' or n.startswith('docrefactor.'))"
            )
            result = subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code,
                                     str(capsule), selected["code_digest"]],
                                    cwd=temp, env=local_namespace.ENV,
                                    capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(controller._capsule_digest(capsule, controller.PLAN_CODE_FILES),
                             selected["code_digest"])

    @unittest.skipUnless(sys.platform == "linux", "Pinned Linux native directory handles")
    def test_historical_native_identity_and_offline_recheck(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            source = root / "source"
            source.mkdir()
            files = generated_fixture_files(bridge.DATA)
            for name, raw in files.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(raw)
            cfg = Config((source,), root / "planning", 8, 64)
            selection = bridge.selection_preview(SOURCE, TARGET)
            revision = profile.create_draft(cfg, selection)
            fields = {key: digest([bridge.BASE_PROFILE, key]) for key in BINDINGS}
            fields["source_root"] = directory_identity_digest(source.stat())
            manifest = build_manifest(tuple(
                GeneratedEntry(name, len(raw), hashlib.sha256(raw).hexdigest(),
                               source_revision_digest((source / name).stat()))
                for name, raw in files.items()), fields)
            directories = {str(parent) for path in files for parent in PurePosixPath(path).parents}
            with ExitStack() as stack:
                handles = {}
                for name in set(files) | directories:
                    fd = os.open(source / name, os.O_RDONLY | os.O_NOFOLLOW)
                    stack.callback(os.close, fd)
                    handles[name] = fd
                bound = profile.bind_live(cfg, manifest, selection, revision, handles)
                self.assertNotEqual(bound.digest, manifest.digest)
                self.assertEqual(bound.entries, manifest.entries)
                with self.assertRaises(AuditError):
                    profile.bind_live(cfg, manifest, selection, "0" * 64, handles)
                wrong = {**handles, SOURCE: handles["empty.txt"]}
                with self.assertRaisesRegex(AuditError, "local_plan_native_inventory_changed"):
                    profile.bind_live(cfg, manifest, selection, revision, wrong)
                # These manifests are internally valid and describe the same
                # fixture bytes but not the observed native root/revisions.
                # Historical row comparisons alone used to accept both.
                forged_root = build_manifest(manifest.entries, {**fields, "source_root": "0" * 64})
                forged_file = build_manifest(tuple(
                    replace(entry, source_revision="0" * 64) if entry.relative_path == SOURCE else entry
                    for entry in manifest.entries), fields)
                for changed in (forged_root, forged_file):
                    with self.subTest(manifest=changed.digest):
                        with self.assertRaisesRegex(AuditError, "local_plan_native_manifest_changed"):
                            profile.bind_live(cfg, changed, selection, revision, handles)
                original_recheck = bridge.recheck_binding

                def changed_during_recheck(*args, **kwargs):
                    result = original_recheck(*args, **kwargs)
                    (source / SOURCE).chmod(0o400)
                    return result

                previous_mode = (source / SOURCE).stat().st_mode & 0o777
                try:
                    with patch.object(bridge, "recheck_binding", side_effect=changed_during_recheck):
                        with self.assertRaisesRegex(AuditError, "local_plan_native_observation_changed"):
                            profile.bind_live(cfg, manifest, selection, revision, handles)
                finally:
                    (source / SOURCE).chmod(previous_mode)
                # Offline reconstruction checks the original anchored draft,
                # not the current source identity; it must not reopen source.
                profile.recheck_offline(cfg, bound, selection, revision)
                source.rename(root / "source-offline")
                profile.recheck_offline(cfg, bound, selection, revision)
                self.assertFalse(source.exists())
                self.assertEqual((root / "source-offline" / SOURCE).read_bytes(), files[SOURCE])
                self.assertFalse((root / "source-offline" / TARGET).exists())

    @unittest.skipUnless(sys.platform == "linux", "Linux local native recovery only")
    def test_plan_bound_native_roundtrip_when_traced_namespace_available(self) -> None:
        witness = local_namespace.check()
        if not (witness["namespace_witness_verified"] and witness["namespace_trace_calibrated"]
                and witness["namespace_worker_trace_verified"]):
            self.skipTest("local traced namespace unavailable; blockers: " +
                          ",".join(witness["blockers"]))
        selected = controller.preview(source=SOURCE, target=TARGET)
        result = controller.execute(selected["scenario_digest"], confirmed=True,
                                    source=SOURCE, target=TARGET)
        self.assertEqual(result["status"], "verified_generated_recovery", result)
        self.assertTrue(result["plan_bound"])
        self.assertTrue(result["recovery_verified"])
        self.assertTrue(result["source_offline_restoration_verified"])
        self.assertTrue(result["independent_recovery_worker_observation_verified"])
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["source_writes"])
        self.assertFalse(result["move_verified"])


if __name__ == "__main__":
    unittest.main()

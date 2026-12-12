"""Actual immutable planning-state regressions for the local recovery bridge."""
from __future__ import annotations

import hashlib
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from docrefactor import generated_plan_binding as bridge, plans
from docrefactor.core import AuditError, Config
from docrefactor.generated_recovery import (
    BINDINGS, GeneratedEntry, build_manifest, check_manifest_binding,
    directory_identity_digest, source_revision_digest,
)
from docrefactor.generated_recovery_record import digest, generated_fixture_files
from docrefactor.inventory import item_id, scan, source_id


class LocalPlanBindingTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve()
        self.source = self.workspace / "source"
        self.source.mkdir()
        self.files = generated_fixture_files(bridge.DATA)
        for name, raw in self.files.items():
            path = self.source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(raw)
        self.cfg = Config((self.source,), self.workspace / "planning", 8, 64)
        self.scan_id = scan(self.cfg)["scan_id"]
        # The manifest is a test input with actual generated-file revisions.
        # It is deliberately not an accepted native recovery result.
        fields = {key: digest([bridge.BASE_PROFILE, key]) for key in BINDINGS}
        fields["source_root"] = directory_identity_digest(self.source.stat())
        self.manifest = build_manifest(tuple(
            GeneratedEntry(name, len(raw), hashlib.sha256(raw).hexdigest(),
                           source_revision_digest((self.source / name).stat()))
            for name, raw in self.files.items()), fields)
        self.old = "fictional.txt"
        self.new = "nested/fictional.txt"
        self.saved = self.save(self.old, self.new)

    def save(self, old, new, *, previous_id=None, extra=()):
        source = source_id(self.source)
        moves = [item_id(source, old) + "=" + new, *extra]
        inputs = {"expected_scope": self.cfg.scope_digest, "scan_id": self.scan_id,
                  "previous_id": previous_id, "manual_moves": moves}
        proposal = plans.preview(self.cfg, [], **inputs)
        return plans.save(self.cfg, [], proposal["revision_digest"], confirmed=True, **inputs)

    def bind(self, **overrides):
        selection = bridge.selection_preview(self.old, self.new)
        inputs = {"source": self.old, "target": self.new,
                  "selection_digest": selection["selection_digest"],
                  "revision_digest": self.saved["revision_digest"],
                  "manifest_digest": self.manifest.digest}
        inputs.update(overrides)
        manifest = inputs.pop("manifest", self.manifest)
        return bridge.bind_current_manual_plan(self.cfg, manifest, **inputs)

    def test_exact_current_manual_revision_and_manifest_link(self) -> None:
        result = self.bind()
        self.assertEqual(result, self.bind())
        self.assertEqual(result.revision_digest, self.saved["revision_digest"])
        self.assertEqual(result.scope_digest, self.cfg.scope_digest)
        self.assertEqual(result.scan_id, self.scan_id)
        self.assertEqual(result.original_manifest_digest, self.manifest.digest)
        self.assertNotEqual(result.manifest.digest, self.manifest.digest)
        self.assertTrue(check_manifest_binding(result.manifest, result.manifest.digest))
        self.assertEqual(result.manifest.entries, self.manifest.entries)
        self.assertEqual(dict(result.manifest.bindings), {
            **dict(self.manifest.bindings), "predecessor": result.binding_digest})
        self.assertFalse(self.saved["execution_authorized"])
        self.assertFalse(bridge.selection_preview(self.old, self.new)["native_identity_verified"])
        self.assertTrue(bridge.recheck_binding(self.cfg, result, source=self.old, target=self.new))
        for name, raw in self.files.items():
            self.assertEqual((self.source / name).read_bytes(), raw)
        self.assertFalse((self.source / self.new).exists())
        # Restoration can be checked against historical planning state even
        # while the original generated source is offline. This is not a
        # positive live identity observation or recovery acceptance.
        offline = self.workspace / "source-offline"
        self.source.rename(offline)
        self.assertTrue(bridge.recheck_binding(self.cfg, result, source=self.old, target=self.new))
        self.assertFalse(self.source.exists())

    def test_selection_and_manifest_refusals(self) -> None:
        for old, new in (("other.txt", self.new), (self.old, "../a.txt"),
                         (self.old, "nested/FICTIONAL.TXT."),
                         (self.old, "nested/second.txt"), (self.old, "nested/x.bin"),
                         (self.old, "missing/x.txt"), (self.old, "x.txt"),
                         (self.old, "nested/SECOND.txt")):
            with self.subTest(old=old, new=new), self.assertRaisesRegex(
                    AuditError, "invalid_local_generated_selection"):
                bridge.selection_preview(old, new)
        for field in ("selection_digest", "manifest_digest", "revision_digest"):
            with self.subTest(field=field), self.assertRaises(AuditError):
                self.bind(**{field: "0" * 64})
        bad_profile = build_manifest(self.manifest.entries, {
            **dict(self.manifest.bindings), "predecessor": "1" * 64})
        with self.assertRaisesRegex(AuditError, "local_manifest_profile_changed"):
            self.bind(manifest=bad_profile, manifest_digest=bad_profile.digest)
        entries = (replace(self.manifest.entries[0], expected_sha256="2" * 64),
                   *self.manifest.entries[1:])
        wrong = build_manifest(entries, dict(self.manifest.bindings))
        with self.assertRaisesRegex(AuditError, "local_manifest_fixture_changed"):
            self.bind(manifest=wrong, manifest_digest=wrong.digest)
        link = self.bind()
        for field in ("scope_digest", "historical_revision_digest", "binding_digest",
                      "original_manifest_digest"):
            self.assertFalse(bridge.recheck_binding(
                self.cfg, replace(link, **{field: "3" * 64}), source=self.old, target=self.new))

    def test_new_revision_or_scan_invalidates_old_binding(self) -> None:
        link = self.bind()
        new = self.save(self.old, "nested/renamed.txt", previous_id=self.saved["id"])
        self.assertFalse(bridge.recheck_binding(self.cfg, link, source=self.old, target=self.new))
        self.saved, self.new = new, "nested/renamed.txt"
        current = self.bind()
        self.assertNotEqual(current.manifest.digest, link.manifest.digest)
        scan(self.cfg)
        self.assertFalse(bridge.recheck_binding(self.cfg, current, source=self.old, target=self.new))

    def test_fixed_batch_binds_one_exact_two_candidate_draft(self) -> None:
        extra = item_id(source_id(self.source), "empty.txt") + "=nested/empty.txt"
        self.saved = self.save(self.old, self.new, previous_id=self.saved["id"], extra=(extra,))
        selection = bridge.selection_preview(self.old, self.new, batch=True)
        self.assertEqual(selection["moves"], [list(pair) for pair in bridge.BATCH_MOVES])
        self.assertFalse(selection["execution_authorized"])
        self.assertNotEqual(selection["selection_digest"],
                            bridge.selection_preview(self.old, self.new)["selection_digest"])
        inputs = {"selection_digest": selection["selection_digest"], "batch": True}
        result = self.bind(**inputs)
        self.assertEqual(result.revision_digest, self.saved["revision_digest"])
        self.assertTrue(bridge.recheck_binding(self.cfg, result, source=self.old,
                                               target=self.new, batch=True))
        self.assertFalse(bridge.recheck_binding(self.cfg, result, source=self.old, target=self.new))
        with self.assertRaisesRegex(AuditError, "local_manual_plan_required"):
            self.bind()
        with self.assertRaises(AuditError):
            bridge.selection_preview(self.old, "nested/renamed.txt", batch=True)
        # One exact revision, not two separately approved plans.
        self.saved = self.save(self.old, self.new, previous_id=self.saved["id"],
                               extra=(item_id(source_id(self.source), "empty.txt") + "=nested/other.txt",))
        self.assertFalse(bridge.recheck_binding(self.cfg, result, source=self.old,
                                                target=self.new, batch=True))
        with self.assertRaisesRegex(AuditError, "local_plan_selection_changed"):
            self.bind(**inputs)

    def test_multiple_candidates_and_unexpected_inventory_refused(self) -> None:
        extra = item_id(source_id(self.source), "empty.txt") + "=nested/empty.txt"
        self.saved = self.save(self.old, self.new, previous_id=self.saved["id"], extra=(extra,))
        with self.assertRaisesRegex(AuditError, "local_manual_plan_required"):
            self.bind()
        (self.source / "unexpected").mkdir()
        self.scan_id = scan(self.cfg)["scan_id"]
        self.saved = self.save(self.old, self.new, previous_id=self.saved["id"])
        with self.assertRaisesRegex(AuditError, "local_plan_fixture_changed"):
            self.bind()


if __name__ == "__main__":
    unittest.main()

"""Explicit new-workspace source selection; synthetic roots only."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from docrefactor.core import AuditError, load_config
from docrefactor.inventory import scan
from docrefactor.sources import create, preview, status


class SourceSelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.parent = Path(temp.name).resolve()
        self.root = self.parent / "source-é"
        self.root.mkdir()
        (self.root / "sample.txt").write_bytes(b"synthetic")
        self.other = self.parent / "second"
        self.other.mkdir()
        self.workspace = self.parent / "workspace"

    def test_preview_and_creation_preserve_sources_and_order(self) -> None:
        roots = [self.other, self.root]
        result = preview(self.workspace, roots)
        self.assertFalse(self.workspace.exists())
        self.assertFalse(result["effective_access_verified"])
        self.assertFalse(result["source_contents_read"])
        with self.assertRaisesRegex(AuditError, "explicit_source_selection"):
            create(self.workspace, roots, result["selection_digest"])
        created = create(self.workspace, roots, result["selection_digest"], confirmed=True)
        config = load_config(self.workspace / "docrefactor.toml")
        self.assertEqual(config.roots, tuple(roots))
        self.assertEqual(config.scope_digest, created["scope_digest"])
        self.assertFalse(config.state.exists())
        self.assertEqual(scan(config)["counts"]["file"], 1)
        self.assertEqual((self.root / "sample.txt").read_bytes(), b"synthetic")
        with self.assertRaisesRegex(AuditError, "selection_workspace_exists"):
            create(self.workspace, roots, result["selection_digest"], confirmed=True)

    def test_selection_digest_binds_order_limits_and_workspace(self) -> None:
        roots = [self.root, self.other]
        digest = preview(self.workspace, roots)["selection_digest"]
        for workspace, selected, limit in (
            (self.workspace, roots[::-1], 100000),
            (self.workspace, roots, 100),
            (self.parent / "another", roots, 100000),
        ):
            with self.assertRaisesRegex(AuditError, "stale_source_selection"):
                create(workspace, selected, digest, confirmed=True, max_entries=limit)
            self.assertFalse(workspace.exists())

    def test_nested_alias_and_relative_paths_rejected(self) -> None:
        child = self.root / "child"
        child.mkdir()
        for roots in ([self.root, child], [self.root, self.root]):
            with self.assertRaisesRegex(AuditError, "overlapping_roots"):
                preview(self.workspace, roots)
        with self.assertRaisesRegex(AuditError, "state_or_config_inside_source"):
            preview(self.root / "workspace", [self.root])
        with self.assertRaisesRegex(AuditError, "absolute_selection_path_required"):
            preview(self.workspace, [Path("relative")])
        with self.assertRaisesRegex(AuditError, "absolute_selection_path_required"):
            preview(self.workspace, [child / ".."])

    def test_symlink_component_rejected(self) -> None:
        link = self.parent / "link"
        try:
            link.symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("directory symlinks unavailable")
        with self.assertRaisesRegex(AuditError, "unsafe_directory"):
            preview(self.workspace, [link])
        self.assertFalse(self.workspace.exists())

    def test_identity_status_before_scan_and_after_root_replacement(self) -> None:
        digest = preview(self.workspace, [self.root])["selection_digest"]
        create(self.workspace, [self.root], digest, confirmed=True)
        cfg = load_config(self.workspace / "docrefactor.toml")
        before = status(cfg)
        self.assertIsNone(before["baseline_scan_id"])
        self.assertEqual(before["roots"][0]["identity_status"], "no_baseline_identity")
        self.assertFalse(cfg.state.exists())
        baseline = scan(cfg)["scan_id"]
        observed = status(cfg)
        self.assertEqual(observed["baseline_scan_id"], baseline)
        self.assertEqual(observed["roots"][0]["identity_status"], "matches_observation")
        self.assertFalse(observed["identity_continuity_proven"])
        self.root.rename(self.parent / "old-root")
        self.root.mkdir()
        (self.root / "sample.txt").write_bytes(b"synthetic replacement")
        self.assertEqual(status(cfg)["roots"][0]["identity_status"], "identity_changed")
        with self.assertRaisesRegex(AuditError, "no_scan_for_current_scope"):
            status(cfg, scan_id="unknown")

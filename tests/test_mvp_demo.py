"""Fictional MVP demo regression; no real source paths."""
from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from docrefactor.core import AuditError, load_config
from docrefactor import plans, placement, taxonomy
from docrefactor.demo import initialize
from docrefactor.duplicates import duplicates
from docrefactor.inventory import scan
from docrefactor.query import page
from scripts.l1_demo_check import snapshot


class RepresentativeDemoTests(unittest.TestCase):
    def test_original_demo_contract_preserved(self) -> None:
        # Exercise fresh creation, not repeated retries on a single fixture.
        for _ in range(3):
            with tempfile.TemporaryDirectory() as temp:
                workspace = Path(temp).resolve() / "synthetic-demo"
                initialize(workspace, synthetic=True)
                result = snapshot(workspace)
                self.assertEqual(result["status"], "verified")
                self.assertEqual(result["files"], 5)
                self.assertEqual(result["directories"], 6)

    def test_representative_fixture_audit_and_preservation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "fictional-mvp"
            initialize(workspace, synthetic=True, representative=True)
            root = workspace / "copy"
            manifest = json.loads((workspace / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["profile"], "representative-v1")
            self.assertEqual(len(manifest["files"]), 19)
            self.assertEqual(len(manifest["directories"]), 8)
            self.assertEqual(manifest["expected_scan_denied"], [])
            self.assertEqual(manifest["unsupported_content"], ["operations/opaque.bin"])
            self.assertEqual(manifest["example_current_version"], "engineering/project-a/design_v1.txt")
            self.assertLess((root / "engineering/project-a/design_v1.txt").stat().st_mtime_ns,
                            (root / "engineering/project-a/design_v3.txt").stat().st_mtime_ns)

            def fingerprint() -> tuple[list[str], list[tuple[str, int, str]]]:
                dirs = ["."] + sorted(p.relative_to(root).as_posix()
                                     for p in root.rglob("*") if p.is_dir())
                records = [(p.relative_to(root).as_posix(), p.stat().st_mtime_ns,
                            hashlib.sha256(p.read_bytes()).hexdigest())
                           for p in sorted(root.rglob("*")) if p.is_file()]
                return dirs, records

            before = fingerprint()
            self.assertEqual(sorted(before[0]), manifest["directories"])
            self.assertEqual(sorted(row[0] for row in before[1]), manifest["files"])
            self.assertEqual(sum((root / name).stat().st_size for name in manifest["files"]),
                             manifest["expected_file_bytes"])
            config = load_config(workspace / "docrefactor.toml")
            report = scan(config)
            self.assertEqual(report["counts"]["file"], 19)
            self.assertEqual(report["counts"]["directory"], 8)
            self.assertEqual(report["status"], "completed")
            self.assertEqual(report["issues"], {})
            hits = page(config, 0, term="notes.md")
            self.assertEqual({row["relative_path"] for row in hits["items"]},
                             {"engineering/project-a/notes.md", "engineering/project-b/notes.md"})
            self.assertEqual(page(config, 0, term="example.secret")["items"], [])
            rules = [".md=records"]
            revision = taxonomy.preview_revision(config, rules, [])
            approved = taxonomy.approve_revision(config, rules, [], revision["approval_digest"], confirmed=True)
            binding = {"expected_scope": config.scope_digest, "scan_id": report["scan_id"],
                       "revision_id": approved["revision"]["id"]}
            draft = plans.preview(config, ["records=empty"], **binding)
            collision = [item for item in draft["placement"]["candidates"]
                         if "candidate_target_collision" in item["blockers"]]
            self.assertEqual({item["source_path"] for item in collision},
                             {"engineering/project-a/notes.md", "engineering/project-b/notes.md"})
            item = next(item for item in collision if item["source_path"].startswith("engineering/project-b/"))
            binding["renames"] = [item["item_id"] + "=notes-project-b.md"]
            revised = plans.preview(config, ["records=empty"], **binding)
            self.assertNotIn("candidate_target_collision", revised["validation"]["blocker_counts"])
            saved = plans.save(config, ["records=empty"], revised["revision_digest"], confirmed=True, **binding)
            self.assertTrue(saved["plan_persisted"])
            self.assertFalse(saved["execution_authorized"])
            paired = plans.tree(config, saved["revision_digest"], parent="empty")
            self.assertEqual(paired["before"], [])
            self.assertEqual({row["relative_path"] for row in paired["after"]},
                             {"empty/notes.md", "empty/notes-project-b.md", "empty/links.md",
                              "empty/index.md", "empty/checklist.md"})
            equality = duplicates(config, confirm_read=True)
            self.assertEqual(
                [{item["path"] for item in group["items"]} for group in equality["groups"]],
                [{"engineering/project-a/report.txt", "engineering/project-a/report-copy.txt"}],
            )
            self.assertEqual(fingerprint(), before)
            with self.assertRaises(FileExistsError):
                initialize(workspace, synthetic=True, representative=True)
            self.assertEqual(fingerprint(), before)

    def test_restricted_fixture_refuses_even_manual_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "fictional-restricted"
            initialize(workspace, synthetic=True, representative=True, restricted=True)
            manifest = json.loads((workspace / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["profile"], "representative-restricted-v1")
            self.assertEqual(len(manifest["files"]), 20)
            self.assertEqual(len(manifest["directories"]), 9)
            self.assertEqual(manifest["expected_scan_denied"], ["restricted/example.secret"])
            config = load_config(workspace / "docrefactor.toml")
            report = scan(config)
            self.assertEqual(report["counts"]["file"], 19)
            self.assertEqual(report["status"], "partial")
            self.assertTrue(report["issues"])
            self.assertEqual(page(config, 0, term="example.secret")["items"], [])
            item = page(config, 0, term="notes.md")["items"][0]["item_id"]
            moves = [item + "=empty/notes.md"]
            preview = placement.manual_preview(config, moves, expected_scope=config.scope_digest)
            self.assertEqual(preview["reason"], "partial_inventory")
            self.assertEqual(preview["candidates"], [])
            with self.assertRaisesRegex(AuditError, "placement_preview_abstained"):
                plans.preview(config, [], expected_scope=config.scope_digest, manual_moves=moves)

    def test_materialization_is_separate_complete_text_fixture(self) -> None:
        from docrefactor.cli import main
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "fictional-materialization"
            self.assertEqual(main(["demo", str(path), "--materialization"]), 0)
            manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["profile"], "materialization-v1")
            self.assertEqual(len(manifest["files"]), 18)
            self.assertEqual(len(manifest["directories"]), 8)
            self.assertEqual(manifest["unsupported_content"], [])
            self.assertEqual(manifest["expected_scan_denied"], [])
            root = path / "copy"
            self.assertEqual((root / "engineering/project-a/links.md").read_bytes(),
                             b"[Report](report.txt)\n")
            self.assertFalse((root / "operations/opaque.bin").exists())
            result = scan(load_config(path / "docrefactor.toml"))
            self.assertEqual(result["status"], "completed")
            self.assertEqual(result["counts"]["file"], 18)
            self.assertEqual(main(["demo", str(path), "--materialization"]), 1)
            self.assertEqual(json.loads((path / "manifest.json").read_text(encoding="utf-8")), manifest)

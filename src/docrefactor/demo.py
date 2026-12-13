"""Reproducible fictional fixture creation, never overwriting an existing tree."""

from __future__ import annotations

import json
import os
from pathlib import Path

from .core import plain_directory

CONFIG = """schema_version = 1
roots = ["./copy"]
max_depth = 64
max_entries = 100000
cloud_enabled = false
source_writes_enabled = false
"""

FIXTURE = {
    "engineering/project-a/report.txt": "Fictional engineering report\n",
    "engineering/project-a/report-copy.txt": "Fictional engineering report\n",
    "engineering/project-a/notes.md": "# Fictional notes\n",
    "engineering/project-b/report.txt": "Fictional engineering report\n",
    "administration/registro.txt": "Synthetic administrative record\n",
}

# Preserve the original five-file pilot and its independent verifier.
# This separate profile is entirely fictional, small and intentionally imperfect.
REPRESENTATIVE_FIXTURE = {
    **FIXTURE,
    "engineering/project-a/design_v1.txt": "Approved fictional design revision one\n",
    "engineering/project-a/design_v2.txt": "Later fictional draft, not approved\n",
    "engineering/project-a/design_v3.txt": "Unreviewed fictional design alternative\n",
    "engineering/project-a/links.md": "[Report](report.txt)\n[Missing](missing.txt)\n",
    "engineering/project-b/notes.md": "# Fictional project B notes\n",
    "engineering/project-b/design.txt": "Independent fictional design\n",
    "administration/invoice-001.txt": "Fictional invoice one\n",
    "administration/invoice-002.txt": "Fictional invoice two\n",
    "administration/contracts/contract_v1.txt": "Fictional signed version\n",
    "administration/contracts/contract_v2.txt": "Fictional draft version\n",
    "administration/contracts/index.md": "[Contract](contract_v1.txt)\n",
    "operations/checklist.md": "# Fictional operational checklist\n",
    "operations/report.txt": "Distinct fictional operations report\n",
    "operations/opaque.bin": "Fictional unsupported format\n",
}
# New generated source, not a transformation or cleanup of the audit demo.
# Keep the two valid reference pairs and omit the intentionally unsafe cases.
MATERIALIZATION_FIXTURE = {
    **{path: content for path, content in REPRESENTATIVE_FIXTURE.items()
       if path != "operations/opaque.bin"},
    "engineering/project-a/links.md": "[Report](report.txt)\n",
}
RESTRICTED_FIXTURE = {
    **REPRESENTATIVE_FIXTURE,
    "restricted/example.secret": "Fictional restricted placeholder\n",
}
REPRESENTATIVE_DENY = """
[[deny]]
operation = "scan"
kind = "extension"
pattern = ".secret"
"""


def initialize(path: Path, *, synthetic: bool = False,
               representative: bool = False, restricted: bool = False,
               materialization: bool = False) -> dict[str, object]:
    if representative and not synthetic:
        raise ValueError("representative_demo_requires_synthetic")
    if restricted and not representative:
        raise ValueError("restricted_demo_requires_representative")
    if materialization and (not synthetic or representative or restricted):
        raise ValueError("materialization_demo_requires_separate_synthetic_profile")
    path = path.absolute()
    plain_directory(path.parent)
    path.mkdir(mode=0o700, exist_ok=False)
    (path / "docrefactor.toml").write_text(
        CONFIG + (REPRESENTATIVE_DENY if restricted else ""), encoding="utf-8",
    )
    root = path / "copy"
    root.mkdir()
    if synthetic:
        directories = {"."}
        fixture = (MATERIALIZATION_FIXTURE if materialization else
                   RESTRICTED_FIXTURE if restricted else
                   REPRESENTATIVE_FIXTURE if representative else FIXTURE)
        for relative, content in fixture.items():
            target = root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode("utf-8"))
            directories.update(
                parent.relative_to(root).as_posix()
                for parent in target.parents if root in parent.parents
            )
        (root / "empty").mkdir()
        directories.add("empty")
        manifest = {
            "files": sorted(fixture),
            "directories": sorted(directories),
            "expected_file_bytes": sum(len(x.encode("utf-8")) for x in fixture.values()),
            "expected_sibling_equal": [
                "engineering/project-a/report.txt",
                "engineering/project-a/report-copy.txt",
            ],
        }
        if representative or materialization:
            # Timestamps are illustrative; only a human designation establishes
            # current-version intent. The manifest is not execution authority.
            for relative, seconds in (
                ("engineering/project-a/design_v1.txt", 1_700_000_000),
                ("engineering/project-a/design_v2.txt", 1_710_000_000),
                ("engineering/project-a/design_v3.txt", 1_720_000_000),
            ):
                os.utime(root / relative, (seconds, seconds))
            manifest.update({
                "profile": ("materialization-v1" if materialization else
                            "representative-restricted-v1" if restricted else "representative-v1"),
                "expected_scan_denied": ["restricted/example.secret"] if restricted else [],
                "unsupported_content": [] if materialization else ["operations/opaque.bin"],
                "example_current_version": "engineering/project-a/design_v1.txt",
                "example_reference_source": "engineering/project-a/links.md",
                "example_collision": ["engineering/project-a/notes.md",
                                      "engineering/project-b/notes.md"],
            })
        if materialization:
            manifest["example_manual_moves"] = [
                ["engineering/project-b/notes.md", "empty/notes-project-b.md"],
                ["operations/checklist.md", "empty/checklist.md"],
            ]
        (path / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8",
        )
    return {"status": "created", "synthetic": synthetic}

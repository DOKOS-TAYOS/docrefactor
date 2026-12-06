"""Reproducible fictional fixture creation, never overwriting an existing tree."""

from __future__ import annotations

import json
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


def initialize(path: Path, *, synthetic: bool = False) -> dict[str, object]:
    path = path.absolute()
    plain_directory(path.parent)
    path.mkdir(mode=0o700, exist_ok=False)
    (path / "docrefactor.toml").write_text(CONFIG, encoding="utf-8")
    root = path / "copy"
    root.mkdir()
    if synthetic:
        directories = {"."}
        for relative, content in FIXTURE.items():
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
            "files": sorted(FIXTURE),
            "directories": sorted(directories),
            "expected_file_bytes": sum(len(x.encode("utf-8")) for x in FIXTURE.values()),
            "expected_sibling_equal": [
                "engineering/project-a/report.txt",
                "engineering/project-a/report-copy.txt",
            ],
        }
        (path / "manifest.json").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8",
        )
    return {"status": "created", "synthetic": synthetic}

"""Canonical record encoding shared by generated-only recovery experiments.

A completion digest must be supplied by the independent experiment controller.
It is an integrity binding, not a signature, authorization or durable commit.
"""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache

from .generated_recovery import (
    MAX_FILES, MAX_FILE_BYTES, MAX_TOTAL_BYTES, GeneratedEntry, GeneratedManifest, build_manifest, check_manifest_binding,
)

MAX_RECORD_BYTES = 1024 * 1024


def encode(value: object) -> bytes:
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                     allow_nan=False).encode("ascii")
    if len(raw) > MAX_RECORD_BYTES:
        raise ValueError("recovery_record_limit")
    return raw


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def digest(value: object) -> str:
    return sha(encode(value))


def decode_verified_record(raw: bytes, anchor: str) -> dict[str, object]:
    if len(raw) > MAX_RECORD_BYTES or sha(raw) != anchor:
        raise ValueError("backup_anchor_mismatch")
    value = json.loads(raw)
    if type(value) is not dict or encode(value) != raw:
        raise ValueError("backup_record_invalid")
    return value


def restore_confirmation(anchor: str, workspace: object, backup: object,
                         approval: str) -> str:
    """Bind the specific completed backup and distinct fixed restore purpose."""
    return digest(["generated-only-restore-v1", anchor, workspace, backup, approval])


def manifest_payload(manifest: GeneratedManifest) -> dict[str, object]:
    return {"entries": [[e.relative_path, e.size, e.expected_sha256, e.source_revision]
                        for e in manifest.entries], "bindings": dict(manifest.bindings),
            "approval": manifest.digest}


def manifest_from_payload(raw: object) -> GeneratedManifest:
    """Rebuild the exact original selection without opening a source path."""
    if type(raw) is not dict or set(raw) != {"entries", "bindings", "approval"}:
        raise ValueError("manifest_invalid")
    entries, bindings = raw["entries"], raw["bindings"]
    if (type(entries) is not list or not 1 <= len(entries) <= MAX_FILES
            or type(bindings) is not dict
            or any(type(entry) is not list or len(entry) != 4 for entry in entries)):
        raise ValueError("manifest_invalid")
    try:
        manifest = build_manifest(tuple(GeneratedEntry(*entry) for entry in entries), bindings)
    except TypeError as exc:
        raise ValueError("manifest_invalid") from exc
    if not check_manifest_binding(manifest, raw["approval"]) or manifest_payload(manifest) != raw:
        raise ValueError("manifest_approval_changed")
    return manifest


@lru_cache(maxsize=2)
def _fixture_items(primary: bytes, boundary: bool) -> tuple[tuple[str, bytes], ...]:
    if not boundary:
        return (("fictional.txt", primary), ("empty.txt", b""),
                ("nested/a/b/c/d/e/f/deep.bin", bytes(range(256)) * 513),
                ("nested/second.txt", b"Independent second generated document\n"))
    count = MAX_TOTAL_BYTES // MAX_FILE_BYTES
    names = ("nested/a/b/c/d/e/f/deep.bin", *(f"large-{i:02d}.bin" for i in range(1, count)))
    large = tuple((name, bytes((j + i) % 256 for j in range(256)) * (MAX_FILE_BYTES // 256))
                  for i, name in enumerate(names))
    empty = tuple((f"empty-{i:02d}.txt", b"") for i in range(MAX_FILES - count))
    return large + empty


def generated_fixture_files(primary: bytes, *, boundary: bool = False) -> dict[str, bytes]:
    """Fixed fictional small or exact-limit cases, never caller-selected paths."""
    return dict(_fixture_items(primary, boundary))

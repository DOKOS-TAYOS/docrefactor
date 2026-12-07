"""Canonical record encoding shared by generated-only recovery experiments.

A completion digest must be supplied by the independent experiment controller.
It is an integrity binding, not a signature, authorization or durable commit.
"""
from __future__ import annotations

import hashlib
import json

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

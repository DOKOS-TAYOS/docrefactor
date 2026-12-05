"""Configuration, capability declarations and local path guards."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from fnmatch import fnmatchcase
import tomllib
from dataclasses import dataclass
from pathlib import Path


class AuditError(Exception):
    """A safe, machine-readable error category."""


@dataclass(frozen=True)
class Restriction:
    kind: str
    pattern: str

    def matches(self, relative: str, *, directory: bool) -> bool:
        name = relative.rsplit("/", 1)[-1]
        if self.kind == "exact":
            return relative == self.pattern
        if self.kind == "subtree":
            return relative == self.pattern or relative.startswith(self.pattern + "/")
        if self.kind == "extension":
            return not directory and name.casefold().endswith(self.pattern.casefold())
        if self.kind == "substring":
            return self.pattern.casefold() in name.casefold()
        return fnmatchcase(relative, self.pattern)


@dataclass(frozen=True)
class Config:
    roots: tuple[Path, ...]
    state: Path
    max_depth: int
    max_entries: int
    restrictions: tuple[Restriction, ...] = ()

    @property
    def scope_digest(self) -> str:
        value = {
            "roots": [os.path.normcase(str(root)) for root in self.roots],
            "max_depth": self.max_depth,
            "max_entries": self.max_entries,
            "restrictions": [(r.kind, r.pattern) for r in self.restrictions],
        }
        return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def parse_restrictions(raw: object) -> tuple[Restriction, ...]:
    if not isinstance(raw, list) or len(raw) > 256:
        raise AuditError("invalid_restrictions")
    result = []
    for rule in raw:
        if not isinstance(rule, dict) or set(rule) != {"kind", "pattern"}:
            raise AuditError("invalid_restriction")
        kind, pattern = rule["kind"], rule["pattern"]
        if not isinstance(kind, str) or kind not in {
            "exact", "subtree", "extension", "substring", "glob",
        }:
            raise AuditError("unsupported_restriction")
        if (
            not isinstance(pattern, str) or not 1 <= len(pattern) <= 256
            or "\\" in pattern or "\x00" in pattern or pattern.startswith("/")
            or ".." in pattern.split("/") or ":" in pattern
            or (kind in {"exact", "subtree"} and pattern == ".")
            or (kind == "extension" and not pattern.startswith("."))
        ):
            raise AuditError("invalid_restriction_pattern")
        result.append(Restriction(kind, pattern))
    return tuple(result)


def is_link(info: os.stat_result) -> bool:
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0)
        & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
    )


def overlaps(a: Path, b: Path) -> bool:
    return a == b or a in b.parents or b in a.parents


def plain_directory(path: Path) -> None:
    """Reject symlink/reparse components; this is not a race-proof sandbox."""
    for part in (*reversed(path.parents), path):
        info = part.lstat()
        if is_link(info) or not stat.S_ISDIR(info.st_mode):
            raise AuditError("unsafe_directory")


def load_config(path: Path) -> Config:
    path = path.absolute()
    plain_directory(path.parent)
    info = path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise AuditError("unsafe_config")
    with path.open("rb") as stream:
        raw = tomllib.load(stream)
    allowed = {
        "schema_version", "roots", "max_depth", "max_entries",
        "cloud_enabled", "source_writes_enabled", "exclude",
    }
    if set(raw) - allowed or type(raw.get("schema_version")) is not int:
        raise AuditError("invalid_config")
    if raw["schema_version"] != 1:
        raise AuditError("unsupported_config_version")
    if raw.get("cloud_enabled", False) is not False:
        raise AuditError("cloud_disabled")
    if raw.get("source_writes_enabled", False) is not False:
        raise AuditError("source_writes_disabled")
    roots = raw.get("roots")
    if not isinstance(roots, list) or not roots:
        raise AuditError("roots_required")
    state = path.parent / ".docrefactor"
    selected: list[Path] = []
    identities: set[tuple[int, int]] = set()
    for value in roots:
        if not isinstance(value, str) or not value.strip():
            raise AuditError("invalid_root")
        candidate = Path(os.path.abspath(path.parent / value))
        plain_directory(candidate)
        root = candidate.resolve(strict=True)
        identity = root.stat()
        key = (identity.st_dev, identity.st_ino)
        if overlaps(root, state) or root in path.parents:
            raise AuditError("state_or_config_inside_source")
        if any(overlaps(root, previous) for previous in selected):
            raise AuditError("overlapping_roots")
        if key[1] and key in identities:
            raise AuditError("aliased_roots")
        identities.add(key)
        selected.append(root)
    depth = raw.get("max_depth", 64)
    entries = raw.get("max_entries", 100000)
    if type(depth) is not int or not 1 <= depth <= 128:
        raise AuditError("invalid_max_depth")
    if type(entries) is not int or not 1 <= entries <= 10000000:
        raise AuditError("invalid_max_entries")
    return Config(tuple(selected), state, depth, entries, parse_restrictions(raw.get("exclude", [])))


@dataclass(frozen=True)
class Capabilities:
    metadata_inventory: bool = True
    content_read: bool = False
    acl_observation: bool = False
    cloud_egress: bool = False
    source_write: bool = False

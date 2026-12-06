"""Configuration, capability declarations and local path guards."""

from __future__ import annotations

import hashlib
import json
import os
import stat
from fnmatch import fnmatchcase
import tomllib
from dataclasses import dataclass, replace
from typing import Final
from pathlib import Path

from .bounded_regex import MAX_PATH as MAX_REGEX_PATH, compile_pattern


class AuditError(Exception):
    """A safe, machine-readable error category."""


OPERATIONS: Final = frozenset({
    "scan", "read", "ai", "cloud", "export", "move", "rename", "modify", "delete",
})
SUPPORTED_OPERATIONS: Final = frozenset({"scan", "read"})
MAX_METADATA_SIZE: Final = 2**63 - 1
EXTRACTION_ISOLATION_PROFILE: Final = "linux_x86_64_text_v1"
OFFICE_ISOLATION_PROFILE: Final = "linux_x86_64_office_v1"
PDF_ISOLATION_PROFILE: Final = "linux_x86_64_pdf_v1"
COMBINED_ISOLATION_PROFILE: Final = "linux_x86_64_formats_v1"
EXTRACTION_ISOLATION_PROFILES: Final = frozenset({
    EXTRACTION_ISOLATION_PROFILE, OFFICE_ISOLATION_PROFILE, PDF_ISOLATION_PROFILE,
    COMBINED_ISOLATION_PROFILE,
})


def size_condition(pattern: str) -> tuple[str, int]:
    operator = pattern[:6]
    digits = pattern[6:]
    if (operator not in {"size>=", "size<="} or not 1 <= len(digits) <= 19
            or not digits.isascii() or not digits.isdecimal()
            or (len(digits) > 1 and digits.startswith("0"))):
        raise AuditError("unsupported_metadata_condition")
    threshold = int(digits)
    if threshold > MAX_METADATA_SIZE:
        raise AuditError("unsupported_metadata_condition")
    return operator, threshold


@dataclass(frozen=True)
class Restriction:
    kind: str
    pattern: str

    def matches(self, relative: str, *, directory: bool, size: int | None = None) -> bool:
        pattern = self.pattern
        if self.kind == "metadata":
            # Size is defined only for regular files. Unknown non-directory
            # evidence must not permit access. Never compare directory sizes.
            if directory:
                return False
            if type(size) is not int or not 0 <= size <= MAX_METADATA_SIZE:
                return True
            try:
                operator, threshold = size_condition(pattern)
            except AuditError:
                return True
            return size >= threshold if operator == "size>=" else size <= threshold
        if self.kind == "regex" and len(relative) > MAX_REGEX_PATH:
            return True
        # Deny conservatively on Windows, where most volumes are case-insensitive.
        if os.name == "nt":
            relative, pattern = relative.casefold(), pattern.casefold()
        name = relative.rsplit("/", 1)[-1]
        if self.kind == "exact":
            return relative == pattern
        if self.kind == "subtree":
            return relative == pattern or relative.startswith(pattern + "/")
        if self.kind == "extension":
            return not directory and name.casefold().endswith(pattern.casefold())
        if self.kind == "substring":
            return pattern.casefold() in name.casefold()
        if self.kind == "regex":
            try:
                return compile_pattern(pattern).fullmatch(relative)
            except ValueError:
                # A directly constructed invalid denial must never grant access.
                return True
        return fnmatchcase(relative, pattern)


@dataclass(frozen=True)
class PolicyRule:
    operation: str
    restriction: Restriction
    root_index: int | None = None

    def matches(self, root_index: int, relative: str, *, directory: bool,
                size: int | None = None) -> bool:
        if self.root_index is not None and self.root_index != root_index:
            return False
        if relative == ".":
            return False
        if self.restriction.matches(relative, directory=directory, size=size):
            return True
        if self.restriction.kind == "metadata":
            return False
        # A matched directory protects its descendants, including read-only
        # operations on items already visible in a metadata inventory.
        parts = relative.split("/")
        return any(
            self.restriction.matches("/".join(parts[:index]), directory=True)
            for index in range(1, len(parts))
        )


@dataclass(frozen=True)
class Config:
    roots: tuple[Path, ...]
    state: Path
    max_depth: int
    max_entries: int
    restrictions: tuple[Restriction, ...] = ()
    policies: tuple[PolicyRule, ...] = ()
    managed_revision: int = 0
    extraction_isolation: str | None = None

    @property
    def root_binding(self) -> str:
        roots = [os.path.normcase(str(root)) for root in self.roots]
        return hashlib.sha256(json.dumps(roots).encode()).hexdigest()

    def allows(self, operation: str, root_index: int, relative: str, *, directory: bool,
               size: int | None = None) -> bool:
        if operation not in SUPPORTED_OPERATIONS or not 0 <= root_index < len(self.roots):
            return False
        # Legacy scan restrictions remain restrictive for content access as well.
        if any(PolicyRule("scan", rule).matches(root_index, relative, directory=directory, size=size)
               for rule in self.restrictions):
            return False
        return not any(
            rule.operation in {"scan", operation}
            and rule.matches(root_index, relative, directory=directory, size=size)
            for rule in self.policies
        )

    @property
    def scope_digest(self) -> str:
        value = {
            "roots": [os.path.normcase(str(root)) for root in self.roots],
            "max_depth": self.max_depth,
            "max_entries": self.max_entries,
            "restrictions": [(r.kind, r.pattern) for r in self.restrictions],
        }
        if self.policies or (os.name == "nt" and self.restrictions):
            value["policy_semantics"] = 1
            value["policies"] = [
                (p.operation, p.root_index, p.restriction.kind, p.restriction.pattern)
                for p in self.policies
            ]
        if (any(r.kind == "regex" for r in self.restrictions)
                or any(p.restriction.kind == "regex" for p in self.policies)):
            value["bounded_regex_semantics"] = 1
        if (any(r.kind == "metadata" for r in self.restrictions)
                or any(p.restriction.kind == "metadata" for p in self.policies)):
            value["metadata_size_semantics"] = 1
        if self.extraction_isolation is not None:
            value["extraction_isolation"] = self.extraction_isolation
        if self.managed_revision:
            value["managed_revision"] = self.managed_revision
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
            "exact", "subtree", "extension", "substring", "glob", "regex", "metadata",
        }:
            raise AuditError("unsupported_restriction")
        if (
            not isinstance(pattern, str) or not 1 <= len(pattern) <= 256
            or (kind != "regex" and "\\" in pattern) or "\x00" in pattern or pattern.startswith("/")
            or ".." in pattern.split("/") or ":" in pattern
            or (kind in {"exact", "subtree"} and pattern == ".")
            or (kind == "extension" and not pattern.startswith("."))
        ):
            raise AuditError("invalid_restriction_pattern")
        if kind == "metadata":
            size_condition(pattern)
        if kind == "regex":
            try:
                compile_pattern(pattern)
                compile_pattern(pattern.casefold())
            except ValueError as exc:
                raise AuditError("unsupported_bounded_regex") from exc
        result.append(Restriction(kind, pattern))
    return tuple(result)


def parse_policies(raw: object, root_count: int) -> tuple[PolicyRule, ...]:
    if not isinstance(raw, list) or len(raw) > 256:
        raise AuditError("invalid_policies")
    result: list[PolicyRule] = []
    for rule in raw:
        if not isinstance(rule, dict) or not {"operation", "kind", "pattern"} <= set(rule):
            raise AuditError("invalid_policy")
        if set(rule) - {"operation", "kind", "pattern", "root_index"}:
            raise AuditError("invalid_policy")
        operation = rule["operation"]
        if not isinstance(operation, str) or operation not in OPERATIONS:
            raise AuditError("unsupported_operation")
        index = rule.get("root_index")
        if "root_index" in rule and (type(index) is not int or not 0 <= index < root_count):
            raise AuditError("invalid_policy_root")
        restriction = parse_restrictions([{"kind": rule["kind"], "pattern": rule["pattern"]}])[0]
        result.append(PolicyRule(operation, restriction, index))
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
    # Inspect the original components before resolving parent traversal.
    # Otherwise a lexical '..' could hide source/state overlap or a link.
    plain_directory(path.parent)
    path = path.parent.resolve(strict=True) / path.name
    info = path.lstat()
    if is_link(info) or not stat.S_ISREG(info.st_mode):
        raise AuditError("unsafe_config")
    with path.open("rb") as stream:
        raw = tomllib.load(stream)
    allowed = {
        "schema_version", "roots", "max_depth", "max_entries",
        "cloud_enabled", "source_writes_enabled", "exclude", "deny", "extraction_isolation",
    }
    if set(raw) - allowed or type(raw.get("schema_version")) is not int:
        raise AuditError("invalid_config")
    if raw["schema_version"] != 1:
        raise AuditError("unsupported_config_version")
    if raw.get("cloud_enabled", False) is not False:
        raise AuditError("cloud_disabled")
    if raw.get("source_writes_enabled", False) is not False:
        raise AuditError("source_writes_disabled")
    isolation = raw.get("extraction_isolation")
    if "extraction_isolation" in raw and (
            not isinstance(isolation, str) or isolation not in EXTRACTION_ISOLATION_PROFILES):
        raise AuditError("unsupported_extraction_isolation_profile")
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
    config = Config(
        tuple(selected), state, depth, entries,
        parse_restrictions(raw.get("exclude", [])),
        parse_policies(raw.get("deny", []), len(selected)),
        extraction_isolation=isolation,
    )
    from .storage import read_managed_policies

    revision, managed = read_managed_policies(config)
    if len(config.policies) + len(managed) > 256:
        raise AuditError("policy_limit")
    return replace(config, policies=config.policies + managed, managed_revision=revision)


@dataclass(frozen=True)
class Capabilities:
    metadata_inventory: bool = True
    content_read: bool = True
    acl_observation: bool = True
    cloud_egress: bool = False
    source_write: bool = False

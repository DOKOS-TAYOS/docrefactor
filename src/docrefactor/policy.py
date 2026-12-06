"""Bounded policy preview and explicit append-only administrative approvals.

Rules only restrict access. No grant, removal, source write or egress is
available from this interface.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from dataclasses import asdict, replace

from .core import (AuditError, Config, MAX_METADATA_SIZE, OPERATIONS,
                   SUPPORTED_OPERATIONS, PolicyRule, parse_policies)
from .inventory import now, select_scan, source_id
from .storage import assert_policy_current, database

PREVIEW_LIMIT = 100_000
EXAMPLES = 20


def _rule_data(rule: PolicyRule) -> dict[str, object]:
    value = {"operation": rule.operation, **asdict(rule.restriction)}
    if rule.root_index is not None:
        value["root_index"] = rule.root_index
    return value


def describe(config: Config) -> dict[str, object]:
    return {
        "scope_digest": config.scope_digest,
        "managed_revision": config.managed_revision,
        "operations": sorted(OPERATIONS),
        "available_operations": sorted(SUPPORTED_OPERATIONS),
        "legacy_scan_rules": [asdict(rule) for rule in config.restrictions],
        "deny_rules": [
            {
                "operation": rule.operation, "root_index": rule.root_index,
                **asdict(rule.restriction),
            } for rule in config.policies
        ],
    }


def _preview(db: sqlite3.Connection, config: Config, rule: PolicyRule) -> dict[str, object]:
    pattern = json.dumps(rule.restriction.pattern, ensure_ascii=False).replace("\x7f", "\\u007f")
    snippet = (
        '[[deny]]\noperation = "' + rule.operation + '"\nkind = "'
        + rule.restriction.kind + '"\npattern = ' + pattern + '\n'
    )
    if rule.root_index is not None:
        snippet += f"root_index = {rule.root_index}\n"
    if len(config.policies) >= 256:
        raise AuditError("policy_limit")
    counts = {"files": 0, "directories": 0, "other": 0}
    examples: list[dict[str, object]] = []
    examined = 0
    truncated = False
    unknown_size = 0
    scan = select_scan(db, config)
    for index, root in enumerate(config.roots):
        if rule.root_index is not None and rule.root_index != index:
            continue
        for row in db.execute(
            "SELECT relative_path,kind,size FROM entries WHERE scan_id=? AND source_id=? "
            "ORDER BY relative_path", (scan["id"], source_id(root)),
        ):
            if examined >= PREVIEW_LIMIT:
                truncated = True
                break
            examined += 1
            directory = row["kind"] == "directory"
            if (rule.restriction.kind == "metadata" and not directory
                    and (type(row["size"]) is not int or not 0 <= row["size"] <= MAX_METADATA_SIZE)):
                unknown_size += 1
            if not rule.matches(index, row["relative_path"], directory=directory,
                                size=row["size"]):
                continue
            category = "directories" if directory else "files" if row["kind"] == "file" else "other"
            counts[category] += 1
            if len(examples) < EXAMPLES:
                examples.append({"root_index": index, "path": row["relative_path"], "kind": row["kind"]})
        if truncated:
            break
    result = {
        "scan_id": scan["id"], "scope_digest": config.scope_digest,
        "managed_revision": config.managed_revision,
        "status": "partial" if truncated or unknown_size or scan["status"] != "completed" else "completed",
        "examined": examined, "counts": counts, "examples": examples,
        "rule": _rule_data(rule), "operation_available": rule.operation in SUPPORTED_OPERATIONS,
        "preview_only": True, "toml": snippet,
    }
    if rule.restriction.kind == "metadata":
        result.update(evidence="historical_regular_file_size", unknown_size_denied=unknown_size)
    result["approval_digest"] = hashlib.sha256(
        json.dumps(result, sort_keys=True, ensure_ascii=True).encode()
    ).hexdigest()
    return result


def preview(config: Config, raw: dict[str, object]) -> dict[str, object]:
    rule = parse_policies([raw], len(config.roots))[0]
    with database(config.state, create=False, config=config) as db:
        return _preview(db, config, rule)


def approve(
    config: Config, raw: dict[str, object], approval_digest: str, *, confirmed: bool,
) -> dict[str, object]:
    """Append one explicit denial after rechecking exact preview and policy."""
    if confirmed is not True:
        raise AuditError("policy_confirmation_required")
    if len(approval_digest) != 64 or not approval_digest.isascii():
        raise AuditError("invalid_approval_digest")
    rule = parse_policies([raw], len(config.roots))[0]
    if rule in config.policies:
        raise AuditError("policy_already_present")
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        active = db.execute(
            "SELECT 1 FROM scan_jobs j JOIN scans s ON s.id=j.scan_id "
            "WHERE s.scope_digest=? AND j.state='active'",
            (config.scope_digest,),
        ).fetchone()
        if active:
            raise AuditError("cancel_or_finish_scan_before_policy_change")
        result = _preview(db, config, rule)
        if not secrets.compare_digest(str(result["approval_digest"]), approval_digest):
            raise AuditError("stale_policy_preview")
        stamp = now()
        cursor = db.execute(
            "INSERT INTO policy_revisions(root_binding,rule_json,approved_at,actor,"
            "prior_scope_digest,approval_digest,scan_id) VALUES (?,?,?,?,?,?,?)",
            (
                config.root_binding, json.dumps(_rule_data(rule), sort_keys=True),
                stamp, "local_operator", config.scope_digest, approval_digest, result["scan_id"],
            ),
        )
        revision = cursor.lastrowid
        if revision is None:
            raise AuditError("policy_revision_failed")
        updated = replace(
            config, policies=config.policies + (rule,), managed_revision=revision,
        )
        return {
            "status": "approved", "managed_revision": revision,
            "scope_digest": updated.scope_digest, "approved_at": stamp,
            "requires_rescan": True,
        }

"""Read-only previews of proposed deny rules against observed metadata.

The preview does not authorize an operation or change the configuration.
Only the authenticated operator may explicitly edit the trusted TOML file.
"""

from __future__ import annotations

import json
from dataclasses import asdict

from .core import AuditError, Config, OPERATIONS, SUPPORTED_OPERATIONS, parse_policies
from .inventory import select_scan, source_id
from .storage import database

PREVIEW_LIMIT = 100_000
EXAMPLES = 20


def describe(config: Config) -> dict[str, object]:
    return {
        "scope_digest": config.scope_digest,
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


def preview(config: Config, raw: dict[str, object]) -> dict[str, object]:
    rule = parse_policies([raw], len(config.roots))[0]
    # JSON basic strings are TOML-compatible for these validated patterns;
    # ensure_ascii=False avoids invalid TOML surrogate-pair escapes.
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
    with database(config.state, create=False) as db:
        scan = select_scan(db, config)
        for index, root in enumerate(config.roots):
            if rule.root_index is not None and rule.root_index != index:
                continue
            for row in db.execute(
                "SELECT relative_path,kind FROM entries WHERE scan_id=? AND source_id=? "
                "ORDER BY relative_path", (scan["id"], source_id(root)),
            ):
                if examined >= PREVIEW_LIMIT:
                    truncated = True
                    break
                examined += 1
                directory = row["kind"] == "directory"
                if not rule.matches(index, row["relative_path"], directory=directory):
                    continue
                category = "directories" if directory else "files" if row["kind"] == "file" else "other"
                counts[category] += 1
                if len(examples) < EXAMPLES:
                    examples.append({"root_index": index, "path": row["relative_path"], "kind": row["kind"]})
            if truncated:
                break
        return {
            "scan_id": scan["id"], "scope_digest": config.scope_digest,
            "status": "partial" if truncated or scan["status"] != "completed" else "completed",
            "examined": examined, "counts": counts, "examples": examples,
            "operation_available": rule.operation in SUPPORTED_OPERATIONS,
            "preview_only": True, "toml": snippet,
        }

"""Model-free CLI. No network or source write operations."""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tomllib
from dataclasses import asdict
from pathlib import Path
from typing import Sequence

from . import __version__
from .core import AuditError, Capabilities, load_config
from .demo import initialize
from .duplicates import duplicates
from .extraction import extract, extraction_capabilities
from . import extraction_batch, review_queue
from .evidence import dependencies, get_evidence, record, review, review_history, review_capabilities, graph_coverage
from .versions import candidates, compare_content, designate
from .inventory import report, scan
from .jobs import cancel_job, job_events, job_status, list_jobs, start_job, step_job
from .query import page
from .policy import describe, preview
from .permissions import permissions
from .reconcile import compare, history, materialize
from .organization import current as organization_current, revise as organization_revise, history as organization_history
from .organization import preview_reentry, approve_reentry
from .analytics import taxonomy_confirm, taxonomy_preview
from .conversation import ask
from .structured_results import FORMATS, ask_structured
from . import taxonomy, placement, plans, local_rehearsal, hybrid_gateway, enterprise, collections
from . import local_namespace
from .recovery import backup, verify, stage, rehearse
from .retention import preview as retention_preview
from .sources import preview as source_preview, create as source_create, status as source_status
from .changeset import inspect_changes
from .change_source import refresh_status, capabilities as change_capabilities
from .diagnostics import issues, scoped_report


def _version_retirement_args(args) -> dict | None:
    values = (args.version_keep, args.version_designation, args.version_family_digest)
    if all(value is None for value in values):
        return None
    if any(value is None for value in values):
        raise AuditError("invalid_version_retirement_binding")
    return dict(zip(("keep_item_id", "designation_id", "family_digest"), values))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="docrefactor")
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("init", "demo", "check", "scan", "report"):
        command_parser = sub.add_parser(command)
        command_parser.add_argument("path", type=Path)
        if command == "demo":
            profile = command_parser.add_mutually_exclusive_group()
            profile.add_argument("--representative", action="store_true",
                                 help="create the fictional MVP planning demonstration")
            profile.add_argument("--representative-restricted", action="store_true",
                                 help="create the separate partial-inventory refusal demonstration")
            profile.add_argument("--materialization", action="store_true",
                                 help="create a separate fictional standalone text collection")
    hybrid = sub.add_parser("hybrid-rehearsal", help="fictional, offline consent and budget demonstration")
    hybrid.add_argument("--budget-units", type=int, default=0)
    hybrid.add_argument("--consent-digest")
    hybrid.add_argument("--confirm", action="store_true")
    local = sub.add_parser("local-rehearsal")
    local.add_argument("path", type=Path, help="new workspace for a fixed synthetic scenario")
    local.add_argument("--scenario-digest")
    local.add_argument("--confirm", action="store_true")
    local.add_argument("--recover", action="store_true", help="restore an interrupted generated scenario")
    sub.add_parser("generated-local-check", help="probe disposable local Linux isolation; no execution")
    generated = sub.add_parser("generated-move-preview",
                               help="preview a move/inverse on the built-in fictional fixture only")
    generated.add_argument("--source", required=True, help="exact built-in fixture file")
    generated.add_argument("--target", required=True, help="vacant path under an existing fixture directory")
    scoped = sub.add_parser("scoped-report")
    scoped.add_argument("path", type=Path)
    scoped.add_argument("--root", type=int, default=0)
    scoped.add_argument("--scan-id")
    scoped.add_argument("--parent", default=".")
    issue_parser = sub.add_parser("issues")
    issue_parser.add_argument("path", type=Path)
    issue_parser.add_argument("--root", type=int, default=0)
    issue_parser.add_argument("--scan-id")
    issue_parser.add_argument("--parent", default=".")
    issue_parser.add_argument("--after", type=int, default=0)
    issue_parser.add_argument("--limit", type=int, default=50)
    issue_parser.add_argument("--category")
    sub.add_parser("change-status").add_argument("path", type=Path)
    changes = sub.add_parser("inspect-changes")
    changes.add_argument("path", type=Path)
    changes.add_argument("baseline")
    changes.add_argument("--item", action="append", required=True, help="relative path; repeat up to 128 times")
    changes.add_argument("--root", type=int, default=0)
    changes.add_argument("--confirm", action="store_true")
    source_status_parser = sub.add_parser("source-status")
    source_status_parser.add_argument("path", type=Path)
    source_status_parser.add_argument("--scan-id")
    for command in ("source-preview", "source-create"):
        selection = sub.add_parser(command)
        selection.add_argument("path", type=Path, help="new absolute workspace path")
        selection.add_argument("--root", type=Path, action="append", required=True)
        selection.add_argument("--max-depth", type=int, default=64)
        selection.add_argument("--max-entries", type=int, default=100000)
        if command == "source-create":
            selection.add_argument("--selection-digest", required=True)
            selection.add_argument("--confirm", action="store_true")
    for command in ("scan-start", "scan-jobs", "scan-step", "scan-status", "scan-cancel"):
        job = sub.add_parser(command)
        job.add_argument("path", type=Path)
        if command in {"scan-step", "scan-status", "scan-cancel"}:
            job.add_argument("scan_id")
        if command == "scan-step":
            job.add_argument("--batch-size", type=int, default=100)
    event_parser = sub.add_parser("scan-events")
    event_parser.add_argument("path", type=Path)
    event_parser.add_argument("scan_id")
    event_parser.add_argument("--after", type=int, default=0)
    event_parser.add_argument("--limit", type=int, default=50)
    for command in ("tree", "search"):
        query = sub.add_parser(command)
        query.add_argument("path", type=Path)
        query.add_argument("--root", type=int, default=0)
        query.add_argument("--after", default="")
        query.add_argument("--limit", type=int, default=100)
        query.add_argument("--scan-id")
        if command == "tree":
            query.add_argument("--parent", default=".")
        else:
            query.add_argument("term")
    sub.add_parser("policies").add_argument("path", type=Path)
    policy_parser = sub.add_parser("policy-preview")
    policy_parser.add_argument("path", type=Path)
    policy_parser.add_argument("operation")
    policy_parser.add_argument("kind")
    policy_parser.add_argument("pattern")
    policy_parser.add_argument("--root", type=int)
    history_parser = sub.add_parser("history")
    history_parser.add_argument("path", type=Path)
    history_parser.add_argument("--limit", type=int, default=100)
    compare_parser = sub.add_parser("compare")
    compare_parser.add_argument("path", type=Path)
    compare_parser.add_argument("base_id")
    compare_parser.add_argument("target_id")
    compare_parser.add_argument("--root", type=int, default=0)
    compare_parser.add_argument("--after", default="")
    compare_parser.add_argument("--limit", type=int, default=100)
    delta_parser = sub.add_parser("compare-materialize")
    delta_parser.add_argument("path", type=Path)
    delta_parser.add_argument("base_id")
    delta_parser.add_argument("target_id")
    delta_parser.add_argument("--root", type=int, default=0)
    delta_parser.add_argument("--confirm", action="store_true")
    extract_parser = sub.add_parser("extract")
    extract_parser.add_argument("path", type=Path)
    extract_parser.add_argument("item_id")
    extract_parser.add_argument("--root", type=int, default=0)
    extract_parser.add_argument("--scan-id")
    extract_parser.add_argument("--confirm-read", action="store_true")
    extract_parser.add_argument("--max-file-bytes", type=int, default=1024**2)
    list_parser = sub.add_parser("extraction-batches")
    list_parser.add_argument("path", type=Path)
    list_parser.add_argument("--root", type=int, default=0)
    graph_parser = sub.add_parser("graph-coverage")
    graph_parser.add_argument("path", type=Path)
    graph_parser.add_argument("--root", type=int, default=0)
    graph_parser.add_argument("--scan-id")
    graph_parser.add_argument("--limit", type=int, default=10000)
    readiness_parser = sub.add_parser("extraction-readiness", help="bounded metadata-only extraction candidates")
    readiness_parser.add_argument("path", type=Path)
    readiness_parser.add_argument("--root", type=int, default=0)
    readiness_parser.add_argument("--scan-id")
    readiness_parser.add_argument("--limit", type=int, default=extraction_batch.MAX_READINESS_FILES)
    queue_parser = sub.add_parser("review-queue", help="bounded historical document review queue")
    queue_parser.add_argument("path", type=Path)
    queue_parser.add_argument("--root", type=int, default=0)
    queue_parser.add_argument("--scan-id")
    queue_parser.add_argument("--parent", default=".", help="observed relative directory (default: source root)")
    queue_parser.add_argument("--filter", choices=sorted(review_queue.FILTERS), default="all")
    queue_parser.add_argument("--tag", choices=sorted(review_queue.TAG_CODES))
    queue_parser.add_argument("--tag-state", choices=sorted(review_queue.TAG_STATES))
    queue_parser.add_argument("--file-limit", type=int, default=review_queue.MAX_FILES)
    queue_parser.add_argument("--limit", type=int, default=review_queue.MAX_RESULTS)
    collection_parser = sub.add_parser("collection-preview", help="blocked historical AI-collection assessment")
    collection_parser.add_argument("path", type=Path)
    collection_parser.add_argument("scan_id")
    collection_parser.add_argument("--scope-digest", required=True)
    collection_parser.add_argument("--purpose", required=True, choices=sorted(collections.PURPOSES))
    collection_parser.add_argument("--root", type=int, default=0)
    collection_parser.add_argument("--item", action="append", required=True)
    collection_parser.add_argument("--expected-preview")
    for command in ("extraction-batch-preview", "extraction-batch-start"):
        batch_parser = sub.add_parser(command)
        batch_parser.add_argument("path", type=Path)
        batch_parser.add_argument("scan_id")
        batch_parser.add_argument("--root", type=int, default=0)
        batch_parser.add_argument("--item", action="append", required=True)
        if command == "extraction-batch-start":
            batch_parser.add_argument("--approval-digest", required=True)
            batch_parser.add_argument("--confirm", action="store_true")
    for command in ("extraction-batch-status", "extraction-batch-step", "extraction-batch-cancel"):
        batch_parser = sub.add_parser(command)
        batch_parser.add_argument("path", type=Path)
        batch_parser.add_argument("batch_id")
        if command != "extraction-batch-status":
            batch_parser.add_argument("--confirm", action="store_true")
        if command == "extraction-batch-step":
            batch_parser.add_argument("--expected-ordinal", type=int)
    for command in ("evidence-record", "evidence", "sensitivity-review", "review-history", "dependencies"):
        evidence_parser = sub.add_parser(command)
        evidence_parser.add_argument("path", type=Path)
        evidence_parser.add_argument("item_id")
        evidence_parser.add_argument("--root", type=int, default=0)
        evidence_parser.add_argument("--scan-id")
        if command in {"evidence-record", "sensitivity-review"}:
            evidence_parser.add_argument("--confirm", action="store_true")
        if command == "sensitivity-review":
            evidence_parser.add_argument("evidence_digest")
            evidence_parser.add_argument("label", choices=["S2", "S3", "S4"])
            evidence_parser.add_argument("--tag", action="append", default=None, metavar="CODE=STATE")
            evidence_parser.add_argument("--clear-tags", action="store_true")
            evidence_parser.add_argument("--previous-review-id", type=int)
        if command == "review-history":
            evidence_parser.add_argument("--evidence-digest")
            evidence_parser.add_argument("--after", type=int, default=0)
            evidence_parser.add_argument("--limit", type=int, default=50)
        if command == "dependencies":
            evidence_parser.add_argument("--direction", choices=["incoming", "outgoing"], default="incoming")
            evidence_parser.add_argument("--after", type=int, default=0)
            evidence_parser.add_argument("--limit", type=int, default=50)
    for command in ("versions", "version-designate", "version-compare"):
        version_parser = sub.add_parser(command)
        version_parser.add_argument("path", type=Path)
        version_parser.add_argument("item_id")
        version_parser.add_argument("--root", type=int, default=0)
        version_parser.add_argument("--scan-id")
        if command == "version-compare":
            version_parser.add_argument("other_item_id")
            version_parser.add_argument("family_digest")
            version_parser.add_argument("--confirm", action="store_true")
        if command == "version-designate":
            version_parser.add_argument("selected_item_id")
            version_parser.add_argument("approval_digest")
            version_parser.add_argument("--confirm", action="store_true")
    acl_parser = sub.add_parser("permissions")
    acl_parser.add_argument("path", type=Path)
    acl_parser.add_argument("--confirm-inspect", action="store_true")
    acl_parser.add_argument("--root", type=int, default=0)
    acl_parser.add_argument("--after", default="")
    acl_parser.add_argument("--limit", type=int, default=20)
    acl_parser.add_argument("--scan-id")
    duplicate_parser = sub.add_parser("duplicates")
    duplicate_parser.add_argument("path", type=Path)
    duplicate_parser.add_argument("--confirm-read", action="store_true")
    duplicate_parser.add_argument("--max-file-bytes", type=int, default=64 * 1024**2)
    duplicate_parser.add_argument("--max-read-bytes", type=int, default=256 * 1024**2)
    duplicate_parser.add_argument("--max-groups", type=int, default=1000)
    for command in ("context", "context-revise", "context-history", "ask"):
        context_parser = sub.add_parser(command)
        context_parser.add_argument("path", type=Path)
        context_parser.add_argument("--root", type=int, default=0)
        if command in {"context-revise", "context-history"}:
            context_parser.add_argument("key")
        if command == "context-revise":
            context_parser.add_argument("category", choices=["fact", "preference", "policy_note", "hypothesis"])
            context_parser.add_argument("statement")
            context_parser.add_argument("provenance")
            context_parser.add_argument("--expected-scope", required=True)
            context_parser.add_argument("--previous-id", type=int)
            context_parser.add_argument("--withdrawn", action="store_true")
            context_parser.add_argument("--confirm", action="store_true")
        if command == "context-history":
            context_parser.add_argument("--after", type=int, default=0)
            context_parser.add_argument("--limit", type=int, default=20)
        if command == "ask":
            context_parser.add_argument("question")
            context_parser.add_argument("--scan-id")
            context_parser.add_argument("--format", choices=FORMATS,
                                        help="Optional bounded presentation; default is the existing raw answer")
    for command in ("context-reentry-preview", "context-reentry-approve"):
        reentry_parser = sub.add_parser(command)
        reentry_parser.add_argument("path", type=Path)
        reentry_parser.add_argument("key")
        reentry_parser.add_argument("category", choices=["fact", "preference", "policy_note", "hypothesis"])
        reentry_parser.add_argument("statement")
        reentry_parser.add_argument("provenance")
        reentry_parser.add_argument("--root", type=int, default=0)
        reentry_parser.add_argument("--expected-scope", required=True)
        if command == "context-reentry-approve":
            reentry_parser.add_argument("--approval-digest", required=True)
            reentry_parser.add_argument("--confirm", action="store_true")
    for command in ("taxonomy-preview", "taxonomy-confirm"):
        taxonomy_parser = sub.add_parser(command)
        taxonomy_parser.add_argument("path", type=Path)
        taxonomy_parser.add_argument("--root", type=int, default=0)
        taxonomy_parser.add_argument("--scan-id")
        taxonomy_parser.add_argument("--rule", action="append", required=True,
                                     metavar="EXTENSION=CATEGORY")
        if command == "taxonomy-confirm":
            taxonomy_parser.add_argument("--preview-digest", required=True)
            taxonomy_parser.add_argument("--confirm", action="store_true")
    for command in ("plan-preview", "plan-save", "plan-current"):
        plan_parser = sub.add_parser(command)
        plan_parser.add_argument("path", type=Path)
        plan_parser.add_argument("--root", type=int, default=0)
        if command != "plan-current":
            plan_parser.add_argument("--expected-scope", required=True)
            plan_parser.add_argument("--scan-id")
            plan_parser.add_argument("--revision-id", type=int)
            plan_parser.add_argument("--previous-id", type=int)
            plan_parser.add_argument("--exclude", action="append", default=[], metavar="ITEM_ID")
            plan_parser.add_argument("--rename", action="append", default=[], metavar="ITEM_ID=FILENAME")
            plan_parser.add_argument("--destination", action="append", default=[], metavar="ITEM_ID=EXISTING_DIRECTORY")
            mode = plan_parser.add_mutually_exclusive_group(required=True)
            mode.add_argument("--target", action="append", default=[],
                              metavar="CATEGORY=EXISTING_DIRECTORY")
            mode.add_argument("--move", action="append", metavar="ITEM_ID=TARGET_PATH")
            plan_parser.add_argument("--version-keep", metavar="ITEM_ID")
            plan_parser.add_argument("--version-designation", type=int, metavar="ID")
            plan_parser.add_argument("--version-family-digest", metavar="DIGEST")
            plan_parser.add_argument("--duplicate-keep", metavar="ITEM_ID")
            plan_parser.add_argument("--confirm-duplicate-read", action="store_true")
        if command == "plan-save":
            plan_parser.add_argument("--revision-digest", required=True)
            plan_parser.add_argument("--confirm", action="store_true")
    for command in ("plan-tree", "plan-preflight"):
        inspection = sub.add_parser(command)
        inspection.add_argument("path", type=Path)
        inspection.add_argument("--root", type=int, default=0)
        inspection.add_argument("--revision-digest", required=True)
        if command == "plan-tree":
            inspection.add_argument("--parent", default=".")
            inspection.add_argument("--offset", type=int, default=0)
            inspection.add_argument("--limit", type=int, default=50)
            inspection.add_argument("--term")
        else:
            inspection.add_argument("--confirm-inspect", action="store_true")
    placement_parser = sub.add_parser("placement-preview")
    placement_parser.add_argument("path", type=Path)
    placement_parser.add_argument("--root", type=int, default=0)
    placement_parser.add_argument("--expected-scope", required=True)
    placement_parser.add_argument("--scan-id")
    placement_parser.add_argument("--revision-id", type=int)
    placement_parser.add_argument("--target", action="append", required=True,
                                  metavar="CATEGORY=EXISTING_DIRECTORY")
    manual_parser = sub.add_parser("manual-placement-preview",
                                   help="preview selected historical file moves without taxonomy")
    manual_parser.add_argument("path", type=Path)
    manual_parser.add_argument("--root", type=int, default=0)
    manual_parser.add_argument("--expected-scope", required=True)
    manual_parser.add_argument("--scan-id")
    manual_parser.add_argument("--move", action="append", required=True,
                               metavar="ITEM_ID=TARGET_PATH")
    naming_parser = sub.add_parser("naming-assess")
    naming_parser.add_argument("path", type=Path)
    naming_parser.add_argument("--root", type=int, default=0)
    naming_parser.add_argument("--scan-id")
    naming_parser.add_argument("--revision-id", type=int)
    for command in ("taxonomy-current", "taxonomy-history",
                    "taxonomy-revision-preview", "taxonomy-revision-approve"):
        revision_parser = sub.add_parser(command)
        revision_parser.add_argument("path", type=Path)
        revision_parser.add_argument("--root", type=int, default=0)
        if command in {"taxonomy-revision-preview", "taxonomy-revision-approve"}:
            revision_parser.add_argument("--rule", action="append", default=[],
                                         metavar="EXTENSION=CATEGORY")
            revision_parser.add_argument("--naming", action="append", default=[],
                                         choices=taxonomy.NAMING_PATTERNS)
            revision_parser.add_argument("--withdrawn", action="store_true")
        if command == "taxonomy-revision-approve":
            revision_parser.add_argument("--approval-digest", required=True)
            revision_parser.add_argument("--confirm", action="store_true")
        if command == "taxonomy-history":
            revision_parser.add_argument("--after", type=int, default=0)
            revision_parser.add_argument("--limit", type=int, default=taxonomy.MAX_HISTORY)
    retention_parser = sub.add_parser("state-retention-preview")
    retention_parser.add_argument("path", type=Path)
    retention_parser.add_argument("scan_id")
    for command in ("state-backup", "state-verify", "state-stage", "state-rehearse"):
        recovery_parser = sub.add_parser(command)
        recovery_parser.add_argument("path", type=Path)
        recovery_parser.add_argument("directory", type=Path)
        if command in {"state-stage", "state-rehearse"}:
            recovery_parser.add_argument("destination", type=Path)
            recovery_parser.add_argument("manifest_sha256")
        if command != "state-verify":
            recovery_parser.add_argument("--confirm", action="store_true")
    server_parser = sub.add_parser("serve")
    server_parser.add_argument("path", type=Path)
    server_parser.add_argument("--port", type=int, default=8765)
    server_parser.add_argument("--prompt-token", "--generate-token", dest="generate_token", action="store_true",
                               help="Request a fresh token through hidden input; --generate-token is a legacy alias")
    demo_server = sub.add_parser("serve-demo", help="create a fresh fictional MVP demo and start local audit")
    demo_server.add_argument("path", type=Path, help="new demo workspace; never overwrite")
    demo_server.add_argument("--port", type=int, default=8765)
    setup_parser = sub.add_parser("serve-setup")
    setup_parser.add_argument("path", type=Path)
    setup_parser.add_argument("--root", type=Path, action="append", required=True)
    setup_parser.add_argument("--max-depth", type=int, default=64)
    setup_parser.add_argument("--max-entries", type=int, default=100000)
    setup_parser.add_argument("--port", type=int, default=8766)
    setup_parser.add_argument("--prompt-token", "--generate-token", dest="generate_token", action="store_true",
                              help="Request a separate setup token through hidden input; --generate-token is a legacy alias")
    args = parser.parse_args(argv)
    try:
        if args.command == "serve-setup":
            try:
                from .setup_server import serve_setup
            except ImportError as exc:
                raise AuditError("install_server_extra") from exc
            serve_setup(args.path, args.root, args.port, max_depth=args.max_depth, max_entries=args.max_entries,
                        generate_token=args.generate_token)
            return 0
        if args.command == "serve-demo":
            try:
                from .server import serve_demo
            except ImportError as exc:
                raise AuditError("install_server_extra") from exc
            serve_demo(args.path, args.port)
            return 0
        if args.command == "serve":
            try:
                from .server import serve
            except ImportError as exc:
                raise AuditError("install_server_extra") from exc
            serve(args.path, args.port, generate_token=args.generate_token)
            return 0
        if args.command in {"init", "demo"}:
            restricted = getattr(args, "representative_restricted", False)
            result = initialize(args.path, synthetic=args.command == "demo",
                                representative=getattr(args, "representative", False) or restricted,
                                restricted=restricted,
                                materialization=getattr(args, "materialization", False))
        elif args.command == "hybrid-rehearsal":
            result = hybrid_gateway.rehearsal(args.budget_units, args.consent_digest, confirmed=args.confirm)
        elif args.command == "local-rehearsal":
            if args.recover:
                result = local_rehearsal.recover(args.path, args.scenario_digest, confirmed=args.confirm)
            elif args.confirm or args.scenario_digest is not None:
                result = local_rehearsal.run(args.path, args.scenario_digest, confirmed=args.confirm)
            else:
                result = local_rehearsal.preview(args.path)
        elif args.command == "generated-local-check":
            result = local_namespace.check()
        elif args.command == "generated-move-preview":
            result = local_rehearsal.preview_selection(args.source, args.target)
        elif args.command == "source-preview":
            result = source_preview(args.path, args.root, max_depth=args.max_depth, max_entries=args.max_entries)
        elif args.command == "source-create":
            result = source_create(args.path, args.root, args.selection_digest, confirmed=args.confirm,
                                   max_depth=args.max_depth, max_entries=args.max_entries)
        else:
            config = load_config(args.path)
            if args.command == "check":
                result = {
                    "status": "valid", "root_count": len(config.roots),
                    "capabilities": asdict(Capabilities()),
                    "extraction": extraction_capabilities(),
                    "sensitivity_review": review_capabilities(),
                    "change_sources": change_capabilities(),
                    "hybrid": hybrid_gateway.capabilities(),
                    "enterprise": enterprise.capabilities(),
                    "ai_collections": collections.capabilities(),
                    "scope_digest": config.scope_digest,
                }
            elif args.command == "collection-preview":
                result = collections.preview(config, args.item, purpose=args.purpose,
                                             expected_scope=args.scope_digest, scan_id=args.scan_id,
                                             root_index=args.root, expected_preview=args.expected_preview)
            elif args.command == "scoped-report":
                result = scoped_report(config, args.root, scan_id=args.scan_id, parent=args.parent)
            elif args.command == "issues":
                result = issues(config, args.root, scan_id=args.scan_id, parent=args.parent,
                                after=args.after, limit=args.limit, category=args.category)
            elif args.command == "change-status":
                result = refresh_status(config)
            elif args.command == "inspect-changes":
                result = inspect_changes(config, args.baseline, args.item, root_index=args.root,
                                         confirmed=args.confirm)
            elif args.command == "source-status":
                result = source_status(config, scan_id=args.scan_id)
            elif args.command == "state-backup":
                result = backup(config, args.directory, confirmed=args.confirm)
            elif args.command == "state-verify":
                result = verify(config, args.directory)
            elif args.command == "state-stage":
                result = stage(config, args.directory, args.destination, args.manifest_sha256,
                               confirmed=args.confirm)
            elif args.command == "state-retention-preview":
                result = retention_preview(config, args.scan_id)
            elif args.command == "state-rehearse":
                result = rehearse(config, args.directory, args.destination, args.manifest_sha256,
                                  confirmed=args.confirm)
            elif args.command == "context":
                result = organization_current(config, root_index=args.root)
            elif args.command == "context-revise":
                result = organization_revise(config, args.key, args.category, args.statement, args.provenance,
                                             root_index=args.root, expected_scope=args.expected_scope,
                                             previous_id=args.previous_id, withdrawn=args.withdrawn,
                                             confirmed=args.confirm)
            elif args.command == "context-reentry-preview":
                result = preview_reentry(config, args.key, args.category, args.statement, args.provenance,
                                         root_index=args.root, expected_scope=args.expected_scope)
            elif args.command == "context-reentry-approve":
                result = approve_reentry(config, args.key, args.category, args.statement, args.provenance,
                                         args.approval_digest, root_index=args.root,
                                         expected_scope=args.expected_scope, confirmed=args.confirm)
            elif args.command == "context-history":
                result = organization_history(config, args.key, root_index=args.root,
                                              after=args.after, limit=args.limit)
            elif args.command == "ask":
                if args.format is None:
                    result = ask(config, args.question, root_index=args.root, scan_id=args.scan_id)
                else:
                    result = ask_structured(config, args.question, format_name=args.format,
                                            root_index=args.root, scan_id=args.scan_id)
            elif args.command == "taxonomy-preview":
                result = taxonomy_preview(config, args.rule, root_index=args.root, scan_id=args.scan_id)
            elif args.command == "taxonomy-confirm":
                result = taxonomy_confirm(config, args.rule, args.preview_digest,
                                          root_index=args.root, scan_id=args.scan_id,
                                          confirmed=args.confirm)
            elif args.command == "plan-preview":
                result = plans.preview(config, args.target, expected_scope=args.expected_scope,
                                       root_index=args.root, scan_id=args.scan_id,
                                       revision_id=args.revision_id, previous_id=args.previous_id,
                                       excluded_item_ids=args.exclude, renames=args.rename,
                                       destinations=args.destination, manual_moves=args.move,
                                       version_retirement=_version_retirement_args(args),
                                       duplicate_keep_item_id=args.duplicate_keep,
                                       confirm_duplicate_read=args.confirm_duplicate_read)
            elif args.command == "plan-save":
                result = plans.save(config, args.target, args.revision_digest, expected_scope=args.expected_scope,
                                    root_index=args.root, scan_id=args.scan_id,
                                    revision_id=args.revision_id, previous_id=args.previous_id,
                                    confirmed=args.confirm, excluded_item_ids=args.exclude, renames=args.rename,
                                    destinations=args.destination, manual_moves=args.move,
                                       version_retirement=_version_retirement_args(args),
                                       duplicate_keep_item_id=args.duplicate_keep,
                                       confirm_duplicate_read=args.confirm_duplicate_read)
            elif args.command == "plan-current":
                result = plans.current(config, root_index=args.root)
            elif args.command == "plan-tree":
                result = plans.tree(config, args.revision_digest, root_index=args.root,
                                    parent=args.parent, offset=args.offset, limit=args.limit, term=args.term)
            elif args.command == "plan-preflight":
                result = plans.preflight(config, args.revision_digest, root_index=args.root,
                                         confirmed=args.confirm_inspect)
            elif args.command == "placement-preview":
                result = placement.preview(config, args.target, root_index=args.root,
                                           expected_scope=args.expected_scope, scan_id=args.scan_id,
                                           revision_id=args.revision_id)
            elif args.command == "manual-placement-preview":
                result = placement.manual_preview(config, args.move, root_index=args.root,
                                                  expected_scope=args.expected_scope,
                                                  scan_id=args.scan_id)
            elif args.command == "naming-assess":
                result = taxonomy.assess_naming(config, root_index=args.root,
                                                scan_id=args.scan_id, revision_id=args.revision_id)
            elif args.command == "taxonomy-current":
                result = taxonomy.current_revision(config, root_index=args.root)
            elif args.command == "taxonomy-history":
                result = taxonomy.history(config, root_index=args.root, after=args.after, limit=args.limit)
            elif args.command == "taxonomy-revision-preview":
                result = taxonomy.preview_revision(config, args.rule, args.naming,
                                                   root_index=args.root, withdrawn=args.withdrawn)
            elif args.command == "taxonomy-revision-approve":
                result = taxonomy.approve_revision(config, args.rule, args.naming, args.approval_digest,
                                                   root_index=args.root, withdrawn=args.withdrawn,
                                                   confirmed=args.confirm)
            elif args.command == "scan":
                result = scan(config)
            elif args.command == "scan-start":
                result = start_job(config)
            elif args.command == "scan-jobs":
                result = list_jobs(config)
            elif args.command == "scan-step":
                result = step_job(config, args.scan_id, batch_size=args.batch_size)
            elif args.command == "scan-events":
                result = job_events(config, args.scan_id, after=args.after, limit=args.limit)
            elif args.command == "scan-status":
                result = job_status(config, args.scan_id)
            elif args.command == "scan-cancel":
                result = cancel_job(config, args.scan_id)
            elif args.command in {"tree", "search"}:
                result = page(
                    config, args.root, parent=getattr(args, "parent", "."),
                    term=getattr(args, "term", None), after=args.after,
                    limit=args.limit, scan_id=args.scan_id,
                )
            elif args.command == "policies":
                result = describe(config)
            elif args.command == "policy-preview":
                rule = {"operation": args.operation, "kind": args.kind, "pattern": args.pattern}
                if args.root is not None:
                    rule["root_index"] = args.root
                result = preview(config, rule)
            elif args.command == "history":
                result = history(config, limit=args.limit)
            elif args.command == "compare-materialize":
                result = materialize(config, args.base_id, args.target_id, root_index=args.root,
                                     confirmed=args.confirm)
            elif args.command == "compare":
                result = compare(
                    config, args.base_id, args.target_id, root_index=args.root,
                    after=args.after, limit=args.limit,
                )
            elif args.command == "extract":
                result = extract(
                    config, args.item_id, root_index=args.root, scan_id=args.scan_id,
                    confirm_read=args.confirm_read, max_file_bytes=args.max_file_bytes,
                )
            elif args.command == "extraction-batches":
                result = extraction_batch.list_batches(config, root_index=args.root)
            elif args.command == "graph-coverage":
                result = graph_coverage(config, root_index=args.root, scan_id=args.scan_id, limit=args.limit)
            elif args.command == "extraction-readiness":
                result = extraction_batch.readiness(config, root_index=args.root,
                                                    scan_id=args.scan_id, limit=args.limit)
            elif args.command == "review-queue":
                result = review_queue.query(config, root_index=args.root, scan_id=args.scan_id,
                                            parent=args.parent,
                                            filter_by=args.filter, tag=args.tag, tag_state=args.tag_state,
                                            file_limit=args.file_limit, limit=args.limit)
            elif args.command == "extraction-batch-preview":
                result = extraction_batch.preview(config, args.scan_id, args.item, root_index=args.root)
            elif args.command == "extraction-batch-start":
                result = extraction_batch.start(config, args.scan_id, args.item, args.approval_digest,
                                                root_index=args.root, confirmed=args.confirm)
            elif args.command == "extraction-batch-status":
                result = extraction_batch.status(config, args.batch_id)
            elif args.command == "extraction-batch-step":
                result = extraction_batch.step(config, args.batch_id, confirmed=args.confirm,
                                               expected_ordinal=args.expected_ordinal)
            elif args.command == "extraction-batch-cancel":
                result = extraction_batch.cancel(config, args.batch_id, confirmed=args.confirm)
            elif args.command == "evidence-record":
                result = record(config, args.item_id, root_index=args.root, scan_id=args.scan_id,
                                confirmed=args.confirm)
            elif args.command == "evidence":
                result = get_evidence(config, args.item_id, root_index=args.root, scan_id=args.scan_id)
            elif args.command == "sensitivity-review":
                if args.clear_tags and args.tag:
                    raise AuditError("invalid_review_tags")
                tags = {} if args.clear_tags or args.tag is not None else None
                for tag in args.tag or []:
                    code, separator, state = tag.partition("=")
                    if not separator or code in tags:
                        raise AuditError("invalid_review_tags")
                    tags[code] = state
                result = review(config, args.item_id, args.evidence_digest, args.label,
                                root_index=args.root, scan_id=args.scan_id, confirmed=args.confirm,
                                tags=tags, previous_review_id=args.previous_review_id)
            elif args.command == "review-history":
                result = review_history(config, args.item_id, root_index=args.root,
                                        scan_id=args.scan_id, evidence_digest=args.evidence_digest,
                                        after=args.after, limit=args.limit)
            elif args.command == "dependencies":
                result = dependencies(config, args.item_id, root_index=args.root, scan_id=args.scan_id,
                                      direction=args.direction, after=args.after, limit=args.limit)
            elif args.command == "versions":
                result = candidates(config, args.item_id, root_index=args.root, scan_id=args.scan_id)
            elif args.command == "version-compare":
                result = compare_content(config, args.item_id, args.other_item_id, args.family_digest,
                                         root_index=args.root, scan_id=args.scan_id, confirmed=args.confirm)
            elif args.command == "version-designate":
                result = designate(config, args.item_id, args.selected_item_id, args.approval_digest,
                                   root_index=args.root, scan_id=args.scan_id, confirmed=args.confirm)
            elif args.command == "permissions":
                result = permissions(
                    config, confirm_inspect=args.confirm_inspect, root_index=args.root,
                    after=args.after, limit=args.limit, scan_id=args.scan_id,
                )
            elif args.command == "duplicates":
                result = duplicates(
                    config, confirm_read=args.confirm_read,
                    max_file_bytes=args.max_file_bytes,
                    max_read_bytes=args.max_read_bytes, max_groups=args.max_groups,
                )
            else:
                result = report(config)
        print(json.dumps(result, ensure_ascii=True, sort_keys=True))
        return 3 if result.get("status") == "partial" else 0
    except AuditError as exc:
        category = str(exc)
    except FileExistsError:
        category = "destination_exists"
    except tomllib.TOMLDecodeError:
        category = "invalid_toml"
    except (OSError, sqlite3.Error, UnicodeError, ValueError):
        category = "operation_failed"
    print(json.dumps({"status": "error", "category": category}), file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

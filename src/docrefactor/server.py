"""Authenticated, single-operator loopback audit interface.

Not a multi-user or LAN deployment. No source mutation endpoints, egress,
arbitrary SQL, filesystem browsing, external assets or model calls.
"""

from __future__ import annotations

import hmac
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from starlette.types import ASGIApp

from .core import AuditError, Config, load_config
from .startup import display_generated_token, startup_token
from .demo import initialize
from .duplicates import duplicates
from .extraction import extract, extraction_capabilities
from . import extraction_batch, taxonomy, plans, review_queue
from .evidence import dependencies, get_evidence, record, review, review_history, review_capabilities, graph_coverage
from .versions import candidates, compare_content, designate
from .inventory import report, scan
from .diagnostics import issues, scoped_report
from .jobs import MAX_BATCH, cancel_job, job_events, job_status, list_jobs, start_job, step_job
from .query import page
from .policy import approve, describe, preview
from .permissions import permissions
from .reconcile import compare, history, materialize
from .sources import status as source_status
from .change_source import refresh_status, capabilities as change_capabilities
from .organization import current as organization_current, revise as organization_revise, history as organization_history
from .organization import preview_reentry, approve_reentry
from .conversation import ask
from .structured_results import ask_structured

from .http_security import COOKIE, MAX_BODY, SESSION_SECONDS, SECURITY_HEADERS, LocalGuard, Sessions
from .api_models import (
    Login,
    StepRequest,
    PolicyPreviewRequest,
    PolicyApprovalRequest,
    ExtractionRequest,
    MaterializeDeltaRequest,
    ContextRevisionRequest, ContextReentryPreviewRequest, ContextReentryApprovalRequest,
    AskRequest,
    TaxonomyPreviewRequest, TaxonomyApprovalRequest, PlanPreviewRequest, PlanSaveRequest, PlanInspectionRequest,
    EvidenceRequest,
    SensitivityReviewRequest,
    VersionComparisonRequest,
    VersionDesignationRequest,
    PermissionRequest,
    DuplicateRequest,
    BatchPreviewRequest, BatchStartRequest, BatchStepRequest, BatchCancelRequest,
)


def create_app(config_path: Path, token: str, port: int = 8765) -> ASGIApp:
    if not 1024 <= port <= 65535:
        raise AuditError("invalid_port")
    config_path = config_path.absolute()
    load_config(config_path)
    sessions = Sessions(token)
    taxonomy_key = secrets.token_bytes(32)
    context_reentry_key = secrets.token_bytes(32)
    plan_key = secrets.token_bytes(32)
    analysis_lock = threading.Lock()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def config() -> Config:
        return load_config(config_path)

    @contextmanager
    def analysis() -> Iterator[None]:
        if not analysis_lock.acquire(blocking=False):
            raise HTTPException(409, "analysis_busy")
        try:
            yield
        finally:
            analysis_lock.release()

    @app.exception_handler(AuditError)
    async def audit_error(_: Request, error: AuditError) -> JSONResponse:
        return JSONResponse({"error": str(error)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"error": "invalid_request"}, status_code=422)

    @app.exception_handler(OSError)
    @app.exception_handler(sqlite3.Error)
    @app.exception_handler(ValueError)
    async def operational_error(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"error": "operation_failed"}, status_code=409)

    @app.get("/")
    def index() -> Response:
        return Response(files("docrefactor").joinpath("web/index.html").read_bytes(),
                        media_type="text/html")

    @app.get("/assets/{name}")
    def asset(name: str) -> Response:
        allowed = {"app.js": "text/javascript", "translations.js": "text/javascript",
                   "organization-ui.js": "text/javascript", "evidence-ui.js": "text/javascript",
                   "versions-ui.js": "text/javascript", "diagnostics-ui.js": "text/javascript",
                   "batch-ui.js": "text/javascript", "taxonomy-ui.js": "text/javascript", "plan-ui.js": "text/javascript",
                   "style.css": "text/css"}
        if name not in allowed:
            raise HTTPException(404)
        return Response(files("docrefactor").joinpath("web", name).read_bytes(),
                        media_type=allowed[name])

    @app.post("/api/session")
    def login(body: Login) -> JSONResponse:
        session, csrf = sessions.login(body.token)
        response = JSONResponse({"csrf": csrf})
        response.set_cookie(
            COOKIE, session, httponly=True, samesite="strict", secure=False,
            max_age=SESSION_SECONDS, path="/api",
        )
        return response

    @app.get("/api/session")
    def session(request: Request) -> dict[str, str]:
        return {"csrf": sessions.authenticate(request)}

    @app.post("/api/logout")
    def logout(request: Request) -> JSONResponse:
        sessions.authenticate(request, write=True)
        sessions.logout(request)
        response = JSONResponse({"status": "logged_out"})
        response.delete_cookie(COOKIE, path="/api", httponly=True, samesite="strict")
        return response

    @app.get("/api/config")
    def configuration(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        cfg = config()
        return {
            "roots": [{"index": n, "name": root.name or f"Root {n + 1}"}
                      for n, root in enumerate(cfg.roots)],
            "restriction_count": len(cfg.restrictions),
            "extraction": extraction_capabilities(cfg),
            "sensitivity_review": review_capabilities(),
            "change_sources": change_capabilities(),
            "cloud_enabled": False, "source_writes_enabled": False,
        }

    @app.get("/api/sources/status")
    def sources_status(request: Request, scan_id: str | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        return source_status(config(), scan_id=scan_id)

    @app.get("/api/changes/status")
    def change_status(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return refresh_status(config())

    @app.get("/api/context")
    def get_context(request: Request, root: int = 0) -> dict[str, object]:
        sessions.authenticate(request)
        return organization_current(config(), root_index=root)

    @app.post("/api/context/revise")
    def revise_context(body: ContextRevisionRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return organization_revise(
                config(), body.key, body.category, body.statement, body.provenance,
                root_index=body.root, expected_scope=body.expected_scope,
                previous_id=body.previous_id, withdrawn=body.withdrawn, confirmed=body.confirmed,
            )

    def context_reentry_binding(csrf: str, digest: str) -> str:
        message = b"context-reentry-v1:" + csrf.encode("ascii") + b":" + digest.encode("ascii")
        return hmac.digest(context_reentry_key, message, "sha256").hex()

    @app.post("/api/context/reentry/preview")
    def context_reentry_preview(body: ContextReentryPreviewRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            proposal = preview_reentry(config(), body.key, body.category, body.statement, body.provenance,
                                       root_index=body.root, expected_scope=body.expected_scope)
            return {**proposal, "session_binding": context_reentry_binding(csrf, str(proposal["approval_digest"]))}

    @app.post("/api/context/reentry/approve")
    def context_reentry_approval(body: ContextReentryApprovalRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            if not hmac.compare_digest(body.session_binding, context_reentry_binding(csrf, body.approval_digest)):
                raise AuditError("stale_context_reentry_session")
            return approve_reentry(config(), body.key, body.category, body.statement, body.provenance,
                                   body.approval_digest, root_index=body.root,
                                   expected_scope=body.expected_scope, confirmed=body.confirmed)

    @app.get("/api/context/history")
    def context_history(request: Request, key: str, root: int = 0,
                        after: int = 0, limit: int = 20) -> dict[str, object]:
        sessions.authenticate(request)
        return organization_history(config(), key, root_index=root, after=after, limit=limit)

    def taxonomy_binding(csrf: str, digest: str) -> str:
        # The session secret is server-derived, not a caller-declared identity.
        message = b"taxonomy-revision-v1:" + csrf.encode("ascii") + b":" + digest.encode("ascii")
        return hmac.digest(taxonomy_key, message, "sha256").hex()

    @app.get("/api/taxonomy/current")
    def taxonomy_current(request: Request, root: int = 0) -> dict[str, object]:
        sessions.authenticate(request)
        return taxonomy.current_revision(config(), root_index=root)

    @app.get("/api/taxonomy/naming-assessment")
    def taxonomy_naming_assessment(request: Request, root: int = 0,
                                   scan_id: str | None = None,
                                   revision_id: int | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        with analysis():
            return taxonomy.assess_naming(config(), root_index=root, scan_id=scan_id,
                                          revision_id=revision_id)

    @app.get("/api/taxonomy/history")
    def taxonomy_history(request: Request, root: int = 0, after: int = 0,
                         limit: int = taxonomy.MAX_HISTORY) -> dict[str, object]:
        sessions.authenticate(request)
        return taxonomy.history(config(), root_index=root, after=after, limit=limit)

    @app.post("/api/taxonomy/preview")
    def taxonomy_proposal(body: TaxonomyPreviewRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            proposal = taxonomy.preview_revision(config(), body.rules, body.naming,
                                                 root_index=body.root, withdrawn=body.withdrawn)
            return {**proposal, "session_binding": taxonomy_binding(csrf, str(proposal["approval_digest"]))}

    @app.post("/api/taxonomy/approve")
    def taxonomy_approval(body: TaxonomyApprovalRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            if not hmac.compare_digest(body.session_binding, taxonomy_binding(csrf, body.approval_digest)):
                raise AuditError("stale_taxonomy_session")
            return taxonomy.approve_revision(
                config(), body.rules, body.naming, body.approval_digest,
                root_index=body.root, withdrawn=body.withdrawn, confirmed=body.confirmed,
            )

    def plan_binding(csrf: str, digest: str) -> str:
        message = b"blocked-plan-v1:" + csrf.encode("ascii") + b":" + digest.encode("ascii")
        return hmac.digest(plan_key, message, "sha256").hex()

    @app.get("/api/plans/current")
    def plan_current(request: Request, root: int = 0) -> dict[str, object]:
        sessions.authenticate(request)
        with analysis():
            return plans.current(config(), root_index=root)

    @app.post("/api/plans/preview")
    def plan_preview(body: PlanPreviewRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            proposal = plans.preview(config(), body.targets, expected_scope=body.expected_scope,
                                     root_index=body.root, scan_id=body.scan_id,
                                     revision_id=body.revision_id, previous_id=body.previous_id,
                                     excluded_item_ids=body.excluded_item_ids, renames=body.renames,
                                     destinations=body.destinations, manual_moves=body.manual_moves,
                                     version_retirement=(body.version_retirement.model_dump()
                                                         if body.version_retirement is not None else None),
                                     duplicate_keep_item_id=body.duplicate_keep_item_id,
                                     confirm_duplicate_read=body.confirm_duplicate_read)
            return {**proposal, "session_binding": plan_binding(csrf, proposal["revision_digest"])}

    @app.post("/api/plans/save")
    def plan_save(body: PlanSaveRequest, request: Request) -> dict[str, object]:
        csrf = sessions.authenticate(request, write=True)
        with analysis():
            if not hmac.compare_digest(body.session_binding, plan_binding(csrf, body.revision_digest)):
                raise AuditError("stale_plan_session")
            return plans.save(config(), body.targets, body.revision_digest, expected_scope=body.expected_scope,
                              root_index=body.root, scan_id=body.scan_id, revision_id=body.revision_id,
                              previous_id=body.previous_id, confirmed=body.confirmed,
                              excluded_item_ids=body.excluded_item_ids, renames=body.renames,
                              destinations=body.destinations, manual_moves=body.manual_moves,
                                     version_retirement=(body.version_retirement.model_dump()
                                                         if body.version_retirement is not None else None),
                                     duplicate_keep_item_id=body.duplicate_keep_item_id,
                                     confirm_duplicate_read=body.confirm_duplicate_read)

    @app.get("/api/plans/tree")
    def plan_tree(request: Request, revision_digest: str, root: int = 0,
                  parent: str = ".", offset: int = 0, limit: int = 50,
                  term: str | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        with analysis():
            return plans.tree(config(), revision_digest, root_index=root, parent=parent,
                              offset=offset, limit=limit, term=term)

    @app.post("/api/plans/preflight")
    def plan_preflight(body: PlanInspectionRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return plans.preflight(config(), body.revision_digest, root_index=body.root,
                                   confirmed=body.confirmed)

    @app.post("/api/ask")
    def ask_inventory(body: AskRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            if body.format is None:
                return ask(config(), body.question, root_index=body.root, scan_id=body.scan_id)
            return ask_structured(config(), body.question, format_name=body.format,
                                  root_index=body.root, scan_id=body.scan_id)

    @app.get("/api/report")
    def get_report(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        current = config()
        try:
            current.state.lstat()
        except FileNotFoundError:
            if current.managed_revision:
                raise AuditError("stale_policy_revision")
            raise AuditError("no_scan_for_current_scope")
        return report(current)

    @app.get("/api/scoped-report")
    def inventory_scoped_report(request: Request, root: int = 0, scan_id: str | None = None,
                                parent: str = ".") -> dict[str, object]:
        sessions.authenticate(request)
        return scoped_report(config(), root, scan_id=scan_id, parent=parent)

    @app.get("/api/issues")
    def inventory_issues(request: Request, root: int = 0, scan_id: str | None = None,
                         parent: str = ".", after: int = 0, limit: int = 50,
                         category: str | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        return issues(config(), root, scan_id=scan_id, parent=parent, after=after,
                      limit=limit, category=category)

    @app.get("/api/tree")
    def tree(
        request: Request, root: int = 0, parent: str = ".", after: str = "",
        limit: int = 100, scan_id: str | None = None, summaries: bool = False,
    ) -> dict[str, object]:
        sessions.authenticate(request)
        return page(config(), root, parent=parent, after=after, limit=limit, scan_id=scan_id, summaries=summaries)

    @app.get("/api/search")
    def search(
        request: Request, term: str, root: int = 0, after: str = "",
        limit: int = 100, scan_id: str | None = None, summaries: bool = False,
    ) -> dict[str, object]:
        sessions.authenticate(request)
        return page(config(), root, term=term, after=after, limit=limit, scan_id=scan_id, summaries=summaries)

    @app.get("/api/jobs")
    def jobs(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return list_jobs(config())

    @app.get("/api/jobs/{scan_id}/events")
    def get_job_events(scan_id: str, request: Request, after: int = 0,
                       limit: int = 50) -> dict[str, object]:
        sessions.authenticate(request)
        return job_events(config(), scan_id, after=after, limit=limit)

    @app.get("/api/jobs/{scan_id}")
    def get_job(scan_id: str, request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return job_status(config(), scan_id)

    @app.post("/api/jobs/start")
    def create_job(request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return start_job(config())

    @app.post("/api/jobs/{scan_id}/step")
    def advance_job(
        scan_id: str, body: StepRequest, request: Request,
    ) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return step_job(config(), scan_id, batch_size=body.batch_size)

    @app.post("/api/jobs/{scan_id}/cancel")
    def stop_job(scan_id: str, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return cancel_job(config(), scan_id)

    @app.get("/api/policies")
    def get_policies(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return describe(config())

    @app.post("/api/policies/preview")
    def preview_policy(body: PolicyPreviewRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        return preview(config(), body.model_dump(exclude_none=True))

    @app.post("/api/policies/approve")
    def approve_policy(body: PolicyApprovalRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return approve(
                config(), body.model_dump(exclude={"approval_digest", "confirmed"}, exclude_none=True),
                body.approval_digest, confirmed=body.confirmed,
            )

    @app.get("/api/history")
    def get_history(request: Request, limit: int = 100) -> dict[str, object]:
        sessions.authenticate(request)
        return history(config(), limit=limit)

    @app.post("/api/compare/materialize")
    def materialize_delta(body: MaterializeDeltaRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return materialize(config(), body.base_id, body.target_id, root_index=body.root,
                               confirmed=body.confirmed)

    @app.get("/api/compare")
    def compare_scans(
        request: Request, base_id: str, target_id: str, root: int = 0,
        after: str = "", limit: int = 100,
    ) -> dict[str, object]:
        sessions.authenticate(request)
        return compare(
            config(), base_id, target_id, root_index=root, after=after, limit=limit,
        )

    @app.post("/api/scan")
    def run_scan(request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return scan(config())

    @app.post("/api/extract")
    def extract_document(body: ExtractionRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return extract(
                config(), body.item_id, root_index=body.root, scan_id=body.scan_id,
                confirm_read=body.confirmed, max_file_bytes=body.max_file_bytes,
            )

    @app.get("/api/extraction-batches")
    def list_extraction_batches(request: Request, root: int = 0) -> dict[str, object]:
        sessions.authenticate(request)
        return extraction_batch.list_batches(config(), root_index=root)

    @app.post("/api/extraction-batches/preview")
    def preview_extraction_batch(body: BatchPreviewRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return extraction_batch.preview(config(), body.scan_id, body.items, root_index=body.root)

    @app.post("/api/extraction-batches/start")
    def start_extraction_batch(body: BatchStartRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return extraction_batch.start(config(), body.scan_id, body.items, body.approval_digest,
                                          root_index=body.root, confirmed=body.confirmed)

    @app.get("/api/extraction-batches/{batch_id}")
    def extraction_batch_status(batch_id: str, request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return extraction_batch.status(config(), batch_id)

    @app.post("/api/extraction-batches/{batch_id}/step")
    def extraction_batch_step(batch_id: str, body: BatchStepRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return extraction_batch.step(config(), batch_id, confirmed=body.confirmed,
                                         expected_ordinal=body.expected_ordinal)

    @app.post("/api/extraction-batches/{batch_id}/cancel")
    def extraction_batch_cancel(batch_id: str, body: BatchCancelRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return extraction_batch.cancel(config(), batch_id, confirmed=body.confirmed)

    @app.get("/api/graph-coverage")
    def reference_coverage(request: Request, root: int = 0, scan_id: str | None = None,
                           limit: int = 10_000) -> dict[str, object]:
        sessions.authenticate(request)
        return graph_coverage(config(), root_index=root, scan_id=scan_id, limit=limit)

    @app.get("/api/extraction-readiness")
    def extraction_readiness(request: Request, root: int = 0, scan_id: str | None = None,
                             limit: int = extraction_batch.MAX_READINESS_FILES) -> dict[str, object]:
        sessions.authenticate(request)
        return extraction_batch.readiness(config(), root_index=root, scan_id=scan_id, limit=limit)

    @app.get("/api/review-queue")
    def historical_review_queue(request: Request, root: int = 0, scan_id: str | None = None,
                                parent: str = ".", filter_by: str = "all", tag: str | None = None,
                                tag_state: str | None = None, file_limit: int = review_queue.MAX_FILES,
                                limit: int = review_queue.MAX_RESULTS) -> dict[str, object]:
        sessions.authenticate(request)
        return review_queue.query(config(), root_index=root, scan_id=scan_id,
                                  parent=parent, filter_by=filter_by, tag=tag, tag_state=tag_state,
                                  file_limit=file_limit, limit=limit)

    @app.post("/api/evidence/record")
    def record_evidence(body: EvidenceRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return record(config(), body.item_id, root_index=body.root,
                          scan_id=body.scan_id, confirmed=body.confirmed)

    @app.get("/api/evidence")
    def read_evidence(request: Request, item_id: str, root: int = 0,
                      scan_id: str | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        return get_evidence(config(), item_id, root_index=root, scan_id=scan_id)

    @app.post("/api/evidence/review")
    def review_evidence(body: SensitivityReviewRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return review(config(), body.item_id, body.evidence_digest, body.label,
                          root_index=body.root, scan_id=body.scan_id, confirmed=body.confirmed,
                          tags=body.tags, previous_review_id=body.previous_review_id)

    @app.get("/api/evidence/reviews")
    def list_reviews(request: Request, item_id: str, root: int = 0,
                     scan_id: str | None = None, evidence_digest: str | None = None,
                     after: int = 0, limit: int = 50) -> dict[str, object]:
        sessions.authenticate(request)
        return review_history(config(), item_id, root_index=root, scan_id=scan_id,
                              evidence_digest=evidence_digest, after=after, limit=limit)

    @app.get("/api/dependencies")
    def get_dependencies(request: Request, item_id: str, root: int = 0,
                         scan_id: str | None = None, direction: str = "incoming",
                         after: int = 0, limit: int = 50,
                         include_paths: bool = False) -> dict[str, object]:
        sessions.authenticate(request)
        return dependencies(config(), item_id, root_index=root, scan_id=scan_id,
                            direction=direction, after=after, limit=limit,
                            include_paths=include_paths)

    @app.get("/api/versions")
    def version_candidates(request: Request, item_id: str, root: int = 0,
                           scan_id: str | None = None) -> dict[str, object]:
        sessions.authenticate(request)
        return candidates(config(), item_id, root_index=root, scan_id=scan_id)

    @app.post("/api/versions/compare")
    def compare_versions(body: VersionComparisonRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return compare_content(config(), body.item_id, body.other_item_id, body.family_digest,
                                   root_index=body.root, scan_id=body.scan_id, confirmed=body.confirmed)

    @app.post("/api/versions/designate")
    def designate_version(body: VersionDesignationRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return designate(config(), body.item_id, body.selected_item_id, body.approval_digest,
                             root_index=body.root, scan_id=body.scan_id, confirmed=body.confirmed)

    @app.post("/api/permissions")
    def inspect_permissions(body: PermissionRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return permissions(
                config(), confirm_inspect=body.confirmed, root_index=body.root,
                after=body.after, limit=body.limit, scan_id=body.scan_id,
            )

    @app.post("/api/duplicates")
    def run_duplicates(body: DuplicateRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return duplicates(config(), confirm_read=body.confirmed)

    return LocalGuard(app, port)


def _run_local(app: ASGIApp, port: int) -> None:
    import uvicorn

    uvicorn.run(
        app, host="127.0.0.1", port=port, access_log=False,
        proxy_headers=False, ws="none", limit_concurrency=16, timeout_keep_alive=5,
    )


def serve(config_path: Path, port: int, *, generate_token: bool = False) -> None:
    token = startup_token(setup=False, generate=generate_token)
    app = create_app(config_path, token, port)
    if generate_token:
        display_generated_token(token, port, setup=False)
    _run_local(app, port)


def serve_demo(workspace: Path, port: int) -> None:
    """Create only a new fictional workspace; never scan or discover real paths."""
    import uvicorn  # noqa: F401 - require the server runtime before creating anything

    if not 1024 <= port <= 65535:
        raise AuditError("invalid_port")
    token = startup_token(setup=False, generate=True)
    initialize(workspace, synthetic=True, representative=True)
    app = create_app(workspace / "docrefactor.toml", token, port)
    display_generated_token(token, port, setup=False)
    _run_local(app, port)

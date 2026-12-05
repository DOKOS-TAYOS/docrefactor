"""Authenticated, single-operator loopback audit interface.

Not a multi-user or LAN deployment. No source mutation endpoints, egress,
arbitrary SQL, filesystem browsing, external assets or model calls.
"""

from __future__ import annotations

import getpass
import os
import secrets
import sqlite3
import sys
import threading
import time
from collections import deque
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path
from typing import Iterator

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .core import AuditError, Config, load_config
from .duplicates import duplicates
from .extraction import extract, extraction_capabilities
from .evidence import dependencies, get_evidence, record, review, review_history, review_capabilities
from .versions import candidates, compare_content, designate
from .inventory import report, scan
from .jobs import MAX_BATCH, cancel_job, job_events, job_status, list_jobs, start_job, step_job
from .query import page
from .policy import approve, describe, preview
from .permissions import permissions
from .reconcile import compare, history, materialize
from .organization import current as organization_current, revise as organization_revise, history as organization_history
from .analytics import ask

COOKIE = "docrefactor_session"
MAX_BODY = 4096
SESSION_SECONDS = 3600
SECURITY_HEADERS = {
    "cache-control": "no-store",
    "content-security-policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; "
        "connect-src 'self'; img-src 'self'; base-uri 'none'; "
        "form-action 'self'; frame-ancestors 'none'"
    ),
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "x-frame-options": "DENY",
}


class LocalGuard:
    def __init__(self, app: ASGIApp, port: int) -> None:
        self.app = app
        self.host = f"127.0.0.1:{port}".encode("ascii")
        self.origin = b"http://" + self.host

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = scope.get("headers", [])
        hosts = [v for k, v in headers if k == b"host"]
        origins = [v for k, v in headers if k == b"origin"]
        method = scope["method"]

        async def secured_send(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = message.get("headers", [])
                message["headers"] = [
                    (k, v) for k, v in existing
                    if k.decode("latin1").lower() not in SECURITY_HEADERS
                ] + [(k.encode(), v.encode()) for k, v in SECURITY_HEADERS.items()]
            await send(message)

        async def reject(status: int, code: str) -> None:
            await JSONResponse({"error": code}, status_code=status)(scope, receive, secured_send)

        client = scope.get("client")
        if not client or client[0] != "127.0.0.1" or hosts != [self.host]:
            await reject(403, "loopback_required")
            return
        if origins and origins != [self.origin]:
            await reject(403, "origin_denied")
            return
        if method not in {"GET", "HEAD", "POST"}:
            await reject(405, "method_denied")
            return
        if method == "POST":
            if origins != [self.origin]:
                await reject(403, "origin_required")
                return
            lengths = [v for k, v in headers if k == b"content-length"]
            try:
                length = int(lengths[0]) if len(lengths) == 1 else -1
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                await reject(413, "body_limit")
                return
            if any(k == b"transfer-encoding" for k, _ in headers):
                await reject(400, "body_encoding_denied")
                return
            # Bound actual received bytes as well as advertised Content-Length.
            chunks = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunks.extend(message.get("body", b""))
                if len(chunks) > MAX_BODY or len(chunks) > length:
                    await reject(413, "body_limit")
                    return
                if not message.get("more_body", False):
                    break
            if len(chunks) != length:
                await reject(400, "invalid_body_length")
                return
            sent = False

            async def bounded_receive() -> Message:
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": bytes(chunks), "more_body": False}
                return await receive()

            await self.app(scope, bounded_receive, secured_send)
            return
        await self.app(scope, receive, secured_send)


class Sessions:
    def __init__(self, token: str) -> None:
        if not 32 <= len(token) <= 256 or not token.isascii():
            raise AuditError("strong_ascii_ui_token_required")
        self.token = token.encode()
        self.lock = threading.Lock()
        self.values: dict[str, tuple[str, float]] = {}
        self.attempts: deque[float] = deque()

    def login(self, value: str) -> tuple[str, str]:
        with self.lock:
            now = time.monotonic()
            while self.attempts and self.attempts[0] < now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 10:
                raise HTTPException(429, "login_rate_limit")
            self.attempts.append(now)
            if not secrets.compare_digest(value.encode(), self.token):
                raise HTTPException(401, "invalid_credentials")
            self.values = {k: v for k, v in self.values.items() if v[1] > now}
            if len(self.values) >= 32:
                raise HTTPException(429, "session_limit")
            session = secrets.token_urlsafe(32)
            csrf = secrets.token_urlsafe(32)
            self.values[session] = (csrf, now + SESSION_SECONDS)
            return session, csrf

    def authenticate(self, request: Request, *, write: bool = False) -> str:
        session = request.cookies.get(COOKIE, "")
        with self.lock:
            record = self.values.get(session)
            if record is None or record[1] <= time.monotonic():
                self.values.pop(session, None)
                raise HTTPException(401, "authentication_required")
            csrf = record[0]
            if write and not secrets.compare_digest(
                request.headers.get("x-csrf-token", "").encode(), csrf.encode(),
            ):
                raise HTTPException(403, "csrf_denied")
            return csrf

    def logout(self, request: Request) -> None:
        with self.lock:
            self.values.pop(request.cookies.get(COOKIE, ""), None)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    token: str = Field(min_length=1, max_length=256)


class StepRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    batch_size: int = Field(default=100, ge=1, le=MAX_BATCH)


class PolicyPreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    operation: str = Field(max_length=16)
    kind: str = Field(max_length=16)
    pattern: str = Field(min_length=1, max_length=256)
    root_index: int | None = None


class PolicyApprovalRequest(PolicyPreviewRequest):
    approval_digest: str = Field(min_length=64, max_length=64)
    confirmed: bool


class ExtractionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    item_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    scan_id: str | None = Field(default=None, max_length=36)
    max_file_bytes: int = Field(default=1024**2, ge=0, le=1024**2)


class MaterializeDeltaRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    base_id: str = Field(min_length=36, max_length=36)
    target_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    confirmed: bool


class ContextRevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    key: str = Field(min_length=1, max_length=64)
    category: str = Field(max_length=20)
    statement: str = Field(max_length=1000)
    provenance: str = Field(min_length=1, max_length=300)
    expected_scope: str = Field(min_length=64, max_length=64)
    previous_id: int | None = Field(default=None, ge=1, le=2**53 - 1)
    withdrawn: bool = False
    confirmed: bool


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    root: int = Field(default=0, ge=0)
    question: str = Field(min_length=1, max_length=300)
    scan_id: str | None = Field(default=None, max_length=36)


class EvidenceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    item_id: str = Field(min_length=36, max_length=36)
    root: int = Field(default=0, ge=0)
    scan_id: str | None = Field(default=None, max_length=36)


class SensitivityReviewRequest(EvidenceRequest):
    evidence_digest: str = Field(min_length=64, max_length=64)
    label: str = Field(min_length=2, max_length=2)
    tags: dict[str, str] | None = Field(default=None, max_length=11)
    previous_review_id: int | None = Field(default=None, ge=1, le=2**53 - 1)


class VersionComparisonRequest(EvidenceRequest):
    other_item_id: str = Field(min_length=36, max_length=36)
    family_digest: str = Field(min_length=64, max_length=64)


class VersionDesignationRequest(EvidenceRequest):
    selected_item_id: str = Field(min_length=36, max_length=36)
    approval_digest: str = Field(min_length=64, max_length=64)


class PermissionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool
    root: int = Field(default=0, ge=0)
    after: str = Field(default="", max_length=2048)
    limit: int = Field(default=20, ge=1, le=50)
    scan_id: str | None = Field(default=None, max_length=36)


class DuplicateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    confirmed: bool


def create_app(config_path: Path, token: str, port: int = 8765) -> ASGIApp:
    if not 1024 <= port <= 65535:
        raise AuditError("invalid_port")
    config_path = config_path.absolute()
    load_config(config_path)
    sessions = Sessions(token)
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
        allowed = {"app.js": "text/javascript", "style.css": "text/css"}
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
            "extraction": extraction_capabilities(),
            "sensitivity_review": review_capabilities(),
            "cloud_enabled": False, "source_writes_enabled": False,
        }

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

    @app.get("/api/context/history")
    def context_history(request: Request, key: str, root: int = 0,
                        after: int = 0, limit: int = 20) -> dict[str, object]:
        sessions.authenticate(request)
        return organization_history(config(), key, root_index=root, after=after, limit=limit)

    @app.post("/api/ask")
    def ask_inventory(body: AskRequest, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with analysis():
            return ask(config(), body.question, root_index=body.root, scan_id=body.scan_id)

    @app.get("/api/report")
    def get_report(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        return report(config())

    @app.get("/api/tree")
    def tree(
        request: Request, root: int = 0, parent: str = ".", after: str = "",
        limit: int = 100, scan_id: str | None = None,
    ) -> dict[str, object]:
        sessions.authenticate(request)
        return page(config(), root, parent=parent, after=after, limit=limit, scan_id=scan_id)

    @app.get("/api/search")
    def search(
        request: Request, term: str, root: int = 0, after: str = "",
        limit: int = 100, scan_id: str | None = None,
    ) -> dict[str, object]:
        sessions.authenticate(request)
        return page(config(), root, term=term, after=after, limit=limit, scan_id=scan_id)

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
                         after: int = 0, limit: int = 50) -> dict[str, object]:
        sessions.authenticate(request)
        return dependencies(config(), item_id, root_index=root, scan_id=scan_id,
                            direction=direction, after=after, limit=limit)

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


def serve(config_path: Path, port: int) -> None:
    import uvicorn

    token = os.environ.get("DOCREFACTOR_UI_TOKEN")
    if token is None:
        if not sys.stdin.isatty():
            raise AuditError("ui_token_required")
        token = getpass.getpass("Enter an ASCII access token (32-256 characters): ")
    app = create_app(config_path, token, port)
    uvicorn.run(
        app, host="127.0.0.1", port=port, access_log=False,
        proxy_headers=False, ws="none", limit_concurrency=16, timeout_keep_alive=5,
    )

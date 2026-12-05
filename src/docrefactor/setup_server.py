"""Separate loopback setup process for one new, pre-authorized workspace.

No audit endpoints, arbitrary path input, policy import or session transfer.
The operator chooses a subset of explicitly supplied CLI candidate roots.
"""

from __future__ import annotations

import getpass
import os
import sys
import threading
from importlib.resources import files
from pathlib import Path
from typing import Sequence

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.types import ASGIApp

from .api_models import Login
from .core import AuditError
from .http_security import LocalGuard, Sessions, SESSION_SECONDS
from .sources import MAX_ROOTS, create, preview

SETUP_COOKIE = "docrefactor_setup_session"


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    indices: list[int] = Field(min_length=1, max_length=MAX_ROOTS)


class Approval(Selection):
    selection_digest: str = Field(min_length=64, max_length=64)
    confirmed: bool


def create_setup_app(workspace: Path, roots: Sequence[Path], token: str,
                     port: int = 8766, *, max_depth: int = 64,
                     max_entries: int = 100000) -> ASGIApp:
    if not 1024 <= port <= 65535:
        raise AuditError("invalid_port")
    # Bind the original explicit directory observations at launch. A
    # replacement between launch and a later preview is not pre-authorized.
    initial = preview(workspace, roots, max_depth=max_depth, max_entries=max_entries)
    workspace = Path(initial["workspace"])
    candidates = tuple(Path(item["path"]) for item in initial["roots"])
    original = tuple((item["device"], item["inode"]) for item in initial["roots"])
    if any(not inode for _, inode in original) or not initial["workspace_parent_identity"][1]:
        raise AuditError("setup_identity_unavailable")
    sessions = Sessions(token, cookie_name=SETUP_COOKIE)
    lock = threading.Lock()
    finished = False
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    def selected(indices: list[int]) -> tuple[Path, ...]:
        if (indices != sorted(set(indices)) or
                any(not 0 <= i < len(candidates) for i in indices)):
            raise AuditError("invalid_setup_selection")
        return tuple(candidates[i] for i in indices)

    def checked(indices: list[int]) -> dict[str, object]:
        if finished:
            raise AuditError("setup_already_completed")
        current = preview(workspace, selected(indices), max_depth=max_depth, max_entries=max_entries)
        identities = tuple((item["device"], item["inode"]) for item in current["roots"])
        if (identities != tuple(original[i] for i in indices)
                or current["workspace_parent_identity"] != initial["workspace_parent_identity"]):
            raise AuditError("setup_identity_changed")
        return current

    @app.exception_handler(AuditError)
    async def audit_error(_: Request, error: AuditError) -> JSONResponse:
        return JSONResponse({"error": str(error)}, status_code=409)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(_: Request, __: RequestValidationError) -> JSONResponse:
        return JSONResponse({"error": "invalid_request"}, status_code=422)

    @app.exception_handler(OSError)
    @app.exception_handler(ValueError)
    async def operational_error(_: Request, __: Exception) -> JSONResponse:
        return JSONResponse({"error": "operation_failed"}, status_code=409)

    @app.get("/")
    def index() -> Response:
        return Response(files("docrefactor").joinpath("web/setup.html").read_bytes(),
                        media_type="text/html")

    @app.get("/assets/{name}")
    def asset(name: str) -> Response:
        allowed = {"setup.js": "text/javascript", "style.css": "text/css"}
        if name not in allowed:
            raise HTTPException(404)
        return Response(files("docrefactor").joinpath("web", name).read_bytes(),
                        media_type=allowed[name])

    @app.post("/api/session")
    def login(body: Login) -> JSONResponse:
        session, csrf = sessions.login(body.token)
        response = JSONResponse({"csrf": csrf})
        response.set_cookie(SETUP_COOKIE, session, httponly=True, samesite="strict",
                            max_age=SESSION_SECONDS, path="/api")
        return response

    @app.get("/api/session")
    def session(request: Request) -> dict[str, str]:
        return {"csrf": sessions.authenticate(request)}

    @app.post("/api/logout")
    def logout(request: Request) -> JSONResponse:
        sessions.authenticate(request, write=True)
        sessions.logout(request)
        response = JSONResponse({"status": "logged_out"})
        response.delete_cookie(SETUP_COOKIE, path="/api", httponly=True, samesite="strict")
        return response

    @app.get("/api/setup")
    def options(request: Request) -> dict[str, object]:
        sessions.authenticate(request)
        with lock:
            return {"workspace": str(workspace), "candidates": [
                {"index": i, "path": str(path)} for i, path in enumerate(candidates)],
                "max_depth": max_depth, "max_entries": max_entries, "completed": finished,
                "config_path": str(workspace / "docrefactor.toml") if finished else None}

    @app.post("/api/setup/preview")
    def selection(body: Selection, request: Request) -> dict[str, object]:
        sessions.authenticate(request, write=True)
        with lock:
            return checked(body.indices)

    @app.post("/api/setup/create")
    def confirm(body: Approval, request: Request) -> dict[str, object]:
        nonlocal finished
        sessions.authenticate(request, write=True)
        with lock:
            current = checked(body.indices)
            if body.confirmed is not True:
                raise AuditError("explicit_source_selection_required")
            if current["selection_digest"] != body.selection_digest:
                raise AuditError("stale_source_selection")
            result = create(workspace, selected(body.indices), body.selection_digest,
                            confirmed=True, max_depth=max_depth, max_entries=max_entries)
            finished = True
            return {**result, "config_path": str(workspace / "docrefactor.toml")}

    return LocalGuard(app, port)


def serve_setup(workspace: Path, roots: Sequence[Path], port: int, *,
                max_depth: int, max_entries: int) -> None:
    import uvicorn

    token = os.environ.get("DOCREFACTOR_SETUP_TOKEN")
    if token is None:
        if not sys.stdin.isatty():
            raise AuditError("setup_token_required")
        token = getpass.getpass("Enter a separate ASCII setup token (32-256 characters): ")
    app = create_setup_app(workspace, roots, token, port,
                           max_depth=max_depth, max_entries=max_entries)
    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False,
                proxy_headers=False, ws="none", limit_concurrency=16, timeout_keep_alive=5)

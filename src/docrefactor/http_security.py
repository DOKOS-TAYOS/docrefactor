"""Loopback HTTP boundary and single-operator session security."""

from __future__ import annotations

import secrets
import threading
import time
from collections import deque

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from .core import AuditError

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
    def __init__(self, token: str, *, cookie_name: str = COOKIE) -> None:
        if not 32 <= len(token) <= 256 or not token.isascii():
            raise AuditError("strong_ascii_ui_token_required")
        self.token = token.encode()
        self.cookie_name = cookie_name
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
        session = request.cookies.get(self.cookie_name, "")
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
            self.values.pop(request.cookies.get(self.cookie_name, ""), None)

"""Focused security and strict request contract regressions."""

from __future__ import annotations

import asyncio
import unittest
from unittest.mock import patch

try:
    from fastapi import HTTPException, Request
    from pydantic import ValidationError
    from docrefactor.api_models import AskRequest, StepRequest
    from docrefactor.http_security import COOKIE, SESSION_SECONDS, LocalGuard, Sessions
except ModuleNotFoundError as error:
    if error.name not in {"fastapi", "pydantic", "starlette"}:
        raise
    Sessions = None


@unittest.skipIf(Sessions is None, "optional server dependencies not installed")
class HttpSecurityTests(unittest.TestCase):
    def request(self, session: str, csrf: str = "") -> Request:
        return Request({"type": "http", "headers": [
            (b"cookie", (COOKIE + "=" + session).encode()),
            (b"x-csrf-token", csrf.encode()),
        ]})

    def test_expired_session_and_csrf(self) -> None:
        token = "synthetic-token-" + "x" * 32
        sessions = Sessions(token)
        with patch("docrefactor.http_security.time.monotonic", return_value=100.0):
            session, csrf = sessions.login(token)
            self.assertEqual(sessions.authenticate(self.request(session, csrf), write=True), csrf)
            with self.assertRaises(HTTPException) as error:
                sessions.authenticate(self.request(session, "wrong"), write=True)
            self.assertEqual(error.exception.status_code, 403)
        with patch("docrefactor.http_security.time.monotonic", return_value=100 + SESSION_SECONDS):
            with self.assertRaises(HTTPException) as error:
                sessions.authenticate(self.request(session))
            self.assertEqual(error.exception.status_code, 401)

    def test_login_throttle_and_recovery(self) -> None:
        token = "synthetic-token-" + "x" * 32
        sessions = Sessions(token)
        with patch("docrefactor.http_security.time.monotonic", return_value=100.0):
            for _ in range(10):
                with self.assertRaises(HTTPException) as error:
                    sessions.login("wrong")
                self.assertEqual(error.exception.status_code, 401)
            with self.assertRaises(HTTPException) as error:
                sessions.login(token)
            self.assertEqual(error.exception.status_code, 429)
        with patch("docrefactor.http_security.time.monotonic", return_value=161.0):
            session, csrf = sessions.login(token)
            sessions.logout(self.request(session, csrf))
            with self.assertRaises(HTTPException) as error:
                sessions.authenticate(self.request(session))
            self.assertEqual(error.exception.status_code, 401)

    def test_strict_request_contract(self) -> None:
        self.assertEqual(StepRequest().batch_size, 100)
        for payload in ({"batch_size": True}, {"batch_size": "1"}, {"batch_size": 0},
                        {"batch_size": 1001}, {"unknown": 1}):
            with self.assertRaises(ValidationError):
                StepRequest.model_validate(payload)
        with self.assertRaises(ValidationError):
            AskRequest.model_validate({"question": "summary", "root": True})

    def test_guard_rejects_duplicate_host_without_calling_application(self) -> None:
        called = False
        messages = []

        async def app(scope: dict, receive: object, send: object) -> None:
            nonlocal called
            called = True

        async def receive() -> dict:
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            messages.append(message)

        guard = LocalGuard(app, 8765)
        asyncio.run(guard({"type": "http", "method": "GET", "client": ("127.0.0.1", 1),
                           "headers": [(b"host", b"127.0.0.1:8765")] * 2}, receive, send))
        self.assertFalse(called)
        self.assertEqual(messages[0]["status"], 403)
        self.assertIn((b"cache-control", b"no-store"), messages[0]["headers"])

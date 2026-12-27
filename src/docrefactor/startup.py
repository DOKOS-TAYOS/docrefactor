"""Explicit local startup credential selection, without disclosure or persistence."""
from __future__ import annotations

import getpass
import os
import sys
import warnings

from .core import AuditError


def startup_token(*, setup: bool, generate: bool = False) -> str:
    """Preserve environment defaults; the legacy generation flag forces hidden input."""
    variable = "DOCREFACTOR_SETUP_TOKEN" if setup else "DOCREFACTOR_UI_TOKEN"
    configured = os.environ.get(variable)
    if generate and configured is not None:
        raise AuditError("generated_token_conflicts_with_environment")
    if configured is not None:
        return configured
    if not sys.stdin.isatty():
        if generate:
            raise AuditError("generated_token_requires_private_terminal")
        raise AuditError("setup_token_required" if setup else "ui_token_required")
    if not sys.stderr.isatty():
        raise AuditError("generated_token_requires_private_terminal" if generate
                         else "token_requires_private_terminal")
    prompt = ("Enter a separate strong ASCII setup token (32-256 characters): " if setup
              else "Enter a strong ASCII access token (32-256 characters): ")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass(prompt)
    except (getpass.GetPassWarning, EOFError):
        raise AuditError("token_requires_hidden_input") from None
    # Match the session token validation before any demo workspace is created.
    if not 32 <= len(token) <= 256 or not token.isascii():
        raise AuditError("strong_ascii_ui_token_required")
    return token


def display_local_url(port: int, *, setup: bool) -> None:
    """Display only the loopback address, never a credential."""
    role = "setup" if setup else "audit"
    print(f"Local {role} URL: http://127.0.0.1:{port}", file=sys.stderr, flush=True)

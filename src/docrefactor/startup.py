"""Explicit local startup credential selection, without persistence or transport."""
from __future__ import annotations

import getpass
import os
import secrets
import sys

from .core import AuditError


def startup_token(*, setup: bool, generate: bool = False) -> str:
    """Preserve environment/prompt defaults; generated tokens are opt-in only."""
    variable = "DOCREFACTOR_SETUP_TOKEN" if setup else "DOCREFACTOR_UI_TOKEN"
    configured = os.environ.get(variable)
    if generate:
        if configured is not None:
            raise AuditError("generated_token_conflicts_with_environment")
        if not sys.stdin.isatty() or not sys.stderr.isatty():
            raise AuditError("generated_token_requires_private_terminal")
        return secrets.token_hex(32)
    if configured is not None:
        return configured
    if not sys.stdin.isatty():
        raise AuditError("setup_token_required" if setup else "ui_token_required")
    prompt = ("Enter a separate ASCII setup token (32-256 characters): " if setup
              else "Enter an ASCII access token (32-256 characters): ")
    return getpass.getpass(prompt)


def display_generated_token(token: str, port: int, *, setup: bool) -> None:
    """Show only an explicitly generated credential, after app validation."""
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise AuditError("generated_token_requires_private_terminal")
    role = "setup" if setup else "audit"
    print(f"Local {role} URL: http://127.0.0.1:{port}", file=sys.stderr)
    print("Private terminal only. Do not record, share or reuse this token.", file=sys.stderr)
    print(f"Generated {role} access token: {token}", file=sys.stderr, flush=True)

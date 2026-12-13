"""Opt-in local credential generation and startup boundary regressions."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.startup import display_generated_token, startup_token


class StartupTests(unittest.TestCase):
    def test_environment_and_hidden_prompt_defaults(self) -> None:
        for setup, variable in ((False, "DOCREFACTOR_UI_TOKEN"),
                                (True, "DOCREFACTOR_SETUP_TOKEN")):
            with self.subTest(setup=setup), patch.dict(os.environ, {variable: "x" * 64}, clear=True):
                with patch("docrefactor.startup.getpass.getpass") as prompt:
                    self.assertEqual(startup_token(setup=setup), "x" * 64)
                    prompt.assert_not_called()
            with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True):
                with patch("docrefactor.startup.getpass.getpass", return_value="y" * 64) as prompt:
                    self.assertEqual(startup_token(setup=setup), "y" * 64)
                    prompt.assert_called_once()
            with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=False):
                with self.assertRaisesRegex(AuditError, "setup_token_required" if setup else "ui_token_required"):
                    startup_token(setup=setup)

    def test_opt_in_generation_and_environment_conflict(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            audit = startup_token(setup=False, generate=True)
            setup = startup_token(setup=True, generate=True)
            self.assertRegex(audit, r"^[0-9a-f]{64}$")
            self.assertRegex(setup, r"^[0-9a-f]{64}$")
            self.assertNotEqual(audit, setup)
            for role, variable in ((False, "DOCREFACTOR_UI_TOKEN"), (True, "DOCREFACTOR_SETUP_TOKEN")):
                with patch.dict(os.environ, {variable: ""}, clear=True):
                    with self.assertRaisesRegex(AuditError, "generated_token_conflicts_with_environment"):
                        startup_token(setup=role, generate=True)

    def test_noninteractive_generation_and_display_refused(self) -> None:
        for stdin, stderr in ((True, False), (False, True), (False, False)):
            with self.subTest(stdin=stdin, stderr=stderr), patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=stdin), patch("sys.stderr.isatty", return_value=stderr):
                with patch("docrefactor.startup.secrets.token_hex") as random_token:
                    with self.assertRaisesRegex(AuditError, "generated_token_requires_private_terminal"):
                        startup_token(setup=False, generate=True)
                    random_token.assert_not_called()
                with self.assertRaisesRegex(AuditError, "generated_token_requires_private_terminal"):
                    display_generated_token("x" * 64, 8765, setup=False)

    def test_generated_credential_only_displayed_on_terminal_stderr(self) -> None:
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            with patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
                display_generated_token("a" * 64, 8766, setup=True)
        self.assertEqual(output.getvalue(), "")
        self.assertIn("http://127.0.0.1:8766", error.getvalue())
        self.assertIn("Generated setup access token: " + "a" * 64, error.getvalue())
        self.assertNotIn("?" + "a" * 64, error.getvalue())

    def test_cli_wires_opt_in_to_both_server_modes(self) -> None:
        from docrefactor.cli import main
        try:
            from docrefactor import server, setup_server
        except ModuleNotFoundError as error:
            if error.name not in {"fastapi", "pydantic", "starlette"}:
                raise
            self.skipTest("optional server dependencies not installed")
        with patch.object(server, "serve") as serve, patch.object(setup_server, "serve_setup") as setup:
            self.assertEqual(main(["serve", "demo.toml", "--generate-token"]), 0)
            serve.assert_called_once_with(Path("demo.toml"), 8765, generate_token=True)
            self.assertEqual(main(["serve-setup", "workspace", "--root", "copy", "--generate-token"]), 0)
            setup.assert_called_once_with(Path("workspace"), [Path("copy")], 8766,
                                          max_depth=64, max_entries=100000, generate_token=True)
            serve.reset_mock()
            self.assertEqual(main(["serve", "demo.toml"]), 0)
            serve.assert_called_once_with(Path("demo.toml"), 8765, generate_token=False)

    def test_no_display_before_app_validation_and_loopback_preserved(self) -> None:
        try:
            from docrefactor import server, setup_server
            import uvicorn
        except ModuleNotFoundError as error:
            if error.name not in {"fastapi", "pydantic", "starlette", "uvicorn"}:
                raise
            self.skipTest("optional server dependencies not installed")
        for module, app_name, invoke in (
            (server, "create_app", lambda: server.serve(Path("demo.toml"), 8765, generate_token=True)),
            (setup_server, "create_setup_app",
             lambda: setup_server.serve_setup(Path("workspace"), [Path("copy")], 8766,
                                             max_depth=64, max_entries=100000, generate_token=True)),
        ):
            with self.subTest(module=module.__name__), patch.object(module, "startup_token", return_value="b" * 64), patch.object(module, "display_generated_token") as display, patch.object(uvicorn, "run") as run:
                with patch.object(module, app_name, side_effect=AuditError("invalid_config")):
                    with self.assertRaisesRegex(AuditError, "invalid_config"):
                        invoke()
                    display.assert_not_called()
                    run.assert_not_called()
                with patch.object(module, app_name) as create:
                    invoke()
                    create.assert_called_once()
                    display.assert_called_once()
                    run.assert_called_once()
                    self.assertEqual(run.call_args.kwargs["host"], "127.0.0.1")
                    self.assertFalse(run.call_args.kwargs["access_log"])
                    self.assertFalse(run.call_args.kwargs["proxy_headers"])

    def test_serve_demo_creates_only_fresh_fictional_workspace(self) -> None:
        from docrefactor.cli import main
        try:
            from docrefactor import server
            import uvicorn
        except ModuleNotFoundError as error:
            if error.name not in {"fastapi", "pydantic", "starlette", "uvicorn"}:
                raise
            self.skipTest("optional server dependencies not installed")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp).resolve() / "fictional-mvp"
            with patch.object(server, "startup_token", side_effect=AuditError("generated_token_requires_private_terminal")):
                with self.assertRaisesRegex(AuditError, "generated_token_requires_private_terminal"):
                    server.serve_demo(path, 8765)
                self.assertFalse(path.exists())
            with patch.object(server, "startup_token", return_value="b" * 64) as token, patch.object(server, "display_generated_token") as display, patch.object(uvicorn, "run") as run:
                self.assertEqual(main(["serve-demo", str(path)]), 0)
                token.assert_called_once_with(setup=False, generate=True)
                display.assert_called_once_with("b" * 64, 8765, setup=False)
                run.assert_called_once()
                self.assertEqual(run.call_args.kwargs["host"], "127.0.0.1")
                self.assertFalse(run.call_args.kwargs["access_log"])
                self.assertFalse(run.call_args.kwargs["proxy_headers"])
                self.assertTrue((path / "manifest.json").is_file())
                self.assertFalse((path / ".docrefactor").exists())
                original = (path / "docrefactor.toml").read_bytes()
                with self.assertRaises(FileExistsError):
                    server.serve_demo(path, 8765)
                self.assertEqual((path / "docrefactor.toml").read_bytes(), original)
                run.assert_called_once()
                display.assert_called_once()

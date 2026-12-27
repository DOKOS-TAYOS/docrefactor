"""Private local credential input and startup boundary regressions."""
from __future__ import annotations

import io
import os
import tempfile
import unittest
import warnings
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError
from docrefactor.startup import display_local_url, startup_token


class StartupTests(unittest.TestCase):
    def test_environment_and_hidden_prompt_defaults(self) -> None:
        for setup, variable in ((False, "DOCREFACTOR_UI_TOKEN"),
                                (True, "DOCREFACTOR_SETUP_TOKEN")):
            with self.subTest(setup=setup), patch.dict(os.environ, {variable: "x" * 64}, clear=True):
                with patch("sys.stdin.isatty", return_value=False), patch("sys.stderr.isatty", return_value=False):
                    with patch("docrefactor.startup.getpass.getpass") as prompt:
                        self.assertEqual(startup_token(setup=setup), "x" * 64)
                        prompt.assert_not_called()
            with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
                with patch("docrefactor.startup.getpass.getpass", return_value="y" * 64) as prompt:
                    self.assertEqual(startup_token(setup=setup), "y" * 64)
                    prompt.assert_called_once()
            with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=False):
                with self.assertRaisesRegex(AuditError, "setup_token_required" if setup else "ui_token_required"):
                    startup_token(setup=setup)

    def test_legacy_opt_in_prompt_and_environment_conflict(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            with patch("docrefactor.startup.getpass.getpass", side_effect=["x" * 64, "y" * 64]) as prompt:
                self.assertEqual(startup_token(setup=False, generate=True), "x" * 64)
                self.assertEqual(startup_token(setup=True, generate=True), "y" * 64)
                self.assertEqual(prompt.call_count, 2)
                self.assertIn("setup token", prompt.call_args.args[0])
            for role, variable in ((False, "DOCREFACTOR_UI_TOKEN"), (True, "DOCREFACTOR_SETUP_TOKEN")):
                with patch.dict(os.environ, {variable: ""}, clear=True):
                    with patch("docrefactor.startup.getpass.getpass") as prompt:
                        with self.assertRaisesRegex(AuditError, "generated_token_conflicts_with_environment"):
                            startup_token(setup=role, generate=True)
                        prompt.assert_not_called()

    def test_noninteractive_prompt_refused(self) -> None:
        for stdin, stderr in ((True, False), (False, True), (False, False)):
            with self.subTest(stdin=stdin, stderr=stderr), patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=stdin), patch("sys.stderr.isatty", return_value=stderr):
                with patch("docrefactor.startup.getpass.getpass") as prompt:
                    with self.assertRaisesRegex(AuditError, "generated_token_requires_private_terminal"):
                        startup_token(setup=False, generate=True)
                    with self.assertRaisesRegex(AuditError, "token_requires_private_terminal" if stdin else "ui_token_required"):
                        startup_token(setup=False)
                    prompt.assert_not_called()

    def test_echo_fallback_and_eof_refused(self) -> None:
        from getpass import GetPassWarning

        def echo_fallback(*args: object, **kwargs: object) -> str:
            warnings.warn("Cannot disable echo", GetPassWarning)
            self.fail("Password reading must stop before falling back to echoed input")

        with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            for fallback in (echo_fallback, EOFError):
                with patch("docrefactor.startup.getpass.getpass", side_effect=fallback):
                    with self.assertRaisesRegex(AuditError, "token_requires_hidden_input"):
                        startup_token(setup=False)
                    with self.assertRaisesRegex(AuditError, "token_requires_hidden_input"):
                        startup_token(setup=True, generate=True)

    def test_interactive_token_validation(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True):
            for invalid in ("x" * 31, "x" * 257, "x" * 32 + "é"):
                with patch("docrefactor.startup.getpass.getpass", return_value=invalid):
                    with self.assertRaisesRegex(AuditError, "strong_ascii_ui_token_required"):
                        startup_token(setup=False, generate=True)

    def test_local_url_contains_no_credential(self) -> None:
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            display_local_url(8766, setup=True)
            display_local_url(8765, setup=False)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(error.getvalue(),
                         "Local setup URL: http://127.0.0.1:8766\n"
                         "Local audit URL: http://127.0.0.1:8765\n")

    def test_cli_wires_opt_in_to_both_server_modes(self) -> None:
        from docrefactor.cli import main
        try:
            from docrefactor import server, setup_server
        except ModuleNotFoundError as error:
            if error.name not in {"fastapi", "pydantic", "starlette"}:
                raise
            self.skipTest("optional server dependencies not installed")
        with patch.object(server, "serve") as serve, patch.object(setup_server, "serve_setup") as setup:
            for flag in ("--prompt-token", "--generate-token"):
                serve.reset_mock()
                setup.reset_mock()
                self.assertEqual(main(["serve", "demo.toml", flag]), 0)
                serve.assert_called_once_with(Path("demo.toml"), 8765, generate_token=True)
                self.assertEqual(main(["serve-setup", "workspace", "--root", "copy", flag]), 0)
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
            with self.subTest(module=module.__name__), patch.object(module, "startup_token", return_value="b" * 64), patch.object(module, "display_local_url") as display, patch.object(uvicorn, "run") as run:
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
            with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=True), patch("sys.stderr.isatty", return_value=True), patch("docrefactor.startup.getpass.getpass", return_value="short"):
                with self.assertRaisesRegex(AuditError, "strong_ascii_ui_token_required"):
                    server.serve_demo(path, 8765)
                self.assertFalse(path.exists())
            with patch.object(server, "startup_token", return_value="b" * 64) as token, patch.object(server, "display_local_url") as display, patch.object(uvicorn, "run") as run:
                self.assertEqual(main(["serve-demo", str(path)]), 0)
                token.assert_called_once_with(setup=False, generate=True)
                display.assert_called_once_with(8765, setup=False)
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

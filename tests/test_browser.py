"""Real loopback browser smoke using synthetic documents only."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import urlopen

from docrefactor.demo import initialize

try:
    from playwright.sync_api import expect, sync_playwright
except ModuleNotFoundError as error:
    if error.name != "playwright":
        raise
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "optional browser test dependencies not installed")
class BrowserTests(unittest.TestCase):
    def test_bilingual_audit_and_session_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "workspace"
            initialize(workspace, synthetic=True)
            malicious_name = "<img src=x onerror=alert(1)>.txt"
            # This fixture is supported on POSIX; the browser CI job runs Linux.
            if os.name != "nt":
                (workspace / "copy" / malicious_name).write_text("fictional")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            token = "synthetic-browser-token-" + "x" * 24
            env = dict(os.environ, DOCREFACTOR_UI_TOKEN=token)
            process = subprocess.Popen(
                [sys.executable, "-m", "docrefactor", "serve",
                 str(workspace / "docrefactor.toml"), "--port", str(port)],
                env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                for _ in range(100):
                    if process.poll() is not None:
                        self.fail("local server exited before browser test")
                    try:
                        with urlopen(url, timeout=1) as response:
                            if response.status == 200:
                                break
                    except OSError:
                        time.sleep(0.1)
                else:
                    self.fail("local server did not start")
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(headless=True)
                    try:
                        page = browser.new_page()
                        outside = []
                        dialogs = []
                        page.on("request", lambda request: (
                            outside.append(request.url) if not request.url.startswith(url + "/") else None
                        ))

                        def accept(dialog: object) -> None:
                            dialogs.append(dialog.type)
                            dialog.accept()

                        page.on("dialog", accept)
                        page.goto(url)
                        expect(page.locator("#login")).to_be_visible()
                        page.locator("#token").fill(token)
                        page.get_by_role("button", name="Sign in").click()
                        expect(page.locator("#workspace")).to_be_visible()
                        page.get_by_role("button", name="Run scan").click()
                        expect(page.locator("#entries")).to_contain_text("engineering")
                        if os.name != "nt":
                            expect(page.locator("#entries")).to_contain_text(malicious_name)
                            expect(page.locator("#entries img")).to_have_count(0)
                        page.get_by_role("button", name="engineering", exact=True).click()
                        expect(page.locator("#entries")).to_contain_text("engineering/project-a")
                        page.locator("#term").fill("report")
                        page.get_by_role("button", name="Search", exact=True).click()
                        expect(page.locator("#entries")).to_contain_text("report-copy.txt")
                        page.get_by_role("button", name="Check sibling equality").click()
                        expect(page.locator("#duplicate-results")).to_contain_text("report-copy.txt")
                        self.assertEqual(dialogs, ["confirm"])
                        page.locator("#lang").select_option("es")
                        expect(page.get_by_role("button", name="Escanear")).to_be_visible()
                        page.get_by_role("button", name="Cerrar sesión").click()
                        expect(page.locator("#login")).to_be_visible()
                        expect(page.locator("#entries")).to_be_empty()
                        expect(page.locator("#duplicate-results")).to_be_empty()
                        expect(page.locator("#metrics")).to_be_empty()
                        self.assertEqual(outside, [])
                    finally:
                        browser.close()
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

"""Real loopback browser smoke using synthetic documents only."""

from __future__ import annotations

import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from urllib.request import urlopen

from docrefactor.demo import initialize
from docrefactor.core import load_config
from docrefactor.jobs import start_job, step_job
from docrefactor.inventory import scan

try:
    from playwright.sync_api import expect, sync_playwright
except ModuleNotFoundError as error:
    if error.name != "playwright":
        raise
    sync_playwright = None


@unittest.skipIf(sync_playwright is None, "optional browser test dependencies not installed")
class BrowserTests(unittest.TestCase):
    @contextmanager
    def browser_case(self, *, active=True, two_roots=False, dismiss_confirmations=False, setup_mode=False, issue_fixture=False):
        with tempfile.TemporaryDirectory() as temp:
            workspace = Path(temp).resolve() / "workspace"
            initialize(workspace, synthetic=True)
            from test_formats import sample_docx

            (workspace / "copy" / "sample.docx").write_bytes(sample_docx())
            folder = workspace / "copy/administration"
            (folder / "version-test_v1.txt").write_text("original approved")
            (folder / "version-test_v2.txt").write_text("longer later draft version")
            os.utime(folder / "version-test_v1.txt", ns=(1_700_000_000_000_000_000,) * 2)
            os.utime(folder / "version-test_v2.txt", ns=(1_800_000_000_000_000_000,) * 2)
            malicious_name = "<img src=x onerror=alert(1)>.txt"
            # This fixture is supported on POSIX; the browser CI job runs Linux.
            if os.name != "nt":
                (workspace / "copy" / malicious_name).write_text("fictional")
            config_path = workspace / "docrefactor.toml"
            if two_roots or setup_mode:
                second = workspace / "second"
                second.mkdir()
                (second / "other.txt").write_text("fictional second source")
                config_path.write_text(config_path.read_text().replace(
                    'roots = ["./copy"]', 'roots = ["./copy", "./second"]'), encoding="utf-8")
            if issue_fixture:
                (workspace / "copy/engineering/project-a/hidden.secret").write_text("synthetic")
                with config_path.open("a", encoding="utf-8") as stream:
                    stream.write("""
[[deny]]
operation="scan"
kind="extension"
pattern=".secret"
""")
            config = load_config(config_path)
            if setup_mode:
                pass
            elif active:
                job = start_job(config)
                step_job(config, job["scan_id"], batch_size=1)
            else:
                scan(config)
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            url = f"http://127.0.0.1:{port}"
            token = "synthetic-browser-token-" + "x" * 24
            env = dict(os.environ, DOCREFACTOR_UI_TOKEN=token, DOCREFACTOR_SETUP_TOKEN=token)
            command = ["serve", str(config_path)]
            if setup_mode:
                command = ["serve-setup", str(workspace.parent / "new-workspace"),
                           "--root", str(workspace / "copy"), "--root", str(workspace / "second")]
            process = subprocess.Popen(
                [sys.executable, "-m", "docrefactor", *command, "--port", str(port)],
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
                            if dismiss_confirmations:
                                dialog.dismiss()
                            else:
                                dialog.accept()

                        page.on("dialog", accept)
                        page.goto(url)
                        yield page, token, dialogs, outside, malicious_name
                    finally:
                        browser.close()
            finally:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)

    def login(self, page, token: str) -> None:
        expect(page.locator("#login")).to_be_visible()
        page.locator("#token").fill(token)
        page.get_by_role("button", name="Sign in").click()
        expect(page.locator("#workspace")).to_be_visible()

    def test_bilingual_audit_and_session_cleanup(self) -> None:
        # Keep the cross-feature acceptance journey: policy changes and logout
        # must clear all views, including the ones loaded by other controllers.
        with self.browser_case() as (page, token, dialogs, outside, malicious_name):
            expect(page.locator("#login")).to_be_visible()
            page.locator("#token").fill(token)
            page.get_by_role("button", name="Sign in").click()
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.get_by_role("button", name="Resume scan")).to_be_visible()
            expect(page.locator("#job-progress")).to_contain_text("Attempted: 1")
            page.reload()
            expect(page.get_by_role("button", name="Resume scan")).to_be_visible()
            page.get_by_role("button", name="Resume scan").click()
            expect(page.locator("#entries")).to_contain_text("engineering")
            expect(page.locator("#job-progress")).to_contain_text("Finished")
            page.get_by_role("button", name="Run scan").click()
            expect(page.get_by_role("button", name="Run scan")).to_be_enabled()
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
            page.locator("#permissions").click()
            expect(page.locator("#permissions-results")).to_contain_text("linux_posix_acl")
            expect(page.locator("#permissions-results img")).to_have_count(0)
            row = page.locator("#entries tr").filter(has_text="report-copy.txt")
            row.get_by_role("button", name="Analyze text").click()
            expect(page.locator("#extraction-digest")).to_contain_text("SHA-256:")
            expect(page.locator("#extraction-coverage")).to_contain_text("Unclassified")
            expect(page.locator("#extraction-metrics")).to_contain_text("Email patterns")
            self.assertEqual(dialogs, ["confirm", "confirm", "confirm"])
            row.get_by_role("button", name="Saved evidence").click()
            expect(page.locator("#saved-status")).to_contain_text("No observation saved")
            page.locator("#saved-record").click()
            expect(page.locator("#saved-digest")).to_contain_text("Evidence digest:")
            expect(page.locator("#saved-review")).to_contain_text("Awaiting human review")
            page.locator("#review-label").select_option("S3")
            page.locator("#review-tag-credentials").select_option("suspected")
            page.locator("#review-submit").click()
            expect(page.locator("#saved-review")).to_contain_text("S3 - Confidential")
            expect(page.locator("#review-tags-summary")).to_contain_text("Credentials: Suspected")
            page.locator("#saved-close").click()
            row.get_by_role("button", name="Saved evidence").click()
            expect(page.locator("#saved-review")).to_contain_text("S3 - Confidential")
            page.locator("#review-correct").click()
            expect(page.locator("#review-tag-credentials")).to_have_value("suspected")
            page.locator("#review-label").select_option("S4")
            page.locator("#review-tag-credentials").select_option("present")
            page.locator("#review-submit").click()
            expect(page.locator("#saved-review")).to_contain_text("S4 - Restricted")
            expect(page.locator("#review-tags-summary")).to_contain_text("Present (operator finding)")
            page.locator("#review-history").click()
            expect(page.locator("#review-history-items")).to_contain_text("S3 - Confidential")
            expect(page.locator("#review-history-items")).to_contain_text("S4 - Restricted")
            row.get_by_role("button", name="Dependencies").click()
            expect(page.locator("#dependencies-entries")).to_contain_text("coverage remains incomplete")
            page.locator("#dependencies-direction").select_option("outgoing")
            expect(page.locator("#dependencies-entries")).to_contain_text("coverage remains incomplete")
            self.assertEqual(dialogs, ["confirm"] * 6)
            page.locator("#term").fill("version-test")
            page.get_by_role("button", name="Search", exact=True).click()
            version_row = page.locator("#entries tr").filter(has_text="version-test_v1.txt")
            version_row.get_by_role("button", name="Versions", exact=True).click()
            expect(page.locator("#versions-entries")).to_contain_text("version-test_v2.txt")
            expect(page.locator("#versions-current")).to_contain_text("No current version designated")
            expect(page.locator("#versions-designate")).to_be_disabled()
            expect(page.locator("#version-comparison-submit")).to_be_disabled()
            page.locator("#version-comparison-select").select_option(label="administration/version-test_v2.txt")
            page.locator("#version-comparison-submit").click()
            expect(page.locator("#version-comparison-metrics")).to_contain_text("Different")
            expect(page.locator("#version-comparison-metrics")).to_contain_text("Insufficient text tokens")
            expect(page.locator("#version-comparison-hashes")).to_contain_text("SHA-256:")
            expect(page.locator("#versions-current")).to_contain_text("No current version designated")
            expect(page.locator("#metadata-efficiency")).to_contain_text("Reused chains")
            page.locator("#versions-select").select_option(label="administration/version-test_v1.txt")
            page.locator("#versions-designate").click()
            expect(page.locator("#versions-current")).to_contain_text("Designated current: administration/version-test_v1.txt")
            self.assertEqual(dialogs, ["confirm"] * 8)
            page.locator("#term").fill("sample.docx")
            page.get_by_role("button", name="Search", exact=True).click()
            office_row = page.locator("#entries tr").filter(has_text="sample.docx")
            office_row.get_by_role("button", name="Analyze document", exact=True).click()
            expect(page.locator("#extraction-format-details")).to_contain_text("Partial Office XML coverage")
            expect(page.locator("#extraction-format-details")).to_contain_text("Unresolved relationships")
            expect(page.locator("#extraction-references")).to_contain_text("Reference discovery unavailable")
            expect(page.locator("#format-capabilities")).to_contain_text(".docx")
            office_row.get_by_role("button", name="Saved evidence", exact=True).click()
            page.locator("#saved-record").click()
            expect(page.locator("#saved-format-details")).to_contain_text("Partial Office XML coverage")
            self.assertEqual(dialogs, ["confirm"] * 10)
            page.locator("#context-load").click()
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            page.locator("#interview-topic").select_option("historical_conventions")
            expect(page.locator("#interview-prompt")).to_contain_text("existing naming or folder conventions")
            expect(page.locator("#context-key")).to_have_value("historical_conventions")
            expect(page.locator("#context-category")).to_have_value("hypothesis")
            page.locator("#context-statement").fill("<b>synthetic project</b>")
            page.locator("#context-provenance").fill("synthetic interview")
            page.locator("#context-save").click()
            expect(page.locator("#context-entries")).to_contain_text("<b>synthetic project</b>")
            expect(page.locator("#context-entries b")).to_have_count(0)
            page.locator("#context-entries").get_by_role("button",name="Edit entry").click()
            page.locator("#context-statement").fill("Revised synthetic hypothesis")
            page.locator("#context-save").click()
            expect(page.locator("#context-entries")).to_contain_text("Revised synthetic hypothesis")
            page.locator("#context-history-key").fill("historical_conventions")
            page.locator("#context-history-load").click()
            expect(page.locator("#context-history-results")).to_contain_text("<b>synthetic project</b>")
            expect(page.locator("#context-history-results")).to_contain_text("Revised synthetic hypothesis")
            page.locator("#ask-question").fill("context")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("Revised synthetic hypothesis")
            page.locator("#ask-question").fill("search: report")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("report")
            expect(page.locator("#ask-metrics")).to_contain_text("Model calls")
            page.locator("#ask-question").fill("folders")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("Top-level folder")
            page.locator("#ask-question").fill("naming patterns")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("Explicit version suffix")
            expect(page.locator("#ask-results")).to_contain_text("Patterns may overlap")
            self.assertEqual(dialogs, ["confirm"] * 12)
            expect(page.locator("#compare")).to_be_enabled()
            page.locator("#compare").click()
            expect(page.locator("#compare-entries")).to_contain_text("No observed metadata changes")
            page.locator("#policy-operation").select_option("read")
            page.locator("#policy-kind").select_option("regex")
            page.locator("#policy-pattern").fill("engineering/project-[a]")
            page.locator("#policy-preview").click()
            expect(page.locator("#policy-counts")).to_contain_text("Files: 3")
            expect(page.locator("#policy-approve")).to_be_enabled()
            page.locator("#policy-approve").click()
            expect(page.locator("#policy-revision")).to_contain_text("Managed revision: 1")
            expect(page.locator("#entries")).to_be_empty()
            expect(page.locator("#duplicate-results")).to_be_empty()
            expect(page.locator("#compare-entries")).to_be_empty()
            expect(page.locator("#policy-impact")).to_be_hidden()
            expect(page.locator("#permissions-results")).to_be_empty()
            expect(page.locator("#extraction-metrics")).to_be_empty()
            expect(page.locator("#saved-digest")).to_be_empty()
            expect(page.locator("#review-tags-summary")).to_be_empty()
            expect(page.locator("#review-history-items")).to_be_empty()
            expect(page.locator("#review-tags")).to_be_empty()
            expect(page.locator("#saved-format-details")).to_be_empty()
            expect(page.locator("#extraction-format-details")).to_be_empty()
            expect(page.locator("#saved-metrics")).to_be_empty()
            expect(page.locator("#dependencies-entries")).to_be_empty()
            expect(page.locator("#versions-entries")).to_be_empty()
            expect(page.locator("#versions-digest")).to_be_empty()
            expect(page.locator("#version-comparison-metrics")).to_be_empty()
            expect(page.locator("#version-comparison-hashes")).to_be_empty()
            expect(page.locator("#context-entries")).to_be_empty()
            expect(page.locator("#context-history-results")).to_be_empty()
            expect(page.locator("#ask-results")).to_be_empty()
            expect(page.locator("#scan")).to_be_enabled()
            page.locator("#scan").click()
            expect(page.locator("#scan")).to_be_enabled()
            page.locator("#duplicates").click()
            expect(page.locator("#duplicate-results")).to_contain_text("read_restricted: 2")
            self.assertEqual(dialogs, ["confirm"] * 14)
            expect(page.locator("#context-entries")).to_be_empty()
            expect(page.locator("#context-history-results")).to_be_empty()
            expect(page.locator("#ask-results")).to_be_empty()
            page.locator("#ask-question").fill("search: engineering/project-a")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("No matching permitted observations")
            page.locator("#lang").select_option("es")
            expect(page.get_by_role("button", name="Escanear")).to_be_visible()
            page.get_by_role("button", name="Cerrar sesión").click()
            expect(page.locator("#login")).to_be_visible()
            expect(page.locator("#entries")).to_be_empty()
            expect(page.locator("#duplicate-results")).to_be_empty()
            expect(page.locator("#metrics")).to_be_empty()
            expect(page.locator("#metadata-efficiency")).to_be_empty()
            expect(page.locator("#job-progress")).to_be_empty()
            expect(page.locator("#policy-rules")).to_be_empty()
            expect(page.locator("#compare-entries")).to_be_empty()
            expect(page.locator("#permissions-results")).to_be_empty()
            expect(page.locator("#extraction-metrics")).to_be_empty()
            expect(page.locator("#saved-digest")).to_be_empty()
            expect(page.locator("#review-tags-summary")).to_be_empty()
            expect(page.locator("#review-history-items")).to_be_empty()
            expect(page.locator("#review-tags")).to_be_empty()
            expect(page.locator("#saved-format-details")).to_be_empty()
            expect(page.locator("#extraction-format-details")).to_be_empty()
            expect(page.locator("#saved-metrics")).to_be_empty()
            expect(page.locator("#dependencies-entries")).to_be_empty()
            expect(page.locator("#versions-entries")).to_be_empty()
            expect(page.locator("#versions-digest")).to_be_empty()
            expect(page.locator("#version-comparison-metrics")).to_be_empty()
            expect(page.locator("#version-comparison-hashes")).to_be_empty()
            expect(page.locator("#context-entries")).to_be_empty()
            expect(page.locator("#context-history-results")).to_be_empty()
            expect(page.locator("#ask-results")).to_be_empty()
            self.assertEqual(outside, [])

    def test_resume_after_reload_in_independent_workspace(self) -> None:
        with self.browser_case() as (page, token, dialogs, outside, _):
            self.login(page, token)
            expect(page.locator("#job-progress")).to_contain_text("Attempted: 1")
            page.reload()
            expect(page.get_by_role("button", name="Resume scan")).to_be_visible()
            page.get_by_role("button", name="Resume scan").click()
            expect(page.locator("#job-progress")).to_contain_text("Finished")
            expect(page.locator("#entries")).to_contain_text("engineering")
            expect(page.locator("#scan")).to_be_enabled()
            page.get_by_role("button", name="Sign out").click()
            expect(page.locator("#job-progress")).to_be_empty()
            expect(page.locator("#entries")).to_be_empty()
            self.assertEqual(dialogs, [])
            self.assertEqual(outside, [])

    def test_taxonomy_revision_preview_and_scope_cleanup(self) -> None:
        with self.browser_case(active=False, two_roots=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#taxonomy-load").click()
            expect(page.locator("#taxonomy-current")).to_contain_text("No approved taxonomy")
            page.locator("#taxonomy-rules").fill(".txt=records")
            page.locator('#taxonomy-naming input[value="no_whitespace"]').check()
            page.locator("#taxonomy-preview").click()
            expect(page.locator("#taxonomy-proposal")).to_be_visible()
            expect(page.locator("#taxonomy-groups")).to_contain_text("records")
            page.locator("#taxonomy-rules").fill(".txt=documents")
            expect(page.locator("#taxonomy-proposal")).to_be_hidden()
            expect(page.locator("#taxonomy-approve")).to_be_disabled()
            page.locator("#taxonomy-preview").click()
            expect(page.locator("#taxonomy-approve")).to_be_enabled()
            page.locator("#taxonomy-approve").click()
            expect(page.locator("#taxonomy-current")).to_contain_text("Approved historical revision")
            page.locator("#taxonomy-history-load").click()
            expect(page.locator("#taxonomy-history")).to_contain_text("documents")
            page.locator("#root").select_option("1")
            expect(page.locator("#entries")).to_contain_text("other.txt")
            expect(page.locator("#taxonomy-panel")).to_be_hidden()
            expect(page.locator("#taxonomy-rules")).to_be_empty()
            expect(page.locator("#taxonomy-history")).to_be_empty()
            page.locator("#taxonomy-load").click()
            expect(page.locator("#taxonomy-current")).to_contain_text("No approved taxonomy")
            page.locator("#root").select_option("0")
            expect(page.locator("#entries")).to_contain_text("engineering")
            page.locator("#taxonomy-load").click()
            expect(page.locator("#taxonomy-rules")).to_have_value(".txt=documents")
            page.locator("#taxonomy-withdraw").click()
            expect(page.locator("#taxonomy-summary")).to_contain_text("Withdrawal proposal")
            page.locator("#taxonomy-approve").click()
            expect(page.locator("#taxonomy-current")).to_contain_text("Withdrawn")
            page.locator("#taxonomy-history-load").click()
            expect(page.locator("#taxonomy-history")).to_contain_text("documents")
            expect(page.locator("#taxonomy-history")).to_contain_text("Withdrawn")
            page.locator("#lang").select_option("es")
            expect(page.locator("#taxonomy-current")).to_contain_text("Retirada")
            page.get_by_role("button", name="Cerrar sesión").click()
            expect(page.locator("#taxonomy-history")).to_be_empty()
            expect(page.locator("#taxonomy-rules")).to_be_empty()
            self.assertEqual(outside, [])
            self.assertEqual(dialogs.count("confirm"), 2)

    def test_approved_naming_assessment_and_invalidation(self) -> None:
        with self.browser_case(active=False, two_roots=True, issue_fixture=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            load = page.locator("#taxonomy-load")
            assess = page.locator("#naming-assessment-load")
            panel = page.locator("#naming-assessment")
            status = page.locator("#naming-assessment-status")
            metrics = page.locator("#naming-assessment-metrics")
            rows = page.locator("#naming-assessment-rows")
            table = page.locator("#naming-assessment-table")
            load.click()
            assess.click()
            expect(status).to_contain_text("Not assessed: No approved taxonomy")
            expect(table).to_be_hidden()
            expect(metrics).to_be_empty()
            page.locator("#taxonomy-rules").fill(".txt=records")
            page.locator('#taxonomy-naming input[value="underscore_separator"]').check()
            expect(panel).to_be_hidden()
            page.locator("#taxonomy-preview").click()
            page.locator("#taxonomy-approve").click()
            expect(page.locator("#taxonomy-current")).to_contain_text("Approved historical revision")
            assess.click()
            expect(status).to_have_text("Partial")
            expect(rows).to_contain_text("Underscore separator")
            expect(rows.locator("td").nth(2)).to_have_text("3")
            expect(metrics).to_contain_text("Violating any")
            expect(page.locator("#naming-assessment-coverage")).to_contain_text("not proof of compliance")
            self.assertNotIn("report-copy.txt", panel.inner_text())
            self.assertNotIn("<img", panel.inner_text())
            self.assertEqual(panel.locator("img").count(), 0)
            page.locator("#lang").select_option("es")
            expect(rows).to_contain_text("Separador de guion bajo")
            expect(metrics).to_contain_text("Incumplen alguna")
            page.locator("#lang").select_option("en")
            # Draft edits clear the result, but never alter the saved preference.
            page.locator('#taxonomy-naming input[value="underscore_separator"]').uncheck()
            page.locator('#taxonomy-naming input[value="hyphen_separator"]').check()
            expect(panel).to_be_hidden()
            assess.click()
            expect(rows).to_contain_text("Underscore separator")
            self.assertNotIn("Hyphen separator", rows.inner_text())
            # Switching root clears every result, including the binding.
            page.locator("#root").select_option("1")
            expect(panel).to_be_hidden()
            expect(rows).to_be_empty()
            expect(page.locator("#naming-assessment-binding")).to_be_empty()
            expect(page.locator("#entries")).to_contain_text("other.txt")
            load.click()
            assess.click()
            expect(status).to_contain_text("No approved taxonomy")
            page.locator("#root").select_option("0")
            expect(page.locator("#entries")).to_contain_text("engineering")
            load.click()
            assess.click()
            expect(rows).to_contain_text("Underscore separator")
            page.locator("#scan").click()
            expect(panel).to_be_hidden()
            expect(page.locator("#scan")).to_be_enabled()
            load.click()
            expect(page.locator("#taxonomy-current")).to_contain_text("Stale revision")
            assess.click()
            expect(status).to_contain_text("Not assessed: Stale revision")
            expect(rows).to_be_empty()
            page.locator("#taxonomy-preview").click()
            page.locator("#taxonomy-approve").click()
            expect(panel).to_be_hidden()
            assess.click()
            expect(rows).to_contain_text("Underscore separator")
            page.locator("#taxonomy-withdraw").click()
            page.locator("#taxonomy-approve").click()
            expect(panel).to_be_hidden()
            assess.click()
            expect(status).to_contain_text("Not assessed: Revision withdrawn")
            expect(table).to_be_hidden()
            expect(metrics).to_be_empty()
            page.get_by_role("button", name="Sign out").click()
            expect(panel).to_be_hidden()
            expect(status).to_be_empty()
            expect(rows).to_be_empty()
            self.assertEqual(outside, [])
            self.assertEqual(dialogs, ["confirm"] * 3)

    def test_context_source_switch_and_withdrawal_independent(self) -> None:
        with self.browser_case(active=False, two_roots=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#context-load").click()
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            page.locator("#interview-topic").select_option("goals")
            page.locator("#context-statement").fill("Synthetic goal for source one")
            page.locator("#context-provenance").fill("Synthetic interview")
            page.locator("#context-save").click()
            expect(page.locator("#context-entries")).to_contain_text("Synthetic goal for source one")
            page.locator("#ask-question").fill("context")
            page.locator("#ask-submit").click()
            expect(page.locator("#ask-results")).to_contain_text("Synthetic goal for source one")
            page.locator("#root").select_option("1")
            expect(page.locator("#entries")).to_contain_text("other.txt")
            expect(page.locator("#context-entries")).to_be_empty()
            expect(page.locator("#ask-results")).to_be_empty()
            page.locator("#context-load").click()
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            page.locator("#root").select_option("0")
            expect(page.locator("#entries")).to_contain_text("engineering")
            page.locator("#context-load").click()
            expect(page.locator("#context-entries")).to_contain_text("Synthetic goal for source one")
            page.locator("#context-entries").get_by_role("button", name="Edit entry").click()
            page.locator("#context-withdraw").click()
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            page.locator("#context-history-key").fill("goals")
            page.locator("#context-history-load").click()
            expect(page.locator("#context-history-results")).to_contain_text("Withdrawn")
            expect(page.locator("#context-history-results")).to_contain_text("Synthetic goal for source one")
            page.locator("#lang").select_option("es")
            expect(page.locator("#context-history-results")).to_contain_text("Retirada")
            page.get_by_role("button", name="Cerrar sesión").click()
            expect(page.locator("#context-history-results")).to_be_empty()
            expect(page.locator("#context-statement")).to_be_empty()
            expect(page.locator("#ask-results")).to_be_empty()
            self.assertEqual(dialogs, ["confirm"] * 2)
            self.assertEqual(outside, [])

    def test_context_reentry_preview_approval_and_cleanup(self) -> None:
        with self.browser_case(active=False, two_roots=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            load = page.locator("#context-load")
            preview = page.locator("#context-reentry-preview")
            approve = page.locator("#context-reentry-approve")
            panel = page.locator("#context-reentry-panel")
            summary = page.locator("#context-reentry-summary")
            digest = page.locator("#context-reentry-digest")
            statement = page.locator("#context-statement")
            def enter(text):
                page.locator("#context-key").fill("goal")
                page.locator("#context-category").select_option("preference")
                statement.fill(text)
                page.locator("#context-provenance").fill("Synthetic operator")
            load.click()
            enter("<img src=x onerror=alert(1)>")
            preview.click()
            expect(approve).to_be_enabled()
            expect(summary).to_contain_text("<img src=x onerror=alert(1)>")
            self.assertEqual(summary.locator("img").count(), 0)
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            expect(digest).to_have_text(re.compile(r"^[0-9a-f]{64}$"))
            statement.fill("Edited declaration")
            expect(panel).to_be_hidden()
            expect(approve).to_be_disabled()
            expect(digest).to_be_empty()
            preview.click()
            expect(approve).to_be_enabled()
            page.locator("#lang").select_option("es")
            expect(approve).to_have_text("Aprobar reintroducción exacta")
            expect(summary).to_contain_text("Preferencia")
            page.locator("#lang").select_option("en")
            approve.click()
            expect(page.locator("#context-entries")).to_contain_text("Edited declaration")
            expect(panel).to_be_hidden()
            page.locator("#context-entries").get_by_role("button", name="Edit entry").click()
            expect(preview).to_be_disabled()
            page.locator("#root").select_option("1")
            expect(page.locator("#entries")).to_contain_text("other.txt")
            expect(statement).to_be_empty()
            load.click()
            expect(page.locator("#context-entries")).to_contain_text("No active context entries")
            enter("Second source draft")
            preview.click()
            expect(approve).to_be_enabled()
            page.locator("#root").select_option("0")
            expect(panel).to_be_hidden()
            expect(summary).to_be_empty()
            expect(digest).to_be_empty()
            expect(page.locator("#entries")).to_contain_text("engineering")
            load.click()
            expect(page.locator("#context-entries")).to_contain_text("Edited declaration")
            page.locator("#context-key").fill("another")
            statement.fill("Unsaved declaration")
            page.locator("#context-provenance").fill("Synthetic operator")
            preview.click()
            expect(approve).to_be_enabled()
            page.get_by_role("button", name="Sign out").click()
            expect(panel).to_be_hidden()
            expect(summary).to_be_empty()
            expect(digest).to_be_empty()
            expect(statement).to_be_empty()
            self.assertEqual(dialogs, ["confirm"])
            self.assertEqual(outside, [])

    def test_cancelled_evidence_and_policy_confirmations_do_not_submit(self) -> None:
        with self.browser_case(active=False, dismiss_confirmations=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            writes = []
            page.on("request", lambda request: writes.append(request.url)
                    if request.method == "POST" else None)
            page.locator("#term").fill("report-copy.txt")
            page.get_by_role("button", name="Search", exact=True).click()
            row = page.locator("#entries tr").filter(has_text="report-copy.txt")
            row.get_by_role("button", name="Saved evidence").click()
            expect(page.locator("#saved-status")).to_contain_text("No observation saved")
            page.locator("#saved-record").click()
            expect(page.locator("#saved-status")).to_contain_text("No observation saved")
            expect(page.locator("#saved-digest")).to_be_empty()
            self.assertFalse(any(url.endswith("/api/evidence/record") for url in writes))
            page.locator("#policy-operation").select_option("read")
            page.locator("#policy-kind").select_option("metadata")
            page.locator("#policy-pattern").fill("size>=0")
            page.locator("#policy-preview").click()
            expect(page.locator("#policy-approve")).to_be_enabled()
            page.locator("#policy-approve").click()
            expect(page.locator("#policy-approve")).to_be_enabled()
            self.assertFalse(any(url.endswith("/api/policies/approve") for url in writes))
            self.assertEqual(dialogs, ["confirm", "confirm"])
            page.reload()
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#policy-revision")).to_contain_text("Managed revision: 0")
            page.locator("#term").fill("report-copy.txt")
            page.get_by_role("button", name="Search", exact=True).click()
            page.locator("#entries tr").filter(has_text="report-copy.txt").get_by_role(
                "button", name="Saved evidence").click()
            expect(page.locator("#saved-status")).to_contain_text("No observation saved")
            self.assertEqual(outside, [])

    def browser_post(self, page, path: str, data: dict) -> dict:
        """Simulate an intervening authorized operation in the same session."""
        result = page.evaluate("""async ({path, data}) => {
            const session = await fetch('/api/session').then(r => r.json());
            const response = await fetch(path, {method: 'POST',
                headers: {'Content-Type': 'application/json', 'X-CSRF-Token': session.csrf},
                body: JSON.stringify(data)});
            return {status: response.status, data: await response.json()};
        }""", {"path": path, "data": data})
        self.assertEqual(result["status"], 200, result)
        return result["data"]

    def test_intervening_observation_blocks_stale_review_and_clears_editor(self) -> None:
        with self.browser_case(active=False) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#term").fill("report-copy.txt")
            page.get_by_role("button", name="Search", exact=True).click()
            row = page.locator("#entries tr").filter(has_text="report-copy.txt")
            row.get_by_role("button", name="Saved evidence").click()
            expect(page.locator("#saved-status")).to_contain_text("No observation saved")
            with page.expect_response(lambda response: response.url.endswith("/api/evidence/record")) as pending:
                page.locator("#saved-record").click()
            initial = pending.value.json()
            expect(page.locator("#saved-digest")).to_contain_text(initial["evidence_digest"])
            request = pending.value.request.post_data_json
            replacement = self.browser_post(page, "/api/evidence/record", request)
            self.assertNotEqual(initial["evidence_digest"], replacement["evidence_digest"])
            page.locator("#review-label").select_option("S3")
            with page.expect_response(lambda response: response.url.endswith("/api/evidence/review")) as rejected:
                page.locator("#review-submit").click()
            self.assertEqual(rejected.value.status, 409)
            self.assertEqual(rejected.value.json()["error"], "stale_evidence_digest")
            expect(page.locator("#message")).to_contain_text("stale_evidence_digest")
            expect(page.locator("#saved-evidence-panel")).to_be_hidden()
            expect(page.locator("#saved-digest")).to_be_empty()
            expect(page.locator("#review-tags")).to_be_empty()
            row.get_by_role("button", name="Saved evidence").click()
            expect(page.locator("#saved-digest")).to_contain_text(replacement["evidence_digest"])
            expect(page.locator("#saved-review")).to_contain_text("Awaiting human review")
            self.assertEqual(dialogs, ["confirm", "confirm"])
            self.assertEqual(outside, [])

    def test_intervening_scan_blocks_stale_policy_preview_and_clears_workspace(self) -> None:
        with self.browser_case(active=False) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#policy-operation").select_option("read")
            page.locator("#policy-kind").select_option("subtree")
            page.locator("#policy-pattern").fill("engineering/project-a")
            page.locator("#policy-preview").click()
            expect(page.locator("#policy-approve")).to_be_enabled()
            self.browser_post(page, "/api/scan", {})
            with page.expect_response(lambda response: response.url.endswith("/api/policies/approve")) as rejected:
                page.locator("#policy-approve").click()
            self.assertEqual(rejected.value.status, 409)
            self.assertEqual(rejected.value.json()["error"], "stale_policy_preview")
            expect(page.locator("#login")).to_be_visible()
            expect(page.locator("#policy-digest")).to_be_empty()
            expect(page.locator("#entries")).to_be_empty()
            expect(page.locator("#saved-digest")).to_be_empty()
            expect(page.locator("#message")).to_contain_text("policy preview is no longer current")
            page.reload()
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#policy-revision")).to_contain_text("Managed revision: 0")
            self.assertEqual(dialogs, ["confirm"])
            self.assertEqual(outside, [])

    def test_separate_graphical_setup_creates_only_selected_configuration(self) -> None:
        with self.browser_case(setup_mode=True) as (page, token, dialogs, outside, _):
            expect(page.locator("#login")).to_be_visible()
            page.locator("#token").fill(token)
            page.get_by_role("button", name="Setup sign in").click()
            expect(page.locator("#workspace")).to_be_visible()
            destination = Path(page.locator("#destination").inner_text())
            self.assertFalse(destination.exists())
            expect(page.locator("#preview")).to_be_disabled()
            page.locator("#root-list input[value='0']").check()
            page.locator("#preview").click()
            expect(page.locator("#digest")).not_to_be_empty()
            expect(page.locator("#create")).to_be_disabled()
            page.locator("#root-list input[value='1']").check()
            expect(page.locator("#digest")).to_be_empty()
            page.locator("#root-list input[value='0']").uncheck()
            page.locator("#lang").select_option("es")
            expect(page.locator("#preview")).to_have_text("Previsualizar selección")
            page.locator("#preview").click()
            expect(page.locator("#selected-roots")).to_contain_text("second")
            page.locator("#confirm").check()
            page.locator("#create").click()
            expect(page.locator("#done")).to_be_visible()
            expect(page.locator("#config-path")).to_have_text(str(destination / "docrefactor.toml"))
            cfg = load_config(destination / "docrefactor.toml")
            self.assertEqual(cfg.roots, (destination.parent / "workspace" / "second",))
            self.assertFalse(cfg.state.exists())
            self.assertEqual((cfg.roots[0] / "other.txt").read_text(), "fictional second source")
            page.reload()
            expect(page.locator("#done")).to_be_visible()
            expect(page.locator("#config-path")).to_have_text(str(destination / "docrefactor.toml"))
            expect(page.locator("#preview")).to_be_disabled()
            page.locator("#logout").click()
            expect(page.locator("#login")).to_be_visible()
            expect(page.locator("#destination")).to_be_empty()
            expect(page.locator("#root-list")).to_be_empty()
            self.assertEqual(dialogs, [])
            self.assertEqual(outside, [])

    def test_source_and_issue_diagnostics_clear_on_navigation_and_logout(self) -> None:
        with self.browser_case(active=False, two_roots=True, issue_fixture=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#source-status-load").click()
            expect(page.locator("#source-status-result")).to_contain_text("Matches recorded observation")
            page.locator("#change-status-load").click()
            expect(page.locator("#change-status-result")).to_contain_text("Full scan required")
            expect(page.locator("#change-status-result")).to_contain_text("No trusted change journal")
            page.locator("#scoped-report-load").click()
            expect(page.locator("#scoped-report-result")).to_contain_text("Source: 1")
            page.locator("#issue-category").fill("metadata_unavailable")
            page.locator("#issue-load").click()
            expect(page.locator("#issue-empty")).to_be_visible()
            page.locator("#issue-category").fill("restricted")
            page.locator("#issue-load").click()
            expect(page.locator("#issue-results")).to_contain_text("Restricted path (hidden)")
            expect(page.locator("#issue-results")).not_to_contain_text("hidden.secret")
            page.locator("#job-events-load").click()
            expect(page.locator("#job-event-results")).to_contain_text("Finished")
            page.locator("#root").select_option("1")
            expect(page.locator("#entries")).to_contain_text("other.txt")
            expect(page.locator("#change-status-result")).to_be_empty()
            expect(page.locator("#scoped-report-result")).to_be_empty()
            expect(page.locator("#issue-category")).to_have_value("")
            expect(page.locator("#issue-results")).to_be_empty()
            expect(page.locator("#source-status-result")).to_be_empty()
            expect(page.locator("#job-event-results")).to_be_empty()
            page.locator("#issue-load").click()
            expect(page.locator("#issue-empty")).to_be_visible()
            page.locator("#source-status-load").click()
            expect(page.locator("#source-status-result")).to_contain_text("Matches recorded observation")
            page.get_by_role("button", name="Sign out").click()
            expect(page.locator("#source-status-result")).to_be_empty()
            expect(page.locator("#issue-results")).to_be_empty()
            expect(page.locator("#job-event-coverage")).to_be_empty()
            self.assertEqual(dialogs, [])
            self.assertEqual(outside, [])

    def test_initial_session_probe_gates_login_in_both_processes(self) -> None:
        for setup_mode in (False, True):
            with self.subTest(setup_mode=setup_mode):
                with self.browser_case(active=False, setup_mode=setup_mode) as (page, token, dialogs, outside, _):
                    expect(page.locator("#login-submit")).to_be_enabled()
                    observed = []

                    def intercept(route: object) -> None:
                        if route.request.method != "GET":
                            route.continue_()
                            return
                        # Evaluate the form while the startup session probe is
                        # still outstanding, before returning its 401 response.
                        observed.append((page.locator("#token").is_disabled(),
                                         page.locator("#login-submit").is_disabled()))
                        route.fulfill(status=401, content_type="application/json",
                                      body='{"error":"authentication_required"}')

                    page.route("**/api/session", intercept)
                    page.reload()
                    expect(page.locator("#login-submit")).to_be_enabled()
                    self.assertEqual(observed, [(True, True)])
                    page.locator("#token").fill(token)
                    page.locator("#login-submit").click()
                    expect(page.locator("#workspace")).to_be_visible()
                    self.assertEqual(dialogs, [])
                    self.assertEqual(outside, [])

    def test_batch_reload_explicit_steps_and_root_session_cleanup(self) -> None:
        with self.browser_case(active=False, two_roots=True) as (page, token, dialogs, outside, _):
            self.login(page, token)
            page.locator("#term").fill("report.txt")
            page.locator("#search-form").get_by_role("button", name="Search", exact=True).click()
            expect(page.locator("#entries")).to_contain_text("engineering/project-a/report.txt")
            expect(page.locator("#entries")).to_contain_text("engineering/project-b/report.txt")
            page.locator("#entries tr").filter(has_text="engineering/project-a/report.txt").get_by_role(
                "button", name="Add to batch").click()
            page.locator("#entries tr").filter(has_text="engineering/project-b/report.txt").get_by_role(
                "button", name="Add to batch").click()
            expect(page.locator("#batch-selection-count")).to_contain_text("2 / 96")
            page.locator("#batch-preview").click()
            expect(page.locator("#batch-preview-result")).to_contain_text("Pending: 2")
            expect(page.locator("#batch-digest")).not_to_be_empty()
            page.locator("#batch-start").click()
            expect(page.locator("#batch-progress")).to_contain_text("Pending: 2")
            page.locator("#batch-step").click()
            expect(page.locator("#batch-progress")).to_contain_text("Completed: 1")
            page.reload()
            expect(page.locator("#workspace")).to_be_visible()
            expect(page.locator("#batch-progress")).to_be_empty()
            page.locator("#batch-list-load").click()
            expect(page.locator("#batch-list")).to_contain_text("Pending: 1")
            page.locator("#batch-status-load").click()
            expect(page.locator("#batch-progress")).to_contain_text("Completed: 1")
            page.locator("#batch-step").click()
            expect(page.locator("#batch-progress")).to_contain_text("Completed: 2")
            expect(page.locator("#batch-step")).to_be_disabled()
            page.locator("#graph-coverage-load").click()
            expect(page.locator("#graph-coverage-result")).to_contain_text("References not evaluated: 2")
            page.locator("#root").select_option("1")
            expect(page.locator("#entries")).to_contain_text("other.txt")
            expect(page.locator("#batch-progress")).to_be_empty()
            expect(page.locator("#graph-coverage-result")).to_be_empty()
            expect(page.locator("#batch-list option")).to_have_count(0)
            page.locator("#batch-list-load").click()
            expect(page.locator("#batch-list option")).to_have_count(0)
            page.get_by_role("button", name="Sign out").click()
            expect(page.locator("#batch-digest")).to_be_empty()
            expect(page.locator("#batch-items")).to_be_empty()
            self.assertEqual(dialogs, ["confirm", "confirm", "confirm"])
            self.assertEqual(outside, [])

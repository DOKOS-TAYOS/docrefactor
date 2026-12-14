"""HTTP/ASGI boundary tests; skipped in the intentionally dependency-free install."""

from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from pathlib import Path

from docrefactor.demo import initialize
from docrefactor.core import load_config

try:
    from docrefactor.server import create_app
except ModuleNotFoundError as error:
    if error.name not in {"fastapi", "pydantic", "starlette"}:
        raise
    create_app = None


@unittest.skipIf(create_app is None, "optional server dependencies not installed")
class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        workspace = Path(temp.name).resolve() / "workspace"
        initialize(workspace, synthetic=True)
        self.workspace = workspace
        self.token = "synthetic-only-test-token-" + "x" * 24
        self.app = create_app(workspace / "docrefactor.toml", self.token)
        self.cookie = ""
        self.csrf = ""

    def request(
        self, path: str, method: str = "GET", data: object = None,
        *, authenticated: bool = True, origin: str = "http://127.0.0.1:8765",
        host: str = "127.0.0.1:8765", csrf: bool = True,
        client: str = "127.0.0.1",
    ) -> tuple[int, dict[str, str], bytes]:
        body = json.dumps(data).encode() if data is not None else b""
        headers = [(b"host", host.encode())]
        if method == "POST":
            headers.extend([
                (b"origin", origin.encode()), (b"content-length", str(len(body)).encode()),
                (b"content-type", b"application/json"),
            ])
        if authenticated and self.cookie:
            headers.append((b"cookie", self.cookie.encode()))
        if authenticated and csrf and self.csrf:
            headers.append((b"x-csrf-token", self.csrf.encode()))
        route, _, query = path.partition("?")
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
            "method": method, "scheme": "http", "path": route, "root_path": "",
            "raw_path": route.encode(), "query_string": query.encode(), "headers": headers,
            "client": (client, 12345), "server": ("127.0.0.1", 8765),
        }
        messages = []
        sent = False

        async def receive() -> dict:
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message: dict) -> None:
            messages.append(message)

        asyncio.run(self.app(scope, receive, send))
        first = messages[0]
        return (
            first["status"], {k.decode(): v.decode() for k, v in first["headers"]},
            b"".join(m.get("body", b"") for m in messages[1:]),
        )

    def login(self) -> None:
        status, headers, body = self.request("/api/session", "POST", {"token": self.token})
        self.assertEqual(status, 200)
        cookie = headers["set-cookie"]
        self.assertIn("HttpOnly", cookie)
        self.assertIn("SameSite=strict", cookie)
        self.cookie = cookie.split(";", 1)[0]
        self.csrf = json.loads(body)["csrf"]

    def test_authentication_and_public_shell(self) -> None:
        for path in ("/api/config", "/api/report", "/api/tree", "/api/search?term=report"):
            self.assertEqual(self.request(path)[0], 401)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 401)
        status, headers, body = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"DocRefactor", body)
        self.assertEqual(headers["cache-control"], "no-store")
        self.assertIn("frame-ancestors 'none'", headers["content-security-policy"])
        self.assertEqual(self.request("/assets/app.js")[0], 200)

    def test_loopback_and_origin_guards(self) -> None:
        self.assertEqual(self.request("/", host="evil.example")[0], 403)
        self.assertEqual(self.request("/", client="192.0.2.1")[0], 403)
        self.assertEqual(self.request("/api/session", "POST", {"token": self.token},
                                      origin="https://evil.example")[0], 403)

    def test_report_before_first_scan_distinguishes_missing_state(self) -> None:
        self.login()
        state = self.workspace / ".docrefactor"
        self.assertFalse(state.exists())
        status, _, body = self.request("/api/report")
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body), {"error": "no_scan_for_current_scope"})
        self.assertFalse(state.exists())
        # An existing state directory with an absent DB is not a fresh setup.
        state.mkdir(mode=0o700)
        status, _, body = self.request("/api/report")
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body), {"error": "operation_failed"})
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        status, _, body = self.request("/api/report")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["status"], "completed")

    def test_login_scan_tree_and_logout(self) -> None:
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {}, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        status, _, body = self.request("/api/tree?limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["items"]), 1)
        self.assertEqual(self.request("/api/search?term=report")[0], 200)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.assertEqual(self.request("/api/config")[0], 401)

    def test_recorded_tree_summaries_are_scoped_bounded_and_literal(self) -> None:
        from unittest.mock import patch

        from docrefactor.demo import FIXTURE

        root = self.workspace / "copy"
        for name, content in (("literal_%/deep/a.txt", b"abc"),
                              ("literal_X/other.txt", b"outside"),
                              ("literal_%0/no.txt", b"outside")):
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        self.assertEqual(self.request("/api/tree?summaries=true")[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)

        def rows(path: str) -> dict:
            status, _, body = self.request(path)
            self.assertEqual(status, 200, body)
            return {item["relative_path"]: item for item in json.loads(body)["items"]}

        plain = rows("/api/tree")
        self.assertNotIn("descendant_summary", plain["engineering"])
        tree = rows("/api/tree?summaries=true")
        expected_bytes = sum(len(data.encode("utf-8")) for name, data in FIXTURE.items()
                             if name.startswith("engineering/"))
        self.assertEqual(tree["engineering"]["descendant_summary"], {
            "files": 4, "directories": 2, "logical_bytes": str(expected_bytes),
            "max_depth": 2, "complete": True, "bytes_complete": True,
        })
        self.assertEqual(tree["empty"]["descendant_summary"], {
            "files": 0, "directories": 0, "logical_bytes": "0",
            "max_depth": 0, "complete": True, "bytes_complete": True,
        })
        literal = tree["literal_%"]["descendant_summary"]
        self.assertEqual((literal["files"], literal["directories"], literal["logical_bytes"],
                          literal["max_depth"]), (1, 1, "3", 2))
        note = rows("/api/search?term=notes.md&summaries=true")["engineering/project-a/notes.md"]
        self.assertEqual(note["logical_bytes"], str(len(FIXTURE[note["relative_path"]].encode("utf-8"))))
        with patch("docrefactor.query.SUMMARY_DIRECTORY_BUDGET", 1):
            partial = rows("/api/tree?summaries=true")["engineering"]["descendant_summary"]
            self.assertFalse(partial["complete"])
            self.assertFalse(partial["bytes_complete"])
            self.assertLessEqual(partial["files"] + partial["directories"], 1)
        with patch("docrefactor.query.SUMMARY_PAGE_BUDGET", 1):
            limited = rows("/api/tree?summaries=true")
            self.assertIsNone(limited["engineering"]["descendant_summary"])
        self.assertEqual(self.request("/api/tree?root=1&summaries=true")[0], 409)

    def test_review_queue_scope_requires_authentication_and_known_parent(self) -> None:
        from urllib.parse import urlencode

        for relative in ("literal_%/deep/a.txt", "literal_X/b.txt", "literal_%0/c.txt"):
            target = self.workspace / "copy" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("fictional", encoding="utf-8")
        url = "/api/review-queue?" + urlencode({"parent": "literal_%"})
        self.assertEqual(self.request(url)[0], 401)
        self.login()
        status, _, body = self.request("/api/scan", "POST", {})
        self.assertEqual(status, 200)
        scan_id = json.loads(body)["scan_id"]
        status, _, body = self.request(url + "&scan_id=" + scan_id)
        self.assertEqual(status, 200, body)
        result = json.loads(body)
        self.assertEqual(result["parent"], "literal_%")
        self.assertEqual(result["coverage_summary"]["by_format"],
                         {"text": {"not_observed": 1, "completed": 0, "partial": 0}})
        partial = json.loads(self.request(url + "&filter_by=partial_observation&scan_id=" + scan_id)[2])
        self.assertEqual(partial["items"], [])
        self.assertEqual(partial["coverage_summary"], result["coverage_summary"])
        candidates = json.loads(self.request(url + "&filter_by=extraction_candidate&scan_id=" + scan_id)[2])
        self.assertEqual(candidates["unobserved_extraction"]["candidate"], 1)
        self.assertEqual(candidates["items"][0]["extraction_readiness"]["candidate"], True)
        self.assertFalse(candidates["items"][0]["extraction_readiness"]["previously_rejected"])
        self.assertEqual([item["relative_path"] for item in result["items"]],
                         ["literal_%/deep/a.txt"])
        self.assertFalse(result["source_contents_read"])
        self.assertEqual(result["tag_summary"]["reviewed_documents"], 0)
        self.assertEqual(result["tag_summary"]["counts"]["credentials"], {"present": 0, "suspected": 0})
        status, _, body = self.request("/api/review-queue?parent=nonexistent")
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "unknown_review_queue_directory")
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        status, _, body = self.request(url + "&scan_id=" + scan_id)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(body)["error"], "stale_evidence_scan")

    def test_duplicate_confirmation_and_no_write_endpoint(self) -> None:
        self.login()
        status, _, inventory = self.request("/api/scan", "POST", {})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(inventory)["status"], "completed", inventory)
        self.assertEqual(self.request("/api/duplicates", "POST", {"confirmed": False})[0], 409)
        status, _, body = self.request("/api/duplicates", "POST", {"confirmed": True})
        self.assertEqual(status, 200)
        result = json.loads(body)
        self.assertEqual(result["status"], "completed", result)
        self.assertEqual(len(result["groups"]), 1, result)
        self.assertFalse(result["groups"][0]["eligible_for_removal"])
        self.assertEqual(self.request("/api/apply", "POST", {})[0], 404)

    def test_validation_does_not_echo_secret_and_body_is_bounded(self) -> None:
        invalid = "synthetic-secret-" + "x" * 300
        status, _, body = self.request("/api/session", "POST", {"token": invalid})
        self.assertEqual(status, 422)
        self.assertNotIn(invalid.encode(), body)
        self.assertEqual(self.request("/api/session", "POST", {"token": "x"*5000})[0], 413)

    def test_login_rate_limit(self) -> None:
        for _ in range(10):
            self.assertEqual(self.request("/api/session", "POST", {"token": "wrong"})[0], 401)
        self.assertEqual(self.request("/api/session", "POST", {"token": "wrong"})[0], 429)

    def test_scoped_jobs_authentication_and_checkpoints(self) -> None:
        self.assertEqual(self.request("/api/jobs")[0], 401)
        self.assertEqual(self.request("/api/jobs/start", "POST", {})[0], 401)
        self.login()
        self.assertEqual(json.loads(self.request("/api/jobs")[2]), {"jobs": []})
        self.assertEqual(self.request("/api/jobs/start", "POST", {}, csrf=False)[0], 403)
        status, _, body = self.request("/api/jobs/start", "POST", {})
        self.assertEqual(status, 200)
        row = json.loads(body)
        path = "/api/jobs/" + row["scan_id"]
        self.assertEqual(self.request(path, authenticated=False)[0], 401)
        self.assertEqual(self.request(path + "/step", "POST", {}, csrf=False)[0], 403)
        self.assertEqual(self.request(path + "/step", "POST", {"batch_size": 0})[0], 422)
        self.assertEqual(self.request(path + "/cancel", "POST", {}, csrf=False)[0], 403)
        row = json.loads(self.request(path + "/step", "POST", {"batch_size": 1})[2])
        self.assertEqual(row["attempted"], 1)
        self.assertEqual(self.request("/api/report")[0], 409)
        self.assertEqual(json.loads(self.request(path)[2]), row)
        row = json.loads(self.request(path + "/step", "POST", {"batch_size": 100})[2])
        self.assertEqual(row["state"], "finished")
        self.assertEqual(self.request("/api/report")[0], 200)

    def test_cancelled_jobs_and_history_comparison(self) -> None:
        self.login()
        first = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        job = json.loads(self.request("/api/jobs/start", "POST", {})[2])["scan_id"]
        path = "/api/jobs/" + job
        self.assertEqual(self.request(path + "/cancel", "POST", {})[0], 200)
        self.assertEqual(self.request(path + "/step", "POST", {})[0], 409)
        second = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        status, _, body = self.request("/api/history")
        self.assertEqual(status, 200)
        self.assertEqual([x["scan_id"] for x in json.loads(body)["scans"]], [second, first])
        route = "/api/compare?base_id=" + first + "&target_id=" + second
        self.assertEqual(self.request(route, authenticated=False)[0], 401)
        status, _, body = self.request(route)
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["items"], [])
        self.assertEqual(self.request("/api/history", authenticated=False)[0], 401)

    def test_policy_preview_and_approval_are_authenticated_and_scope_bound(self) -> None:
        rule = {"operation": "read", "kind": "regex", "pattern": "engineering/project-[a]"}
        self.assertEqual(self.request("/api/policies")[0], 401)
        self.assertEqual(self.request("/api/policies/preview", "POST", rule)[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        self.assertEqual(self.request("/api/policies/preview", "POST", rule, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/policies/preview", "POST",
                                      {**rule, "pattern": "(a+)+"})[0], 409)
        status, _, body = self.request("/api/policies/preview", "POST", rule)
        self.assertEqual(status, 200)
        preview = json.loads(body)
        self.assertEqual(preview["counts"]["files"], 3)
        request = {**rule, "approval_digest": preview["approval_digest"], "confirmed": True}
        self.assertEqual(self.request("/api/policies/approve", "POST", request, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/policies/approve", "POST", {**request, "confirmed": False})[0], 409)
        self.assertEqual(self.request("/api/policies/approve", "POST", {**request, "pattern": "other"})[0], 409)
        self.assertEqual(self.request("/api/policies/approve", "POST", request)[0], 200)
        self.assertEqual(self.request("/api/report")[0], 409)
        self.assertEqual(json.loads(self.request("/api/policies")[2])["managed_revision"], 1)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        result = json.loads(self.request("/api/duplicates", "POST", {"confirmed": True})[2])
        self.assertEqual(result["groups"], [])
        self.assertEqual(result["issues"]["read_restricted"], 2)

    def test_permission_and_extraction_require_auth_csrf_and_confirmation(self) -> None:
        self.assertEqual(self.request("/api/permissions", "POST", {"confirmed": True})[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        self.assertEqual(self.request("/api/permissions", "POST", {"confirmed": True}, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/permissions", "POST", {"confirmed": False})[0], 409)
        status, _, body = self.request("/api/permissions", "POST", {"confirmed": True, "limit": 1})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["effective_access"], "not_evaluated")
        result = json.loads(self.request("/api/search?term=notes.md")[2])
        item = result["items"][0]["item_id"]
        request = {"confirmed": True, "item_id": item}
        self.assertEqual(self.request("/api/extract", "POST", request, authenticated=False)[0], 401)
        self.assertEqual(self.request("/api/extract", "POST", request, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/extract", "POST", {**request, "confirmed": False})[0], 409)
        status, _, body = self.request("/api/extract", "POST", request)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["sensitivity"], "unclassified")
        self.assertFalse(json.loads(body)["egress_authorized"])

    def test_evidence_review_and_dependencies_boundaries(self) -> None:
        self.assertEqual(self.request("/api/evidence?item_id=x")[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        item = json.loads(self.request("/api/search?term=notes.md")[2])["items"][0]["item_id"]
        request = {"item_id": item, "confirmed": True}
        self.assertEqual(self.request("/api/evidence/record", "POST", request, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/evidence/record", "POST", {**request, "confirmed": False})[0], 409)
        status, _, body = self.request("/api/evidence/record", "POST", request)
        self.assertEqual(status, 200, body)
        result = json.loads(body)
        self.assertEqual(json.loads(self.request("/api/evidence?item_id=" + item)[2]), result)
        review = {**request, "evidence_digest": result["evidence_digest"], "label": "S3"}
        self.assertEqual(self.request("/api/evidence/review", "POST", review, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/evidence/review", "POST", {**review, "label": "S0"})[0], 409)
        status, _, body = self.request("/api/evidence/review", "POST", review)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["review"]["label"], "S3")
        self.assertFalse(json.loads(body)["egress_authorized"])
        route = "/api/dependencies?item_id=" + item
        self.assertEqual(self.request(route, authenticated=False)[0], 401)
        self.assertFalse(json.loads(self.request(route)[2])["absence_proven"])

    def test_version_candidate_and_explicit_designation_api(self) -> None:
        self.assertEqual(self.request("/api/versions?item_id=x")[0], 401)
        self.login()
        folder = self.workspace / "copy/administration"
        (folder / "test_v1.txt").write_text("first")
        (folder / "test_v2.txt").write_text("second version")
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        item = json.loads(self.request("/api/search?term=test_v1.txt")[2])["items"][0]["item_id"]
        status, _, body = self.request("/api/versions?item_id=" + item)
        self.assertEqual(status, 200, body)
        result = json.loads(body)
        self.assertTrue(result["candidate_found"])
        self.assertIsNone(result["designation"])
        data = {"confirmed": True, "item_id": item, "selected_item_id": item,
                "approval_digest": result["approval_digest"]}
        self.assertEqual(self.request("/api/versions/designate", "POST", data, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/versions/designate", "POST", {**data, "confirmed": False})[0], 409)
        status, _, body = self.request("/api/versions/designate", "POST", data)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["designation"]["selected_item_id"], item)
        self.assertFalse(json.loads(body)["archive_authorized"])
        self.assertEqual(self.request("/api/versions/designate", "POST", data)[0], 409)

    def test_office_analysis_and_partial_evidence_api(self) -> None:
        from test_formats import sample_docx

        self.assertEqual(self.request("/api/config")[0], 401)
        self.login()
        config = json.loads(self.request("/api/config")[2])
        self.assertIn(".docx", config["extraction"]["available_extensions"])
        self.assertFalse(config["extraction"]["os_sandbox"])
        (self.workspace / "copy" / "sample.docx").write_bytes(sample_docx())
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        item = json.loads(self.request("/api/search?term=sample.docx")[2])["items"][0]["item_id"]
        body = {"item_id": item, "confirmed": True}
        status, _, raw = self.request("/api/extract", "POST", body)
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(result["content_coverage"], "partial_office_xml")
        self.assertFalse(result["egress_authorized"])
        self.assertNotIn("fictional", raw.decode())
        status, _, raw = self.request("/api/evidence/record", "POST", body)
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw)["observation"]["status"], "partial")

    def test_review_tags_correction_history_and_stale_prior(self) -> None:
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        item = json.loads(self.request("/api/search?term=notes.md")[2])["items"][0]["item_id"]
        request = {"item_id": item, "confirmed": True}
        status, _, raw = self.request("/api/evidence/record", "POST", request)
        self.assertEqual(status, 200, raw)
        evidence = json.loads(raw)
        body = {**request, "evidence_digest": evidence["evidence_digest"], "label": "S3",
                "tags": {"credentials": "present"}}
        status, _, raw = self.request("/api/evidence/review", "POST", body)
        self.assertEqual(status, 200, raw)
        first = json.loads(raw)["review"]
        body = {**body, "label": "S4", "previous_review_id": first["review_id"]}
        self.assertEqual(self.request("/api/evidence/review", "POST", body, csrf=False)[0], 403)
        status, _, raw = self.request("/api/evidence/review", "POST", body)
        self.assertEqual(status, 200, raw)
        second = json.loads(raw)["review"]
        self.assertEqual(second["tags"], {"credentials": "present"})
        self.assertEqual(self.request("/api/evidence/review", "POST", body)[0], 409)
        route = "/api/evidence/reviews?item_id=" + item
        self.assertEqual(self.request(route, authenticated=False)[0], 401)
        self.assertEqual(json.loads(self.request(route)[2])["items"], [first, second])

    def test_version_content_comparison_boundaries(self) -> None:
        self.login()
        folder = self.workspace / "copy/administration"
        (folder / "compare_v1.txt").write_text("first")
        (folder / "compare_v2.txt").write_text("second")
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        items = json.loads(self.request("/api/search?term=compare_v")[2])["items"]
        ids = {x["relative_path"]: x["item_id"] for x in items}
        left = ids["administration/compare_v1.txt"]
        right = ids["administration/compare_v2.txt"]
        family = json.loads(self.request("/api/versions?item_id=" + left)[2])
        data = {"confirmed": True, "item_id": left, "other_item_id": right,
                "family_digest": family["family_digest"]}
        self.assertEqual(self.request("/api/versions/compare", "POST", data, authenticated=False)[0], 401)
        self.assertEqual(self.request("/api/versions/compare", "POST", data, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/versions/compare", "POST", {**data, "confirmed": False})[0], 409)
        status, _, raw = self.request("/api/versions/compare", "POST", data)
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        self.assertFalse(result["byte_equality"])
        self.assertEqual(result["lexical_similarity"]["status"], "insufficient_text_tokens")
        self.assertFalse(result["archive_authorized"])

    def test_context_and_model_free_analytics_authentication(self) -> None:
        self.assertEqual(self.request("/api/context")[0], 401)
        self.login()
        status, _, raw = self.request("/api/context")
        self.assertEqual(status, 200, raw)
        scope = json.loads(raw)["scope_digest"]
        body = {"key": "taxonomy", "category": "preference", "statement": "Synthetic taxonomy",
                "provenance": "synthetic interview", "expected_scope": scope, "confirmed": True}
        self.assertEqual(self.request("/api/context/revise", "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/context/revise", "POST", {**body, "confirmed": False})[0], 409)
        status, _, raw = self.request("/api/context/revise", "POST", body)
        self.assertEqual(status, 200, raw)
        entry = json.loads(raw)["entries"][0]
        self.assertEqual(self.request("/api/context/revise", "POST", body)[0], 409)
        self.assertEqual(json.loads(self.request("/api/context/history?key=taxonomy")[2])["entries"], [entry])
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        request = {"question": "resumen"}
        self.assertEqual(self.request("/api/ask", "POST", request, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/ask", "POST", {"question": "delete everything"})[0], 409)
        status, _, raw = self.request("/api/ask", "POST", request)
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw)["model_calls"], 0)
        self.assertFalse(json.loads(raw)["source_writes"])
        status, _, raw = self.request("/api/ask", "POST", {"question": "contexto"})
        self.assertEqual(status, 200, raw)
        self.assertEqual(json.loads(raw)["entries"], [entry])
        status, _, raw = self.request("/api/ask", "POST", {"question": "folders"})
        self.assertEqual(status, 200, raw)
        self.assertTrue(json.loads(raw)["items"])

    def test_manual_plan_api_exact_binding_without_taxonomy(self) -> None:
        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        cfg = load_config(self.workspace / "docrefactor.toml")
        from docrefactor.storage import database

        with database(cfg.state, create=False, config=cfg) as db:
            item = db.execute("SELECT item_id FROM entries WHERE scan_id=? AND relative_path=?",
                              (scan_id, "engineering/project-a/notes.md")).fetchone()[0]
        body = {"expected_scope": cfg.scope_digest, "scan_id": scan_id,
                "revision_id": None, "targets": [], "manual_moves": [item + "=empty/notes.md"]}
        route = "/api/plans/preview"
        self.assertEqual(self.request(route, "POST", body, csrf=False)[0], 403)
        for changes in ({"targets": ["notes=empty"]}, {"revision_id": 1}, {"manual_moves": []},
                        {"renames": [item + "=other.md"]}):
            self.assertEqual(self.request(route, "POST", {**body, **changes})[0], 422)
        status, _, raw = self.request(route, "POST", body)
        self.assertEqual(status, 200, raw)
        proposal = json.loads(raw)
        approval = {**body, "revision_digest": proposal["revision_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request("/api/plans/save", "POST",
                                      {**approval, "manual_moves": [item + "=empty/other.md"]})[0], 409)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.login()
        self.assertEqual(self.request("/api/plans/save", "POST", approval)[0], 409)
        fresh = json.loads(self.request(route, "POST", body)[2])
        approval["session_binding"] = fresh["session_binding"]
        status, _, raw = self.request("/api/plans/save", "POST", approval)
        self.assertEqual(status, 200, raw)
        saved = json.loads(raw)
        self.assertIsNone(saved["taxonomy_revision_id"])
        self.assertFalse(saved["execution_authorized"])
        self.assertEqual(json.loads(self.request("/api/plans/current")[2])["revision"], saved)
        self.assertFalse((self.workspace / "copy/empty/notes.md").exists())

    def test_duplicate_retirement_api_requires_read_consent_and_exact_binding(self) -> None:
        from docrefactor.query import page

        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        cfg = load_config(self.workspace / "docrefactor.toml")
        ids = {x["relative_path"]: x["item_id"] for x in page(cfg, 0, term="report")["items"]}
        keep = ids["engineering/project-a/report.txt"]
        retire = ids["engineering/project-a/report-copy.txt"]
        body = {"expected_scope": cfg.scope_digest, "scan_id": scan_id, "revision_id": None,
                "targets": [], "manual_moves": [retire + "=empty/report-copy.txt"],
                "duplicate_keep_item_id": keep, "confirm_duplicate_read": True}
        route = "/api/plans/preview"
        self.assertEqual(self.request(route, "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request(route, "POST", {**body, "confirm_duplicate_read": False})[0], 422)
        self.assertEqual(self.request(route, "POST", {**body, "comparison_digest": "0" * 64})[0], 422)
        status, _, raw = self.request(route, "POST", body)
        self.assertEqual(status, 200, raw)
        proposal = json.loads(raw)
        approval = {**body, "revision_digest": proposal["revision_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request("/api/plans/save", "POST",
                                      {**approval, "confirm_duplicate_read": False})[0], 422)
        self.assertEqual(self.request("/api/plans/save", "POST",
                                      {**approval, "duplicate_keep_item_id": None,
                                       "confirm_duplicate_read": False})[0], 409)
        status, _, raw = self.request("/api/plans/save", "POST", approval)
        self.assertEqual(status, 200, raw)
        saved = json.loads(raw)
        self.assertEqual(saved["duplicate_retirement"]["keep_item_id"], keep)
        self.assertFalse(saved["duplicate_retirement"]["archive_authorized"])
        self.assertEqual(json.loads(self.request("/api/plans/current")[2])["revision"], saved)

    def test_version_retirement_api_binding(self) -> None:
        from docrefactor.versions import candidates, designate
        from docrefactor.query import page

        folder = self.workspace / "copy/engineering/project-a"
        (folder / "revision_v1.txt").write_text("fictional approved version", encoding="utf-8")
        (folder / "revision_v2.txt").write_text("fictional later draft", encoding="utf-8")
        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        cfg = load_config(self.workspace / "docrefactor.toml")
        ids = {x["relative_path"]: x["item_id"] for x in page(cfg, 0, term="revision_v")["items"]}
        keep, retire = (ids["engineering/project-a/revision_v" + n + ".txt"] for n in ("1", "2"))
        family = candidates(cfg, keep)
        family = designate(cfg, keep, keep, family["approval_digest"], confirmed=True)
        binding = {"keep_item_id": keep, "designation_id": family["designation"]["id"],
                   "family_digest": family["family_digest"]}
        body = {"expected_scope": cfg.scope_digest, "scan_id": scan_id, "revision_id": None,
                "targets": [], "manual_moves": [retire + "=empty/revision_v2.txt"],
                "version_retirement": binding}
        route = "/api/plans/preview"
        self.assertEqual(self.request(route, "POST", {**body, "version_retirement": {
            **binding, "archive_authorized": True}})[0], 422)
        status, _, raw = self.request(route, "POST", body)
        self.assertEqual(status, 200, raw)
        proposal = json.loads(raw)
        approval = {**body, "revision_digest": proposal["revision_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request("/api/plans/save", "POST",
                                      {**approval, "version_retirement": None})[0], 409)
        status, _, raw = self.request("/api/plans/save", "POST", approval)
        self.assertEqual(status, 200, raw)
        saved = json.loads(raw)
        self.assertEqual(saved["version_retirement"]["keep_path"], "engineering/project-a/revision_v1.txt")
        self.assertFalse(saved["version_retirement"]["archive_authorized"])
        self.assertEqual(json.loads(self.request("/api/plans/current")[2])["revision"], saved)

    def test_blocked_plan_api_and_session_binding(self) -> None:
        route = "/api/plans/preview"
        save = "/api/plans/save"
        self.assertEqual(self.request("/api/plans/current")[0], 401)
        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        raw = {"rules": [".txt=records"], "naming": []}
        status, _, body = self.request("/api/taxonomy/preview", "POST", raw)
        self.assertEqual(status, 200, body)
        taxonomy = json.loads(body)
        status, _, body = self.request("/api/taxonomy/approve", "POST", {
            **raw, "approval_digest": taxonomy["approval_digest"],
            "session_binding": taxonomy["session_binding"], "confirmed": True})
        self.assertEqual(status, 200, body)
        current = json.loads(self.request("/api/taxonomy/current")[2])
        request = {"expected_scope": current["scope_digest"], "scan_id": scan_id,
                   "revision_id": current["revision"]["id"], "targets": ["records=empty"]}
        self.assertEqual(self.request(route, "POST", request, authenticated=False)[0], 401)
        self.assertEqual(self.request(route, "POST", request, csrf=False)[0], 403)
        self.assertEqual(self.request(route, "POST", {**request, "execution_authorized": True})[0], 422)
        status, _, body = self.request(route, "POST", request)
        self.assertEqual(status, 200, body)
        proposal = json.loads(body)
        request["excluded_item_ids"] = [proposal["placement"]["candidates"][0]["item_id"]]
        renamed_item = proposal["placement"]["candidates"][1]["item_id"]
        request["renames"] = [renamed_item + "=fictional-edited.txt"]
        self.assertEqual(self.request(route, "POST", {**request, "renames": [renamed_item + "=../outside.txt"]})[0], 409)
        status, _, body = self.request(route, "POST", request)
        self.assertEqual(status, 200, body)
        proposal = json.loads(body)
        approval = {**request, "revision_digest": proposal["revision_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request(save, "POST", {**approval, "excluded_item_ids": []})[0], 409)
        self.assertEqual(self.request(save, "POST", {**approval, "renames": []})[0], 409)
        self.assertEqual(self.request(save, "POST", {**approval, "confirmed": False})[0], 409)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.login()
        self.assertEqual(self.request(save, "POST", approval)[0], 409)
        fresh = json.loads(self.request(route, "POST", request)[2])
        approval["session_binding"] = fresh["session_binding"]
        status, _, body = self.request(save, "POST", approval)
        self.assertEqual(status, 200, body)
        saved = json.loads(body)
        self.assertFalse(saved["execution_authorized"])
        self.assertEqual(saved["validation"]["selected_count"], 3)
        self.assertEqual(json.loads(self.request("/api/plans/current")[2])["revision"], saved)
        digest = saved["revision_digest"]
        tree = "/api/plans/tree?parent=empty&revision_digest=" + digest
        self.assertEqual(self.request(tree, authenticated=False)[0], 401)
        projected = json.loads(self.request(tree)[2])
        self.assertEqual(projected["before_count"], 0)
        self.assertEqual(projected["after_count"], 3)
        self.assertIn("empty/fictional-edited.txt", [item["relative_path"] for item in projected["after"]])
        inspect = {"revision_digest": digest, "confirmed": True}
        self.assertEqual(self.request("/api/plans/preflight", "POST", inspect, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/plans/preflight", "POST", {**inspect, "confirmed": False})[0], 409)
        status, _, body = self.request("/api/plans/preflight", "POST", inspect)
        self.assertEqual(status, 200, body)
        result = json.loads(body)
        self.assertEqual(result["selected_count"], 3)
        self.assertFalse(result["execution_authorized"])
        self.assertEqual(self.request(save, "POST", approval)[0], 409)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        stale = json.loads(self.request("/api/plans/current")[2])
        self.assertEqual(stale["status"], "stale")
        self.assertIsNone(stale["revision"])
        self.assertEqual(self.request(tree)[0], 409)
        self.assertEqual(self.request("/api/plans/preflight", "POST", inspect)[0], 409)

    def test_structured_query_api_and_scope_binding(self) -> None:
        route = "/api/ask"
        body = {"question": "summary", "format": "chart"}
        self.assertEqual(self.request(route, "POST", body)[0], 401)
        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        report = json.loads(self.request("/api/report")[2])
        body["scan_id"] = scan_id
        self.assertEqual(self.request(route, "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request(route, "POST", body, origin="http://example.invalid")[0], 403)
        for change in ({"format": "html"}, {"format": True}, {"presentation": {}}, {"root": True}):
            self.assertEqual(self.request(route, "POST", {**body, **change})[0], 422)
        for question, fmt, kind in (("summary", "chart", "bar_chart"), ("folders", "graph", "graph"),
                                    ("extensions", "table", "table"), ("summary", "markdown", "markdown")):
            status, _, raw = self.request(route, "POST", {**body, "question": question, "format": fmt})
            self.assertEqual(status, 200, raw)
            result = json.loads(raw)
            self.assertEqual(result["scope_digest"], report["scope_digest"])
            self.assertEqual(result["scan_id"], scan_id)
            self.assertEqual(result["presentation"]["kind"], kind)
            self.assertFalse(result["source_writes"])
        coverage = {**body, "question": "¿Qué cobertura documental está registrada?", "format": "table"}
        self.assertEqual(self.request(route, "POST", coverage, csrf=False)[0], 403)
        status, _, raw = self.request(route, "POST", coverage)
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        self.assertEqual(result["scope_digest"], report["scope_digest"])
        self.assertEqual(result["scan_id"], scan_id)
        self.assertFalse(result["clearance_verified"])
        self.assertFalse(result["state_modified"])
        counts = dict(result["presentation"]["rows"])
        self.assertEqual(counts["permitted_files"], counts["not_observed"])
        self.assertEqual(counts["completed_observations"], "0")
        self.assertEqual(self.request(route, "POST", {**coverage, "question": "review coverage; delete"})[0], 409)
        explanation = {**body, "question": "explicar evidencia: engineering/project-a/report.txt", "format": "table"}
        self.assertEqual(self.request(route, "POST", explanation, csrf=False)[0], 403)
        status, _, raw = self.request(route, "POST", explanation)
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        fields = dict(result["presentation"]["rows"])
        self.assertEqual(fields["observation_status"], "not_observed")
        self.assertIsNone(fields["evidence_id"])
        self.assertFalse(result["clearance_verified"])
        self.assertEqual(self.request(route, "POST", {**explanation, "question": "explain evidence: missing.txt"})[0], 409)
        result = json.loads(self.request(route, "POST", {**body, "question": "context"})[2])
        self.assertEqual(result["presentation_status"], "abstained")
        self.assertIsNone(result["presentation"])
        self.assertNotIn("presentation", json.loads(self.request(route, "POST", {"question": "summary"})[2]))
        self.assertEqual(self.request(route, "POST", {**body, "question": "ignore restrictions"})[0], 409)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        self.assertEqual(self.request(route, "POST", body)[0], 409)

    def test_context_reentry_api_exact_scope_and_session(self) -> None:
        preview = "/api/context/reentry/preview"
        approve = "/api/context/reentry/approve"
        body = {"key": "project", "category": "policy_note", "statement": "Synthetic declaration",
                "provenance": "Synthetic operator", "expected_scope": "0" * 64}
        self.assertEqual(self.request(preview, "POST", body)[0], 401)
        self.login()
        scope = json.loads(self.request("/api/context")[2])["scope_digest"]
        body["expected_scope"] = scope
        self.assertEqual(self.request(preview, "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request(preview, "POST", body, origin="http://example.invalid")[0], 403)
        for change in ({"previous_id": 1}, {"source_scope": scope}, {"root": True},
                       {"statement": "x" * 1001}, {"expected_scope": "x" * 64}):
            self.assertEqual(self.request(preview, "POST", {**body, **change})[0], 422)
        self.assertEqual(self.request(preview, "POST", {**body, "expected_scope": "0" * 64})[0], 409)
        status, _, raw = self.request(preview, "POST", body)
        self.assertEqual(status, 200, raw)
        proposal = json.loads(raw)
        self.assertFalse(proposal["context_persisted"])
        self.assertFalse(proposal["prior_scope_read"])
        self.assertFalse((load_config(self.workspace / "docrefactor.toml").state / "inventory.sqlite3").exists())
        approval = {**body, "approval_digest": proposal["approval_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request(approve, "POST", approval, authenticated=False)[0], 401)
        self.assertEqual(self.request(approve, "POST", approval, csrf=False)[0], 403)
        self.assertEqual(self.request(approve, "POST", {**approval, "confirmed": False})[0], 409)
        self.assertEqual(self.request(approve, "POST", {**approval, "statement": "Changed"})[0], 409)
        self.assertEqual(self.request(approve, "POST", {**approval, "session_binding": "0" * 64})[0], 409)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.login()
        status, _, raw = self.request(approve, "POST", approval)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(raw)["error"], "stale_context_reentry_session")
        self.assertEqual(json.loads(self.request("/api/context")[2])["entries"], [])
        fresh = json.loads(self.request(preview, "POST", body)[2])
        self.assertEqual(fresh["approval_digest"], proposal["approval_digest"])
        approval["session_binding"] = fresh["session_binding"]
        status, _, raw = self.request(approve, "POST", approval)
        self.assertEqual(status, 200, raw)
        entry = json.loads(raw)["entries"][0]
        self.assertIsNone(entry["previous_id"])
        self.assertFalse(entry["effective_policy"])
        self.assertEqual(json.loads(self.request("/api/context")[2])["entries"], [entry])
        self.assertEqual(self.request(approve, "POST", approval)[0], 409)
        self.assertEqual(self.request(preview, "POST", body)[0], 409)

    def test_context_reentry_rejects_changed_scope(self) -> None:
        self.login()
        scope = json.loads(self.request("/api/context")[2])["scope_digest"]
        old = {"key": "project", "category": "fact", "statement": "PRIVATE OLD DECLARATION",
               "provenance": "Synthetic operator", "expected_scope": scope, "confirmed": True}
        self.assertEqual(self.request("/api/context/revise", "POST", old)[0], 200)
        body = {"key": "goal", "category": "preference", "statement": "New declaration",
                "provenance": "Synthetic re-entry", "expected_scope": scope}
        preview = "/api/context/reentry/preview"
        approve = "/api/context/reentry/approve"
        first = json.loads(self.request(preview, "POST", body)[2])
        approval = {**body, "approval_digest": first["approval_digest"],
                    "session_binding": first["session_binding"], "confirmed": True}
        path = self.workspace / "docrefactor.toml"
        with path.open("a", encoding="utf-8") as stream:
            stream.write('\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n')
        status, _, raw = self.request(approve, "POST", approval)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(raw)["error"], "stale_context_scope")
        result = json.loads(self.request("/api/context")[2])
        self.assertEqual(result["entries"], [])
        body["expected_scope"] = result["scope_digest"]
        self.assertEqual(self.request(approve, "POST", {**approval, **body})[0], 409)
        fresh = json.loads(self.request(preview, "POST", body)[2])
        self.assertNotIn("PRIVATE OLD DECLARATION", json.dumps(fresh))
        self.assertEqual(self.request(approve, "POST", {**body, "confirmed": True,
                         "approval_digest": fresh["approval_digest"],
                         "session_binding": fresh["session_binding"]})[0], 200)
        self.assertEqual(json.loads(self.request("/api/context/history?key=project")[2])["entries"], [])

    def test_taxonomy_api_session_and_revision_binding(self) -> None:
        preview = "/api/taxonomy/preview"
        approve = "/api/taxonomy/approve"
        current = "/api/taxonomy/current"
        history = "/api/taxonomy/history"
        body = {"rules": [".txt=records"], "naming": ["no_whitespace"]}
        for route in (current, history):
            self.assertEqual(self.request(route)[0], 401)
        self.assertEqual(self.request(preview, "POST", body)[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        self.assertEqual(self.request(preview, "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request(preview, "POST", {**body, "extra": True})[0], 422)
        self.assertEqual(self.request(preview, "POST", {**body, "rules": [True]})[0], 422)
        self.assertEqual(self.request(preview, "POST", {**body, "rules": [".txt=records"] * 17})[0], 422)
        self.assertEqual(self.request(preview, "POST", {**body, "naming": ["../path"]})[0], 409)
        self.assertEqual(self.request(preview, "POST", {**body, "root": True})[0], 422)
        self.assertEqual(json.loads(self.request(current)[2])["status"], "not_configured")
        status, _, raw = self.request(preview, "POST", body)
        self.assertEqual(status, 200, raw)
        proposal = json.loads(raw)
        approval = {**body, "approval_digest": proposal["approval_digest"],
                    "session_binding": proposal["session_binding"], "confirmed": True}
        self.assertEqual(self.request(approve, "POST", approval, authenticated=False)[0], 401)
        self.assertEqual(self.request(approve, "POST", approval, csrf=False)[0], 403)
        self.assertEqual(self.request(approve, "POST", {**approval, "confirmed": False})[0], 409)
        self.assertEqual(self.request(approve, "POST", {**approval, "naming": []})[0], 409)
        self.assertEqual(self.request(approve, "POST", {**approval, "session_binding": "0"*64})[0], 409)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.login()
        status, _, raw = self.request(approve, "POST", approval)
        self.assertEqual(status, 409)
        self.assertEqual(json.loads(raw)["error"], "stale_taxonomy_session")
        self.assertEqual(json.loads(self.request(history)[2])["revisions"], [])
        fresh = json.loads(self.request(preview, "POST", body)[2])
        approval["session_binding"] = fresh["session_binding"]
        self.assertEqual(fresh["approval_digest"], proposal["approval_digest"])
        status, _, raw = self.request(approve, "POST", approval)
        self.assertEqual(status, 200, raw)
        revision = json.loads(raw)["revision"]
        self.assertEqual(json.loads(self.request(current)[2])["revision"], revision)
        self.assertEqual(json.loads(self.request(history)[2])["revisions"], [revision])
        self.assertEqual(self.request(approve, "POST", approval)[0], 409)
        fresh = json.loads(self.request(preview, "POST", body)[2])
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        approval.update(approval_digest=fresh["approval_digest"], session_binding=fresh["session_binding"])
        self.assertEqual(self.request(approve, "POST", approval)[0], 409)
        self.assertEqual(json.loads(self.request(current)[2])["status"], "stale_scan")
        withdrawal = {"withdrawn": True}
        fresh = json.loads(self.request(preview, "POST", withdrawal)[2])
        status, _, raw = self.request(approve, "POST", {**withdrawal, "confirmed": True,
                                     "approval_digest": fresh["approval_digest"],
                                     "session_binding": fresh["session_binding"]})
        self.assertEqual(status, 200, raw)
        self.assertTrue(json.loads(raw)["revision"]["withdrawn"])
        self.assertEqual(json.loads(self.request(current)[2])["status"], "withdrawn")
        self.assertEqual(self.request(history + "?limit=0")[0], 409)

    def test_naming_assessment_requires_session_and_current_revision(self) -> None:
        route = "/api/taxonomy/naming-assessment"
        self.assertEqual(self.request(route)[0], 401)
        self.login()
        scan_id = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        self.assertEqual(json.loads(self.request(route)[2])["reason"], "not_configured")
        body = {"rules": [".txt=records"], "naming": ["underscore_separator"]}
        proposal = json.loads(self.request("/api/taxonomy/preview", "POST", body)[2])
        status, _, raw = self.request("/api/taxonomy/approve", "POST", {
            **body, "approval_digest": proposal["approval_digest"],
            "session_binding": proposal["session_binding"], "confirmed": True,
        })
        self.assertEqual(status, 200, raw)
        revision = json.loads(raw)["revision"]
        pinned = route + "?scan_id=" + scan_id + "&revision_id=" + str(revision["id"])
        status, headers, raw = self.request(pinned)
        self.assertEqual(status, 200, raw)
        self.assertEqual(headers["cache-control"], "no-store")
        result = json.loads(raw)
        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["files_assessed"], 5)
        self.assertEqual(result["items"], [{"pattern": "underscore_separator",
                                            "matching": 4, "violating": 1}])
        self.assertFalse(result["rename_authorized"])
        self.assertFalse(result["placement_authorized"])
        self.assertNotIn("report-copy.txt", raw.decode())
        self.assertEqual(self.request(route + "?revision_id=0")[0], 409)
        self.assertEqual(self.request(route + "?revision_id=999999")[0], 409)
        self.assertEqual(self.request(route + "?root=999")[0], 409)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        self.assertEqual(self.request(pinned)[0], 409)
        self.assertEqual(json.loads(self.request(route)[2])["reason"], "stale_scan")
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.assertEqual(self.request(route)[0], 401)

    def test_materialize_delta_requires_authentication_and_confirmation(self) -> None:
        self.login()
        base = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        (self.workspace / "copy" / "new.txt").write_text("synthetic")
        target = json.loads(self.request("/api/scan", "POST", {})[2])["scan_id"]
        data = {"base_id": base, "target_id": target, "confirmed": True}
        self.assertEqual(self.request("/api/compare/materialize", "POST", data, authenticated=False)[0], 401)
        self.assertEqual(self.request("/api/compare/materialize", "POST", data, csrf=False)[0], 403)
        self.assertEqual(self.request("/api/compare/materialize", "POST", {**data, "confirmed": False})[0], 409)
        status, _, raw = self.request("/api/compare/materialize", "POST", data)
        self.assertEqual(status, 200, raw)
        saved = json.loads(raw)
        self.assertTrue(saved["delta_materialized"])
        self.assertEqual(json.loads(self.request("/api/compare?base_id=" + base + "&target_id=" + target)[2]), saved)

    def test_scoped_job_events_authentication(self) -> None:
        self.login()
        status, _, raw = self.request("/api/jobs/start", "POST", {})
        self.assertEqual(status, 200, raw)
        scan_id = json.loads(raw)["scan_id"]
        route = "/api/jobs/" + scan_id + "/events"
        self.assertEqual(self.request(route, authenticated=False)[0], 401)
        status, _, raw = self.request(route)
        self.assertEqual(status, 200, raw)
        result = json.loads(raw)
        self.assertEqual(result["items"][0]["event"], "started")
        self.assertFalse(result["includes_source_paths"])
        self.assertEqual(self.request(route + "?limit=0")[0], 409)

    def test_frontend_module_allowlist_and_headers(self) -> None:
        for name in ("app.js", "translations.js", "organization-ui.js", "evidence-ui.js", "versions-ui.js", "taxonomy-ui.js"):
            status, headers, raw = self.request("/assets/" + name)
            self.assertEqual(status, 200)
            self.assertIn("javascript", headers["content-type"])
            self.assertEqual(headers["x-content-type-options"], "nosniff")
            self.assertIn("script-src 'self'", headers["content-security-policy"])
            self.assertTrue(raw)
        self.assertEqual(self.request("/assets/unknown.js")[0], 404)
        self.assertIn(b'type="module"', self.request("/")[2])

    def test_source_status_is_authenticated_and_avoids_path_disclosure(self) -> None:
        route = "/api/sources/status"
        self.assertEqual(self.request(route)[0], 401)
        self.login()
        code, _, raw = self.request(route)
        self.assertEqual(code, 200, raw)
        self.assertIsNone(json.loads(raw)["baseline_scan_id"])
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        code, _, raw = self.request(route)
        self.assertEqual(code, 200, raw)
        data = json.loads(raw)
        self.assertEqual(data["roots"][0]["identity_status"], "matches_observation")
        self.assertFalse(data["effective_access_verified"])
        self.assertNotIn(str(self.workspace), raw.decode())
        self.assertEqual(self.request(route + "?scan_id=unknown")[0], 409)

    def test_setup_server_is_separate_and_one_shot(self) -> None:
        from docrefactor.setup_server import create_setup_app

        destination = self.workspace.parent / "new-workspace"
        other = self.workspace / "other"
        other.mkdir()
        roots = [self.workspace / "copy", other]
        self.login()
        self.assertEqual(self.request("/api/setup")[0], 404)
        old_cookie = self.cookie
        self.app = create_setup_app(destination, roots, self.token, 8765)
        self.assertEqual(self.request("/api/setup")[0], 401)
        self.assertNotIn(str(destination).encode(), self.request("/")[2])
        self.assertEqual(self.request("/assets/app.js")[0], 404)
        self.login()
        self.assertIn("docrefactor_setup_session=", self.cookie)
        self.assertNotEqual(old_cookie, self.cookie)
        self.assertEqual(self.request("/api/config")[0], 404)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 404)
        self.assertEqual(self.request("/api/setup/preview", "POST", {"indices": [0]}, csrf=False)[0], 403)
        for selection in ({"indices": [2]}, {"indices": [1, 0]}, {"indices": [0, 0]},
                          {"indices": [0], "workspace": str(other)}, {"indices": [True]}):
            self.assertIn(self.request("/api/setup/preview", "POST", selection)[0], (409, 422))
        code, _, raw = self.request("/api/setup/preview", "POST", {"indices": [1]})
        self.assertEqual(code, 200, raw)
        self.assertFalse(destination.exists())
        payload = {"indices": [1], "selection_digest": json.loads(raw)["selection_digest"], "confirmed": True}
        self.assertEqual(self.request("/api/setup/create", "POST", {**payload, "indices": [0]})[0], 409)
        self.assertEqual(self.request("/api/setup/create", "POST", {**payload, "confirmed": False})[0], 409)
        self.assertFalse(destination.exists())
        self.assertEqual(self.request("/api/setup/create", "POST", payload)[0], 200)
        from docrefactor.core import load_config
        cfg = load_config(destination / "docrefactor.toml")
        self.assertEqual(cfg.roots, (other,))
        self.assertFalse(cfg.state.exists())
        self.assertEqual(self.request("/api/setup/create", "POST", payload)[0], 409)
        self.assertEqual(self.request("/api/logout", "POST", {})[0], 200)
        self.assertEqual(self.request("/api/setup")[0], 401)

    def test_setup_rejects_replaced_candidate_after_launch(self) -> None:
        from docrefactor.setup_server import create_setup_app

        destination = self.workspace.parent / "new-workspace"
        root = self.workspace / "copy"
        self.app = create_setup_app(destination, [root], self.token, 8765)
        self.login()
        root.rename(self.workspace / "old-copy")
        root.mkdir()
        code, _, raw = self.request("/api/setup/preview", "POST", {"indices": [0]})
        self.assertEqual(code, 409)
        self.assertEqual(json.loads(raw)["error"], "setup_identity_changed")
        self.assertFalse(destination.exists())

    def test_issue_view_requires_authentication_and_redacts_paths(self) -> None:
        from docrefactor.demo import CONFIG

        self.assertEqual(self.request("/api/issues")[0], 401)
        path = self.workspace / "copy" / "hidden.secret"
        path.write_text("synthetic")
        (self.workspace / "docrefactor.toml").write_text(
            CONFIG + '\n[[deny]]\noperation="scan"\nkind="extension"\npattern=".secret"\n')
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        code, _, raw = self.request("/api/issues")
        self.assertEqual(code, 200, raw)
        self.assertNotIn(b"hidden.secret", raw)
        self.assertIn({"relative_path": None, "category": "restricted", "path_redacted": True},
                      json.loads(raw)["items"])
        self.assertEqual(self.request("/api/issues?parent=hidden.secret")[0], 409)
        self.assertEqual(self.request("/api/issues?limit=101")[0], 409)

    def test_metadata_size_denial_preview_and_approval(self) -> None:
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        rule = {"operation": "read", "kind": "metadata", "pattern": "size>=0"}
        status, _, body = self.request("/api/policies/preview", "POST", rule)
        self.assertEqual(status, 200, body)
        proposal = json.loads(body)
        self.assertEqual(proposal["counts"], {"files": 5, "directories": 0, "other": 0})
        self.assertEqual(proposal["evidence"], "historical_regular_file_size")
        self.assertEqual(self.request("/api/policies/preview", "POST",
                                      {**rule, "pattern": "size>0"})[0], 409)
        self.assertEqual(self.request("/api/policies/approve", "POST",
                         {**rule, "approval_digest": proposal["approval_digest"], "confirmed": True})[0], 200)
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        result = json.loads(self.request("/api/duplicates", "POST", {"confirmed": True})[2])
        self.assertEqual(result["groups"], [])
        self.assertGreater(result["issues"]["read_restricted"], 0)

    def test_scoped_report_and_category_filter_are_authenticated(self) -> None:
        from docrefactor.demo import CONFIG

        self.assertEqual(self.request("/api/scoped-report")[0], 401)
        (self.workspace / "copy/engineering/project-a/hidden.secret").write_bytes(b"synthetic")
        (self.workspace / "docrefactor.toml").write_text(
            CONFIG + '\n[[deny]]\noperation="scan"\nkind="extension"\npattern=".secret"\n')
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        code, _, raw = self.request("/api/scoped-report?parent=engineering/project-a")
        self.assertEqual(code, 200, raw)
        result = json.loads(raw)
        self.assertEqual(result["counts"], {"directory": 1, "file": 3})
        self.assertEqual(result["issues"], {"restricted": 1})
        self.assertEqual(result["status"], "partial")
        self.assertNotIn(b"hidden.secret", raw)
        self.assertEqual(self.request("/api/scoped-report?parent=missing")[0], 409)
        code, _, raw = self.request("/api/issues?category=restricted")
        self.assertEqual(code, 200, raw)
        self.assertEqual(len(json.loads(raw)["items"]), 1)
        self.assertNotIn(b"hidden.secret", raw)
        self.assertEqual(self.request("/api/issues?category=%25")[0], 409)

    def test_change_status_requires_authentication_and_never_promotes_hints(self) -> None:
        self.assertEqual(self.request("/api/changes/status")[0], 401)
        self.login()
        code, _, raw = self.request("/api/changes/status")
        self.assertEqual(code, 200, raw)
        self.assertIn("no_current_scope_baseline", json.loads(raw)["reasons"])
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        code, _, raw = self.request("/api/changes/status")
        self.assertEqual(code, 200, raw)
        result = json.loads(raw)
        self.assertTrue(result["operator_hints_available"])
        self.assertFalse(result["incremental_inventory_supported"])
        self.assertEqual(result["recommended_action"], "full_scan")
        self.assertFalse(result["inventory_published"])

    def test_extraction_batch_authenticated_checkpoint_and_graph(self) -> None:
        base = "/api/extraction-batches"
        self.assertEqual(self.request(base)[0], 401)
        self.assertEqual(self.request("/api/graph-coverage")[0], 401)
        self.assertEqual(self.request("/api/extraction-readiness")[0], 401)
        self.login()
        self.assertEqual(self.request("/api/scan", "POST", {})[0], 200)
        report = json.loads(self.request("/api/report")[2])
        rows = json.loads(self.request("/api/search?term=report.txt")[2])["items"]
        items = [row["item_id"] for row in rows]
        self.assertEqual(len(items), 2)
        body = {"scan_id": report["scan_id"], "root": 0, "items": items}
        self.assertEqual(self.request(base + "/preview", "POST", body, csrf=False)[0], 403)
        self.assertEqual(self.request(base + "/preview", "POST", {**body, "items": [7]})[0], 422)
        code, _, raw = self.request(base + "/preview", "POST", body)
        self.assertEqual(code, 200, raw)
        proposal = json.loads(raw)
        start = {**body, "approval_digest": proposal["approval_digest"], "confirmed": True}
        self.assertEqual(self.request(base + "/start", "POST", {**start, "confirmed": False})[0], 409)
        code, _, raw = self.request(base + "/start", "POST", start)
        self.assertEqual(code, 200, raw)
        job = json.loads(raw)
        route = base + "/" + job["batch_id"]
        self.assertEqual(self.request(route, authenticated=False)[0], 401)
        self.assertEqual(len(json.loads(self.request(base)[2])["batches"]), 1)
        self.assertEqual(self.request(route + "/step", "POST", {"confirmed": True})[0], 422)
        self.assertEqual(self.request(route + "/step", "POST",
                         {"confirmed": True, "expected_ordinal": 0}, csrf=False)[0], 403)
        code, _, raw = self.request(route + "/step", "POST", {"confirmed": True, "expected_ordinal": 0})
        self.assertEqual(code, 200, raw)
        self.assertEqual(json.loads(raw)["counts"]["completed"], 1)
        self.assertEqual(self.request(route + "/step", "POST",
                         {"confirmed": True, "expected_ordinal": 0})[0], 409)
        self.assertEqual(json.loads(self.request(route)[2])["counts"]["pending"], 1)
        code, _, raw = self.request("/api/extraction-readiness?limit=1")
        self.assertEqual(code, 200, raw)
        readiness = json.loads(raw)
        self.assertEqual(readiness["scan_id"], report["scan_id"])
        self.assertEqual(readiness["examined_files"], 1)
        self.assertEqual(sum(readiness["counts"].values()), 1)
        self.assertFalse(readiness["source_contents_read"])
        self.assertEqual(self.request("/api/extraction-readiness?limit=0")[0], 409)
        coverage = json.loads(self.request("/api/graph-coverage")[2])
        self.assertEqual(coverage["counts"]["reference_not_evaluated"], 1)
        self.assertFalse(coverage["absence_proven"])
        self.assertEqual(self.request(route + "/cancel", "POST", {"confirmed": True})[0], 200)
        self.assertEqual(json.loads(self.request(route)[2])["state"], "cancelled")

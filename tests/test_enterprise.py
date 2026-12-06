"""Provider-shaped responses and exact read-only requests; no network."""
from __future__ import annotations

import json
import unittest
from dataclasses import replace
from unittest.mock import patch
from urllib.parse import parse_qs, urlencode, urlsplit

from docrefactor import enterprise as e
from docrefactor.core import AuditError


def body(value):
    return json.dumps(value, ensure_ascii=False).encode("utf-8")


class EnterpriseTests(unittest.TestCase):
    def setUp(self):
        self.graph = e.Scope(e.Provider.GRAPH, "tenant-a", "actor-a", "folder-a", "drive-a")
        self.google = e.Scope(e.Provider.DRIVE, "tenant-b", "actor-b", "folder-b", "shared-b")

    def graph_item(self, item, parent, *, folder=False, **changes):
        value = {"id": item, "name": item, "size": 0 if folder else 2**53 + 1,
                 "eTag": '"fictional-revision"', "parentReference": {"driveId": "drive-a", "id": parent},
                 "folder" if folder else "file": {}, "lastModifiedDateTime": "2026-01-01T00:00:00Z"}
        return {**value, **changes}

    def google_item(self, item, parent, *, mime="text/plain", **changes):
        return {"id": item, "name": item, "mimeType": mime, "parents": [parent],
                "driveId": "shared-b", "version": "9007199254740993", "size": "9007199254740993",
                "trashed": False, **changes}

    def read(self, scope, pages):
        calls = []
        def transport(request):
            calls.append(request)
            return pages[len(calls) - 1]
        result = e.enumerate_metadata(scope, transport)
        return result, calls

    def test_graph_children_pagination_and_native_identity(self):
        link = "https://graph.microsoft.com/v1.0/drives/drive-a/items/folder-a/children?" + urlencode(
            {"$skiptoken": "opaque+value/=", "$top": e.PAGE_SIZE, "$select": e.GRAPH_FIELDS})
        result, calls = self.read(self.graph, [
            body({"value": [self.graph_item("sub", "folder-a", folder=True)], "@odata.nextLink": link}),
            body({"value": [self.graph_item("file-a", "folder-a", name="same.txt")]}),
            body({"value": [self.graph_item("file-b", "sub", name="same.txt")]}),
        ])
        self.assertEqual(result["status"], "observed_metadata")
        self.assertEqual(result["item_count"], 3)
        self.assertEqual(calls[1].url, link)
        self.assertIn("/items/sub/children?", calls[2].url)
        self.assertTrue(all(call.method == "GET" and call.scope_digest == result["scope_digest"] for call in calls))
        self.assertEqual(result["items"][2]["size_bytes"], "9007199254740993")
        self.assertEqual(result["items"][2]["parent_id"], "sub")
        for flag in ("complete_inventory", "effective_access_verified", "inventory_published",
                     "source_content_read", "source_writes", "provider_writes_authorized"):
            self.assertFalse(result[flag])
        self.assertNotIn("opaque+value", json.dumps(result))

    def test_google_shared_drive_pagination_native_docs_and_duplicate_names(self):
        result, calls = self.read(self.google, [
            body({"files": [self.google_item("sub", "folder-b", mime=e.GOOGLE_FOLDER)], "nextPageToken": "token+/="}),
            body({"files": [self.google_item("one", "folder-b", name="same"),
                            self.google_item("two", "folder-b", name="same", mime="application/vnd.google-apps.document", size=None)]}),
            body({"files": [self.google_item("three", "sub", shared=True)]}),
        ])
        self.assertEqual(result["status"], "observed_metadata")
        self.assertEqual(result["item_count"], 4)
        queries = [parse_qs(urlsplit(call.url).query) for call in calls]
        self.assertEqual(queries[0]["corpora"], ["drive"])
        self.assertEqual(queries[0]["driveId"], ["shared-b"])
        self.assertEqual(queries[1]["pageToken"], ["token+/="])
        self.assertEqual(queries[2]["q"], ["'sub' in parents and trashed = false"])
        self.assertEqual(result["items"][2]["kind"], "native_document")
        self.assertIsNone(result["items"][2]["size_bytes"])
        self.assertEqual(result["items"][2]["revision"], "9007199254740993")
        self.assertFalse(result["items"][3]["acl_observed"])

    def test_personal_drive_and_strict_scope(self):
        personal = replace(self.google, drive_id=None)
        result, calls = self.read(personal, [body({"files": [self.google_item("one", "folder-b", driveId=None)]})])
        self.assertEqual(result["item_count"], 1)
        query = parse_qs(urlsplit(calls[0].url).query)
        self.assertEqual(query["corpora"], ["user"])
        self.assertNotIn("driveId", query)
        self.assertNotEqual(e._scope(personal), e._scope(self.google))
        self.assertNotEqual(e._scope(self.google), e._scope(replace(self.google, principal="actor-other")))
        for invalid in (replace(self.graph, drive_id=None), replace(self.google, root_id="root"),
                        replace(self.google, root_id="x' or 'y"), replace(self.graph, root_id=".."),
                        replace(self.graph, root_id="root:"), replace(self.graph, root_id="root")):
            with self.assertRaises(AuditError):
                e.enumerate_metadata(invalid, lambda _: self.fail("transport called"))

    def test_graph_unsafe_continuations_never_dispatched(self):
        prefix = "https://graph.microsoft.com/v1.0/drives/drive-a/items/folder-a/children"
        for url in (
            "https://example.invalid/v1.0/drives/drive-a/items/folder-a/children?$skiptoken=x",
            prefix.replace("graph.microsoft.com", "graph.microsoft.com:443") + "?$skiptoken=x",
            prefix.replace("graph.microsoft.com", "graph.microsoft.com@example.invalid") + "?$skiptoken=x",
            prefix.replace("folder-a", "other") + "?$skiptoken=x",
            prefix + "?$skiptoken=x&$expand=permissions", prefix + "?$skiptoken=x&$skiptoken=y",
            prefix + "?$skiptoken=%ZZ", prefix + "?$skiptoken=x#fragment",
        ):
            with self.subTest(url=url):
                result, calls = self.read(self.graph, [body({"value": [], "@odata.nextLink": url})])
                self.assertEqual(len(calls), 1)
                self.assertEqual(result["status"], "partial")
                self.assertEqual(result["issues"], ["invalid_or_unsafe_page"])
                self.assertEqual(result["items"], [])

    def test_partial_coverage_aliases_cycles_and_untrusted_tokens(self):
        result, calls = self.read(self.google, [
            body({"incompleteSearch": True, "nextPageToken": "repeat", "files": [
                self.google_item("link", "folder-b", mime=e.GOOGLE_SHORTCUT, shortcutDetails={"targetId": "secret"}),
                self.google_item("folder-b", "folder-b", mime=e.GOOGLE_FOLDER),
                self.google_item("one", "folder-b", version=None)]}),
            body({"nextPageToken": "repeat", "files": [self.google_item("one", "folder-b")]}),
        ])
        self.assertEqual(len(calls), 2)
        self.assertEqual(result["item_count"], 1)
        self.assertEqual(result["status"], "partial")
        self.assertEqual(set(result["issues"]), {"provider_incomplete_search", "external_or_unsupported_item",
                         "duplicate_or_cyclic_identity", "revision_unavailable", "repeated_continuation"})
        self.assertNotIn("secret", json.dumps(result))
        result, calls = self.read(self.graph, [body({"value": [
            self.graph_item("remote", "folder-a", remoteItem={"id": "secret"}),
        ]})])
        self.assertEqual(result["issues"], ["external_or_unsupported_item"])
        self.assertEqual(len(calls), 1)

    def test_wrong_parent_drive_invalid_page_and_no_error_leak(self):
        for scope, raw in (
            (self.graph, body({"value": [self.graph_item("one", "other")]})),
            (self.google, body({"files": [self.google_item("one", "folder-b", driveId="other")]})),
            (self.google, body({"files": [self.google_item("one", "folder-b", trashed=True)]})),
            (self.google, body({"files": [self.google_item("one", "folder-b", size=True)]})),
            (self.graph, b'{"value":[],"value":[]}'),
            (self.graph, b'{"error":{"message":"private response"}}'),
        ):
            result, calls = self.read(scope, [raw])
            self.assertEqual(len(calls), 1)
            self.assertEqual(result["issues"], ["invalid_or_unsafe_page"])
            self.assertEqual(result["items"], [])
        def transport(_):
            raise RuntimeError("private credential")
        report = e.enumerate_metadata(self.graph, transport)
        self.assertEqual(report["issues"], ["transport_unavailable"])
        self.assertNotIn("private credential", json.dumps(report))

    def test_bounds_and_capabilities(self):
        raw = body({"value": [self.graph_item("sub", "folder-a", folder=True)]})
        for limit, value, issue in (("MAX_PAGES", 1, "page_limit"),
                                    ("MAX_DEPTH", 1, "depth_limit"),
                                    ("MAX_ITEMS", 0, "item_limit"),
                                    ("MAX_TOTAL_BYTES", 1, "response_budget"),
                                    ("MAX_REPORT_BYTES", 1, "report_budget")):
            with self.subTest(limit=limit), patch("docrefactor.enterprise." + limit, value):
                result, _ = self.read(self.graph, [raw, body({"value": []})])
                self.assertEqual(result["status"], "partial")
                self.assertIn(issue, result["issues"])
        cap = e.capabilities()
        self.assertFalse(cap["live_transport_enabled"])
        self.assertFalse(cap["provider_writes_enabled"])
        self.assertFalse(cap["inventory_publication_enabled"])

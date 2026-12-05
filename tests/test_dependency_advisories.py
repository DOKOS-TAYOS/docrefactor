"""No-network tests for the CI advisory query boundary."""

from __future__ import annotations

import json
import unittest

from scripts.dependency_advisories import dependency_pins, evaluate, request_body


class AdvisoryTests(unittest.TestCase):
    def test_exact_union_and_minimal_request(self) -> None:
        manifest = {"build-system": {"requires": ["setuptools==1.0"]},
                    "project": {"name": "private-test", "dependencies": [],
                                "optional-dependencies": {"win": ["Example_a==2.0; sys_platform == 'win32'"],
                                                          "test": ["example-a==2.0"]}}}
        pins = dependency_pins(manifest)
        self.assertEqual(pins, [("example-a", "2.0"), ("setuptools", "1.0")])
        data = json.loads(request_body(pins))
        self.assertEqual(data["queries"][0], {"package": {"ecosystem": "PyPI", "name": "example-a"},
                                              "version": "2.0"})
        self.assertNotIn("private-test", str(data))

    def test_clean_and_known_findings_are_distinct(self) -> None:
        pins = [("a", "1"), ("b", "2")]
        self.assertEqual(evaluate(pins, {"results": [{}, {}]})["status"], "no_known_findings")
        result = evaluate(pins, {"results": [{}, {"vulns": [{"id": "GHSA-abcd-efgh-ijkl"}]}]})
        self.assertEqual(result["status"], "findings")
        self.assertEqual(result["findings"][0]["name"], "b")

    def test_missing_paginated_or_malformed_results_fail_closed(self) -> None:
        pins = [("a", "1")]
        for response in ({}, {"results": []}, {"results": [{"next_page_token": "more"}]},
                         {"results": [{"vulns": None}]}, {"results": [{"vulns": [{"id": "\nraw"}]}]},
                         {"results": [{"unexpected": True}]}):
            with self.subTest(response=response), self.assertRaises(ValueError):
                evaluate(pins, response)

"""Fictional gateway end-to-end admission, budget, cache and negative evidence."""
from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout, redirect_stderr
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from docrefactor import hybrid_gateway as gateway
from docrefactor.cli import main
from docrefactor.core import AuditError
from docrefactor.local_projection import Coverage, Decision, FixtureIdentity, Sensitivity, Signal


class HybridGatewayTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        gateway.initialize(self.db)
        self.snapshot = gateway.fixture()

    def consent(self, budget=16, snapshot=None):
        snapshot = self.snapshot if snapshot is None else snapshot
        proposal = gateway.preview(self.db, snapshot, budget)
        return gateway.approve(self.db, snapshot, budget, proposal["consent_digest"],
                               confirmed=True)["consent_digest"]

    def test_disabled_zero_budget_and_exact_consent(self):
        self.assertFalse(gateway.status(self.db)["cloud_enabled"])
        self.assertEqual(gateway.status(self.db)["actual_budget"], 0)
        with patch("docrefactor.hybrid_gateway._mock_transport") as transport:
            with self.assertRaisesRegex(AuditError, "mock_consent_inactive"):
                gateway.run(self.db, self.snapshot, "0" * 64)
            proposal = gateway.preview(self.db, self.snapshot, 0)
            with self.assertRaisesRegex(AuditError, "explicit_mock_consent_required"):
                gateway.approve(self.db, self.snapshot, 0, proposal["consent_digest"])
            digest = self.consent(0)
            with self.assertRaisesRegex(AuditError, "mock_budget_exhausted"):
                gateway.run(self.db, self.snapshot, digest)
            transport.assert_not_called()
        self.assertEqual(gateway.status(self.db)["mock_reservation_count"], 0)

    def test_minimal_actual_payload_exact_cache_and_known_accounting(self):
        digest = self.consent()
        with patch("docrefactor.hybrid_gateway._mock_transport", wraps=gateway._mock_transport) as transport:
            first = gateway.run(self.db, self.snapshot, digest)
            cached = gateway.run(self.db, self.snapshot, digest)
        transport.assert_called_once()
        raw, _ = transport.call_args.args
        self.assertEqual(json.loads(raw), {
            "version": 1, "purpose": gateway.PURPOSE, "representation": gateway.REPRESENTATION,
            "signal": "observed", "synthetic_only": True,
        })
        self.assertNotIn(b"fictional_a", raw)
        self.assertNotIn(b"revision", raw)
        self.assertEqual(first["mock_settled_units"], gateway.KNOWN_COST)
        self.assertEqual(first["mock_pending_units"], 0)
        self.assertEqual(first["mock_available_units"], 16 - gateway.KNOWN_COST)
        self.assertFalse(first["suggestion"]["clearance_authorized"])
        self.assertFalse(first["egress_authorized"])
        self.assertTrue(cached["cache_hit"])
        self.assertEqual(cached["mock_reservation_count"], 1)
        self.assertEqual(cached["suggestion"], first["suggestion"])

    def test_scope_and_revocation_invalidate_cache(self):
        digest = self.consent()
        gateway.run(self.db, self.snapshot, digest)
        for snapshot in (replace(self.snapshot, actor=FixtureIdentity.B),
                         replace(self.snapshot, policy_revision=2),
                         replace(self.snapshot, signal=Signal.NOT_OBSERVED),
                         replace(self.snapshot, rights=Decision.UNKNOWN),
                         replace(self.snapshot, sensitivity=Sensitivity.RESTRICTED),
                         replace(self.snapshot, coverage=Coverage.PARTIAL)):
            with self.assertRaises(AuditError):
                gateway.run(self.db, snapshot, digest)
        gateway.revoke(self.db, confirmed=True)
        with self.assertRaisesRegex(AuditError, "mock_consent_inactive"):
            gateway.run(self.db, self.snapshot, digest)
        new = self.consent()
        self.assertNotEqual(new, digest)
        second = gateway.run(self.db, self.snapshot, new)
        self.assertFalse(second["cache_hit"])
        self.assertEqual(second["mock_settled_units"], 2 * gateway.KNOWN_COST)
        original = gateway._reserve

        def cache_and_revoke(*args):
            result = original(*args)
            self.assertIsNotNone(result[2])
            gateway.revoke(self.db, confirmed=True)
            return result

        with patch("docrefactor.hybrid_gateway._reserve", side_effect=cache_and_revoke):
            with self.assertRaisesRegex(AuditError, "mock_consent_inactive"):
                gateway.run(self.db, self.snapshot, new)

    def test_unknown_billing_and_failure_retain_reservations_without_retry(self):
        for fault in ("unknown", "malformed", "exception"):
            with self.subTest(fault=fault), closing(sqlite3.connect(":memory:")) as db:
                gateway.initialize(db)
                proposal = gateway.preview(db, self.snapshot, gateway.MAX_COST)
                digest = gateway.approve(db, self.snapshot, gateway.MAX_COST, proposal["consent_digest"],
                                         confirmed=True)["consent_digest"]
                real = gateway._mock_transport

                def broken(payload, reservation):
                    if fault == "exception":
                        raise RuntimeError("private fictional error")
                    if fault == "malformed":
                        return b"not-json"
                    value = json.loads(real(payload, reservation))
                    value["usage_units"] = None
                    return json.dumps(value).encode()

                with patch("docrefactor.hybrid_gateway._mock_transport", side_effect=broken) as transport:
                    with self.assertRaises(AuditError) as raised:
                        gateway.run(db, self.snapshot, digest)
                    self.assertNotIn("private fictional error", str(raised.exception))
                    self.assertEqual(gateway.status(db)["mock_pending_units"], gateway.MAX_COST)
                    with self.assertRaisesRegex(AuditError, "mock_budget_exhausted"):
                        gateway.run(db, self.snapshot, digest)
                    transport.assert_called_once()
                gateway.revoke(db, confirmed=True)
                self.assertEqual(gateway.status(db)["mock_pending_units"], gateway.MAX_COST)
                low = gateway.preview(db, self.snapshot, 0)
                with self.assertRaisesRegex(AuditError, "mock_budget_below_commitments"):
                    gateway.approve(db, self.snapshot, 0, low["consent_digest"], confirmed=True)

    def test_unknown_quote_and_revocation_between_reserve_and_dispatch(self):
        digest = self.consent()
        with patch("docrefactor.hybrid_gateway.MAX_COST", None):
            with self.assertRaisesRegex(AuditError, "mock_price_unknown"):
                gateway.run(self.db, self.snapshot, digest)
        original = gateway._reserve

        def reserve_and_revoke(*args):
            result = original(*args)
            gateway.revoke(self.db, confirmed=True)
            return result

        with patch("docrefactor.hybrid_gateway._reserve", side_effect=reserve_and_revoke), \
                patch("docrefactor.hybrid_gateway._mock_transport") as transport:
            with self.assertRaisesRegex(AuditError, "mock_consent_inactive"):
                gateway.run(self.db, self.snapshot, digest)
            transport.assert_not_called()
        self.assertEqual(gateway.status(self.db)["mock_pending_units"], gateway.MAX_COST)

    def test_concurrent_reservations_cannot_overspend_and_survive_reopen(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional-ledger.sqlite3"
            with closing(sqlite3.connect(path)) as db:
                gateway.initialize(db)
                proposal = gateway.preview(db, self.snapshot, gateway.MAX_COST)
                digest = gateway.approve(db, self.snapshot, gateway.MAX_COST, proposal["consent_digest"],
                                         confirmed=True)["consent_digest"]
            barrier = threading.Barrier(2)

            def reserve():
                with closing(sqlite3.connect(path, timeout=10)) as db:
                    barrier.wait(timeout=10)
                    try:
                        gateway._reserve(db, self.snapshot, digest)
                        return "reserved"
                    except AuditError as exc:
                        return str(exc)

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(lambda _: reserve(), range(2)))
            self.assertCountEqual(results, ["reserved", "mock_budget_exhausted"])
            with closing(sqlite3.connect(path)) as db:
                self.assertEqual(gateway.status(db)["mock_pending_units"], gateway.MAX_COST)
                self.assertEqual(gateway.status(db)["mock_reservation_count"], 1)
                with self.assertRaisesRegex(AuditError, "mock_budget_exhausted"):
                    gateway.run(db, self.snapshot, digest)

    def test_cli_rehearsal_uses_no_workspace_or_real_provider(self):
        def invoke(*args):
            out, err = io.StringIO(), io.StringIO()
            with redirect_stdout(out), redirect_stderr(err):
                code = main(["hybrid-rehearsal", *args])
            return code, json.loads(out.getvalue() or err.getvalue())
        code, result = invoke("--budget-units", "8")
        self.assertEqual(code, 0)
        self.assertFalse(result["cloud_enabled"])
        digest = result["proposal"]["consent_digest"]
        code, result = invoke("--budget-units", "8", "--consent-digest", digest, "--confirm")
        self.assertEqual(code, 0)
        self.assertTrue(result["cache_hit"])
        self.assertEqual(result["first_mock_dispatches"], 1)
        self.assertEqual(result["external_dispatches"], 0)
        self.assertEqual(result["actual_cost"], 0)
        self.assertFalse(result["ledger_persisted"])

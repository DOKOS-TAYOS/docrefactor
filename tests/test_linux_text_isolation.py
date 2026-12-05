"""Synthetic kernel isolation admission and actual Linux syscall probes."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config, OFFICE_ISOLATION_PROFILE
from docrefactor.demo import CONFIG, initialize
from docrefactor.inventory import scan
from docrefactor.query import page
from docrefactor.evidence import record, get_evidence, review
from docrefactor import extraction_batch as batch
from docrefactor.extraction import extract, extraction_capabilities
from docrefactor.extraction import run_worker
from docrefactor.linux_text_isolation import PROFILE, platform_supported


class PolicyFixture(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace)
        self.path = self.workspace / "docrefactor.toml"
        self.root = self.workspace / "copy"
        (self.root / "sample.md").write_bytes(b"password=fictional\n[ref](target.txt)")
        (self.root / "target.txt").write_bytes(b"synthetic")
        (self.root / "sample.pdf").write_bytes(b"fictional unsupported")
        self.default = load_config(self.path)
        self.path.write_text(CONFIG + f'extraction_isolation = "{PROFILE}"\n', encoding="utf-8")
        self.cfg = load_config(self.path)
        self.scan_id = scan(self.cfg)["scan_id"]
        self.items = {row["relative_path"]: row["item_id"] for row in page(self.cfg, 0)["items"]}


class IsolationPolicyTests(PolicyFixture):
    def test_scope_and_strict_profile_config(self) -> None:
        self.assertNotEqual(self.default.scope_digest, self.cfg.scope_digest)
        self.assertEqual(self.cfg.extraction_isolation, PROFILE)
        self.assertEqual(load_config(self.path).scope_digest, self.cfg.scope_digest)
        for value in ('"unknown"', 'false', '1'):
            self.path.write_text(CONFIG + f"extraction_isolation = {value}\n", encoding="utf-8")
            with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                load_config(self.path)

    def test_preflight_fails_before_source_open_and_preview_is_metadata_only(self) -> None:
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.verified_open") as reader, \
                patch("docrefactor.extraction.run_worker", side_effect=AuditError("extraction_worker_failed")) as worker:
            with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                extract(self.cfg, self.items["sample.pdf"], confirm_read=True)
            proposal = batch.preview(self.cfg, self.scan_id, [self.items["sample.md"], self.items["sample.pdf"]])
            self.assertEqual(proposal["required_extraction_isolation"], PROFILE)
            self.assertEqual(proposal["items"][1]["reason"], "unsupported_extraction_isolation_profile")
            self.assertEqual(proposal["items"][0]["status"], "pending")
            worker.assert_not_called()
            self.assertEqual(extraction_capabilities(self.cfg)["available_extensions"], [".markdown", ".md", ".txt"])
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                extract(self.cfg, self.items["sample.md"], confirm_read=True)
            worker.assert_called_once_with(b"", "markdown", isolation=PROFILE)
            reader.assert_not_called()
        self.assertEqual(get_evidence(self.cfg, self.items["sample.md"])["status"], "not_observed")


class IsolationAdmissionTests(unittest.TestCase):
    def test_explicit_profile_no_fallback(self) -> None:
        with patch("docrefactor.extraction.bounded_worker") as child:
            for adapter, profile in (("pdf", PROFILE), ("text", "unknown")):
                with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                    run_worker(b"synthetic", adapter, isolation=profile)
            with patch("docrefactor.extraction.platform_supported", return_value=False):
                with self.assertRaisesRegex(AuditError, "text_isolation_platform_unsupported"):
                    run_worker(b"synthetic", "text", isolation=PROFILE)
            child.assert_not_called()
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.bounded_worker", side_effect=AuditError("extraction_worker_failed")) as child:
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                run_worker(b"synthetic", "text", isolation=PROFILE)
            self.assertEqual(child.call_count, 1)
            self.assertIn("docrefactor.isolated_text_worker", child.call_args.args[0])


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_ISOLATION") == "1",
                     "explicit mandatory Linux isolation CI profile")
class LinuxKernelIsolationTests(unittest.TestCase):
    def test_actual_worker_matches_baseline(self) -> None:
        self.assertTrue(platform_supported())
        self.assertNotEqual(os.geteuid(), 0)
        for adapter, raw in (
            ("text", b"\xef\xbb\xbfpassword=fictional\nsynthetic@example.invalid"),
            ("markdown", b"[fixture](a.txt)\n" * 130),
            ("text", "Contraseña: ficción".encode()),
            ("text", b""),
        ):
            with self.subTest(adapter=adapter, length=len(raw)):
                self.assertEqual(run_worker(raw, adapter, isolation=PROFILE), run_worker(raw, adapter))
        for raw in (b"\xff", b"\x00"):
            with self.assertRaisesRegex(AuditError, "unsupported_"):
                run_worker(raw, "text", isolation=PROFILE)

    def test_kernel_denies_files_sockets_processes_without_audit_hook(self) -> None:
        # Probe a temporary synthetic canary. No live source is provided.
        script = """
import errno, os, socket, sys
from docrefactor.linux_text_isolation import confine
from docrefactor.text_worker import restrict_resources
path = sys.argv[1]
assert open(path, 'rb').read() == b'fictional'
restrict_resources()
abi = confine()
assert abi >= 3
def blocked(operation):
    try:
        operation()
    except OSError as exc:
        assert exc.errno in (errno.EPERM, errno.EACCES), exc.errno
        return
    raise AssertionError('kernel_operation_not_blocked')
blocked(lambda: os.open(path, os.O_RDONLY))
blocked(lambda: os.open(path, os.O_WRONLY))
blocked(lambda: os.stat(path))
blocked(lambda: os.listdir('.'))
blocked(lambda: socket.socket())
blocked(lambda: os.kill(os.getpid(), 0))
def fork():
    pid = os.fork()
    if pid == 0:
        os._exit(8)
    os.waitpid(pid, 0)
blocked(fork)
print('kernel_isolation_probe_passed abi=' + str(abi))
"""
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fictional-canary.txt"
            path.write_bytes(b"fictional")
            proc = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(path)],
                                  input=b"", stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  check=False, timeout=15, env={})
            self.assertEqual(proc.returncode, 0, proc.stderr.decode(errors="replace"))
            self.assertIn(b"kernel_isolation_probe_passed abi=", proc.stdout)
            self.assertEqual(path.read_bytes(), b"fictional")


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_ISOLATION") == "1",
                     "explicit mandatory Linux isolation CI profile")
class LinuxPolicyIntegrationTests(PolicyFixture):
    def test_actual_evidence_review_and_batch_bind_profile(self) -> None:
        item = self.items["sample.md"]
        value = record(self.cfg, item, confirmed=True)
        self.assertEqual(value["observation"]["extraction_isolation"], PROFILE)
        self.assertFalse(value["egress_authorized"])
        self.assertEqual(get_evidence(self.cfg, item), value)
        reviewed = review(self.cfg, item, value["evidence_digest"], "S3", confirmed=True)
        self.assertEqual(reviewed["review"]["label"], "S3")
        selected = [item, self.items["sample.pdf"]]
        proposal = batch.preview(self.cfg, self.scan_id, selected)
        job = batch.start(self.cfg, self.scan_id, selected, proposal["approval_digest"], confirmed=True)
        self.assertEqual(job["required_extraction_isolation"], PROFILE)
        result = batch.step(self.cfg, job["batch_id"], confirmed=True, expected_ordinal=0)
        self.assertEqual(result["counts"]["completed"], 1)
        self.assertEqual(result["counts"]["rejected"], 1)
        self.assertEqual(get_evidence(self.cfg, item)["observation"]["extraction_isolation"], PROFILE)
        self.assertFalse(result["eligible_for_removal"])


class OfficeIsolationPolicyTests(PolicyFixture):
    def test_separate_scope_and_static_admission(self) -> None:
        self.path.write_text(CONFIG + f'extraction_isolation = "{OFFICE_ISOLATION_PROFILE}"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        self.assertNotEqual(cfg.scope_digest, self.cfg.scope_digest)
        self.assertNotEqual(cfg.scope_digest, self.default.scope_digest)
        with patch("docrefactor.extraction.platform_supported", return_value=True):
            self.assertEqual(extraction_capabilities(cfg)["available_extensions"],
                             [".docx", ".markdown", ".md", ".pptx", ".txt", ".xlsx"])
        with patch("docrefactor.extraction.bounded_worker") as child:
            with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                run_worker(b"fictional", "docx", isolation=PROFILE)
            with self.assertRaisesRegex(AuditError, "unsupported_extraction_isolation_profile"):
                run_worker(b"fictional", "pdf", isolation=OFFICE_ISOLATION_PROFILE)
            child.assert_not_called()

    def test_office_preflight_failure_and_metadata_only_preview(self) -> None:
        from docrefactor.isolated_office_worker import synthetic_archives
        name, raw = synthetic_archives()[0]
        (self.root / f"sample.{name}").write_bytes(raw)
        self.path.write_text(CONFIG + f'extraction_isolation = "{OFFICE_ISOLATION_PROFILE}"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        scan_id = scan(cfg)["scan_id"]
        items = {row["relative_path"]: row["item_id"] for row in page(cfg, 0)["items"]}
        item = items[f"sample.{name}"]
        with patch("docrefactor.extraction.platform_supported", return_value=True), \
                patch("docrefactor.extraction.verified_open") as reader, \
                patch("docrefactor.extraction.run_worker", side_effect=AuditError("extraction_worker_failed")) as worker:
            proposal = batch.preview(cfg, scan_id, [item, items["sample.pdf"]])
            self.assertEqual(proposal["items"][0]["status"], "pending")
            self.assertEqual(proposal["items"][1]["reason"], "unsupported_extraction_isolation_profile")
            worker.assert_not_called()
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                extract(cfg, item, confirm_read=True)
            worker.assert_called_once_with(b"", "text", isolation=OFFICE_ISOLATION_PROFILE)
            reader.assert_not_called()
        self.assertEqual(get_evidence(cfg, item)["status"], "not_observed")


@unittest.skipUnless(os.environ.get("DOCREFACTOR_TEST_LINUX_ISOLATION") == "1",
                     "explicit mandatory Linux isolation CI profile")
class LinuxOfficeIsolationTests(PolicyFixture):
    def test_all_gold_office_fixtures_match_baseline(self) -> None:
        from docrefactor.gold_corpus import cases
        self.assertTrue(platform_supported())
        observed, rejected = set(), set()
        for case in cases(3):
            adapter = Path(case.name).suffix[1:]
            if adapter not in {"docx", "xlsx", "pptx"}:
                continue
            with self.subTest(case=case.name):
                try:
                    expected = run_worker(case.raw, adapter)
                except AuditError as exc:
                    rejected.add(adapter)
                    with self.assertRaises(AuditError) as actual:
                        run_worker(case.raw, adapter, isolation=OFFICE_ISOLATION_PROFILE)
                    self.assertEqual(str(actual.exception), str(exc))
                else:
                    observed.add(adapter)
                    self.assertEqual(run_worker(case.raw, adapter, isolation=OFFICE_ISOLATION_PROFILE),
                                     expected)
        self.assertEqual(observed, {"docx", "xlsx", "pptx"})
        self.assertTrue(rejected)
        self.assertEqual(run_worker(b"", "text", isolation=OFFICE_ISOLATION_PROFILE),
                         run_worker(b"", "text"))

    def test_office_batch_evidence_is_partial_and_profile_bound(self) -> None:
        from docrefactor.isolated_office_worker import synthetic_archives
        for adapter, raw in synthetic_archives():
            (self.root / f"sample.{adapter}").write_bytes(raw)
        self.path.write_text(CONFIG + f'extraction_isolation = "{OFFICE_ISOLATION_PROFILE}"\n',
                             encoding="utf-8")
        cfg = load_config(self.path)
        scan_id = scan(cfg)["scan_id"]
        items = {row["relative_path"]: row["item_id"] for row in page(cfg, 0)["items"]}
        selected = [items["sample.docx"], items["sample.xlsx"], items["sample.pptx"], items["sample.pdf"]]
        proposal = batch.preview(cfg, scan_id, selected)
        job = batch.start(cfg, scan_id, selected, proposal["approval_digest"], confirmed=True)
        for ordinal, item in enumerate(selected[:3]):
            job = batch.step(cfg, job["batch_id"], confirmed=True, expected_ordinal=ordinal)
            evidence = get_evidence(cfg, item)
            self.assertEqual(evidence["observation"]["extraction_isolation"], OFFICE_ISOLATION_PROFILE)
            self.assertEqual(evidence["observation"]["status"], "partial")
            self.assertFalse(evidence["egress_authorized"])
        self.assertEqual(job["counts"], {"pending": 0, "completed": 0, "partial": 3, "rejected": 1})
        self.assertFalse(job["eligible_for_removal"])

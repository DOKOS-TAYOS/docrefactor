"""Local text extraction, reference boundaries and sensitivity abstention."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from docrefactor.core import AuditError, load_config
from docrefactor.demo import CONFIG, initialize
from docrefactor.extraction import extract, run_worker
from docrefactor.inventory import scan
from docrefactor.query import page
from docrefactor.text_worker import analyze_bytes


class ExtractionTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.workspace = Path(temp.name).resolve() / "workspace"
        initialize(self.workspace, synthetic=True)
        self.path = self.workspace / "docrefactor.toml"
        self.cfg = load_config(self.path)
        self.root = self.workspace / "copy"

    def item(self, term: str, cfg=None) -> str:
        items = page(cfg or self.cfg, 0, term=term)["items"]
        return next(x["item_id"] for x in items if x["relative_path"].endswith(term))

    def test_native_worker_and_reference_resolution(self) -> None:
        target = self.root / "engineering/project-a/notes.md"
        text = ("Contact: synthetic@example.invalid\npassword = fictional-token\n"
                "[report](report.txt)\n[missing](absent.txt)\n"
                "[outside](../../../private.txt)\n"
                "[remote](https://example.invalid/?token=fictional-secret)\n"
                "[anchor](#heading)\n[encoded](%2e%2e/report.txt)\n")
        target.write_text(text, encoding="utf-8")
        scan(self.cfg)
        result = extract(self.cfg, self.item("notes.md"), confirm_read=True)
        self.assertEqual(result["signals"]["email_pattern"], 1)
        # Both the password assignment and the URL token parameter are signals.
        self.assertEqual(result["signals"]["credential_assignment"], 2)
        self.assertEqual([x["status"] for x in result["references"]],
                         ["observed_target", "not_observed", "outside_scope",
                          "absolute_or_external_unresolved", "anchor_unverified",
                          "unsupported_reference_syntax"])
        self.assertEqual(result["references"][0]["target_item_id"], self.item("project-a/report.txt"))
        self.assertFalse(result["egress_authorized"])
        self.assertEqual(result["sensitivity"], "unclassified")
        encoded = json.dumps(result)
        for secret in ("synthetic@example.invalid", "fictional-token", "fictional-secret", "private.txt"):
            self.assertNotIn(secret, encoded)
        self.assertEqual(target.read_text(encoding="utf-8"), text)

    def test_expanded_credentials_are_local_bounded_and_additive(self) -> None:
        text = ("Clave de acceso: ficticia-42\n"
                "Passphrase: fictional-long phrase\n"
                "La contraseña es ficticia-42.\n"
                "password=legacy-fictional\n"
                "La clave de acceso es " + "x" * 129 + "-42\n"
                "passphrase" + " " * 129 + "= fictional\n"
                "The passphrase is discussed in the documentation.\n")
        target = self.root / "engineering/project-a/notes.md"
        target.write_text(text, encoding="utf-8")
        scan(self.cfg)
        result = extract(self.cfg, self.item("notes.md"), confirm_read=True)
        self.assertEqual(result["adapter"], "markdown_utf8_v2")
        self.assertEqual(result["signals"]["credential_assignment"], 4)
        self.assertEqual(result["sensitivity"], "unclassified")
        self.assertTrue(result["requires_human_review"])
        self.assertFalse(result["egress_authorized"])
        self.assertFalse(result["eligible_for_removal"])
        self.assertNotIn("ficticia-42", json.dumps(result))
        self.assertEqual(target.read_text(encoding="utf-8"), text)
        self.assertEqual(analyze_bytes(text.encode(), True, legacy=True)["signals"]["credential_assignment"], 1)
        # Complex format workers call analyze_text directly and stay at v1.
        from docrefactor.text_worker import analyze_text
        self.assertEqual(analyze_text(text, False)["signals"]["credential_assignment"], 1)

    def test_read_restricted_before_open(self) -> None:
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="extension"\npattern=".md"\n')
        cfg = load_config(self.path)
        scan(cfg)
        with patch("docrefactor.extraction.verified_open") as open_file:
            with self.assertRaisesRegex(AuditError, "read_restricted"):
                extract(cfg, self.item("notes.md", cfg), confirm_read=True)
        open_file.assert_not_called()

    def test_confirmation_limit_and_unknown_item(self) -> None:
        scan(self.cfg)
        item_id = self.item("notes.md")
        with self.assertRaisesRegex(AuditError, "explicit_content_read_required"):
            extract(self.cfg, item_id)
        with patch("docrefactor.extraction.verified_open") as open_file:
            with self.assertRaisesRegex(AuditError, "file_size_limit"):
                extract(self.cfg, item_id, confirm_read=True, max_file_bytes=1)
        open_file.assert_not_called()
        with self.assertRaisesRegex(AuditError, "unknown_item"):
            extract(self.cfg, "00000000-0000-0000-0000-000000000000", confirm_read=True)

    def test_changed_source_and_unsupported_format(self) -> None:
        (self.root / "document.doc").write_bytes(b"synthetic")
        scan(self.cfg)
        item_id = self.item("notes.md")
        (self.root / "engineering/project-a/notes.md").write_text("different synthetic length")
        with self.assertRaisesRegex(AuditError, "file_revision_changed"):
            extract(self.cfg, item_id, confirm_read=True)
        with self.assertRaisesRegex(AuditError, "unsupported_extraction_format"):
            extract(self.cfg, self.item("document.doc"), confirm_read=True)

    def test_restricted_target_not_resolved(self) -> None:
        (self.root / "engineering/project-a/notes.md").write_text("[report](report.txt)")
        self.path.write_text(CONFIG + '\n[[deny]]\noperation="read"\nkind="exact"\npattern="engineering/project-a/report.txt"\n')
        cfg = load_config(self.path)
        scan(cfg)
        result = extract(cfg, self.item("notes.md", cfg), confirm_read=True)
        self.assertEqual(result["references"], [{"line": 1, "status": "restricted_or_unsupported"}])

    def test_parser_limits_and_invalid_encoding(self) -> None:
        self.assertEqual(analyze_bytes(b"\xff", True)["error"], "unsupported_text_encoding")
        self.assertEqual(analyze_bytes(b"abc\x00", False)["error"], "unsupported_control_characters")
        result = analyze_bytes(b"[x](a.txt)\n" * 150, True)
        self.assertEqual(len(result["references"]), 128)
        self.assertTrue(result["references_truncated"])

    def test_worker_timeout_and_invalid_result(self) -> None:
        with patch("docrefactor.extraction.bounded_worker",
                   side_effect=AuditError("extraction_timeout")):
            with self.assertRaisesRegex(AuditError, "extraction_timeout"):
                run_worker(b"synthetic", "text")
        with patch("docrefactor.extraction.bounded_worker", return_value=b'{"signals":{}}'):
            with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                run_worker(b"synthetic", "text")

    def test_worker_json_duplicate_nested_and_nonfinite_rejected(self) -> None:
        for raw in (b'{"error":"unsupported_text_encoding","error":"file_size_limit"}',
                    b"[" * 2000 + b"]" * 2000, b'{"characters":NaN}'):
            with self.subTest(length=len(raw)), patch("docrefactor.extraction.bounded_worker", return_value=raw):
                with self.assertRaisesRegex(AuditError, "extraction_worker_failed"):
                    run_worker(b"synthetic", "text")
        with patch("docrefactor.extraction.bounded_worker") as child:
            with self.assertRaisesRegex(AuditError, "invalid_extraction_worker_request"):
                run_worker(b"x" * (1024**2 + 1), "text")
            with self.assertRaisesRegex(AuditError, "invalid_extraction_worker_request"):
                run_worker(b"synthetic", "unsupported")
            child.assert_not_called()

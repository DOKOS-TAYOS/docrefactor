"""Explicit local extraction of a single inventoried UTF-8 text document."""

from __future__ import annotations

import hashlib
import importlib.metadata
import importlib.util
import json
import os
import posixpath
import re
import sqlite3
import sys
import uuid
from pathlib import PurePosixPath

from .core import (AuditError, Config, OFFICE_ISOLATION_PROFILE, PDF_ISOLATION_PROFILE,
                   COMBINED_ISOLATION_PROFILE)
from .duplicates import read_exact, verified_open
from .inventory import now, select_scan, source_id
from .storage import database
from .text_worker import MAX_BYTES, MAX_LINKS
from .worker_transport import bounded_worker
from .linux_text_isolation import PROFILE as LINUX_TEXT_PROFILE, platform_supported

MAX_OUTPUT = 2 * 1024 * 1024
WORKER_SECONDS = 10
OFFICE_ADAPTERS = frozenset({"docx", "xlsx", "pptx"})
COMPLEX_ADAPTERS = OFFICE_ADAPTERS | {"pdf"}
ADAPTERS = {".txt": "text", ".md": "markdown", ".markdown": "markdown",
            **{"." + name: name for name in COMPLEX_ADAPTERS}}
ISOLATION_ADAPTERS = {
    LINUX_TEXT_PROFILE: frozenset({"text", "markdown"}),
    OFFICE_ISOLATION_PROFILE: frozenset({"text", "markdown", "docx", "xlsx", "pptx"}),
    PDF_ISOLATION_PROFILE: frozenset({"text", "markdown", "pdf"}),
    COMBINED_ISOLATION_PROFILE: frozenset(ADAPTERS.values()),
}
FORMAT_ERRORS = frozenset({
    "office_xml_encoding_unsupported", "office_xml_structure_limit", "office_xml_dtd_forbidden",
    "office_xml_invalid", "office_archive_part_limit", "office_archive_path_forbidden",
    "office_archive_duplicate_part", "office_encrypted_or_unsupported", "office_archive_special_part",
    "office_archive_compression_unsupported", "office_active_or_embedded_content",
    "office_archive_expansion_limit", "office_package_type_mismatch", "office_no_supported_text_parts",
    "office_archive_invalid", "pdf_platform_unsupported", "pdf_extra_required", "pdf_invalid",
    "pdf_adapter_version_mismatch", "pdf_encrypted", "pdf_page_limit", "pdf_stream_limit",
    "pdf_invalid_or_unsupported", "parser_resource_limit", "extracted_text_limit",
})


def pdf_availability() -> str:
    if sys.platform != "linux":
        return "pdf_platform_unsupported"
    if importlib.util.find_spec("pypdf") is None:
        return "pdf_extra_required"
    try:
        version = importlib.metadata.version("pypdf")
    except importlib.metadata.PackageNotFoundError:
        return "pdf_extra_required"
    if version != "7.2.0":
        return "pdf_adapter_version_mismatch"
    return "available"


def effective_isolation(profile: str | None, adapter: str) -> str | None:
    """Resolve the combined policy to a single minimal, fixed worker profile."""
    if profile is None:
        return None
    if adapter not in ISOLATION_ADAPTERS.get(profile, frozenset()):
        raise AuditError("unsupported_extraction_isolation_profile")
    if profile != COMBINED_ISOLATION_PROFILE:
        return profile
    if adapter == "pdf":
        return PDF_ISOLATION_PROFILE
    if adapter in {"docx", "xlsx", "pptx"}:
        return OFFICE_ISOLATION_PROFILE
    return LINUX_TEXT_PROFILE


def isolation_rejection(config: Config, adapter: str) -> str | None:
    """Static admission only; never claim the kernel is available from this check."""
    if config.extraction_isolation is None:
        return None
    if adapter not in ISOLATION_ADAPTERS.get(config.extraction_isolation, frozenset()):
        return "unsupported_extraction_isolation_profile"
    if not platform_supported():
        return "text_isolation_platform_unsupported"
    if effective_isolation(config.extraction_isolation, adapter) == PDF_ISOLATION_PROFILE:
        availability = pdf_availability()
        if availability != "available":
            return availability
    return None


def extraction_capabilities(config: Config | None = None) -> dict[str, object]:
    pdf_status = pdf_availability()
    return {
        "available_extensions": sorted(ext for ext, adapter in ADAPTERS.items()
                                       if (adapter != "pdf" or pdf_status == "available")
                                       and (config is None or isolation_rejection(config, adapter) is None)),
        "pdf_status": pdf_status,
        "max_file_bytes": MAX_BYTES,
        "worker_seconds": WORKER_SECONDS,
        "worker_output_bytes": MAX_OUTPUT,
        "parent_output_bounded": True,
        "linux_resource_limits": sys.platform == "linux",
        "os_sandbox": False,
        "experimental_text_isolation_profile": LINUX_TEXT_PROFILE if platform_supported() else None,
        "experimental_text_isolation_active": False,
        "experimental_isolation_profiles": sorted(ISOLATION_ADAPTERS) if platform_supported() else [],
        "required_extraction_isolation": config.extraction_isolation if config is not None else None,
        "isolation_availability": "requires_per_read_probe" if config is not None and config.extraction_isolation is not None else "not_required",
        "configured_worker_profiles": ({ext: effective_isolation(config.extraction_isolation, adapter)
                                       for ext, adapter in sorted(ADAPTERS.items())
                                       if isolation_rejection(config, adapter) is None}
                                      if config is not None and config.extraction_isolation is not None else {}),
    }


def run_worker(raw: bytes, adapter: str, *, isolation: str | None = None) -> dict[str, object]:
    # The worker receives only the explicitly approved bytes via stdin.
    # No source paths or application secrets are supplied. This is not an
    # OS sandbox; parser code is trusted, pure Python and format-limited.
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP")
           if key in os.environ}
    if adapter not in ADAPTERS.values() or len(raw) > MAX_BYTES:
        raise AuditError("invalid_extraction_worker_request")
    module = "docrefactor.text_worker"
    if isolation is not None:
        isolation = effective_isolation(isolation, adapter)
        if not platform_supported():
            raise AuditError("text_isolation_platform_unsupported")
        if isolation == PDF_ISOLATION_PROFILE:
            availability = pdf_availability()
            if availability != "available":
                raise AuditError(availability)
            module = "docrefactor.isolated_pdf_worker"
        elif isolation == OFFICE_ISOLATION_PROFILE:
            module = "docrefactor.isolated_office_worker"
        else:
            module = "docrefactor.isolated_text_worker"
    output = bounded_worker(
        [sys.executable, "-I", "-B", "-m", module, adapter],
        raw, env, max_output=MAX_OUTPUT, timeout=WORKER_SECONDS,
    )

    def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_worker_key")
            result[key] = value
        return result

    def reject_constant(value: str) -> object:
        raise ValueError("invalid_worker_constant")

    try:
        result = json.loads(output, object_pairs_hook=unique_object, parse_constant=reject_constant)
    except (ValueError, UnicodeError, RecursionError) as exc:
        raise AuditError("extraction_worker_failed") from exc
    if not isinstance(result, dict):
        raise AuditError("extraction_worker_failed")
    error = result.get("error")
    if set(result) == {"error"} and isinstance(error, str) and error in FORMAT_ERRORS | {
        "file_size_limit", "unsupported_text_encoding", "unsupported_control_characters",
    }:
        raise AuditError(error)
    expected = {"characters", "lines", "signals", "references", "references_truncated"}
    if adapter in COMPLEX_ADAPTERS:
        expected.add("format_details")
    if (
        set(result) != expected
        or any(type(result[k]) is not int or not 0 <= result[k] <= MAX_BYTES
               for k in ("characters", "lines"))
        or not isinstance(result["signals"], dict)
        or set(result["signals"]) != {"email_pattern", "credential_assignment", "private_key_marker"}
        or any(type(v) is not int or not 0 <= v <= MAX_BYTES for v in result["signals"].values())
        or type(result["references_truncated"]) is not bool
        or not isinstance(result["references"], list)
        or len(result["references"]) > MAX_LINKS
    ):
        raise AuditError("extraction_worker_failed")
    for ref in result["references"]:
        if (not isinstance(ref, dict) or set(ref) != {"line", "target"}
                or type(ref["line"]) is not int
                or (ref["line"] != 0 if adapter in COMPLEX_ADAPTERS
                    else not 1 <= ref["line"] <= result["lines"])
                or not isinstance(ref["target"], str) or not 1 <= len(ref["target"]) <= 2048):
            raise AuditError("extraction_worker_failed")
    if adapter in COMPLEX_ADAPTERS:
        details = result["format_details"]
        if (not isinstance(details, dict)
                or set(details) != {"units_seen", "units_with_text", "external_relationships", "omitted_parts"}
                or any(type(details[k]) is not int or not 0 <= details[k] <= MAX_BYTES
                       for k in ("units_seen", "units_with_text"))
                or details["units_with_text"] > details["units_seen"]):
            raise AuditError("extraction_worker_failed")
        for key in ("external_relationships", "omitted_parts"):
            value = details[key]
            if adapter == "pdf":
                if value is not None:
                    raise AuditError("extraction_worker_failed")
            elif type(value) is not int or not 0 <= value <= MAX_BYTES:
                raise AuditError("extraction_worker_failed")
        if adapter in OFFICE_ADAPTERS:
            if (len(result["references"]) > details["external_relationships"]
                    or (result["references_truncated"]
                        and (len(result["references"]) != MAX_LINKS
                             or details["external_relationships"] <= MAX_LINKS))):
                raise AuditError("extraction_worker_failed")
    return result


def resolve_reference(db: sqlite3.Connection, config: Config, scan_id: str,
                      source: str, root_index: int, relative: str,
                      ref: dict[str, object], *, office: bool = False,
                      pdf: bool = False) -> dict[str, object]:
    target = str(ref["target"])
    result = {"line": ref["line"]}
    # Never fetch, open or echo the raw reference. It may contain credentials,
    # absolute paths, tokens, fragments or external URLs.
    if target.startswith("#"):
        return {**result, "status": "anchor_unverified"}
    if ":" in target or target.startswith(("/", "\\")):
        return {**result, "status": "absolute_or_external_unresolved"}
    if any(c in target for c in ("%", "\\", "?", "\x00")):
        return {**result, "status": "unsupported_reference_syntax"}
    if office or pdf:
        # External OPC relative URIs and simple PDF file specifications
        # are relative to the containing document. Do not decode, guess
        # a Windows path or interpret PDF filename fragments.
        if pdf and ("#" in target or not target.lower().endswith(".pdf")):
            return {**result, "status": "unsupported_reference_syntax"}
        local = target.split("#", 1)[0]
        if (re.fullmatch(r"[A-Za-z0-9._/-]+(?:#[A-Za-z0-9._-]+)?", target) is None
                or any(not part or part.endswith(".") and part not in {".", ".."}
                       for part in local.split("/"))
                or local.split("/")[-1] in {".", ".."}):
            return {**result, "status": "unsupported_reference_syntax"}
    path = posixpath.normpath(posixpath.join(posixpath.dirname(relative), target.split("#", 1)[0]))
    if path == ".." or path.startswith("../") or path.startswith("/"):
        return {**result, "status": "outside_scope"}
    row = db.execute(
        "SELECT item_id,kind,size FROM entries WHERE scan_id=? AND source_id=? AND relative_path=?",
        (scan_id, source, path),
    ).fetchone()
    if row is None:
        return {**result, "status": "not_observed"}
    if (row["kind"] not in {"file", "directory"} or (pdf and row["kind"] != "file")
            or not config.allows("read", root_index, path, directory=row["kind"] == "directory",
                                 size=row["size"])):
        return {**result, "status": "restricted_or_unsupported"}
    return {**result, "status": "observed_target", "target_item_id": row["item_id"],
            "fragment_unverified": "#" in target}


def extract(config: Config, item_id: str, *, root_index: int = 0,
            confirm_read: bool = False, scan_id: str | None = None,
            max_file_bytes: int = MAX_BYTES) -> dict[str, object]:
    if confirm_read is not True:
        raise AuditError("explicit_content_read_required")
    try:
        valid_id = str(uuid.UUID(item_id)) == item_id
    except (ValueError, AttributeError, TypeError):
        valid_id = False
    if (not valid_id or not 0 <= root_index < len(config.roots)
            or type(max_file_bytes) is not int or not 0 <= max_file_bytes <= MAX_BYTES):
        raise AuditError("invalid_extraction_request")
    with database(config.state, create=False, config=config) as db:
        return extract_in_snapshot(db, config, item_id, root_index=root_index,
                                   scan_id=scan_id, max_file_bytes=max_file_bytes)


def extract_in_snapshot(db: sqlite3.Connection, config: Config, item_id: str, *,
                        root_index: int, scan_id: str | None,
                        max_file_bytes: int = MAX_BYTES) -> dict[str, object]:
    """Internal adapter; caller owns confirmation and scoped DB transaction."""
    root = config.roots[root_index]
    source = source_id(root)
    snapshot = select_scan(db, config, scan_id)
    scan_id = snapshot["id"]
    row = db.execute(
        "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND item_id=?",
        (scan_id, source, item_id),
    ).fetchone()
    if row is None:
        raise AuditError("unknown_item_for_current_scope")
    relative = row["relative_path"]
    if not config.allows("read", root_index, relative, directory=row["kind"] == "directory",
                         size=row["size"]):
        raise AuditError("read_restricted")
    if row["kind"] != "file" or row["nlink"] != 1:
        raise AuditError("unsupported_extraction_item")
    suffix = PurePosixPath(relative).suffix.casefold()
    adapter = ADAPTERS.get(suffix)
    if adapter is None:
        raise AuditError("unsupported_extraction_format")
    rejection = isolation_rejection(config, adapter)
    if rejection is not None:
        raise AuditError(rejection)
    if adapter == "pdf":
        availability = pdf_availability()
        if availability != "available":
            raise AuditError(availability)
    if row["size"] > max_file_bytes:
        raise AuditError("file_size_limit")
    root_row = db.execute(
        "SELECT device FROM entries WHERE scan_id=? AND source_id=? AND relative_path='.'",
        (scan_id, source),
    ).fetchone()
    if root_row is None or root_row["device"] != row["device"]:
        raise AuditError("mount_boundary")
    worker_profile = effective_isolation(config.extraction_isolation, adapter)
    if worker_profile is not None:
        # Probe the exact profile with empty bytes before opening the source.
        # The real child must independently confine itself again. A successful
        # probe is not cached or treated as a guarantee of later setup.
        # Complex profiles reject empty document containers. Their workers
        # run fixed format self-tests even for the empty text preflight.
        probe_adapter = "text" if worker_profile in {OFFICE_ISOLATION_PROFILE, PDF_ISOLATION_PROFILE} else adapter
        run_worker(b"", probe_adapter, isolation=worker_profile)
    with verified_open(db, scan_id, root, source, row) as stream:
        raw = read_exact(stream, row["size"])
    data = (run_worker(raw, adapter, isolation=worker_profile)
            if worker_profile is not None else run_worker(raw, adapter))
    refs = [resolve_reference(db, config, scan_id, source, root_index, relative, ref,
                              office=adapter in OFFICE_ADAPTERS, pdf=adapter == "pdf")
            for ref in data["references"]]
    complex_format = adapter in COMPLEX_ADAPTERS
    coverage = (
        {"content_coverage": "partial_pdf_text" if adapter == "pdf" else "partial_office_xml",
         "format_details": data["format_details"],
         "coverage_gaps": (["ocr_images", "annotations_forms", "attachments", "actions_links",
                            "hidden_layers_metadata"] if adapter == "pdf" else
                           ["images_ocr", "unselected_parts", "relationships_unresolved",
                            "format_semantics_hidden_content"])}
        if complex_format else {}
    )
    return {
        "status": "partial" if complex_format else "completed",
        "scan_id": scan_id, "root_index": root_index,
        "item_id": item_id, "observed_at": now(),
        "adapter": adapter + ("_partial_v1" if complex_format else "_utf8_v2"),
        **coverage,
        **({"extraction_isolation": config.extraction_isolation}
           if config.extraction_isolation is not None else {}),
        **({"extraction_worker_profile": worker_profile}
           if config.extraction_isolation == COMBINED_ISOLATION_PROFILE else {}),
        "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
        "characters": data["characters"], "lines": data["lines"],
        "signals": data["signals"], "sensitivity": "unclassified",
        "sensitivity_coverage": "heuristic_only", "requires_human_review": True,
        "reference_coverage": ("limited_inline_markdown" if adapter == "markdown" else
                               "limited_office_external_relationships" if adapter in OFFICE_ADAPTERS
                               else "limited_pdf_remote_links" if adapter == "pdf" else "not_evaluated"),
        "references_truncated": data["references_truncated"], "references": refs,
        "inventory_status": snapshot["status"], "content_persisted": False,
        "external_access": False, "egress_authorized": False, "eligible_for_removal": False,
    }

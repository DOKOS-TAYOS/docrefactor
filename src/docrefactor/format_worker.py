"""Bounded, intentionally partial OOXML and optional PDF extraction.

Never unpack an archive to disk, resolve a relationship, evaluate a formula,
execute an action/macro or render a document. Input is a trusted static copy.
"""

from __future__ import annotations

import io
import re
import stat
import sys
import zipfile
from xml.parsers import expat

from .text_worker import MAX_BYTES, MAX_LINKS, analyze_text

MAX_PARTS = 256
MAX_PART_BYTES = 2 * 1024**2
MAX_EXPANDED_BYTES = 8 * 1024**2
MAX_RATIO = 200
MAX_XML_DEPTH = 64
MAX_XML_NODES = 100_000
MAX_PDF_PAGES = 100
MAX_PDF_ANNOTATIONS = 512
W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
A = "http://schemas.openxmlformats.org/drawingml/2006/main"
REL = "http://schemas.openxmlformats.org/package/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
OFFICE_REL_TYPES = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/",
    "http://purl.oclc.org/ooxml/officeDocument/relationships/",
)
XML_BASE = "http://www.w3.org/XML/1998/namespace|base"
MAIN = {
    "docx": ("word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"),
    "xlsx": ("xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"),
    "pptx": ("ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"),
}
PARTS = {
    "docx": re.compile(r"word/(?:document|header[0-9]+|footer[0-9]+|comments|footnotes|endnotes)\.xml"),
    "xlsx": re.compile(r"xl/(?:sharedStrings|worksheets/sheet[0-9]+|comments[0-9]+)\.xml"),
    "pptx": re.compile(r"ppt/(?:slides/slide[0-9]+|notesSlides/notesSlide[0-9]+|comments/comment[0-9]+)\.xml"),
}


class FormatError(Exception):
    """Fixed diagnostic category; never embed document text or paths."""


def parse_xml(raw: bytes, adapter: str, *,
              references: list[dict[str, object]] | None = None
              ) -> tuple[str, int, set[tuple[str, str]]]:
    """Stream recognized text/relationship metadata, rejecting all DTDs."""
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeError as exc:
        raise FormatError("office_xml_encoding_unsupported") from exc
    if "\x00" in text:
        raise FormatError("office_xml_encoding_unsupported")
    parser = expat.ParserCreate(namespace_separator="|")
    depth = 0
    nodes = 0
    captured = 0
    stack: list[bool] = []
    fragments: list[str] = []
    external = 0
    types: set[tuple[str, str]] = set()
    relationship_root = False
    allowed = {
        "docx": {W + "|t", W + "|delText", W + "|instrText", W + "|delInstrText"},
        "xlsx": {S + "|t", S + "|v", S + "|f"},
        "pptx": {A + "|t"},
    }.get(adapter, set())
    boundaries = {W + "|p", S + "|c", S + "|si", S + "|r", A + "|p"}
    # Spreadsheet rich runs must remain contiguous to detect split strings.
    boundaries.discard(S + "|r")

    def append(value: str) -> None:
        nonlocal captured
        captured += len(value)
        if captured > MAX_BYTES:
            raise FormatError("extracted_text_limit")
        fragments.append(value)

    def start(name: str, attrs: dict[str, str]) -> None:
        nonlocal depth, nodes, external, relationship_root
        depth += 1
        if depth == 1:
            relationship_root = name == REL + "|Relationships" and XML_BASE not in attrs
        nodes += 1
        if depth > MAX_XML_DEPTH or nodes > MAX_XML_NODES:
            raise FormatError("office_xml_structure_limit")
        stack.append(name in allowed)
        if name == REL + "|Relationship" and attrs.get("TargetMode", "").casefold() == "external":
            external += 1
            # Only a declared external target in a conventional relationships
            # part is an observation. Do not follow internal package links,
            # execute relationship actions or infer use by a document element.
            target = attrs.get("Target", "")
            kind = attrs.get("Type", "")
            if (references is not None and relationship_root and depth == 2
                    and attrs.get("TargetMode") == "External"
                    and XML_BASE not in attrs and attrs.get("Id")
                    and any(kind.startswith(prefix) and len(kind) > len(prefix)
                            for prefix in OFFICE_REL_TYPES)
                    and len(references) <= MAX_LINKS):
                # Empty/overlong targets remain unsupported rather than being
                # truncated into a different path. The bounded placeholder
                # can only resolve to unsupported_reference_syntax.
                if not 1 <= len(target) <= 2048 or any(ord(ch) < 32 for ch in target):
                    target = "?"
                references.append({"line": 0, "target": target})
        if name == CT + "|Override":
            types.add((attrs.get("PartName", ""), attrs.get("ContentType", "")))
        if adapter == "docx" and name in {W + "|tab", W + "|br", W + "|cr"}:
            append("\n")

    def end(name: str) -> None:
        nonlocal depth
        stack.pop()
        depth -= 1
        if name in boundaries:
            append("\n")

    def chars(value: str) -> None:
        if stack and stack[-1]:
            append(value)

    def reject(*_: object) -> None:
        raise FormatError("office_xml_dtd_forbidden")

    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.CharacterDataHandler = chars
    parser.StartDoctypeDeclHandler = reject
    parser.EntityDeclHandler = reject
    parser.ExternalEntityRefHandler = reject
    try:
        parser.Parse(text, True)
    except expat.ExpatError as exc:
        raise FormatError("office_xml_invalid") from exc
    return "".join(fragments), external, types


def archive_entries(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    entries = archive.infolist()
    if not entries or len(entries) > MAX_PARTS:
        raise FormatError("office_archive_part_limit")
    names: set[str] = set()
    result = {}
    total = 0
    for entry in entries:
        name = entry.filename
        pieces = name.rstrip("/").split("/")
        if (name != entry.orig_filename or len(name) > 1024 or
                any(not p or p in {".", ".."} or ":" in p or "\\" in p or "\x00" in p for p in pieces)):
            raise FormatError("office_archive_path_forbidden")
        folded = name.rstrip("/").casefold()
        if folded in names:
            raise FormatError("office_archive_duplicate_part")
        names.add(folded)
        if entry.flag_bits & 1:
            raise FormatError("office_encrypted_or_unsupported")
        mode = entry.external_attr >> 16
        if stat.S_IFMT(mode) not in {0, stat.S_IFREG, stat.S_IFDIR}:
            raise FormatError("office_archive_special_part")
        if entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}:
            raise FormatError("office_archive_compression_unsupported")
        if ("vbaproject" in folded or "/activex/" in folded or "/embeddings/" in folded
                or folded.endswith((".bin", ".exe", ".dll"))):
            raise FormatError("office_active_or_embedded_content")
        total += entry.file_size
        if (entry.file_size > MAX_PART_BYTES or total > MAX_EXPANDED_BYTES
                or entry.file_size > MAX_RATIO * max(1, entry.compress_size)):
            raise FormatError("office_archive_expansion_limit")
        if not entry.is_dir():
            result[name] = entry
    return result


def read_part(archive: zipfile.ZipFile, entry: zipfile.ZipInfo) -> bytes:
    with archive.open(entry) as stream:
        raw = stream.read(MAX_PART_BYTES + 1)
    if len(raw) != entry.file_size or len(raw) > MAX_PART_BYTES:
        raise FormatError("office_archive_expansion_limit")
    return raw


def relationship_part(name: str, entries: dict[str, zipfile.ZipInfo]) -> bool:
    """Check the conventional OPC relationship-part name and owner existence."""
    if name == "_rels/.rels":
        return True
    parent, separator, leaf = name.rpartition("/")
    if not separator or not leaf.endswith(".rels") or leaf == ".rels":
        return False
    if parent == "_rels":
        owner = leaf[:-5]
    elif parent.endswith("/_rels"):
        owner = parent[:-6] + "/" + leaf[:-5]
    else:
        return False
    return owner in entries


def office(raw: bytes, adapter: str) -> dict[str, object]:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            entries = archive_entries(archive)
            main, mime = MAIN[adapter]
            if main not in entries or "[Content_Types].xml" not in entries:
                raise FormatError("office_package_type_mismatch")
            _, _, types = parse_xml(read_part(archive, entries["[Content_Types].xml"]), "")
            if ("/" + main, mime) not in types:
                raise FormatError("office_package_type_mismatch")
            if any("macroenabled" in content.casefold() or "vba" in content.casefold()
                   for _, content in types):
                raise FormatError("office_active_or_embedded_content")
            parts = []
            captured = 0
            seen = 0
            with_text = 0
            external = 0
            references: list[dict[str, object]] = []
            inspected = {"[Content_Types].xml"}
            for name in sorted(entries):
                selected = PARTS[adapter].fullmatch(name) is not None
                if not selected and not name.endswith(".rels"):
                    continue
                extracted, relationships, _ = parse_xml(
                    read_part(archive, entries[name]), adapter if selected else "",
                    references=references if relationship_part(name, entries) else None)
                inspected.add(name)
                external += relationships
                if selected:
                    seen += 1
                    with_text += int(bool(extracted.strip()))
                    captured += len(extracted) + 1
                    if captured > MAX_BYTES:
                        raise FormatError("extracted_text_limit")
                    parts.append(extracted)
            if not seen:
                raise FormatError("office_no_supported_text_parts")
            result = analyze_text("\n".join(parts), False)
            if "error" in result:
                return result
            result["references"] = references[:MAX_LINKS]
            result["references_truncated"] = len(references) > MAX_LINKS
            result["format_details"] = {
                "units_seen": seen, "units_with_text": with_text,
                "external_relationships": external, "omitted_parts": len(entries) - len(inspected),
            }
            return result
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as exc:
        raise FormatError("office_archive_invalid") from exc


def pdf_remote_target(annotation: object) -> str | None:
    """Observe a direct remote go-to link; never execute or traverse actions."""
    from pypdf.generic import DictionaryObject, IndirectObject, NameObject, TextStringObject

    def dereference(value: object) -> object:
        return value.get_object() if isinstance(value, IndirectObject) else value

    item = dereference(annotation)
    if type(item) is not DictionaryObject or item.get("/Subtype") != NameObject("/Link"):
        return None
    action = dereference(item.get("/A"))
    if type(action) is not DictionaryObject or action.get("/S") != NameObject("/GoToR"):
        return None
    # Deliberately do not traverse /Next, embedded file specifications,
    # destinations, alternate OS filenames, or any other action.
    filename = action.get("/F")
    if type(filename) is not TextStringObject:
        return "?"
    target = str(filename)
    if (not 1 <= len(target) <= 2048 or any(ord(ch) < 32 for ch in target)
            or "#" in target or "\\" in target or "%" in target or "?" in target):
        return "?"
    # Absolute paths and URL-like strings stay unresolved in the controller.
    if target.startswith("/") or ":" in target:
        return target
    if not target.lower().endswith(".pdf"):
        return "?"
    return target


def pdf(raw: bytes) -> dict[str, object]:
    if sys.platform != "linux":
        raise FormatError("pdf_platform_unsupported")
    if not raw.startswith(b"%PDF-"):
        raise FormatError("pdf_invalid")
    try:
        import pypdf
    except ImportError as exc:
        raise FormatError("pdf_extra_required") from exc
    if pypdf.__version__ != "7.2.0":
        raise FormatError("pdf_adapter_version_mismatch")
    try:
        reader = pypdf.PdfReader(io.BytesIO(raw), strict=True,
                                root_object_recovery_limit=100,
                                xref_stream_maximum_entries=100_000)
        if reader.is_encrypted:
            raise FormatError("pdf_encrypted")
        # Text layer plus bounded direct GoToR link metadata only. No
        # action execution, attachment/form/annotation content extraction,
        # destination following or claim of complete reference coverage.
        from pypdf.generic import ArrayObject, IndirectObject
        if len(reader.pages) > MAX_PDF_PAGES:
            raise FormatError("pdf_page_limit")
        parts = []
        captured = 0
        with_text = 0
        references: list[dict[str, object]] = []
        annotation_count = 0
        truncated = False
        for page in reader.pages:
            contents = page.get_contents()
            if contents is not None and len(contents.get_data()) > MAX_PART_BYTES:
                raise FormatError("pdf_stream_limit")
            extracted = page.extract_text() or ""
            captured += len(extracted) + 1
            if captured > MAX_BYTES:
                raise FormatError("extracted_text_limit")
            with_text += int(bool(extracted.strip()))
            parts.append(extracted)
            if truncated:
                continue
            annotations = page.get("/Annots")
            if isinstance(annotations, IndirectObject):
                annotations = annotations.get_object()
            if annotations is None:
                continue
            if type(annotations) is not ArrayObject:
                continue
            for annotation in annotations:
                if annotation_count >= MAX_PDF_ANNOTATIONS:
                    truncated = True
                    break
                annotation_count += 1
                target = pdf_remote_target(annotation)
                if target is None:
                    continue
                if len(references) == MAX_LINKS:
                    truncated = True
                    break
                references.append({"line": 0, "target": target})
        result = analyze_text("\n".join(parts), False)
        if "error" in result:
            return result
        result["references"] = references
        result["references_truncated"] = truncated
        result["format_details"] = {
            "units_seen": len(parts), "units_with_text": with_text,
            "external_relationships": None, "omitted_parts": None,
        }
        return result
    except FormatError:
        raise
    except Exception as exc:
        # pypdf errors may include source text/objects. Suppress them.
        raise FormatError("pdf_invalid_or_unsupported") from exc


def analyze_format(raw: bytes, adapter: str) -> dict[str, object]:
    if len(raw) > MAX_BYTES:
        return {"error": "file_size_limit"}
    try:
        return pdf(raw) if adapter == "pdf" else office(raw, adapter)
    except FormatError as exc:
        return {"error": str(exc)}
    except MemoryError:
        return {"error": "parser_resource_limit"}

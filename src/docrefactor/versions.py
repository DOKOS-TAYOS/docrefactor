"""Bounded sibling version-name candidates and explicit metadata-only designation.

Names are hints, not proof of shared lineage, equality or semantic similarity.
A designation records a human decision, never a retirement or archive plan.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import sqlite3
from pathlib import PurePosixPath

from .core import AuditError, Config
from .duplicates import read_exact, verified_open
from .evidence import _canonical, _entry, _identity, _latest_scan
from .inventory import now
from .permissions import matches_entry, observed_path
from .storage import assert_policy_current, database

MAX_SIBLINGS = 1000
MAX_MEMBERS = 32
MAX_COMPARISON_BYTES = 1024 * 1024
MAX_TOKENS = 50_000
MIN_TOKENS = 12
TOKEN = re.compile(r"[^\W_]+", re.UNICODE)
VERSION_SUFFIX = re.compile(
    r"[ ._-](?:v(?:er(?:sion)?)?[ ._-]*[0-9]{1,6}(?:\.[0-9]{1,6}){0,3}"
    r"|rev(?:ision)?[ ._-]*[0-9]{1,6}(?:\.[0-9]{1,6}){0,3}"
    r"|draft|final|borrador|definitivo)$", re.IGNORECASE,
)


def name_key(relative: str) -> tuple[str, str, bool]:
    path = PurePosixPath(relative)
    stem, suffix = path.stem, path.suffix.casefold()
    if not suffix or len(stem) > 1024:
        return stem.casefold(), suffix, False
    marked = False
    # Strip at most three explicit trailing markers, never bare numbers,
    # arbitrary dates or the entire document name.
    for _ in range(3):
        match = VERSION_SUFFIX.search(stem)
        if not match:
            break
        base = stem[:match.start()].rstrip(" ._-")
        if not base:
            break
        stem = base
        marked = True
    return stem.casefold(), suffix, marked


def _hash(value: object) -> str:
    return hashlib.sha256(_canonical(value).encode()).hexdigest()


def _member(row: sqlite3.Row, marked: bool) -> dict[str, object]:
    return {
        "item_id": row["item_id"], "path": row["relative_path"], "version_marker": marked,
        "metadata_revision": {k: row[k] for k in ("device", "inode", "size", "mtime_ns", "mode", "nlink")},
    }


def _preview(db: sqlite3.Connection, config: Config, source: str, root_index: int,
             item_id: str, scan_id: str) -> dict[str, object]:
    selected = _entry(db, config, scan_id, source, root_index, item_id)
    if selected["kind"] != "file":
        raise AuditError("version_file_required")
    stem, suffix, _ = name_key(selected["relative_path"])
    siblings = db.execute(
        "SELECT * FROM entries WHERE scan_id=? AND source_id=? AND parent_path=? "
        "AND kind='file' ORDER BY relative_path LIMIT ?",
        (scan_id, source, selected["parent_path"], MAX_SIBLINGS + 1),
    ).fetchall()
    partial = len(siblings) > MAX_SIBLINGS
    members = []
    for row in siblings[:MAX_SIBLINGS]:
        if not config.allows("read", root_index, row["relative_path"], directory=False,
                             size=row["size"]):
            partial = True
            continue
        key, ext, marked = name_key(row["relative_path"])
        if suffix and key == stem and ext == suffix:
            members.append(_member(row, marked))
    if len(members) > MAX_MEMBERS:
        partial = True
    members = members[:MAX_MEMBERS]
    scan = db.execute("SELECT status FROM scans WHERE id=?", (scan_id,)).fetchone()
    partial = partial or scan["status"] != "completed"
    family = (len(members) >= 2 and any(m["version_marker"] for m in members)
              and any(m["item_id"] == item_id for m in members))
    family_key = _hash([source, selected["parent_path"], stem, suffix])
    result = {
        "scan_id": scan_id, "scope_digest": config.scope_digest, "root_index": root_index,
        "item_id": item_id, "family_key": family_key, "members": members if family else [],
        "status": "partial" if partial else "completed",
        "candidate_found": family, "method": "explicit_filename_suffix_v1",
        "lineage_verified": False, "content_verified": False, "automatic_current": False,
        "eligible_for_removal": False, "archive_authorized": False,
    }
    prior = db.execute(
        "SELECT id,selected_item_id,family_digest,actor,designated_at FROM version_designations "
        "WHERE scan_id=? AND source_id=? AND family_key=? ORDER BY id DESC LIMIT 1",
        (scan_id, source, family_key),
    ).fetchone()
    # Candidate set is independent of which member opened the view.
    family_digest = _hash({k: v for k, v in result.items() if k != "item_id"})
    result["family_digest"] = family_digest
    result["designation"] = (dict(prior) if prior and prior["family_digest"] == family_digest else None)
    result["approval_digest"] = _hash([family_digest, prior["id"] if prior else None])
    result["designation_available"] = family and not partial
    return result


def candidates(config: Config, item_id: str, *, root_index: int = 0,
               scan_id: str | None = None) -> dict[str, object]:
    source = _identity(config, root_index, item_id)
    with database(config.state, create=False, config=config) as db:
        scan_id = _latest_scan(db, config, scan_id)
        return _preview(db, config, source, root_index, item_id, scan_id)


def designate(config: Config, item_id: str, selected_item_id: str,
              approval_digest: str, *, root_index: int = 0,
              scan_id: str | None = None, confirmed: bool = False) -> dict[str, object]:
    if confirmed is not True:
        raise AuditError("explicit_version_designation_required")
    if len(approval_digest) != 64 or not approval_digest.isascii():
        raise AuditError("invalid_version_approval_digest")
    source = _identity(config, root_index, item_id)
    _identity(config, root_index, selected_item_id)
    with database(config.state, create=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        assert_policy_current(db, config)
        scan_id = _latest_scan(db, config, scan_id)
        preview = _preview(db, config, source, root_index, item_id, scan_id)
        if not preview["designation_available"]:
            raise AuditError("version_candidates_incomplete")
        if not secrets.compare_digest(str(preview["approval_digest"]), approval_digest):
            raise AuditError("stale_version_preview")
        members = preview["members"]
        if not any(member["item_id"] == selected_item_id for member in members):
            raise AuditError("selection_outside_version_family")
        # No content read or mutation. Verify every observed candidate's
        # identity and metadata; this does not prove a live complete directory.
        for member in members:
            row = _entry(db, config, scan_id, source, root_index, member["item_id"])
            path = observed_path(db, scan_id, config.roots[root_index], source, row)
            if not matches_entry(path.lstat(), row):
                raise AuditError("version_member_revision_changed")
        db.execute(
            "INSERT INTO version_designations(scan_id,source_id,family_key,family_digest,"
            "approval_digest,selected_item_id,members_json,actor,designated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (scan_id, source, preview["family_key"], preview["family_digest"], approval_digest,
             selected_item_id, _canonical(members), "local_operator", now()),
        )
        return _preview(db, config, source, root_index, item_id, scan_id)


def _trigrams(raw: bytes) -> tuple[set[tuple[str, str, str]] | None, str]:
    try:
        text = raw.decode("utf-8-sig", errors="strict")
    except UnicodeError:
        return None, "unsupported_text_encoding"
    if any(ord(c) < 32 and c not in "\t\n\r" for c in text):
        return None, "unsupported_control_characters"
    tokens = []
    for match in TOKEN.finditer(text):
        if len(tokens) >= MAX_TOKENS or len(match.group()) > 256:
            return None, "text_token_limit"
        tokens.append(match.group().casefold())
    if len(tokens) < MIN_TOKENS:
        return None, "insufficient_text_tokens"
    return set(zip(tokens, tokens[1:], tokens[2:])), "observed"


def compare_content(
    config: Config, item_id: str, other_item_id: str, family_digest: str, *,
    root_index: int = 0, scan_id: str | None = None, confirmed: bool = False,
) -> dict[str, object]:
    """Fresh, bounded pair evidence; no raw document text or authorization."""
    if confirmed is not True:
        raise AuditError("explicit_version_comparison_required")
    if item_id == other_item_id:
        raise AuditError("distinct_version_members_required")
    if not isinstance(family_digest, str) or len(family_digest) != 64 or not family_digest.isascii():
        raise AuditError("invalid_version_family_digest")
    source = _identity(config, root_index, item_id)
    _identity(config, root_index, other_item_id)
    with database(config.state, create=False, config=config) as db:
        scan_id = _latest_scan(db, config, scan_id)
        preview = _preview(db, config, source, root_index, item_id, scan_id)
        if not secrets.compare_digest(str(preview["family_digest"]), family_digest):
            raise AuditError("stale_version_preview")
        if not preview["candidate_found"] or not any(
            member["item_id"] == other_item_id for member in preview["members"]
        ):
            raise AuditError("selection_outside_version_family")
        if not preview["designation_available"]:
            raise AuditError("version_candidates_incomplete")
        left = _entry(db, config, scan_id, source, root_index, item_id)
        right = _entry(db, config, scan_id, source, root_index, other_item_id)
        root = config.roots[root_index]
        root_row = db.execute(
            "SELECT device FROM entries WHERE scan_id=? AND source_id=? AND relative_path='.'",
            (scan_id, source),
        ).fetchone()
        for row in (left, right):
            if row["kind"] != "file" or row["nlink"] != 1:
                raise AuditError("unsupported_version_comparison_item")
            if not 0 <= row["size"] <= MAX_COMPARISON_BYTES:
                raise AuditError("version_comparison_size_limit")
            if root_row is None or row["device"] != root_row["device"]:
                raise AuditError("mount_boundary")
        # Both handles remain open during the reads and the existing guards
        # validate identity/revision at context exit. Hash is not equality.
        try:
            with (
                verified_open(db, scan_id, root, source, left) as first,
                verified_open(db, scan_id, root, source, right) as second,
            ):
                a = read_exact(first, left["size"])
                b = read_exact(second, right["size"])
        except OSError as exc:
            raise AuditError("version_content_unavailable") from exc
        hashes = [hashlib.sha256(raw).hexdigest() for raw in (a, b)]
        byte_equal = a == b
        similarity: dict[str, object] = {
            "method": "casefolded_word_trigram_set_jaccard_v1",
            "status": "unsupported_format", "intersection": None, "union": None,
        }
        if PurePosixPath(left["relative_path"]).suffix.casefold() in {".txt", ".md", ".markdown"}:
            first_set, reason_a = _trigrams(a)
            second_set, reason_b = _trigrams(b)
            if first_set is not None and second_set is not None:
                similarity.update(
                    status="observed", intersection=len(first_set & second_set),
                    union=len(first_set | second_set),
                )
            else:
                similarity["status"] = reason_a if first_set is None else reason_b
        return {
            "scan_id": scan_id, "scope_digest": config.scope_digest,
            "root_index": root_index, "family_digest": family_digest,
            "observed_at": now(), "item_id": item_id, "other_item_id": other_item_id,
            "members": [
                {"item_id": row["item_id"], "size": row["size"], "sha256": digest,
                 "metadata_revision": _member(row, False)["metadata_revision"]}
                for row, digest in zip((left, right), hashes)
            ],
            "byte_equality": byte_equal, "bytes_read": len(a) + len(b),
            "lexical_similarity": similarity,
            "lineage_verified": False, "semantic_similarity_verified": False,
            "automatic_current": False, "persisted": False,
            "egress_authorized": False, "archive_authorized": False,
            "eligible_for_removal": False,
        }

"""Read-first Microsoft Graph and Drive v3 metadata protocol adapters.

Internal transport boundary only: no HTTP client, credentials, OAuth, actual
tenant admission, persistence, content fetch, or write operations. The trusted
caller/transport is not established by these scope objects or request digests.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from enum import Enum
from urllib.parse import parse_qsl, urlencode, urlsplit

from .core import AuditError
from .local_inference import _canonical, _reject_constant, _unique_object

VERSION = 1
PAGE_SIZE = 100
MAX_PAGE_BYTES = 512 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_REPORT_BYTES = 4 * 1024 * 1024
MAX_PAGES = 256
MAX_ITEMS = 10_000
MAX_DEPTH = 64
MAX_TOKEN = 4096
ID = re.compile(r"[A-Za-z0-9_!.-]{1,256}", re.ASCII)
GRAPH_FIELDS = "id,name,size,eTag,parentReference,file,folder,remoteItem,package,deleted,shared,lastModifiedDateTime"
DRIVE_FIELDS = "nextPageToken,incompleteSearch,files(id,name,mimeType,parents,driveId,version,size,trashed,shared,modifiedTime,shortcutDetails)"
GOOGLE_FOLDER = "application/vnd.google-apps.folder"
GOOGLE_SHORTCUT = "application/vnd.google-apps.shortcut"


class Provider(str, Enum):
    GRAPH = "microsoft_graph"
    DRIVE = "google_drive"


@dataclass(frozen=True)
class Scope:
    provider: Provider
    tenant: str
    principal: str
    root_id: str
    drive_id: str | None = None


@dataclass(frozen=True)
class ReadRequest:
    method: str
    url: str
    scope_digest: str


Transport = Callable[[ReadRequest], bytes]


def capabilities() -> dict:
    return {"providers": [Provider.GRAPH.value, Provider.DRIVE.value],
            "metadata_protocol_adapters": True, "live_transport_enabled": False,
            "credentials_configurable": False, "native_acl_verified": False,
            "content_read_enabled": False, "incremental_tokens_trusted": False,
            "inventory_publication_enabled": False, "provider_writes_enabled": False}


def _id(value: object) -> str:
    if type(value) is not str or ID.fullmatch(value) is None or value in {".", ".."}:
        raise AuditError("invalid_enterprise_identity")
    return value


def _scope(scope: Scope) -> str:
    if type(scope) is not Scope or type(scope.provider) is not Provider:
        raise AuditError("invalid_enterprise_scope")
    for value in (scope.tenant, scope.principal, scope.root_id):
        _id(value)
    if scope.drive_id is not None:
        _id(scope.drive_id)
    if scope.provider is Provider.GRAPH and scope.drive_id is None:
        raise AuditError("enterprise_drive_required")
    # Require explicit native folder IDs, never a provider-relative alias.
    if scope.root_id == "root":
        raise AuditError("native_enterprise_root_required")
    return hashlib.sha256(_canonical({"version": VERSION, **asdict(scope)})).hexdigest()


def _text(value: object, maximum: int, *, required: bool = False) -> str | None:
    if value is None and not required:
        return None
    if (type(value) is not str or not 1 <= len(value) <= maximum
            or any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in value)):
        raise AuditError("invalid_enterprise_metadata")
    return value


def _size(value: object, provider: Provider) -> str | None:
    if value is None:
        return None
    if provider is Provider.GRAPH:
        if type(value) is not int:
            raise AuditError("invalid_enterprise_size")
        number = value
    else:
        if type(value) is not str or re.fullmatch(r"0|[1-9][0-9]{0,18}", value, re.ASCII) is None:
            raise AuditError("invalid_enterprise_size")
        number = int(value)
    if not 0 <= number <= 2**63 - 1:
        raise AuditError("invalid_enterprise_size")
    return str(number)


def _graph_path(scope: Scope, parent: str) -> str:
    return f"/v1.0/drives/{scope.drive_id}/items/{parent}/children"


def _graph_next(scope: Scope, parent: str, link: object) -> str:
    # Preserve the provider-issued opaque continuation verbatim after checking
    # origin, exact collection path and the small supported query vocabulary.
    link = _text(link, MAX_TOKEN, required=True)
    if not link.isascii() or any(char.isspace() for char in link) or "\\" in link:
        raise AuditError("unsafe_enterprise_continuation")
    try:
        parts = urlsplit(link)
        if (parts.scheme != "https" or parts.netloc != "graph.microsoft.com"
                or parts.path != _graph_path(scope, parent) or parts.fragment
                or re.search(r"%(?![0-9A-Fa-f]{2})", parts.query)):
            raise ValueError
        pairs = parse_qsl(parts.query, keep_blank_values=True, strict_parsing=True,
                          max_num_fields=4, encoding="utf-8", errors="strict")
        query = dict(pairs)
        if (len(query) != len(pairs) or not set(query) <= {"$skiptoken", "$top", "$select"}
                or "$skiptoken" not in query or not query["$skiptoken"]
                or len(query["$skiptoken"]) > MAX_TOKEN
                or any(ord(char) < 32 or ord(char) == 127 for char in query["$skiptoken"])
                or ("$top" in query and query["$top"] != str(PAGE_SIZE))
                or ("$select" in query and query["$select"] != GRAPH_FIELDS)):
            raise ValueError
    except (ValueError, UnicodeError):
        raise AuditError("unsafe_enterprise_continuation") from None
    return link


def _request(scope: Scope, parent: str, continuation: str | None = None) -> ReadRequest:
    digest = _scope(scope)
    parent = _id(parent)
    if scope.provider is Provider.GRAPH:
        url = (_graph_next(scope, parent, continuation) if continuation is not None else
               "https://graph.microsoft.com" + _graph_path(scope, parent) +
               "?" + urlencode({"$select": GRAPH_FIELDS, "$top": PAGE_SIZE}))
    else:
        # Validated native ID cannot inject quotes or escape the parent query.
        params = {"q": f"'{parent}' in parents and trashed = false",
                  "fields": DRIVE_FIELDS, "pageSize": PAGE_SIZE,
                  "supportsAllDrives": "true", "includeItemsFromAllDrives": "true",
                  "corpora": "drive" if scope.drive_id is not None else "user"}
        if scope.drive_id is not None:
            params["driveId"] = scope.drive_id
        if continuation is not None:
            params["pageToken"] = _text(continuation, MAX_TOKEN, required=True)
        url = "https://www.googleapis.com/drive/v3/files?" + urlencode(params)
    return ReadRequest("GET", url, digest)


def _page(scope: Scope, parent: str, raw: bytes) -> tuple[list[dict], str | None, bool, list[str]]:
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_PAGE_BYTES:
        raise AuditError("enterprise_page_size")
    try:
        page = json.loads(raw.decode("utf-8", errors="strict"),
                          object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if type(page) is not dict:
            raise ValueError
        if scope.provider is Provider.GRAPH:
            values = page["value"]
            next_value = page.get("@odata.nextLink")
            incomplete = False
            if next_value is not None:
                next_value = _graph_next(scope, parent, next_value)
        else:
            values = page["files"]
            next_value = page.get("nextPageToken")
            incomplete = page.get("incompleteSearch", False)
            if type(incomplete) is not bool:
                raise ValueError
            if next_value is not None:
                next_value = _text(next_value, MAX_TOKEN, required=True)
        if type(values) is not list or len(values) > PAGE_SIZE:
            raise ValueError
    except (ValueError, KeyError, TypeError, UnicodeError, RecursionError):
        raise AuditError("invalid_enterprise_page") from None
    result, issues = [], []
    for value in values:
        if type(value) is not dict:
            raise AuditError("invalid_enterprise_item")
        item_id = _id(value.get("id"))
        if scope.provider is Provider.GRAPH:
            if any(value.get(key) is not None for key in ("remoteItem", "package", "deleted")):
                issues.append("external_or_unsupported_item")
                continue
            reference = value.get("parentReference")
            if (type(reference) is not dict or reference.get("id") != parent
                    or reference.get("driveId") != scope.drive_id):
                raise AuditError("enterprise_parent_mismatch")
            folder, file = value.get("folder"), value.get("file")
            if ((folder is not None and type(folder) is not dict)
                    or (file is not None and type(file) is not dict)
                    or (type(folder) is dict) == (type(file) is dict)):
                issues.append("unsupported_item_kind")
                continue
            kind = "directory" if type(folder) is dict else "file"
            revision = _text(value.get("eTag"), 512)
            shared_value = value.get("shared")
            if shared_value is not None and type(shared_value) is not dict:
                raise AuditError("invalid_enterprise_metadata")
            shared = True if shared_value is not None else None
            modified = _text(value.get("lastModifiedDateTime"), 64)
        else:
            if value.get("driveId") != scope.drive_id:
                raise AuditError("enterprise_drive_mismatch")
            if value.get("parents") != [parent]:
                raise AuditError("enterprise_parent_mismatch")
            if type(value.get("trashed")) is not bool or value["trashed"]:
                raise AuditError("enterprise_trashed_or_unknown")
            mime = _text(value.get("mimeType"), 256, required=True)
            if mime == GOOGLE_SHORTCUT or value.get("shortcutDetails") is not None:
                issues.append("external_or_unsupported_item")
                continue
            kind = ("directory" if mime == GOOGLE_FOLDER else
                    "native_document" if mime.startswith("application/vnd.google-apps.") else "file")
            revision = _text(value.get("version"), 64)
            if revision is not None and re.fullmatch(r"[1-9][0-9]{0,18}", revision, re.ASCII) is None:
                raise AuditError("invalid_enterprise_revision")
            shared = value.get("shared")
            if shared is not None and type(shared) is not bool:
                raise AuditError("invalid_enterprise_metadata")
            modified = _text(value.get("modifiedTime"), 64)
        name = _text(value.get("name"), 512, required=True)
        size = _size(value.get("size"), scope.provider)
        if revision is None:
            issues.append("revision_unavailable")
        result.append({"native_id": item_id, "parent_id": parent, "display_name": name,
                       "kind": kind, "revision": revision, "size_bytes": size if kind != "directory" else None,
                       "modified_observation": modified, "sharing_observed": shared,
                       "owner_observed": False, "acl_observed": False, "history_observed": False})
    return result, next_value, incomplete, issues


def enumerate_metadata(scope: Scope, read_page: Transport) -> dict:
    """Bounded protocol traversal using an internal trusted transport seam.

    No endpoint selection, real principal authentication or transport provided.
    Response IDs/names are provider metadata, never local filesystem paths.
    No successful traversal implies effective rights or complete live coverage.
    """
    digest = _scope(scope)
    queue = deque([(scope.root_id, 0)])
    seen = {scope.root_id}
    items = []
    issues: set[str] = set()
    pages = total_bytes = 0
    stopped = False
    while queue and not stopped:
        parent, depth = queue.popleft()
        token = None
        tokens: set[str] = set()
        while True:
            if pages >= MAX_PAGES:
                issues.add("page_limit")
                stopped = True
                break
            request = _request(scope, parent, token)
            pages += 1
            try:
                raw = read_page(request)
            except Exception:
                issues.add("transport_unavailable")
                stopped = True
                break
            if type(raw) is not bytes:
                issues.add("invalid_enterprise_page")
                stopped = True
                break
            total_bytes += len(raw)
            if total_bytes > MAX_TOTAL_BYTES:
                issues.add("response_budget")
                stopped = True
                break
            try:
                rows, next_token, incomplete, page_issues = _page(scope, parent, raw)
            except AuditError:
                # Do not log raw response, continuation URL, provider exception,
                # or a partially parsed unsafe page.
                issues.add("invalid_or_unsafe_page")
                stopped = True
                break
            issues.update(page_issues)
            if incomplete:
                issues.add("provider_incomplete_search")
            for row in rows:
                native_id = row["native_id"]
                if native_id in seen:
                    issues.add("duplicate_or_cyclic_identity")
                    continue
                if len(items) >= MAX_ITEMS:
                    issues.add("item_limit")
                    stopped = True
                    break
                seen.add(native_id)
                items.append(row)
                if row["kind"] == "directory":
                    if depth + 1 >= MAX_DEPTH:
                        issues.add("depth_limit")
                    else:
                        queue.append((native_id, depth + 1))
            if stopped or next_token is None:
                break
            if next_token in tokens:
                issues.add("repeated_continuation")
                stopped = True
                break
            tokens.add(next_token)
            token = next_token
    report = {"contract_version": VERSION, "provider": scope.provider.value,
              "scope_digest": digest, "root_id": scope.root_id,
              "status": "partial" if issues else "observed_metadata",
              "issues": sorted(issues), "pages_requested": pages, "items": items,
              "item_count": len(items), "complete_inventory": False,
              "root_identity_verified": False, "effective_access_verified": False,
              "trusted_change_token_available": False, "snapshot_consistency_verified": False,
              "inventory_published": False, "source_content_read": False, "source_writes": False,
              "provider_writes_authorized": False, "egress_authorized": False}
    if len(_canonical(report)) > MAX_REPORT_BYTES:
        report.update(status="partial", issues=sorted(issues | {"report_budget"}), items=[], item_count=0)
    return report

"""Actual installed CLI loopback smoke on the fixed fictional demo in CI.

No browser automation, network proxy, external endpoint, persisted credentials
or production workspace. The child process is always reaped.
"""
from __future__ import annotations

import http.client
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time

from scripts.l1_demo_check import snapshot

ASSETS = ("app.js", "translations.js", "organization-ui.js", "evidence-ui.js",
          "versions-ui.js", "diagnostics-ui.js", "batch-ui.js", "taxonomy-ui.js",
          "plan-ui.js", "style.css")
MAX_RESPONSE = 2 * 1024**2


def require(condition: bool, code: str) -> None:
    if not condition:
        raise RuntimeError(code)


def available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def request(port: int, path: str, *, payload: dict | None = None,
            cookie: str = "", csrf: str = "", host: str | None = None,
            origin: str | None = None) -> tuple[int, dict[str, str], bytes]:
    headers = {"Host": host or f"127.0.0.1:{port}", "Connection": "close"}
    if cookie:
        headers["Cookie"] = cookie
    if csrf:
        headers["X-CSRF-Token"] = csrf
    if payload is not None:
        headers["Content-Type"] = "application/json"
        headers["Origin"] = origin or f"http://127.0.0.1:{port}"
    body = None if payload is None else json.dumps(payload).encode("ascii")
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET" if payload is None else "POST", path,
                           body=body, headers=headers)
        response = connection.getresponse()
        data = response.read(MAX_RESPONSE + 1)
        require(len(data) <= MAX_RESPONSE, "response_limit")
        return response.status, dict((k.lower(), v) for k, v in response.getheaders()), data
    finally:
        connection.close()


def stop(child: subprocess.Popen) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=10)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=10)
    else:
        child.wait(timeout=10)


def installed_review_smoke(port: int, cookie: str, csrf: str, item: str) -> None:
    """Explicit synthetic review and correction through the installed server."""
    def get(path: str) -> dict:
        status, _, raw = request(port, path, cookie=cookie)
        require(status == 200, "installed_review_query_failed")
        return json.loads(raw)

    def post(path: str, body: dict) -> dict:
        status, _, raw = request(port, path, payload=body, cookie=cookie, csrf=csrf)
        require(status == 200, "installed_review_write_failed")
        return json.loads(raw)

    route = "/api/review-queue?parent=engineering/project-a"
    before = get(route)
    require(before["counts"]["not_observed"] == 3
            and before["tag_summary"]["reviewed_documents"] == 0,
            "installed_review_initial_state")
    body = {"item_id": item, "scan_id": before["scan_id"], "confirmed": True}
    require(request(port, "/api/evidence/record", payload=body, cookie=cookie)[0] == 403,
            "installed_review_csrf_guard")
    require(request(port, "/api/evidence/record", payload={**body, "confirmed": False},
                    cookie=cookie, csrf=csrf)[0] == 409, "installed_review_confirmation_guard")
    observation = post("/api/evidence/record", body)
    pending = get(route + "&filter_by=awaiting_review")
    require([row["item_id"] for row in pending["items"]] == [item],
            "installed_review_pending_state")
    review_body = {**body, "evidence_digest": observation["evidence_digest"],
                   "label": "S3", "tags": {"credentials": "suspected"}}
    first = post("/api/evidence/review", review_body)["review"]
    positive = get(route + "&tag=credentials&tag_state=suspected")
    require([row["item_id"] for row in positive["items"]] == [item]
            and positive["tag_summary"]["counts"]["credentials"] == {"suspected": 1, "present": 0},
            "installed_review_initial_finding")
    correction = {**review_body, "previous_review_id": first["review_id"],
                  "label": "S4", "tags": {"credentials": "present"}}
    second = post("/api/evidence/review", correction)["review"]
    require(request(port, "/api/evidence/review", payload=correction,
                    cookie=cookie, csrf=csrf)[0] == 409, "installed_review_stale_correction")
    result = get(route + "&filter_by=S4&tag=credentials&tag_state=present")
    require([row["item_id"] for row in result["items"]] == [item]
            and result["items"][0]["review_id"] == second["review_id"]
            and result["tag_summary"]["reviewed_documents"] == 1
            and result["tag_summary"]["documents_with_positive_tags"] == 1
            and result["tag_summary"]["counts"]["credentials"] == {"suspected": 0, "present": 1}
            and result["source_contents_read"] is False
            and result["state_modified"] is False
            and result["clearance_verified"] is False
            and result["egress_authorized"] is False,
            "installed_review_corrected_finding")
    require(get("/api/review-queue?parent=engineering/project-b")["tag_summary"]["reviewed_documents"] == 0
            and get(route + "&tag=credentials&tag_state=suspected")["items"] == [],
            "installed_review_scope_or_revision")
    require(get("/api/evidence/reviews?item_id=" + item)["items"] == [first, second],
            "installed_review_history")


def smoke(root: Path) -> dict[str, object]:
    require(sys.prefix != sys.base_prefix, "isolated_environment_required")
    root = root.resolve(strict=True)
    workspace = root / "distribution-smoke" / "synthetic-demo"
    before = snapshot(workspace)
    installed = Path(metadata.distribution("docrefactor").locate_file("docrefactor")).resolve(strict=True)
    require(installed.is_relative_to(Path(sys.prefix).resolve(strict=True)),
            "installed_package_outside_environment")
    port = available_port()
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env.pop("DOCREFACTOR_SETUP_TOKEN", None)
    env["DOCREFACTOR_UI_TOKEN"] = token
    child = subprocess.Popen(
        [sys.executable, "-I", "-m", "docrefactor", "serve",
         "synthetic-demo/docrefactor.toml", "--port", str(port)],
        cwd=workspace.parent, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            require(child.poll() is None, "installed_server_exited")
            require(time.monotonic() < deadline, "installed_server_start_timeout")
            try:
                status, headers, raw = request(port, "/")
                break
            except (OSError, http.client.HTTPException):
                time.sleep(0.1)
        # Compare actual served bytes to the installed package before sending
        # any session credential. All calls are direct loopback HTTP.
        require(status == 200 and raw == (installed / "web/index.html").read_bytes(),
                "installed_shell_mismatch")
        require(headers.get("cache-control") == "no-store"
                and "frame-ancestors 'none'" in headers.get("content-security-policy", ""),
                "installed_security_headers_missing")
        for name in ASSETS:
            status, _, raw = request(port, "/assets/" + name)
            require(status == 200 and raw == (installed / "web" / name).read_bytes(),
                    "installed_asset_mismatch")
        require(request(port, "/", host="example.invalid")[0] == 403,
                "host_guard_failed")
        require(request(port, "/api/config")[0] == 401, "anonymous_access_allowed")
        require(request(port, "/api/session", payload={"token": "fictional-invalid"},
                        origin="https://example.invalid")[0] == 403, "origin_guard_failed")
        status, headers, raw = request(port, "/api/session", payload={"token": token})
        require(status == 200, "installed_login_failed")
        cookie_header = headers.get("set-cookie", "")
        cookie = cookie_header.split(";", 1)[0]
        require(cookie.startswith("docrefactor_session=")
                and "httponly" in cookie_header.lower() and "samesite=strict" in cookie_header.lower(),
                "installed_cookie_invalid")
        csrf = json.loads(raw)["csrf"]
        require(type(csrf) is str and len(csrf) >= 32, "installed_csrf_missing")
        status, _, raw = request(port, "/api/config", cookie=cookie)
        config = json.loads(raw)
        require(status == 200 and config["cloud_enabled"] is False
                and config["source_writes_enabled"] is False, "installed_config_guard_failed")
        require(request(port, "/api/report", cookie=cookie)[0] == 200,
                "installed_report_failed")
        status, _, raw = request(port, "/api/search?term=notes.md", cookie=cookie)
        require(status == 200 and len(json.loads(raw)["items"]) == 1, "installed_search_failed")
        item = json.loads(raw)["items"][0]["item_id"]
        installed_review_smoke(port, cookie, csrf, item)
        require(request(port, "/api/logout", payload={}, cookie=cookie)[0] == 403,
                "csrf_guard_failed")
        require(request(port, "/api/logout", payload={}, cookie=cookie, csrf=csrf)[0] == 200,
                "installed_logout_failed")
        require(request(port, "/api/config", cookie=cookie)[0] == 401,
                "session_not_revoked")
        require(child.poll() is None, "installed_server_exited")
    finally:
        stop(child)
    require(before == snapshot(workspace), "installed_demo_changed")
    return {"status": "verified", "served_assets": len(ASSETS) + 1,
            "loopback_http_verified": True, "session_lifecycle_verified": True,
            "source_fingerprint_unchanged": True, "child_reaped": True,
            "scoped_review_and_correction_verified": True,
            "human_acceptance": False}


def installed_task_smoke(root: Path) -> dict[str, object]:
    """Exercise the current wheel, not imports from the checkout."""
    require(sys.prefix != sys.base_prefix, "isolated_environment_required")
    working = root / "distribution-smoke"
    reports = {}
    for module in ("inventory_task_benchmark", "workflow_task_benchmark"):
        completed = subprocess.run(
            [sys.executable, "-I", "-m", "docrefactor." + module],
            cwd=working, stdin=subprocess.DEVNULL, capture_output=True, timeout=120, check=False,
        )
        require(completed.returncode == 0 and len(completed.stdout) <= MAX_RESPONSE,
                "installed_task_benchmark_failed")
        report = json.loads(completed.stdout)
        require(report["synthetic_only"] is True and report["independent_holdout"] is False
                and report["model_calls"] == 0 and report["execution_authorized"] is False,
                "installed_task_benchmark_authority")
        reports[module] = report
    inventory = reports["inventory_task_benchmark"]
    workflow = reports["workflow_task_benchmark"]
    require(inventory["metrics"]["exact"] == inventory["metrics"]["cases"] == 20
            and inventory["metrics"]["exact_refusals"] == 8
            and inventory["source_fixture_verified"] is True
            and workflow["family"]["pairs"] == 276
            and workflow["family"]["restricted_partial_refusal_verified"] is True
            and workflow["family"]["source_fixture_verified"] is True
            and workflow["planning"]["actionable_operations"] == 0
            and workflow["planning"]["source_fixture_verified"] is True,
            "installed_task_benchmark_mismatch")
    return {"inventory_exact": 20, "inventory_exact_refusals": 8, "family_pairs": 276,
            "blocked_plan_operations": workflow["planning"]["selected_operations"],
            "independent_holdout_verified": False, "human_acceptance": False}


def installed_representative_smoke(root: Path) -> dict[str, object]:
    """Installed CLI setup-to-plan journey on a separate fictional source."""
    require(sys.prefix != sys.base_prefix, "isolated_environment_required")
    working = root / "distribution-smoke"

    def cli(*args: str, expected: int = 0) -> dict:
        completed = subprocess.run(
            [sys.executable, "-I", "-m", "docrefactor", *args],
            cwd=working, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=False,
        )
        require(completed.returncode == expected and len(completed.stdout) <= MAX_RESPONSE,
                "installed_representative_cli_failed")
        return json.loads(completed.stdout)

    cli("demo", "representative", "--representative")
    source = (working / "representative" / "copy").resolve(strict=True)
    manifest = json.loads((source.parent / "manifest.json").read_text(encoding="utf-8"))
    require(manifest["profile"] == "representative-v1"
            and len(manifest["files"]) == 19 and len(manifest["directories"]) == 8,
            "installed_representative_manifest")

    def fingerprint() -> tuple[list[str], list[tuple[str, int, str]]]:
        directories = ["."] + sorted(p.relative_to(source).as_posix()
                                     for p in source.rglob("*") if p.is_dir())
        files = [(p.relative_to(source).as_posix(), p.stat().st_mtime_ns,
                  hashlib.sha256(p.read_bytes()).hexdigest())
                 for p in sorted(source.rglob("*")) if p.is_file()]
        return directories, files

    before = fingerprint()
    require(sorted(before[0]) == manifest["directories"]
            and sorted(row[0] for row in before[1]) == manifest["files"],
            "installed_representative_ground_truth")
    destination = str(working / "selected-workspace")
    selection = cli("source-preview", destination, "--root", str(source))
    cli("source-create", destination, "--root", str(source),
        "--selection-digest", selection["selection_digest"], "--confirm")
    config = str(Path(destination) / "docrefactor.toml")
    report = cli("scan", config)
    require(report["status"] == "completed" and report["counts"]["file"] == 19,
            "installed_representative_inventory")
    hits = cli("search", config, "notes.md")["items"]
    require({item["relative_path"] for item in hits} ==
            {"engineering/project-a/notes.md", "engineering/project-b/notes.md"},
            "installed_representative_search")
    rule = ["--rule", ".md=records"]
    draft = cli("taxonomy-revision-preview", config, *rule)
    revision = cli("taxonomy-revision-approve", config, *rule,
                   "--approval-digest", draft["approval_digest"], "--confirm")
    binding = ["--expected-scope", report["scope_digest"], "--scan-id", report["scan_id"],
               "--revision-id", str(revision["revision"]["id"]), "--target", "records=empty"]
    collision = cli("plan-preview", config, *binding)
    require(collision["validation"]["blocker_counts"]["candidate_target_collision"] == 2,
            "installed_representative_collision")
    item = next(item for item in hits if item["relative_path"] == "engineering/project-b/notes.md")
    binding += ["--rename", item["item_id"] + "=notes-project-b.md"]
    preview = cli("plan-preview", config, *binding)
    require("candidate_target_collision" not in preview["validation"]["blocker_counts"],
            "installed_representative_collision_unresolved")
    saved = cli("plan-save", config, *binding, "--revision-digest", preview["revision_digest"],
                "--confirm")
    require(saved["plan_persisted"] is True and saved["execution_authorized"] is False
            and saved["source_writes"] is False, "installed_representative_plan_guard")
    paired = cli("plan-tree", config, "--revision-digest", saved["revision_digest"], "--parent", "empty")
    require(paired["before"] == [] and {item["relative_path"] for item in paired["after"]} ==
            {"empty/notes.md", "empty/notes-project-b.md", "empty/links.md",
             "empty/index.md", "empty/checklist.md"},
            "installed_representative_paired_tree")
    require(fingerprint() == before, "installed_representative_source_changed")
    return {"selected_source_verified": True, "files": 19, "collision_resolved": True,
            "saved_blocked_plan_verified": True, "paired_tree_verified": True,
            "source_fingerprint_unchanged": True, "human_acceptance": False}


def main() -> int:
    try:
        result = smoke(Path.cwd())
        result["installed_task_benchmarks"] = installed_task_smoke(Path.cwd())
        result["representative_journey"] = installed_representative_smoke(Path.cwd())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError, http.client.HTTPException) as exc:
        # Never echo credential, response body, command line or path.
        code = str(exc) if type(exc) is RuntimeError and str(exc).replace("_", "").isalpha() else "installed_smoke_failed"
        result = {"status": "failed", "category": code}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

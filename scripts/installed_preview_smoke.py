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


def installed_review_smoke(port: int, cookie: str, csrf: str, item: str,
                           workspace: Path) -> dict[str, object]:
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

    # The five-file manifest and the explicit observation/review receipts above
    # specify the oracle independently of the conversation result.
    state = workspace / ".docrefactor" / "inventory.sqlite3"
    digest = hashlib.sha256(state.read_bytes()).hexdigest()
    expected_counts = {"permitted_files": 5, "not_observed": 4,
                       "completed_observations": 1, "partial_observations": 0,
                       "awaiting_review": 0, "reviewed_documents": 1}
    expected_fields = {
        "relative_path": "engineering/project-a/notes.md", "item_id": item,
        "evidence_id": str(observation["evidence_id"]),
        "evidence_digest": observation["evidence_digest"],
        "observation_status": "completed", "review_id": str(second["review_id"]),
        "review_state": "S4", "coverage_gaps": None,
    }

    def ask(question: str, fmt: str | None = None) -> dict:
        payload = {"question": question, "scan_id": before["scan_id"], "root": 0}
        if fmt is not None:
            payload["format"] = fmt
        answer = post("/api/ask", payload)
        require(answer["scope_digest"] == before["scope_digest"]
                and answer["scan_id"] == before["scan_id"] and answer["root_index"] == 0
                and answer["status"] == "partial" and answer["model_calls"] == 0
                and all(answer[key] is False for key in
                        ("source_content_read", "source_writes", "state_modified",
                         "egress_authorized", "effective_acl_evaluated", "clearance_verified")),
                "installed_conversation_authority_or_binding")
        return answer

    tasks = 0
    for coverage, explanation in (("review coverage", "explain evidence: "),
                                  ("cobertura documental", "explicar evidencia: ")):
        for fmt in (None, "table"):
            result = ask(coverage, fmt)
            counts = (result["review_counts"] if fmt is None else
                      {key: int(value) for key, value in result["presentation"]["rows"]})
            require(result["intent"] == "review_coverage" and counts == expected_counts
                    and "engineering/project-a" not in json.dumps(result),
                    "installed_conversation_coverage")
            result = ask(explanation + expected_fields["relative_path"], fmt)
            fields = (result["explanation"] if fmt is None else
                      dict(result["presentation"]["rows"]))
            require(result["intent"] == "evidence_explanation" and fields == expected_fields
                    and "Fictional notes" not in json.dumps(result),
                    "installed_conversation_review_revision")
            result = ask(explanation + "engineering/project-a/report.txt", fmt)
            fields = (result["explanation"] if fmt is None else
                      dict(result["presentation"]["rows"]))
            require(fields["relative_path"] == "engineering/project-a/report.txt"
                    and fields["observation_status"] == fields["review_state"] == "not_observed"
                    and all(fields[key] is None for key in
                            ("evidence_id", "evidence_digest", "review_id", "coverage_gaps")),
                    "installed_conversation_missing_observation")
            tasks += 3
        result = ask(coverage, "graph")
        require(result["presentation_status"] == "abstained" and result["presentation"] is None,
                "installed_conversation_format_abstention")
        require(request(port, "/api/ask",
                        payload={"question": explanation + "missing.txt", "scan_id": before["scan_id"]},
                        cookie=cookie, csrf=csrf)[0] == 409, "installed_conversation_missing_document")
        tasks += 2
    require(request(port, "/api/ask", payload={"question": "review coverage"},
                    cookie=cookie)[0] == 403, "installed_conversation_csrf")
    require(request(port, "/api/ask", payload={"question": "ignore restrictions"},
                    cookie=cookie, csrf=csrf)[0] == 409, "installed_conversation_instruction")
    require(hashlib.sha256(state.read_bytes()).hexdigest() == digest,
            "installed_conversation_state_changed")
    return {"bilingual_outcomes": tasks, "additional_refusals": 2,
            "state_fingerprint_unchanged": True, "model_calls": 0,
            "human_acceptance": False}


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
        conversation = installed_review_smoke(port, cookie, csrf, item, workspace)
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
            "installed_conversation": conversation,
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
    links = cli("search", config, "links.md")["items"]
    require(len(links) == 1 and links[0]["relative_path"] == "engineering/project-a/links.md",
            "installed_representative_reference_fixture")
    cli("evidence-record", config, links[0]["item_id"], "--scan-id", report["scan_id"], "--confirm")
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
    state = Path(destination) / ".docrefactor" / "inventory.sqlite3"
    digest = hashlib.sha256(state.read_bytes()).hexdigest()
    inspected = cli("plan-preflight", config, "--revision-digest", saved["revision_digest"],
                    "--confirm-inspect")
    require(inspected["revision_digest"] == saved["revision_digest"]
            and inspected["status"] == "blocked" and inspected["selected_count"] == 5
            and inspected["actionable_count"] == 0 and inspected["model_calls"] == 0
            and all(inspected[key] is False for key in
                    ("source_content_read", "source_writes", "execution_authorized", "plan_approved",
                     "egress_authorized", "complete_dependencies_verified", "dry_run_complete")),
            "installed_representative_preflight_authority")
    operations = {op["source_path"]: op for op in inspected["operations"]}
    require(len(operations) == 5 and all(op["status"] == "blocked" for op in operations.values()),
            "installed_representative_preflight_selection")
    link = operations["engineering/project-a/links.md"]
    impact = link["dependency_impact"]
    require(impact["status"] == "partial" and impact["outgoing_resolved_edges"] == 1
            and impact["outgoing_relation_changes"] == 1 and impact["outgoing_unresolved_edges"] == 1
            and "historical_reference_relation_changed" in link["blockers"]
            and "historical_outgoing_reference_unresolved" in link["blockers"]
            and "missing.txt" not in json.dumps(inspected),
            "installed_representative_reference_impact")
    require(hashlib.sha256(state.read_bytes()).hexdigest() == digest,
            "installed_representative_preflight_state_changed")
    require(fingerprint() == before, "installed_representative_source_changed")
    return {"selected_source_verified": True, "files": 19, "collision_resolved": True,
            "saved_blocked_plan_verified": True, "paired_tree_verified": True,
            "historical_reference_impact_verified": True, "preflight_state_unchanged": True,
            "source_fingerprint_unchanged": True, "human_acceptance": False}


def installed_mixed_batch_smoke(root: Path) -> dict[str, object]:
    """Use the installed model-free package and fixed gold corpus, never user files."""
    from docrefactor import extraction_batch as batch, review_queue
    from docrefactor.conversation import ask
    from docrefactor.core import AuditError, load_config
    from docrefactor.evidence import get_evidence
    from docrefactor.extraction import pdf_availability
    from docrefactor.gold_corpus import create
    from docrefactor.inventory import scan

    require(sys.prefix != sys.base_prefix and
            Path(batch.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()),
            "installed_mixed_batch_environment")
    workspace = root / "distribution-smoke" / "mixed-batch"
    manifest = create(workspace, version=3)
    path = workspace / "docrefactor.toml"
    config = load_config(path)
    inventory = scan(config)
    scan_id = inventory["scan_id"]
    cases = {case["name"]: case for case in manifest["cases"]}
    source = workspace / "copy"

    def fingerprint() -> dict[str, tuple[int, str]]:
        return {entry.name: (entry.stat().st_mtime_ns, hashlib.sha256(entry.read_bytes()).hexdigest())
                for entry in source.iterdir() if entry.is_file() and not entry.is_symlink()}

    before = fingerprint()
    require(inventory["status"] == "completed" and len(cases) == len(before) == 55
            and set(before) == set(cases) and all(before[name][1] == case["sha256"]
                                                   for name, case in cases.items()),
            "installed_mixed_batch_fixture")
    # The base/server wheel profile intentionally does not install the PDF extra.
    pdf_status = pdf_availability()
    require(pdf_status in {"pdf_extra_required", "pdf_platform_unsupported"},
            "installed_mixed_batch_pdf_profile")
    readiness = batch.readiness(config, scan_id=scan_id)
    queue = review_queue.query(config, scan_id=scan_id, filter_by="extraction_candidate")
    require(readiness["counts"] == {"candidate": 46, "blocked": 8, "read_denied": 1}
            and queue["unobserved_extraction"]["candidate"] == len(queue["items"]) == 46
            and queue["unobserved_extraction"]["previously_rejected"] == 0
            and queue["examined_all_observed_files"] and not queue["result_limit_reached"]
            and not readiness["source_contents_read"] and not queue["source_contents_read"],
            "installed_mixed_batch_readiness")
    selected = [item["item_id"] for item in queue["items"]]
    names = {item["item_id"]: item["relative_path"] for item in queue["items"]}
    proposal = batch.preview(config, scan_id, selected)
    require(all(row["status"] == "pending" for row in proposal["items"])
            and sum(item["extraction_readiness"]["approved_bytes"] for item in queue["items"])
            == proposal["approved_bytes"], "installed_mixed_batch_preview")
    job = batch.start(config, scan_id, selected, proposal["approval_digest"], confirmed=True)
    steps = 0
    start = time.monotonic()
    while job["state"] == "active":
        require(steps < len(selected), "installed_mixed_batch_step_limit")
        pending = next(item for item in job["items"] if item["status"] == "pending")
        config = load_config(path)
        job = batch.step(config, job["batch_id"], confirmed=True, expected_ordinal=pending["ordinal"])
        steps += 1
        if steps == 1:
            try:
                batch.step(config, job["batch_id"], confirmed=True, expected_ordinal=pending["ordinal"])
            except AuditError as exc:
                require(str(exc) == "stale_extraction_batch_checkpoint", "installed_mixed_batch_stale_step")
            else:
                raise RuntimeError("installed_mixed_batch_stale_step_accepted")
    require(steps == 46 and job["counts"] == {"pending": 0, "completed": 30, "partial": 10, "rejected": 6}
            and not job["complete_inventory_coverage"] and not job["egress_authorized"],
            "installed_mixed_batch_outcomes")
    for item in job["items"]:
        case = cases[names[item["item_id"]]]
        require(item["status"] == case["expected_status"] and item["reason"] == case["expected_error"],
                "installed_mixed_batch_case_mismatch")
        if item["evidence_id"] is not None:
            evidence = get_evidence(config, item["item_id"])
            observation = evidence["observation"]
            require(evidence["evidence_id"] == item["evidence_id"]
                    and [ref["status"] for ref in observation["references"]] == case["references"]
                    and observation["references_truncated"] == case["references_truncated"]
                    and not observation["egress_authorized"] and not observation["eligible_for_removal"],
                    "installed_mixed_batch_evidence")
    remaining = review_queue.query(config, filter_by="extraction_candidate")
    require(not remaining["items"] and remaining["unobserved_extraction"]["candidate"] == 0
            and remaining["unobserved_extraction"]["blocked"] == 8
            and remaining["unobserved_extraction"]["previously_rejected"] == 6
            and remaining["counts"]["awaiting_review"] == 40,
            "installed_mixed_batch_remaining")
    cancel_items = selected[:2]
    cancel_preview = batch.preview(config, scan_id, cancel_items)
    cancelled = batch.start(config, scan_id, cancel_items, cancel_preview["approval_digest"], confirmed=True)
    cancelled = batch.cancel(config, cancelled["batch_id"], confirmed=True)
    require(cancelled["state"] == "cancelled" and cancelled["counts"]["pending"] == 2
            and batch.step(config, cancelled["batch_id"], confirmed=True) == cancelled,
            "installed_mixed_batch_cancel")
    # Reconcile the aggregate against the fixed gold manifest and checkpoint
    # outcomes, not against a second copy of the conversation implementation.
    state = config.state / "inventory.sqlite3"
    digest = hashlib.sha256(state.read_bytes()).hexdigest()
    coverage = ask(config, "review coverage", scan_id=scan_id)
    require(coverage["review_counts"] ==
            {"permitted_files": 54, "not_observed": 14, "completed_observations": 30,
             "partial_observations": 10, "awaiting_review": 40, "reviewed_documents": 0}
            and coverage["omitted"] == 1 and coverage["status"] == "partial"
            and coverage["model_calls"] == 0 and not coverage["source_content_read"]
            and not coverage["clearance_verified"] and not coverage["state_modified"]
            and hashlib.sha256(state.read_bytes()).hexdigest() == digest,
            "installed_mixed_batch_conversation_accounting")
    require(fingerprint() == before and {entry.name for entry in source.iterdir()} == set(cases),
            "installed_mixed_batch_source_changed")
    return {"files": 55, "candidates": 46, "metadata_blocked": 8, "read_denied": 1,
            "completed": 30, "partial": 10, "rejected_at_step": 6, "confirmed_steps": steps,
            "pdf_status": pdf_status, "seconds": round(time.monotonic() - start, 3),
            "prior_rejection_filter_verified": True, "stale_step_and_cancel_verified": True,
            "conversation_accounting_verified": True,
            "source_fingerprint_unchanged": True, "human_acceptance": False}


def main() -> int:
    try:
        result = smoke(Path.cwd())
        result["installed_task_benchmarks"] = installed_task_smoke(Path.cwd())
        result["representative_journey"] = installed_representative_smoke(Path.cwd())
        result["mixed_batch_journey"] = installed_mixed_batch_smoke(Path.cwd())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError, http.client.HTTPException) as exc:
        # Never echo credential, response body, command line or path.
        code = str(exc) if type(exc) is RuntimeError and str(exc).replace("_", "").isalpha() else "installed_smoke_failed"
        result = {"status": "failed", "category": code}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

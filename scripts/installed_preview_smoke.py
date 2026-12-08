"""Actual installed CLI loopback smoke on the fixed fictional demo in CI.

No browser automation, network proxy, external endpoint, persisted credentials
or production workspace. The child process is always reaped.
"""
from __future__ import annotations

import http.client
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


def main() -> int:
    try:
        result = smoke(Path.cwd())
        result["installed_task_benchmarks"] = installed_task_smoke(Path.cwd())
    except (OSError, ValueError, KeyError, TypeError, RuntimeError,
            subprocess.SubprocessError, http.client.HTTPException) as exc:
        # Never echo credential, response body, command line or path.
        code = str(exc) if type(exc) is RuntimeError and str(exc).replace("_", "").isalpha() else "installed_smoke_failed"
        result = {"status": "failed", "category": code}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "verified" else 1


if __name__ == "__main__":
    raise SystemExit(main())

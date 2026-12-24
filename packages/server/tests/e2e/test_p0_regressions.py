import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect  # noqa: F401  (requires pytest-playwright)

HERE = Path(__file__).parent

SOURCE = '''@cpu(retry=1)
def fetch(url):
    return client.get(url, retry=5)


@pipeline
def flow(data):
    def inner(x):
        return x + 1
    return data >> fetch
'''


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    # Behave like browsers without Chromium's local-network prompt (Firefox, Safari)
    return {**browser_type_launch_args, "args": [
        "--disable-features=LocalNetworkAccessChecks,BlockInsecurePrivateNetworkRequests,"
        "PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults"]}


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    port = int(os.environ.get("TEST_PORT", "0"))
    if not port:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
    proc = subprocess.Popen(
        [sys.executable, str(HERE / "serve.py"), str(port)],
        cwd=tmp_path_factory.mktemp("srv"),
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(100):
        try:
            urllib.request.urlopen(url + "/health", timeout=2)
            break
        except OSError:
            time.sleep(0.2)
    yield url
    proc.terminate()
    proc.wait(10)


def _wait_run(request, server, run_id):
    for _ in range(100):
        run = request.get(f"{server}/api/runs/{run_id}").json()
        if run["status"] in ("completed", "failed"):
            return run
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def test_foreign_website_cannot_run_shell_commands(server, page, tmp_path):
    marker = tmp_path / "pwned"
    page.route(
        "http://evil.example/**",
        lambda route: route.fulfill(body="<html></html>", content_type="text/html"),
    )
    page.goto("http://evil.example/")
    page.evaluate(
        """async ([url, cmd]) => {
            try {
                await fetch(url + '/api/runs', {method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({stages: ['shell'], initial_input: JSON.stringify(cmd)})});
            } catch (e) {}
            try {
                await fetch(url + '/api/runs', {method: 'POST', mode: 'no-cors',
                    body: new Blob([JSON.stringify({stages: ['shell'], initial_input: JSON.stringify(cmd)})])});
            } catch (e) {}
        }""",
        [server, f"touch {marker}"],
    )
    time.sleep(1.5)
    assert not marker.exists()


def test_local_ui_origin_is_still_allowed(server, page):
    r = page.request.post(
        f"{server}/api/runs",
        headers={"Origin": "http://localhost:3000"},
        data={"stages": ["echo"]},
    )
    assert r.status == 201
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"


def _patch(page, server, tmp_path, name, op):
    path = tmp_path / f"{name}.py"
    path.write_text(SOURCE)
    made = page.request.post(
        f"{server}/api/pipelines", data={"name": name, "file_path": str(path)}
    ).json()
    import json

    r = page.request.patch(f"{server}/api/pipelines/{made['id']}", data={"graph_json": json.dumps(op)})
    assert r.ok
    return path.read_text()


def test_editing_a_decorator_param_leaves_the_function_body_alone(server, page, tmp_path):
    out = _patch(page, server, tmp_path, "deco",
                 {"op": "update_decorator", "fn_name": "fetch", "param": "retry", "value": 3})
    assert "@cpu(retry=3)" in out
    assert "client.get(url, retry=5)" in out


def test_rewiring_the_chain_keeps_nested_function_returns(server, page, tmp_path):
    out = _patch(page, server, tmp_path, "chain",
                 {"op": "update_chain", "pipeline_fn": "flow", "chain": ["data", "parse"]})
    assert "return data >> parse" in out
    assert "return x + 1" in out


def test_stage_type_error_fails_the_run_instead_of_dropping_the_input(server, page):
    r = page.request.post(f"{server}/api/runs",
                          data={"stages": ["needs_int"], "initial_input": '"41"'})
    assert _wait_run(page.request, server, r.json()["id"])["status"] == "failed"

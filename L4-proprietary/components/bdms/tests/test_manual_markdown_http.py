"""Canonical Markdown manuals must be readable by the in-chat Board over real HTTP."""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for candidate in (str(SRC), str(ROOT)):
    if candidate not in sys.path:
        sys.path.insert(0, candidate)

from bdms.core import db as bdms_db  # noqa: E402

MANUALS = (
    (
        "revenue-analysis-manual.md",
        SRC / "bdms" / "web" / "static" / "docs" / "revenue-analysis-manual.md",
    ),
    ("OPERATIONS-v2.1.md", ROOT / "OPERATIONS-v2.1.md"),
)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_ready(url: str) -> None:
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1):
                return
        except Exception:
            time.sleep(0.2)
    raise AssertionError(f"server did not become ready: {url}")


@pytest.fixture()
def client(tmp_path):
    db_path = tmp_path / "manual-http.db"
    bdms_db.init_db(db_path)
    port = _free_port()
    env = dict(os.environ, BDMS_DB=str(db_path), PYTHONPATH=str(SRC))
    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "bdms.web.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--log-level",
            "warning",
        ],
        cwd=str(SRC),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    base_url = f"http://127.0.0.1:{port}"
    try:
        _wait_ready(base_url + "/api/health")
        with httpx.Client(base_url=base_url, timeout=10) as http:
            yield http
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.mark.parametrize(("name", "path"), MANUALS)
def test_manual_markdown_served_from_canonical_file(client, name, path):
    response = client.get(f"/docs/{name}")
    assert response.status_code == 200, response.text[:300]
    assert response.headers["content-type"].startswith("text/markdown")
    assert response.content == path.read_bytes()


@pytest.mark.parametrize("name", [m[0] for m in MANUALS])
def test_manual_markdown_allows_board_origin(client, name):
    origin = "http://127.0.0.1:18789"
    response = client.get(
        f"/docs/{name}",
        headers={"Origin": origin},
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "*"
    assert "GET" in response.headers["access-control-allow-methods"]

    preflight = client.options(
        f"/docs/{name}",
        headers={
            "Origin": origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert preflight.status_code == 204
    assert preflight.headers["access-control-allow-origin"] == "*"


def test_manual_route_is_whitelisted(client):
    traversal = client.get("/docs/..%2fmain.py")
    assert traversal.status_code in (400, 404)

    missing = client.get("/docs/not-a-manual.md")
    assert missing.status_code == 404
    assert missing.headers["content-type"].startswith("application/json")

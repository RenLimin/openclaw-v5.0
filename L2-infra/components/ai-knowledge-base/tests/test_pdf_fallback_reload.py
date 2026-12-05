"""Tests for PDF pypdf fallback + serve /reload endpoint (DESIGN v1.0)."""
import os
import sqlite3
from fastapi.testclient import TestClient

from ai_kb.parsers import get_parser_for_format
from api.server import app, _service_registry, _db_path


# === 1. PdfParser pypdf fallback ===

def test_pdf_parser_available_in_current_venv():
    """pypdf is installed in the venv, so PdfParser must be available even
    without pdfplumber (the historical breakage)."""
    parser = get_parser_for_format('pdf')
    assert parser is not None
    assert parser.is_available(), "PdfParser should be available via pypdf fallback"


def test_pdf_parse_real_book(tmp_path):
    """Parse the real FDE book PDF via fallback; content must be non-empty."""
    src = "/Users/bangcle/Bangcle Workspace/02. Learning/FDE/前线部署工程师（FDE）v1.0.26.pdf"
    if not os.path.exists(src):
        import pytest; pytest.skip("source PDF not present on this machine")
    parser = get_parser_for_format('pdf')
    doc = parser.parse(src)
    assert doc.content and len(doc.content) > 2000, f"content too short: {len(doc.content)}"
    assert '--- Page' in doc.content
    assert doc.quality_score >= 0.5, f"quality too low: {doc.quality_score}"


# === 2. /reload endpoint ===

def _make_db_with_domain(tmp_path):
    from ai_kb.db import AIKB
    db_path = str(tmp_path / "t.db")
    kb = AIKB(db_path); kb.connect(); kb.init_db()
    kb.get_or_create_domain("测试域", "test-dom")
    kb.close()
    return db_path


def test_reload_refreshes_registry(tmp_path, monkeypatch):
    """After adding a new domain to the DB, /reload makes it queryable
    without restarting the process."""
    db_path = _make_db_with_domain(tmp_path)
    monkeypatch.setattr("api.server._db_path", db_path)
    _service_registry.clear()
    from api.server import _load_instances
    _load_instances(db_path)
    assert "test-dom" in _service_registry

    # Add a second domain directly in DB (simulating CLI ingest path)
    from ai_kb.db import AIKB
    kb = AIKB(db_path); kb.connect()
    kb.get_or_create_domain("第二域", "second-dom")
    kb.close()
    assert "second-dom" not in _service_registry  # not yet visible

    client = TestClient(app)
    r = client.post("/api/v1/admin/reload")
    assert r.status_code == 200
    data = r.json()
    assert "second-dom" in data["instances"]
    assert "test-dom" in data["instances"]
    # service is healthy after reload
    assert client.get("/health").json()["status"] == "healthy"


def test_reload_idempotent(tmp_path, monkeypatch):
    db_path = _make_db_with_domain(tmp_path)
    monkeypatch.setattr("api.server._db_path", db_path)
    _service_registry.clear()
    from api.server import _load_instances
    _load_instances(db_path)

    client = TestClient(app)
    r1 = client.post("/api/v1/admin/reload").json()
    r2 = client.post("/api/v1/admin/reload").json()
    assert r1["instances"] == r2["instances"]
    assert client.get("/health").status_code == 200

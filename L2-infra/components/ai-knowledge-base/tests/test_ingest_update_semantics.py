"""
Regression tests for ingest update semantics (HOTFIX 2026-12-05).

Before: ingesting a changed file (same path, new md5) INSERTed a brand-new
doc_asset row while the old doc + chunks stayed forever -> duplicates in
retrieval. Now: same original_path reuses the doc row, refreshes md5 and
rebuilds chunks; same md5 with chunks present is an idempotent skip.
"""
import os
import tempfile

from ai_kb.db import AIKB
from ai_kb.ingestion import IngestionPipeline


def _mk(tmp, content, name="doc.md"):
    p = os.path.join(tmp, name)
    with open(p, "w", encoding="utf-8") as f:
        f.write(content)
    return p


DOC1 = "# 标题\n\n" + "内容段落 A。\n" * 30
DOC1B = "# 标题\n\n" + "内容段落 A。\n" * 20 + "新增段落 B。\n" * 10
DOC2 = "# 另一篇\n\n" + "完全不同内容。\n" * 30


def _setup():
    tmp = tempfile.mkdtemp()
    db_path = os.path.join(tmp, "t.db")
    kb = AIKB(db_path)
    kb.init_db()
    dom_id = kb.get_or_create_domain("测试域", "test-dom", "测试")
    pipe = IngestionPipeline(kb)
    return tmp, db_path, kb, dom_id, pipe


def test_same_path_new_md5_reuses_doc_row_and_rebuilds_chunks():
    tmp, db_path, kb, dom_id, pipe = _setup()
    try:
        p = _mk(tmp, DOC1)
        r1 = pipe.ingest_single_file(dom_id, p)
        assert r1.success and r1.chunks_created > 0
        doc_id1 = r1.doc_id
        n_docs = kb.get_doc_by_original_path(os.path.abspath(p))  # noqa
        import sqlite3
        con = sqlite3.connect(db_path)
        n_before = con.execute("SELECT COUNT(*) FROM doc_asset").fetchone()[0]
        # update the file
        with open(p, "w", encoding="utf-8") as f:
            f.write(DOC1B)
        r2 = pipe.ingest_single_file(dom_id, p)
        assert r2.success and r2.chunks_created > 0
        assert r2.doc_id == doc_id1, "doc row must be reused, not re-created"
        n_after = con.execute("SELECT COUNT(*) FROM doc_asset").fetchone()[0]
        assert n_before == n_after == 1, "exactly one doc_asset row"
        # md5 refreshed
        row = kb.get_doc_by_original_path(os.path.abspath(p))
        import hashlib
        expect = hashlib.md5(open(p, "rb").read()).hexdigest()
        assert row["md5"] == expect, "md5 refreshed to new content"
        # old text gone from chunks
        n_old = con.execute(
            "SELECT COUNT(*) FROM doc_chunk WHERE doc_id=? AND text LIKE '%新增段落 B%'",
            (doc_id1,)).fetchone()[0]
        assert n_old == r2.chunks_created, "new chunks present"
        # every chunk contains new content only (no stale A-only chunks)
        stale = con.execute(
            "SELECT COUNT(*) FROM doc_chunk WHERE doc_id=? AND text NOT LIKE '%新增段落 B%'",
            (doc_id1,)).fetchone()[0]
        assert stale == 0, "no stale chunks"
        con.close()
    finally:
        kb.close()


def test_same_md5_idempotent_skip():
    tmp, db_path, kb, dom_id, pipe = _setup()
    try:
        p = _mk(tmp, DOC1)
        r1 = pipe.ingest_single_file(dom_id, p)
        r2 = pipe.ingest_single_file(dom_id, p)
        assert r2.success and r2.chunks_created == 0
        assert r2.doc_id == r1.doc_id
        assert "Duplicate" in r2.issues[0]
    finally:
        kb.close()


def test_reingest_after_update_is_idempotent():
    """Re-running ingest on the already-updated file must not duplicate chunks."""
    tmp, db_path, kb, dom_id, pipe = _setup()
    try:
        p = _mk(tmp, DOC1)
        r1 = pipe.ingest_single_file(dom_id, p)
        with open(p, "w", encoding="utf-8") as f:
            f.write(DOC1B)
        r2 = pipe.ingest_single_file(dom_id, p)  # update
        r3 = pipe.ingest_single_file(dom_id, p)  # rerun -> idempotent skip
        assert r3.success and r3.chunks_created == 0
        assert r3.doc_id == r2.doc_id == r1.doc_id
    finally:
        kb.close()


def test_different_path_creates_new_doc():
    tmp, db_path, kb, dom_id, pipe = _setup()
    try:
        p1 = _mk(tmp, DOC1, "a.md")
        p2 = _mk(tmp, DOC2, "b.md")
        r1 = pipe.ingest_single_file(dom_id, p1)
        r2 = pipe.ingest_single_file(dom_id, p2)
        assert r2.doc_id != r1.doc_id
        import sqlite3
        con = sqlite3.connect(db_path)
        assert con.execute("SELECT COUNT(*) FROM doc_asset").fetchone()[0] == 2
        con.close()
    finally:
        kb.close()

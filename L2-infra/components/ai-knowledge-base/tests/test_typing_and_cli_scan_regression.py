"""
Regression tests for two L2 ai-knowledge-base defects (fixed 2026-12-04):

1. ai_kb/retrieval/query_processor.py used `Dict` in annotations without
   importing it. Under Python < 3.14 (no PEP 649 deferred annotation
   evaluation) `import ai_kb` failed with NameError, breaking every L3/L4
   caller (e.g. contract ontology bridge). We force annotation resolution via
   typing.get_type_hints so the bug is caught on 3.14 too.

2. `ai-kb ingest scan` echoed the scan_directory result with raw json.dumps;
   the nested IngestionResult dataclasses raised
   "Object of type IngestionResult is not JSON serializable" AFTER writes
   completed, returning exit code 1. CLI must now exit 0 and emit valid JSON.
"""
import json
import os
import tempfile
import typing

from ai_kb.retrieval.query_processor import QueryProcessor


def test_query_processor_annotations_resolve_on_all_pythons():
    """Defect 1: every annotation name must be resolvable at import/use time."""
    # get_type_hints forces resolution even when PEP 649 defers annotations (3.14+).
    hints = typing.get_type_hints(QueryProcessor.__init__)
    assert "synonyms" in hints
    assert "catalog_normalizer" in hints


def test_package_import_chain():
    """Defect 1 blast radius: the public import L3/L4 rely on must work."""
    import ai_kb  # noqa: F401
    from ai_kb.db import AIKB  # noqa: F401
    from ai_kb.ingestion import IngestionPipeline  # noqa: F401


def test_cli_ingest_scan_emits_valid_json_and_exits_zero():
    """Defect 2: scan echo must serialize nested IngestionResult objects."""
    from click.testing import CliRunner
    from cli.main import cli
    from ai_kb.db import AIKB

    runner = CliRunner()
    with tempfile.TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "t.db")
        docs_dir = os.path.join(tmp, "docs")
        os.makedirs(docs_dir)

        kb = AIKB(db_path)
        kb.connect()
        kb.init_db()
        kb.get_or_create_domain("Regression Domain", "regdom", "regression test")
        kb.close()

        md_path = os.path.join(docs_dir, "note.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write("# 标题\n" + "这是用于回归测试的中文正文内容，需超过最短长度阈值。\n" * 4)

        result = runner.invoke(
            cli,
            ["ingest", "scan",
             "--db-path", db_path,
             "--domain-code", "regdom",
             "--dir", docs_dir],
            obj={},
        )

        assert result.exit_code == 0, f"CLI failed: {result.output}\n{result.exception}"
        # The per-file progress line precedes the JSON payload; locate the JSON block.
        json_start = result.output.index("{")
        payload = json.loads(result.output[json_start:])
        assert payload["success"] is True
        assert payload["success_count"] >= 1
        # Nested IngestionResult must be a plain dict, not a serialized dataclass failure.
        first = next(iter(payload["results"].values()))
        assert isinstance(first, dict)
        assert "chunks_created" in first

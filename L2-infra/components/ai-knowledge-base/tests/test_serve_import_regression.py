"""
Regression test for an ai-knowledge-base defect (found during FDE stage-3,
2026-12-04):

`ai-kb serve` (cli/main.py) imported `from ai_kb.api.server import run_server`.
The REST server actually lives in the top-level package `api/server.py`;
`ai_kb/api.py` is a module file that shadows any `ai_kb.api` package, so the
import raised ModuleNotFoundError and the server could never start via CLI.

The callback performs the import lazily, so plain --help does not catch it.
We invoke the real `serve` command while stubbing run_server (to avoid binding
a port / blocking in uvicorn); a successful call proves the deferred import
resolves.
"""
import api.server as rest_server
from click.testing import CliRunner

from cli.main import cli


def test_serve_callback_import_resolves(monkeypatch):
    calls = {}

    def fake_run_server(host="0.0.0.0", port=8000, config=""):
        calls.update(host=host, port=port, config=config)

    # The callback does `from api.server import run_server`, so patching the
    # attribute is exactly what the deferred import statement will bind.
    monkeypatch.setattr(rest_server, "run_server", fake_run_server)

    result = CliRunner().invoke(
        cli,
        ["serve", "--host", "127.0.0.1", "--port", "8011",
         "--config", "/tmp/does-not-matter.yaml"],
        obj={},
    )

    assert result.exit_code == 0, f"serve callback failed: {result.output}\n{result.exception}"
    assert calls == {"host": "127.0.0.1", "port": 8011,
                     "config": "/tmp/does-not-matter.yaml"}


def test_rest_run_server_is_callable():
    """The real REST entrypoint must import and be callable from its package."""
    from api.server import run_server
    assert callable(run_server)

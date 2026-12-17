"""AC-L3-2: static scan gate — no IO libraries, no vendor identifiers anywhere in L3."""
import pathlib
import re

SKILL_ROOT = pathlib.Path(__file__).resolve().parents[1]

FORBIDDEN = re.compile(
    r"requests|httpx|playwright|selenium|ones\.bangcle\.com|Ones-Auth-Token|XSZS"
)

SCAN_DIRS = ["pdl", "contracts"]


def _iter_scanned_files():
    for d in SCAN_DIRS:
        for path in (SKILL_ROOT / d).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".json", ".md", ".txt"}:
                yield path


def test_no_forbidden_tokens_in_source():
    hits = []
    for path in _iter_scanned_files():
        text = path.read_text(encoding="utf-8")
        for m in FORBIDDEN.finditer(text):
            hits.append(f"{path.relative_to(SKILL_ROOT)}: {m.group(0)}")
    assert not hits, "forbidden tokens found:\n" + "\n".join(hits)


def test_no_third_party_io_imports():
    io_import = re.compile(
        r"^\s*(?:from|import)\s+(requests|httpx|playwright|selenium|pandas|pydantic)\b",
        re.MULTILINE,
    )
    hits = []
    for path in (SKILL_ROOT / "pdl").rglob("*.py"):
        if io_import.search(path.read_text(encoding="utf-8")):
            hits.append(str(path.relative_to(SKILL_ROOT)))
    assert not hits

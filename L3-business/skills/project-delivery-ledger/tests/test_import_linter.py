"""PDL-NF-4 / AC-L3-2: pdl package must never import any L4 module."""
import ast
import pathlib

SKILL_ROOT = pathlib.Path(__file__).resolve().parents[1]

FORBIDDEN_SUBSTRINGS = ("customer-project-register", "customer_project_register", "L4")


def test_pdl_does_not_import_l4():
    hits = []
    for path in (SKILL_ROOT / "pdl").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            else:
                continue
            for name in names:
                for bad in FORBIDDEN_SUBSTRINGS:
                    if bad in name:
                        hits.append(f"{path.relative_to(SKILL_ROOT)}: import {name}")
    assert not hits, "L4 leakage:\n" + "\n".join(hits)


def test_pdl_imports_stdlib_only():
    allowed_roots = {"pdl", "__future__", "typing", "dataclasses", "enum", "datetime", "json", "re"}
    bad = []
    for path in (SKILL_ROOT / "pdl").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                roots = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                roots = [(node.module or "").split(".")[0]]
            else:
                continue
            for root in roots:
                if root and root not in allowed_roots:
                    bad.append(f"{path.relative_to(SKILL_ROOT)}: {root}")
    assert not bad, "non-stdlib imports:\n" + "\n".join(bad)

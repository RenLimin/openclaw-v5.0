#!/usr/bin/env python3
"""W7 只读审计：资产完成度（tests / README / SKILL frontmatter / health）。

复用 capability_registry.enumerate_assets()，不另造目录口径（事故 2026-11-25/26）。
输出 JSON：每个自建组件/skill 的完成度信号。
"""
from __future__ import annotations
import json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[4]  # workspace
sys.path.insert(0, str(HERE / "L2-infra/components/config/capability-registry"))
import capability_registry as cr  # noqa: E402


def has_tests(d: Path) -> bool:
    for pat in ("tests", "test"):
        td = d / pat
        if td.is_dir():
            for p in td.rglob("*"):
                if p.suffix in (".py", ".sh") and "test" in p.name.lower():
                    return True
    # 内联 test_*.py
    return any(r.name.startswith("test_") and r.suffix == ".py" for r in d.rglob("test_*.py"))


def has_doc(d: Path) -> str:
    # 系统文档规范：README / SKILL / DESIGN(-v| -OUTLINE|-DETAIL) / VERIFICATION / OPERATIONS / PRD
    for r in sorted(d.glob("*.md")):
        n = r.name
        if n == "README.md" or n == "SKILL.md":
            return n
        if n.startswith(("DESIGN", "VERIFICATION", "OPERATIONS", "PRD", "COMPONENT-REVIEW")):
            return n
    # docs/ 子目录也算
    docs = d / "docs"
    if docs.is_dir() and any(docs.glob("*.md")):
        return "docs/*.md"
    for name in ("README.md", "SKILL.md", "DESIGN.md"):
        if (d / name).is_file():
            return name
    return ""


def has_health(d: Path) -> bool:
    for r in d.rglob("*"):
        if r.is_file() and "health" in r.name.lower() and r.suffix in (".py", ".sh"):
            return True
    return False


def has_code(d: Path) -> bool:
    for r in d.rglob("*"):
        if any(x in r.parts for x in (".venv", "venv", "node_modules", "__pycache__", "backups")):
            continue
        if r.is_file() and r.suffix in (".py", ".sh") and not r.name.startswith("test_"):
            return True
    return False


def has_skill_selftest(d: Path) -> bool:
    return any(
        r.is_file() and r.name in ("self_test.sh", "selftest.sh", "SELF_TEST.md")
        for r in d.rglob("*")
        if ".venv" not in r.parts
    )


def main() -> int:
    rows = cr.enumerate_assets(root=HERE)
    out = []
    for layer, kind, d in rows:
        rel = str(d.relative_to(HERE))
        code = has_code(d)
        doc = has_doc(d)
        if kind == "skills":
            tested = has_skill_selftest(d) or has_tests(d)
        else:
            tested = has_tests(d)
        rec = {
            "layer": layer, "kind": kind, "name": d.name, "dir": rel,
            "has_code": code,
            "has_tests": tested,
            "doc": doc,
            "has_health": has_health(d),
        }
        out.append(rec)
    # 组件与 skill 分别统计；有逻辑代码但无测试/selftest
    no_test = [r for r in out
               if r["has_code"] and not r["has_tests"]
               and r["kind"] == "components"]
    skill_no_selftest = [r for r in out
                         if r["kind"] == "skills" and not r["has_tests"]
                         and r["has_code"]]
    no_doc = [r for r in out if not r["doc"] and r["kind"] == "components"]
    summary = {
        "total": len(out),
        "components": sum(1 for r in out if r["kind"] == "components"),
        "skills": sum(1 for r in out if r["kind"] == "skills"),
        "component_code_no_test": len(no_test),
        "skill_no_selftest": len(skill_no_selftest),
        "component_no_doc": len(no_doc),
        "component_code_no_test_list": [f"{r['layer']}:{r['name']}" for r in no_test],
        "skill_no_selftest_list": [f"{r['layer']}:{r['name']}" for r in skill_no_selftest],
        "component_no_doc_list": [f"{r['layer']}:{r['name']}" for r in no_doc],
    }
    print(json.dumps({"summary": summary, "assets": out}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

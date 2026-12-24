#!/usr/bin/env python3
"""SKILL.md 内引用的兄弟技能路径不得悬空（2026-12-24 遗留1 回归）。"""
import re
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_MD = SKILL_DIR / "SKILL.md"
REPO_ROOT = SKILL_DIR.parent.parent.parent


def test_referenced_sibling_skills_exist():
    text = SKILL_MD.read_text(encoding="utf-8")
    # 提取所有反引号包裹的相对路径（含 ../ 且以 / 结尾或指向 SKILL.md）
    refs = re.findall(r"`((?:\.\./)+[^`]+?)(?:/SKILL\.md|/)`", text)
    refs = [r for r in refs if r.startswith("..")]
    assert refs, "应至少引用到兄弟技能路径"
    missing = []
    for r in refs:
        base = (SKILL_DIR / r).resolve()
        if not (base / "SKILL.md").exists() and not base.with_suffix(".md").exists():
            missing.append(r)
    assert not missing, f"悬空的兄弟技能引用：{missing}"


def test_skill_declares_domain_pytest_gate():
    """遗留2：SKILL 交付闸门必须含域 pytest 指令。"""
    text = SKILL_MD.read_text(encoding="utf-8")
    assert "域格式闸门" in text
    assert "pytest L3-business/skills/bangcle-project-summary/tests" in text

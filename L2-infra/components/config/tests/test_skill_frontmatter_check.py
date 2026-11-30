#!/usr/bin/env python3
"""skill_frontmatter_check 回归测试。

核心保证：SKILL.md 缺 frontmatter / 缺 `description` / YAML 解析失败时必须**硬失败**，
与 L1 加载器 `loadSingleSkillDirectory` 的 `return null` 口径一致（事故 2026-11-29：
5 份自建 SKILL.md 无 frontmatter → skills list/check/info/会话全部查无）。

L1 源码依据（`/opt/homebrew/lib/node_modules/openclaw/dist/skill-paths-BcXtEU9H.mjs`）:
    const name = frontmatter.name?.trim() || fallbackName;   // name 缺省回退目录名
    const description = frontmatter.description?.trim();
    if (!name || !description) { onDiagnostic("invalid"); return null; }
  → description 是硬门禁；name 缺失仅回退目录名（不阻断）。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import skill_frontmatter_check as sfc


VALID = "---\nname: demo\ndescription: 演示技能\n---\n\n# Demo\n"


def _write(tmp_path: Path, text: str, name: str = "demo") -> Path:
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    p = d / "SKILL.md"
    p.write_text(text, encoding="utf-8")
    return p


# ── 硬错误：L1 会丢弃整个 skill ────────────────────────────────

def test_no_frontmatter_is_hard_error(tmp_path):
    r = sfc.check_file(_write(tmp_path, "# 只有标题\n\n正文\n"))
    assert r["errors"], "无 frontmatter 必须报错"
    assert any("return null" in e or "不可见" in e for e in r["errors"])


def test_missing_description_is_hard_error(tmp_path):
    r = sfc.check_file(_write(tmp_path, "---\nname: demo\n---\n\n# Demo\n"))
    assert r["errors"], "缺 description 是 L1 硬门禁，必须报错"
    assert any("description" in e for e in r["errors"])


def test_yaml_parse_failure_is_hard_error(tmp_path):
    r = sfc.check_file(_write(tmp_path, "---\nname: [unclosed\n---\n\n# Demo\n"))
    assert r["errors"], "YAML 解析失败必须报错"
    assert any("YAML" in e for e in r["errors"])


def test_frontmatter_not_mapping_is_hard_error(tmp_path):
    r = sfc.check_file(_write(tmp_path, "---\n- just\n- a\n- list\n---\n\n# Demo\n"))
    assert r["errors"], "frontmatter 非映射必须报错"


# ── 合法：最小 frontmatter 即可见 ─────────────────────────────

def test_minimal_frontmatter_passes(tmp_path):
    r = sfc.check_file(_write(tmp_path, VALID))
    assert not r["errors"], r["errors"]


def test_missing_name_is_warning_not_error(tmp_path):
    # L1 回退目录名 → 仍可见，故为提示而非阻断
    r = sfc.check_file(_write(tmp_path, "---\ndescription: 演示技能\n---\n\n# Demo\n"))
    assert not r["errors"], r["errors"]
    assert any("name" in w for w in r["warnings"])


def test_duplicate_key_is_warning(tmp_path):
    # 同级重复键：yaml.safe_load 静默接受（后值覆盖），正是需提示的场景
    r = sfc.check_file(_write(tmp_path, VALID.replace(
        "description: 演示技能", "description: 第一\ndescription: 第二")))
    assert not r["errors"], r["errors"]
    assert any("重复键" in w for w in r["warnings"]), r["warnings"]


# ── 全仓现状：所有 SKILL.md 必须合规（防复发） ────────────────

def test_repo_skills_all_compliant():
    bad = []
    for p in sfc._repo_skill_files():
        r = sfc.check_file(p)
        if r["errors"]:
            bad.append((r["path"], r["errors"]))
    assert not bad, f"以下 SKILL.md 无法被 L1 加载: {bad}"

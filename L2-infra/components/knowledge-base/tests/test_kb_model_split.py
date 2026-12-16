"""ADR-202612-039 D2：知识库三维/业务双模型分治口径回归测试。

锁定：
- 业务库（dimension 或 kb_model=business）category 受 VALID_BUSINESS_CATEGORIES 约束，
  层级路径式 category（business/saas-development/01-...）必须报阻断（2026-12-16 实测 46 篇漂移）；
- 合法维度枚举值通过；
- 业务文档不报缺 layers/stage；
- 技术库非法 category 仍报阻断；
- 角色四件套 category=business 不再误判（显式 kb_model: business）。
"""

from __future__ import annotations

import importlib.util
import sys
import textwrap
from pathlib import Path

KB_DIR = Path(__file__).resolve().parent.parent
KB_INDEX = KB_DIR / "kb_index.py"


def _load():
    spec = importlib.util.spec_from_file_location("kb_index_model_split", KB_INDEX)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["kb_index_model_split"] = mod
    spec.loader.exec_module(mod)
    return mod


def _write(root: Path, rel: str, body: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(textwrap.dedent(body), encoding="utf-8")
    return p


def _validate(tmp_path, mod, capsys):
    mod.REPO = tmp_path
    kb = tmp_path / "docs/knowledge-base"
    roots = [kb] if kb.exists() else [tmp_path]
    docs = []
    for root in roots:
        docs += [mod.parse_doc(p, base=tmp_path) for p in sorted(root.rglob("*.md"))]
    rc = mod.validate(docs)
    return rc, capsys.readouterr().out


def _fm(**kw):
    lines = ["---", "title: T", "tags: [a, b, c]"]
    for k, v in kw.items():
        lines.append(f"{k}: {v}")
    lines += ["---", "", "# T", ""]
    return "\n".join(lines)


def test_business_layer_path_category_is_hard_error(tmp_path, capsys):
    mod = _load()
    _write(tmp_path, "by-category/business/saas/doc.md", _fm(
        dimension="saas-development", sub_area="x",
        category="business/saas-development/01-product-management",
    ))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 1
    assert "非法 category" in out


def test_business_valid_category_passes(tmp_path, capsys):
    mod = _load()
    _write(tmp_path, "by-category/business/saas/doc.md", _fm(
        dimension="saas-development", sub_area="x", category="saas-development",
    ))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 0, out
    assert "非法 category" not in out
    assert "缺 stage" not in out


def test_explicit_kb_model_business_role_passes(tmp_path, capsys):
    """by-layer 下的角色文件显式 kb_model=business 后按业务口径放行。"""
    mod = _load()
    _write(tmp_path, "by-layer/L2-infrastructure/roles/fe/AGENTS.md", _fm(
        **{"id": "r1", "kb_model": "business", "dimension": "software-development",
           "sub_area": "role-definition", "category": "business",
           "last_reviewed": "2026-12-16", "source": "web"},
    ))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 0, out
    assert "非法 category" not in out


def test_tech_bad_category_still_hard_error(tmp_path, capsys):
    mod = _load()
    _write(tmp_path, "by-layer/L3/doc.md", _fm(
        **{"layers": "[L3]", "stage": "manage", "category": "business"}
    ))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 1
    assert "非法 category" in out


# ── ADR-039 D4：角色 runtime_skill 映射 ──

def _role_agents(**kw):
    lines = ["---", "title: 角色", "dimension: contract-management",
             "sub_area: roles", "category: contract-management",
             "tags: [role, x, y]", "source: web", "last_reviewed: 2026-12-16"]
    for k, v in kw.items():
        lines.append(f"{k}: {v}")
    lines += ["---", "", "# 角色", ""]
    return "\n".join(lines)


def test_role_without_mapping_is_soft_warning(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "REPO", tmp_path)
    _write(tmp_path, "by-category/business/contract-management/roles/r/AGENTS.md",
           _role_agents())
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 0
    assert "reference_only" in out


def test_reference_only_role_passes(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "REPO", tmp_path)
    _write(tmp_path, "by-category/business/contract-management/roles/r/AGENTS.md",
           _role_agents(**{"reference_only": "true"}))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 0, out
    assert "reference_only" not in out


def test_runtime_skill_must_exist(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "REPO", tmp_path)
    _write(tmp_path, "by-category/business/contract-management/roles/r/AGENTS.md",
           _role_agents(runtime_skill="ghost-skill"))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 1
    assert "runtime_skill `ghost-skill` 不存在" in out


def test_runtime_skill_existing_skill_passes(tmp_path, capsys, monkeypatch):
    mod = _load()
    monkeypatch.setattr(mod, "REPO", tmp_path)
    # 构造一个真实 skill 目录
    sk = tmp_path / "L4-proprietary/skills/real-skill"
    sk.mkdir(parents=True)
    (sk / "SKILL.md").write_text(
        "---\ntitle: real skill\nlayers: [L4]\nstage: manage\ntags: [x]\n---\n# real\n"
    )
    _write(tmp_path, "by-category/business/contract-management/roles/r/AGENTS.md",
           _role_agents(runtime_skill="real-skill"))
    rc, out = _validate(tmp_path, mod, capsys)
    assert rc == 0, out

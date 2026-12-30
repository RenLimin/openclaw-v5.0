"""F-1 漂移断言测试：索引与 registry.yaml 无漂移 + 28 自建 skill 全入册 + schema 运行时中立。

对齐 DESIGN-v1.0 §2.1 门禁：
- 索引指纹 == registry.yaml 当前指纹（registry 变化 → --check 必须失败）
- 28 个自建 skill 全部入册
- CapabilityRecord 不含 OpenClaw 专有字段（M-8 运行时隔离的一部分）
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
COMPONENT = REPO_ROOT / "L2-infra" / "components" / "capability-router"
sys.path.insert(0, str(COMPONENT / "scripts"))
sys.path.insert(0, str(REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry"))

import index_builder  # noqa: E402
from capability_registry import enumerate_assets  # noqa: E402

FORBIDDEN_FIELDS = {"openclaw", "skill_path", "plugin", "runtime_specific"}


def test_28_self_built_skills_all_indexed():
    records = index_builder.build_index()
    ids = {r.id for r in records}
    real_skills = {p.name for _, _, p in enumerate_assets(kind="skills") if (p / "SKILL.md").is_file()}
    assert ids == real_skills, f"索引 {len(ids)} 条 != 实际 {len(real_skills)} 条"
    # 自建 skill 数随建设增长（2026-12-31 实测 30：新增 git-index-misalignment-diagnosis
    # + system-asset-inventory）；此处断言下界 + 全等，避免每加一个 skill 就要改测试。
    assert len(records) >= 28


def test_index_fingerprint_matches_registry():
    """漂移门禁：--check 在 registry.yaml 未变时通过。"""
    rc = index_builder.main(["--check"])
    assert rc == 0


def test_index_file_exists_and_valid():
    data = json.loads((COMPONENT / "data" / "capability_index.json").read_text(encoding="utf-8"))
    # 自建 skill 数随建设增长（2026-12-31 实测 30）；断言下界，不锁死数字。
    assert len(data) >= 28
    assert all("id" in r and "description" in r and "capability_tags" in r for r in data)


def test_schema_runtime_neutral():
    """M-8 的一部分：schema 不含 OpenClaw 专有字段，且脚本不 import openclaw。"""
    records = index_builder.build_index()
    for r in records:
        fields = set(r.__dataclass_fields__)
        assert not (fields & FORBIDDEN_FIELDS), f"{r.id} 含专有字段"
    src = (COMPONENT / "scripts" / "index_builder.py").read_text(encoding="utf-8")
    assert "import openclaw" not in src
    assert "from openclaw" not in src


def test_description_nonempty():
    records = index_builder.build_index()
    for r in records:
        assert r.description.strip(), f"{r.id} description 为空"


def test_trigger_hints_extracted():
    """dag-orchestrator 触发条件段应抽出 ≥1 条 hint（正文「触发条件」段解析）。"""
    records = {r.id: r for r in index_builder.build_index()}
    dag = records.get("dag-orchestrator")
    assert dag is not None
    assert len(dag.trigger_hints) >= 1


def test_entry_ref_resolvable():
    """entry_ref 指向真实存在的路径（registry entry 或 SKILL.md）。"""
    for r in index_builder.build_index():
        ref = r.entry_ref
        if ref.startswith(("python3 ", "bash ", "openclaw ")):
            # 命令式入口：取第一个路径片段验证存在
            parts = ref.split()
            for p in parts:
                if p.endswith(".py") or p.endswith(".sh") or p.endswith("SKILL.md"):
                    cand = REPO_ROOT / p
                    assert cand.exists(), f"{r.id}: {p} 不存在"
                    break
        else:
            cand = REPO_ROOT / ref
            assert cand.exists(), f"{r.id}: {ref} 不存在"

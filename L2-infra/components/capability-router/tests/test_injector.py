"""F-4 注入器测试：对齐 M-3（token 降幅可测）/ M-5（注入上限）。

- 注入输出为结构化文本，token 估算可复算
- 增量注入的 token 应显著小于「全量目录注入」（现状行为，28 条全量）
- max_items 上限生效
"""

from __future__ import annotations

import sys
from pathlib import Path

COMPONENT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(COMPONENT / "scripts"))

import injector  # noqa: E402
import retriever  # noqa: E402


def test_inject_nonempty():
    r = injector.inject("生成项目复盘报告")
    assert r.count >= 1
    assert "能力路由" in r.text
    assert r.token_estimate > 0


def test_token_reduction_vs_full_injection():
    """M-3：top-k 增量注入 token 应远小于全量目录注入。

    全量目录 = 28 个自建 skill 全部渲染（现状行为的等价物）。
    """
    topk = injector.inject("生成项目复盘报告", k=5)
    full_text = injector.render_injection(
        [retriever.RetrievalResult(id=rec["id"], score=0, name=rec.get("name", rec["id"]),
                                   source="self-built-skill", tags=rec.get("capability_tags", []),
                                   entry=rec.get("entry_ref", ""), layer=rec.get("layer", ""))
         for rec in injector._load_full_index()])
    full_tokens = injector.estimate_tokens(full_text)
    assert topk.token_estimate < full_tokens
    assert topk.token_estimate <= full_tokens * 0.6  # top-5 应显著小于全量


def test_max_items_limit():
    """M-5：max_items 上限生效（渲染截断到 3 条）。"""
    r = injector.inject("生成项目复盘报告", k=10, max_items=3)
    assert r.text.count("入口:") <= 3


def test_k_from_policy():
    """默认 k 从 router-policy.yaml 读取（5）。"""
    r = injector.inject("生成项目复盘报告")
    assert r.count <= 5


def test_empty_query():
    r = injector.inject("")
    assert r.count == 0
    assert r.text == ""


def test_estimate_tokens():
    assert injector.estimate_tokens("abc") >= 1
    assert injector.estimate_tokens("中文测试") == 4

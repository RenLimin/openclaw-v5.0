#!/usr/bin/env python3
"""DESIGN-v1.1：recalls 复用硬门槛 + 存量未召回清洗。

事故回归：v1.0 加权评分在 recalls=0 时可由 days/conf/occ 凑到 floor 0.3269 越过 0.30，
首轮 33 条噪音/流水因此灌进 MEMORY.md。本测试锁定：
  ① recalls=0 即使分数/days 达标也不晋升（硬门槛，非加权）
  ② recalls≥1 且其余达标正常晋升
  ③ --allow-unrecalled 逃生门恢复旧行为
  ④ purge 只删 recalls<min 的 dream-promoted 块，绝不碰其他正文
  ⑤ purge dry-run 不写盘；apply 写盘；空章节清理
  ⑥ purge 幂等
"""
from pathlib import Path

import pytest

import promote as pg


def _scored(recalls, days=3, conf=0.9, occ=5, snippet="关键决策：统一命名口径与模板", risk="low"):
    """构造一个已评分条目（score 由真实 score_candidate 计算）。"""
    entry = {
        "fingerprint": pg.fingerprint(snippet + str(recalls) + str(days)),
        "snippet": snippet,
        "days_seen": days,
        "occurrences": occ,
        "avg_confidence": conf,
        "evidence": ["memory/2026-09-14.md:42-42"],
        "report_recalls": 0,
        "phases": ["deep"],
    }
    e = pg.score_candidate(entry, recalls=recalls)
    e["risk"] = risk  # 固定风险，避免 snippet 文本干扰分类
    return e


# ── B1/B2/B7：recalls 硬门槛 ────────────────────────────────────────

def test_zero_recalls_blocked_even_when_score_passes(tmp_path):
    """recalls=0、score≥阈、days 足 → 不晋升，标 no_recalls（事故根因回归）。"""
    e = _scored(recalls=0, days=7, conf=1.0, occ=10)
    assert e["score"] >= 0.30  # 前置：旧逻辑下它本会过线
    promotable, blocked, pending = pg.build_plan(
        tmp_path, [e], min_score=0.30, min_days=2, min_recalls=1)
    assert promotable == []
    assert len(blocked) == 1
    assert blocked[0]["block_reason"] == "no_recalls"


def test_recalls_above_one_promotes(tmp_path):
    e = _scored(recalls=2, days=3, conf=0.6, occ=2)
    promotable, blocked, _ = pg.build_plan(
        tmp_path, [e], min_score=0.30, min_days=2, min_recalls=1)
    assert len(promotable) == 1
    assert promotable[0]["fingerprint"] == e["fingerprint"]


def test_allow_unrecalled_escape_hatch(tmp_path):
    """--allow-unrecalled 等价 min_recalls=0：恢复 v1.0 行为。"""
    e = _scored(recalls=0, days=7, conf=1.0, occ=10)
    promotable, blocked, _ = pg.build_plan(
        tmp_path, [e], min_score=0.30, min_days=2, min_recalls=0)
    assert len(promotable) == 1


def test_high_risk_still_pending_even_with_recalls(tmp_path):
    e = _scored(recalls=5, risk="medium", snippet="普通内容")
    e["risk"] = "high"
    _, _, pending = pg.build_plan(tmp_path, [e], 0.0, 1, min_recalls=1)
    assert len(pending) == 1


def test_mixed_batch_zero_recalls_does_not_hitchhike(tmp_path):
    """批里 1 条带召回 + 1 条零召回：零召回不得搭车写入（v1.0 fail-closed 漏洞）。"""
    good = _scored(recalls=3, snippet="决策 A 命名口径")
    bad = _scored(recalls=0, days=7, conf=1.0, occ=10, snippet="审核进度 ✅ 通过")
    promotable, blocked, _ = pg.build_plan(tmp_path, [good, bad], 0.30, 2, min_recalls=1)
    assert [e["fingerprint"] for e in promotable] == [good["fingerprint"]]
    assert blocked[0]["block_reason"] == "no_recalls"


# ── 会话元数据假阳性（靠 token-overlap 刷 recalls 仍须判噪）────────────

@pytest.mark.parametrize("text", [
    "Session: 2026-10-02 21:14:56 Asia/Shanghai: **Session Key**: agent:main:main",
    "Session: 2026-10-26 15:34:38 Asia/Shanghai: **Source**: webchat",
    "Session: 2026-10-02 21:14:56 Asia/Shanghai: **Session ID**: 1fbbfe45-de4b",
])
def test_session_metadata_is_noise_even_with_recalls(text, tmp_path):
    """会话元数据在别的会话互相命中会刷出 recalls≥1，但仍必须被判噪拦截。"""
    assert pg.is_noise(text) is True
    entry = {
        "fingerprint": pg.fingerprint(text), "snippet": text, "days_seen": 3,
        "occurrences": 5, "avg_confidence": 0.9, "evidence": [],
        "report_recalls": 0, "phases": ["deep"],
    }
    e = pg.score_candidate(entry, recalls=4)
    promotable, blocked, _ = pg.build_plan(tmp_path, [e], 0.0, 1, min_recalls=1)
    assert promotable == []
    assert blocked[0]["block_reason"] == "noise"


def test_normal_decision_not_noise():
    assert pg.is_noise("关键决策：统一命名口径，模板对齐，SOP 步骤顺序") is False


# ── B3/B4/B5/B6：purge 清洗 ─────────────────────────────────────────

def _memory_with_blocks():
    return (
        "# MEMORY.md\n\n"
        "## 长期事实\n\n- 重要的人工记忆，绝不能动。\n\n"
        "## Dreaming 晋升（自动 · memory-promotion-gate）\n\n"
        "<!-- dream-promoted: aaaaaaaaaaaa -->\n"
        "- 决策：被复用的根因  (evidence: memory/2026-11-17.md:16-17; recalls=2; score=0.55)\n"
        "<!-- dream-promoted: bbbbbbbbbbbb -->\n"
        "- Session: 2026-10-02 Session Key: xxx  (evidence: memory/2026-10-02.md:3-3; recalls=0; score=0.33)\n"
        "<!-- dream-promoted: cccccccccccc -->\n"
        "- 审核进度 ✅ 通过  (evidence: memory/2026-09-20.md:11-11; recalls=0; score=0.33)\n"
    )


def test_purge_dry_run_does_not_write(tmp_path):
    p = tmp_path / "MEMORY.md"
    body = _memory_with_blocks()
    p.write_text(body, encoding="utf-8")
    removed = pg.purge_unrecalled(p, min_recalls=1, apply=False)
    assert {r["fp"] for r in removed} == {"bbbbbbbbbbbb", "cccccccccccc"}
    assert p.read_text(encoding="utf-8") == body  # 未写盘


def test_purge_apply_removes_only_unrecalled(tmp_path):
    p = tmp_path / "MEMORY.md"
    p.write_text(_memory_with_blocks(), encoding="utf-8")
    removed = pg.purge_unrecalled(p, min_recalls=1, apply=True)
    assert len(removed) == 2
    out = p.read_text(encoding="utf-8")
    assert "aaaaaaaaaaaa" in out          # recalls=2 保留
    assert "被复用的根因" in out
    assert "bbbbbbbbbbbb" not in out      # recalls=0 删除
    assert "cccccccccccc" not in out
    # B4：非 dream-promoted 正文原样保留
    assert "重要的人工记忆，绝不能动" in out
    assert "## 长期事实" in out


def test_purge_removes_empty_section_header(tmp_path):
    """整个章节全是 recalls=0 → 标题也清掉，但其他章节保留。"""
    body = (
        "# MEMORY.md\n\n## 长期事实\n\n- 留。\n\n"
        "## Dreaming 晋升（自动 · memory-promotion-gate）\n\n"
        "<!-- dream-promoted: bbbbbbbbbbbb -->\n"
        "- 噪音  (evidence: memory/x.md:1-1; recalls=0; score=0.33)\n"
    )
    p = tmp_path / "MEMORY.md"
    p.write_text(body, encoding="utf-8")
    pg.purge_unrecalled(p, min_recalls=1, apply=True)
    out = p.read_text(encoding="utf-8")
    assert "Dreaming 晋升" not in out
    assert "## 长期事实" in out and "- 留。" in out


def test_purge_idempotent(tmp_path):
    p = tmp_path / "MEMORY.md"
    p.write_text(_memory_with_blocks(), encoding="utf-8")
    first = pg.purge_unrecalled(p, min_recalls=1, apply=True)
    body_after = p.read_text(encoding="utf-8")
    second = pg.purge_unrecalled(p, min_recalls=1, apply=True)
    assert len(first) == 2
    assert second == []
    assert p.read_text(encoding="utf-8") == body_after


def test_purge_keeps_all_when_threshold_zero(tmp_path):
    p = tmp_path / "MEMORY.md"
    body = _memory_with_blocks()
    p.write_text(body, encoding="utf-8")
    removed = pg.purge_unrecalled(p, min_recalls=0, apply=True)
    assert removed == []
    assert p.read_text(encoding="utf-8") == body

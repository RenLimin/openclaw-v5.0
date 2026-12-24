#!/usr/bin/env python3
"""Report 模板域格式契约（G-FMT/G-GATE）。

通用 checker 只硬校信封 F1-F5；域内必需章节/固定列由本测试在技能内强制。
断言用"必需集合子集"，允许作者加节，禁止缺必需节。
"""
import datetime
import re
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_DIR = Path(__file__).resolve().parent.parent
REPORT_TEMPLATE = SKILL_DIR / "assets" / "project-summary-report-template.md"

# P2 §4.1 项目汇总必需章节（关键字命中即可）
REQUIRED_SECTIONS = [
    r"##\s*0\.\s*溯源链",
    r"##\s*1\.\s*结论总览",
    r"##\s*2[^\n]*客户实体",          # §2 含实体清单（§1.1 多实体维度）
    r"##\s*2[^\n]*项目清单",
    r"##\s*3\.\s*履约义务结构",
    r"##\s*4[^\n]*交付物",
    r"##\s*5\.\s*风险分析",
    r"##\s*质量信号",
]
# §2.2 项目清单固定 8 列（P2 §4.1-2）
REQUIRED_PROJECT_COLS = ["完整项目编号", "签约主体", "类型", "状态", "结项", "工作项", "完成数", "完成率"]
# 风险 RAG 固定 6 列（format-spec §4）
REQUIRED_RAG_COLS = ["编号", "风险", "级别", "证据", "行动项", "时限/责任"]
# §1.1 七维度覆盖关键词
DIMENSIONS = ["客户实体", "项目清单", "任务量", "履约义务", "交付物", "内部研发支撑"]


def _report_text():
    return REPORT_TEMPLATE.read_text(encoding="utf-8")


def test_report_template_sections_subset():
    text = _report_text()
    missing = [pat for pat in REQUIRED_SECTIONS if not re.search(pat, text)]
    assert not missing, f"Report 缺必需章节：{missing}"


def test_report_project_table_8_columns():
    text = _report_text()
    header = next(l for l in text.splitlines() if l.startswith("| 完整项目编号"))
    cells = [c.strip() for c in header.strip("|").split("|")]
    assert cells == REQUIRED_PROJECT_COLS


def test_report_rag_table_6_columns():
    text = _report_text()
    header = next(l for l in text.splitlines() if l.startswith("| 编号 | 风险"))
    cells = [c.strip() for c in header.strip("|").split("|")]
    assert cells == REQUIRED_RAG_COLS


def test_report_covers_seven_dimensions():
    text = _report_text()
    missing = [d for d in DIMENSIONS if d not in text]
    # 第七维度"落盘"由 SKILL Step4/质量信号承载，不在此查；这里查前六内容维度
    assert not missing, f"Report 未覆盖 §1.1 维度：{missing}"


def test_report_instantiated_passes_checker(tmp_path, contract_checker):
    text = _report_text()
    today = datetime.date.today().isoformat()
    text = text.replace("YYYY-MM-DD", today).replace("【客户全称】", "测试客户")
    f = tmp_path / "report.md"
    f.write_text(text, encoding="utf-8")
    r = subprocess.run([sys.executable, str(contract_checker), str(f)],
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, f"Report 实例化应 PASS：\n{r.stdout}"


@pytest.mark.parametrize("dropped", [REQUIRED_SECTIONS[1], REQUIRED_SECTIONS[6]])
def test_dropping_required_section_fails(dropped, tmp_path):
    """fail-closed 自证：删掉必需章节 -> 域断言红。"""
    text = _report_text()
    pat = re.compile(r"^" + dropped + r".*$", re.M)
    assert pat.search(text), "前置：章节应存在"
    broken = pat.sub("", text, count=1)
    assert not re.search(dropped, broken)

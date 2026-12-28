"""前端规范静态门 R1-R5 单测（DESIGN-UI-GOVERNANCE-v1.0 + owner 2026-12-28 R5）。"""
import importlib.util
from pathlib import Path

MOD = Path(__file__).resolve().parents[1] / "web_ui_convention_check.py"
spec = importlib.util.spec_from_file_location("wucc", MOD)
wucc = importlib.util.module_from_spec(spec); spec.loader.exec_module(wucc)

DEFINED = {"--c-text", "--c-primary", "--c-border"}


def _rules(html):
    hits = wucc.scan_html(html, DEFINED)
    return {r: [s for _, _, s in lst] for r, lst in hits.items()}


def test_r5_flags_bare_explanatory_text():
    html = "<body><div>单位：万元；金额基准为元，归一后折万元。</div></body>"
    assert _rules(html)["R5"], "≥12中文字句子型说明应被 R5 命中"


def test_r5_allows_tip_icon_wrapped():
    html = ('<body><span class="tip-i" data-tip="口径说明" onclick="toggleTip(event)">ⓘ</span>'
            '<div>口径：</div></body>')
    assert not _rules(html)["R5"]


def test_r5_allows_short_label_and_non_sentence():
    assert not _rules("<body><div>合同编号</div></body>")["R5"]
    assert not _rules("<body><div>单位：万元（保留两位）</div></body>")["R5"]  # 无句末标点


def test_r5_skips_script_and_loading_hint():
    html = "<body><script>var x='这是一句很长的说明文字内容。';</script><div>加载中…</div></body>"
    assert not _rules(html)["R5"]


def test_r5_allows_inline_lint_override():
    html = "<body><div>口径说明文字超过十二个字。<!-- ui-lint-allow:R5 --></div></body>"
    # 注释在同行才豁免；此处注释在行内文本之后
    assert not _rules(html)["R5"]

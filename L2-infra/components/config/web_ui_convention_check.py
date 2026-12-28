#!/usr/bin/env python3
"""前端规范静态门（DESIGN-UI-GOVERNANCE-v1.0 · D2）。

把 bdms-web-ui-design SKILL / ADR-202610-033 的前端铁律机器化，在提交时
（staged/paths）与 CI（range）同一判定，根治"规则只在文档里、靠 owner 眼睛发现"。

只【只读】：不写工作树、不改文件（--update-baseline 除外，显式人工触发）。

规则
----
R1 阻断：禁手写遮罩弹窗——内联脚本里 createElement 后构造 position:fixed 全屏遮罩
         （应复用 web-common static/js/modal.js 的 openModal/Modal.open）。
R2 阻断：禁硬编码颜色——style 属性 / <style> / JS cssText 里出现 #hex 颜色
         （应走 var(--c-*) 主题变量）。
R3 阻断：禁引用未定义 CSS 变量——var(--xxx) 的 xxx 在全仓【已跟踪】CSS 定义并集中不存在。
R4 告警：穿透/提示类交互只挂原生 title 而无 data-tip（不阻断，仅打印）。
R5 阻断：说明性质文字须收进 ⓘ 悬停提示（owner 2026-12-28：BDMS 全系统）。
        可见标签文本若含中文且长度 ≥12、且既不在 .tip-i 内也无 data-tip 兄弟，
        判为裸露说明文字。短标签（"合同编号"）与纯数字不受影响。

存量：web_ui_baseline.yaml 登记 file+rule+签名(规范化违规片段 sha12)，
      仅豁免精确匹配；新增/改动引入的新签名必拦。
应急：违规行尾加注释 ui-lint-allow:R2（可审计）即跳过该行。
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("❌ 缺 pyyaml", file=sys.stderr)
    sys.exit(2)

CONFIG_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
BASELINE_FILE = CONFIG_DIR / "web_ui_baseline.yaml"

BLOCKING = {"R1", "R2", "R3", "R5"}
ALL_RULES = ("R1", "R2", "R3", "R4", "R5")

# 仅审模板/组件库 html；examples 是文档演示，单独可被 --include-examples 打开。
TEMPLATE_RE = re.compile(r"(/templates/|/macros/)")
# R2 v1.0 只禁【表面/背景】裸 hex（问4"白底色块不匹配"的本质）。
# 不查文字 color / fill / stroke / border：语义色（成功绿/危险红/蓝底白字）合理，误伤高；
# 文字语义色后续走 --c-success/--c-danger 主题变量治理，不在 v1.0 范围。
HEX_COLOR = re.compile(
    r"background(?:-color)?\s*:\s*[^;\"']*?#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})\b"
)
VAR_USE = re.compile(r"var\(\s*(--[a-zA-Z0-9-]+)")
INLINE_ALLOW = re.compile(r"ui-lint-allow\s*:\s*([A-Z0-9, ]+)")


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args],
                          capture_output=True, text=True, timeout=60)


def changed_files(mode: str, args) -> list[str]:
    if mode == "staged":
        r = git("diff", "--cached", "--name-only", "--diff-filter=ACMR")
    elif mode == "paths":
        if not args.paths_file:
            print("❌ --mode paths 需要 --paths-file", file=sys.stderr); sys.exit(2)
        return [ln.strip() for ln in Path(args.paths_file).read_text().splitlines()
                if ln.strip() and not ln.startswith("#")]
    elif mode == "range":
        if not (args.base and args.head):
            print("❌ --mode range 需要 --base/--head", file=sys.stderr); sys.exit(2)
        r = git("diff", "--name-only", "--diff-filter=ACMR", f"{args.base}...{args.head}")
    elif mode == "working-tree":
        r = git("ls-files", "*.html")   # 全量已跟踪模板（工作树巡检语义）
    else:  # all
        r = git("ls-files", "*.html")
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def css_defined_vars() -> set[str]:
    """全仓【已跟踪】CSS + html <style> 块中定义的变量并集。

    含组件自有 style.css（如 bdms 的 --c-surface-secondary）与跨模板共享的
    base 模板 <style> 定义（如 finance-engine 的 --primary/--text-muted）。
    """
    defined: set[str] = set()
    r = git("ls-files", "*.css", "*.html")
    var_def = re.compile(r"^\s*(--[a-zA-Z0-9-]+)\s*:", re.M)
    style_blk = re.compile(r"<style\b[^>]*>([\s\S]*?)</style>", re.I)
    for rel in r.stdout.splitlines():
        fp = REPO_ROOT / rel
        if not fp.is_file():
            continue
        text = fp.read_text(errors="ignore")
        if rel.endswith(".css"):
            defined.update(m.group(1) for m in var_def.finditer(text))
        else:
            for blk in style_blk.finditer(text):
                defined.update(m.group(1) for m in var_def.finditer(blk.group(1)))
    return defined


def _sig(rule: str, snippet: str) -> str:
    norm = re.sub(r"\s+", "", snippet)
    return hashlib.sha1(f"{rule}|{norm}".encode()).hexdigest()[:12]


def scan_html(text: str, defined: set[str]) -> dict[str, list[tuple[int, str, str]]]:
    """返回 {rule: [(lineno, snippet, signature)]}。"""
    hits: dict[str, list[tuple[int, str, str]]] = {r: [] for r in ALL_RULES}
    lines = text.splitlines()

    def allowed(rule: str, line: str) -> bool:
        m = INLINE_ALLOW.search(line)
        return bool(m and rule in [x.strip() for x in m.group(1).split(",")])

    # 抽 <script> 块（R1）与全文（R2/R3/R4）。
    scripts = [m.group(0) for m in re.finditer(r"<script\b[^>]*>([\s\S]*?)</script>", text, re.I)]
    # R1：createElement 与 fixed 全屏遮罩强信号共现（同 script 块）。
    for blk in scripts:
        if re.search(r"createElement\s*\(", blk) and re.search(
                r"position\s*:\s*fixed", blk) and re.search(
                r"(rgba\(\s*0\s*,\s*0\s*,\s*0|background[^;]{0,20}rgba\(0)", blk):
            ln = text[:text.find(blk)].count("\n") + 1
            snip = "createElement+position:fixed+遮罩"
            if not any(allowed("R1", l) for l in blk.splitlines() if "createElement" in l):
                hits["R1"].append((ln, snip, _sig("R1", snip)))

    # 文件局部变量：同文件 <style> 块内自定义的 token（自包含模板，如 cockpit 的 --ck-*）。
    local_defined: set[str] = set()
    for sm in re.finditer(r"<style\b[^>]*>([\s\S]*?)</style>", text, re.I):
        for dm in re.finditer(r"(--[a-zA-Z0-9-]+)\s*:", sm.group(1)):
            local_defined.add(dm.group(1))
    eff_defined = defined | local_defined

    # R2/R3：逐行（style 属性、<style>、JS cssText 同处一行的常见形态）。
    var_call = re.compile(r"var\([^;)]*\)")
    for i, line in enumerate(lines, 1):
        # R2：先把行内 var(--x,#hex) 兜底整段抹掉，再扫剩余裸 hex——
        # 变量 fallback 是合规写法，不是绕过主题的硬编码。
        if not allowed("R2", line):
            masked = var_call.sub("", line)
            for m in HEX_COLOR.finditer(masked):
                hits["R2"].append((i, m.group(0).strip()[:60], _sig("R2", m.group(0))))
        if not allowed("R3", line):
            for m in VAR_USE.finditer(line):
                if m.group(1) not in eff_defined:
                    snip = f"var({m.group(1)})"
                    hits["R3"].append((i, snip, _sig("R3", snip)))

    # R5：裸露说明文字（owner 2026-12-28：数据/口径说明收进 ⓘ）。
    # 只扫 <body> 静态 HTML；排除 <script>/<style>；排除加载失败/空状态提示
    # （"加载中/暂无数据/请确认…/请重新…"）；要求"句子型"（≥12 中文字且含 。；！？）。
    def _han_len(t: str) -> int:
        return len(re.findall(r"[\u4e00-\u9fff]", t))
    body_m = re.search(r"<body\b[^>]*>([\s\S]*)</body>", text, re.I)
    body_text = body_m.group(1) if body_m else text
    body_text = re.sub(r"<script\b[^>]*>[\s\S]*?</script>", " ", body_text, flags=re.I)
    body_text = re.sub(r"<style\b[^>]*>[\s\S]*?</style>", " ", body_text, flags=re.I)
    skip_hint = re.compile(r"^(加载中|暂无数据|暂无|无数据|请确认|请重新|请确保|请先|等待处理|正在)")
    b_lines = body_text.splitlines()
    for m in re.finditer(r">([^<>{}]+)<", body_text):
        t = m.group(1).strip()
        if _han_len(t) < 12:
            continue
        if not re.search(r"[。；！？]", t):
            continue
        if skip_hint.match(t):
            continue
        ln = body_text[:m.start()].count("\n") + 1
        line = b_lines[ln - 1] if ln - 1 < len(b_lines) else ""
        if ".tip-i" in line or "data-tip" in line:
            continue
        head = body_text[:m.start()]
        opens = list(re.finditer(r"<\w+[^>]*>$", head))
        if opens and "data-tip" in opens[-1].group(0):
            continue
        if "{{" in t or "}}" in t or "${" in t:
            continue
        if allowed("R5", line):
            continue
        hits["R5"].append((ln, "裸露说明: " + t[:40], _sig("R5", t)))

    # R4 告警：可见交互元素挂 title 但无 data-tip（穿透/提示语义）。
    for i, line in enumerate(lines, 1):
        if ("title=" in line and "data-tip" not in line
                and re.search(r"(onclick|cursor\s*:\s*pointer|drill|穿透|悬停)", line)):
            hits["R4"].append((i, "原生 title 提示，建议 data-tip", _sig("R4", line.strip())))
    return hits


def load_baseline() -> set[str]:
    if not BASELINE_FILE.is_file():
        return set()
    data = yaml.safe_load(BASELINE_FILE.read_text()) or {}
    return set(data.get("exempt_signatures", []))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="前端规范静态门")
    ap.add_argument("--mode", choices=["staged", "paths", "range", "working-tree", "all"], default="staged")
    ap.add_argument("--paths-file")
    ap.add_argument("--base"); ap.add_argument("--head")
    ap.add_argument("--include-examples", action="store_true", help="同时审 examples 演示页")
    ap.add_argument("--update-baseline", action="store_true",
                    help="把当前全量命中写入基线（人工确认存量技术债时用）")
    ap.add_argument("--disable", default="", help="逗号分隔临时关闭规则，如 R2,R3")
    args = ap.parse_args(argv)

    disabled = {x.strip() for x in args.disable.split(",") if x.strip()}
    defined = css_defined_vars()

    if args.update_baseline:
        files = [f for f in git("ls-files", "*.html").stdout.splitlines()
                 if TEMPLATE_RE.search(f) or args.include_examples]
        sigs: set[str] = set()
        for rel in files:
            if rel.startswith("backups/") or "/archive" in rel:
                continue  # 历史备份/归档不计入活代码技术债
            p = REPO_ROOT / rel
            if p.is_file():
                for rule, lst in scan_html(p.read_text(errors="ignore"), defined).items():
                    if rule in BLOCKING:
                        sigs.update(s for _, _, s in lst)
        BASELINE_FILE.write_text(
            "# 存量前端技术债基线（DESIGN-UI-GOVERNANCE-v1.0 D3）。\n"
            "# 仅豁免精确签名；新增违规签名不在此列即被静态门阻断。\n"
            "# 重生成本：清债后 python3 web_ui_convention_check.py --mode all --update-baseline\n"
            + yaml.safe_dump({"exempt_signatures": sorted(sigs)}, allow_unicode=True, sort_keys=True))
        print(f"✅ 基线已更新：{len(sigs)} 个存量签名 → {BASELINE_FILE.name}")
        return 0

    files = changed_files(args.mode, args)
    files = [f for f in files if f.endswith(".html") and (TEMPLATE_RE.search(f) or (
        args.include_examples and "/examples/" in f))]
    if not files:
        print("✅ 前端规范静态门：变更集无模板 html（跳过）")
        return 0

    baseline = load_baseline()
    new_viol: dict[str, list[str]] = {r: [] for r in BLOCKING}
    warn_r4 = 0
    for rel in files:
        p = REPO_ROOT / rel
        if not p.is_file():
            continue
        text = p.read_text(errors="ignore")
        # range/staged 已删除文件可能仍在列表：is_file 已挡；新增/修改才审。
        for rule, lst in scan_html(text, defined).items():
            if rule in disabled:
                continue
            for lineno, snip, sig in lst:
                if rule == "R4":
                    warn_r4 += 1; continue
                if sig in baseline:
                    continue  # 存量已登记
                new_viol[rule].append(f"  {rel}:{lineno}  {snip}")

    print(f"=== 前端规范静态门（{len(files)} 个模板，模式 {args.mode}）===")
    rc = 0
    for rule in ("R1", "R2", "R3", "R5"):
        if rule in disabled:
            print(f"⏭️  {rule} 已临时关闭")
            continue
        if new_viol[rule]:
            rc = 1
            print(f"❌ {rule} 新增违规 {len(new_viol[rule])} 处：")
            for line in new_viol[rule][:30]:
                print(line)
        else:
            print(f"✅ {rule} 无新增违规")
    if warn_r4:
        print(f"⚠️  R4 原生 title 提示 {warn_r4} 处（建议 data-tip，不阻断）")
    print("结果: " + ("PASS" if rc == 0 else "FAIL"))
    if rc:
        print("\n处理: 复用 web-common 组件/主题变量；或登记存量基线 / 行内 ui-lint-allow 注释（需理由）。")
    return rc


if __name__ == "__main__":
    sys.exit(main())

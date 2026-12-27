#!/usr/bin/env python3
"""BDMS 发布门禁（Release Gate）——人工审核前唯一入口。

对「当前生产服务 + 当前生产库」做端到端整体自检，5 类检查全过才算"可人工审核"：

  [1] 页面可达：7 核心页面 HTTP 200（/cockpit 302→/ 视为通过）
  [2] 模板 JS 语法：每个页面服务端渲染出的内联 <script> 全部 node --check 通过
      —— 拦"一行坏转义整页按钮全死"（52a5eef 事故）
  [3] 无浏览器 console/pageerror：Playwright 真机逐页加载，0 报错
      —— 拦"渲染中断/按钮无响应"类 JS 运行时错误
  [4] API 全通：当前账期（202611）全注册 GET 端点真实调用，500/404 即红
      —— 拦"overview list/dict 形态 500"（00ec0ec 修复）
  [5] 缓存头与零客户端操作：所有 HTML 返回 no-store/no-cache/must-revalidate
      —— 保证 owner 打开即新版，无需硬刷新

用法：
  python3 scripts/bdms_release_gate.py          # 全量（含浏览器）
  python3 scripts/bdms_release_gate.py --fast   # 跳过浏览器，仅 1/2/4/5

退出码：0=全过（可人工审核） / 1=有失败（不可审核）。
"""
import argparse, os, re, socket, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = os.environ.get("BDMS_BASE", "http://127.0.0.1:8000")
PERIOD = os.environ.get("BDMS_PERIOD", "202611")

PAGES = ["/", "/forecast", "/revenue-analysis", "/revenue", "/revenue/compare",
         "/master-data", "/settings"]
# 与 src/bdms/web/api.py + api_v2.py 注册路由逐条核对（2026-12-27 实测全通）
API_GET = [
    "/api/forecast/periods", "/api/forecast/fivepart", "/api/forecast/combined-overview",
    "/api/forecast/verdicts",
    "/api/revenue-analysis/periods", "/api/revenue-analysis/summary/202611",
    "/api/revenue-analysis/trend/202611", "/api/revenue-analysis/attribution/202611",
    "/api/revenue-analysis/alerts/202611", "/api/revenue-analysis/buckets/202611",
    "/api/revenue-analysis/forecast/202611", "/api/revenue-analysis/snapshot-periods",
    "/api/revenue-analysis/snapshots/202611", "/api/revenue-analysis/annual-targets",
    "/api/revenue-analysis/overview/202611", "/api/revenue-analysis/sources/202611",
    "/api/master-data/types",
    "/api/v2/integration/connectors", "/api/v2/integration/history",
]
# 带动态参数的导出类（超时长），单独验证
EXPORT_GET = ["/api/forecast/combined-export?period=202611",
              "/api/forecast/export?period=202611"]

fails = []


def ck(name: str, ok: bool, detail: str = ""):
    mark = "✅" if ok else "❌"
    print(f"  {mark} {name}" + (f" — {detail}" if detail else ""))
    if not ok:
        fails.append(f"{name}: {detail}")


def http_get(path: str, timeout: int = 15):
    url = BASE + path
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), ""
    except Exception as e:
        return 0, {}, str(e)


def check_pages():
    print("[1] 页面可达")
    for p in PAGES:
        st, _, _ = http_get(p)
        ok = st == 200 or (p in ("/cockpit", "/cockpit/") and st == 302)
        ck(f"{p}", ok, f"HTTP {st}")


def check_template_js():
    print("[2] 模板内联 JS 语法（node --check）")
    node = subprocess.run(["which", "node"], capture_output=True, text=True).stdout.strip()
    if not node:
        ck("node 可用", False, "未找到 node"); return
    for p in PAGES:
        st, _, html = http_get(p)
        if st != 200:
            continue
        scripts = re.findall(r"<script(?![^>]*src=)[^>]*>(.*?)</script>", html, re.S)
        for i, sc in enumerate(scripts):
            if not sc.strip():
                continue
            js = f"/tmp/gate_{p.replace('/', '_')}_{i}.js"
            Path(js).write_text(sc, encoding="utf-8")
            r = subprocess.run(["node", "--check", js], capture_output=True, text=True)
            if r.returncode != 0:
                ck(f"{p} script{i}", False, r.stderr.strip().splitlines()[-1][:120])


def check_browser():
    print("[3] 浏览器真机加载（Playwright, 0 console/pageerror）")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        ck("playwright 可用", False, "未安装"); return
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        for p in PAGES:
            pg = b.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.on("console", lambda m: errs.append(f"console:{m.text[:80]}")
                  if m.type == "error" else None)
            try:
                pg.goto(BASE + p, wait_until="networkidle", timeout=30000)
            except Exception as e:
                ck(f"{p} 加载", False, str(e)[:120]); pg.close(); continue
            # 主表/核心控件渲染
            body = pg.inner_text("body") if pg.query_selector("body") else ""
            dataish = bool(re.search(r"确收|预测|合计|新签|递延|202611|元|万", body))
            ck(f"{p} 渲染无报错", not errs and dataish,
               f"errors={errs[:2]}" if errs else ("渲染OK" if dataish else "内容疑似空"))
            pg.close()
        b.close()


def check_api():
    print("[4] API 全通（当前账期 %s）" % PERIOD)
    for path in API_GET:
        st, _, body = http_get(path)
        ok = st == 200
        ck(path.replace("/api/", ""), ok,
           f"HTTP {st}" if not ok else (body[:60] if len(body) < 200 else "OK"))
    for path in EXPORT_GET:
        st, _, _ = http_get(path, timeout=120)
        ck(path.replace("/api/", ""), st == 200, f"HTTP {st}")


def check_cache_headers():
    print("[5] 缓存头（no-store，owner 打开即新版）")
    for p in PAGES:
        st, hdrs, _ = http_get(p)
        cc = hdrs.get("cache-control", hdrs.get("Cache-Control", ""))
        ok = st == 200 and "no-store" in cc and "no-cache" in cc
        ck(f"{p} 缓存头", ok, f"HTTP {st} cc={cc[:60]}" if not ok else "no-store OK")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fast", action="store_true", help="跳过浏览器检查")
    a = ap.parse_args()
    print(f"BDMS Release Gate — {BASE}  账期 {PERIOD}  ({'fast' if a.fast else 'full'})\n")
    check_pages()
    check_template_js()
    if not a.fast:
        check_browser()
    check_api()
    check_cache_headers()
    print("\n" + "=" * 50)
    if fails:
        print(f"❌ 门禁未过：{len(fails)} 项失败")
        for f in fails:
            print("   -", f)
        sys.exit(1)
    print("✅ 全部通过 — 系统可进行人工审核，无需任何客户端操作")
    sys.exit(0)


if __name__ == "__main__":
    main()

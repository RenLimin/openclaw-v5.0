"""确收分析「无交付月报→一键生成」两阶段闭环 · 真实浏览器 E2E（两场景共 19 断言）

场景 fail(202612)=10 断言；场景 ok(202606)=9 断言。两场景分别用独立空态副本各跑一次。

与人工验收操作单 OPERATIONS-RA-NODEP-TWOSTAGE-v1.0.md 严格同用例（同编号口径）。
功能提交：bdc9741（纯前端 revenue_analysis.html，三态 A/B/C + 两阶段一键生成）。

【实测校准的真实行为，勿再想当然】
- 第一阶段「生成交付月报」走 /api/report/generate，数据源是合同/交付宽表：
  当月 202612 也能成功（签约 17181 行等），生成后 report_month 登记 → 切态B。
- 第二阶段「生成确收分析」走 /api/revenue-analysis/generate，依赖预算执行表+计划底稿：
  202612 缺这两者 → fail-closed「宽表数据缺失: 预算执行表=0 底稿=0」，ra_period 不登记，停留态B；
  202606 两者齐全 → 成功登记 ra_period → 切态C。

驱动：自起当前代码 uvicorn（随机端口）+ Playwright Chromium，对【副本库】真实点击/输入/刷新。
前置：
  export BDMS_E2E_DB=/path/to/新鲜空态副本.db   # report_month=0 且 ra_period=0；脚本会真实写库
  export RA_SCENARIO=fail   # fail=202612(月报成→RA fail-closed) ｜ ok=202606(全程到态C)
  python3 tests/e2e_ra_nodep_twostage.py
无 BDMS_E2E_DB → skip。
"""
import os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DB = os.environ.get("BDMS_E2E_DB", "/tmp/ra_reg/ui_full.db")
SCEN = os.environ.get("RA_SCENARIO", "fail")
if not Path(DB).exists():
    print("skip: 未设置 BDMS_E2E_DB 或库副本不存在"); sys.exit(0)
SHOT = ROOT / "tmp" / "ra_nodep"
SHOT.mkdir(parents=True, exist_ok=True)

FAIL_MONTH = "202612"   # 月报可生成；RA 因预算/底稿=0 fail-closed
OK_MONTH = "202606"     # 月报 + RA 均应成功


def main():
    month = FAIL_MONTH if SCEN == "fail" else OK_MONTH
    tag = "FAIL" if SCEN == "fail" else "OK"

    def free_port():
        s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p

    def wait_up(url, t=40):
        end = time.time() + t
        while time.time() < end:
            try: urllib.request.urlopen(url, timeout=2); return True
            except Exception: time.sleep(0.3)
        return False

    port = free_port()
    env = dict(os.environ, BDMS_DB=DB, PYTHONPATH=str(SRC))
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "bdms.web.main:app",
                             "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
                            cwd=str(ROOT), env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True)
    base = f"http://127.0.0.1:{port}"
    results = []
    def ck(name, ok, detail=""):
        results.append((name, bool(ok), detail))
        print(("✅" if ok else "❌"), f"[{tag}]", name, "—", detail, flush=True)

    try:
        assert wait_up(base + "/api/health"), "uvicorn 未启动"
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True, args=["--no-sandbox"])
            pg = b.new_page(viewport={"width": 1440, "height": 1100})
            js_errs, api5 = [], []
            pg.on("pageerror", lambda e: js_errs.append(str(e)))
            pg.on("response", lambda r: api5.append(f"{r.status} {r.url}")
                  if "/api/" in r.url and r.status >= 500 else None)

            def vis(sel):
                loc = pg.locator(sel).first
                return loc.count() > 0 and loc.is_visible()

            def btn_enabled():
                return pg.locator("#ra-nodep-btn").count() > 0 and not pg.locator("#ra-nodep-btn").is_disabled()

            def wait_report_terminal(timeout=360):
                end = time.time() + timeout
                while time.time() < end:
                    err = vis("#ra-nodep-err") and pg.locator("#ra-nodep-err").inner_text().strip()
                    pct = pg.locator("#ra-nodep-pct").inner_text() if pg.locator("#ra-nodep-pct").count() else ""
                    st = pg.locator("#ra-nodep-status").inner_text() if pg.locator("#ra-nodep-status").count() else ""
                    if err:
                        return ("err", err)
                    if "已生成" in st and "100%" in pct:
                        for _ in range(30):
                            if btn_enabled(): break
                            pg.wait_for_timeout(500)
                        return ("ok", st[:40])
                    pg.wait_for_timeout(1000)
                return ("timeout", "")

            def wait_ra_terminal(timeout=360):
                end = time.time() + timeout
                while time.time() < end:
                    st = pg.locator("#ra-nodep-status").inner_text() if pg.locator("#ra-nodep-status").count() else ""
                    # RA 失败也写在 #ra-nodep-status（红字 span），成功为「✅…已生成」
                    if "确收分析已生成" in st:
                        return ("ok", st[:50])
                    low = st
                    if ("宽表数据缺失" in low or "失败" in low or "color:var(--c-danger" in st
                            or "color: rgb(220, 38, 38)" in st or "color:#dc2626" in low.replace(" ", "")):
                        return ("err", st[:80])
                    pg.wait_for_timeout(1000)
                return ("timeout", "")

            def open_ra():
                pg.goto(base + "/revenue-analysis", wait_until="networkidle", timeout=20000)
                pg.wait_for_timeout(900)

            open_ra()
            pg.screenshot(path=str(SHOT / f"{tag}_01_stateA.png"), full_page=True)

            ck(f"{tag}1 态A 引导卡可见", vis("#ra-nodep"), "")
            ck(f"{tag}2 账期框默认当月6位",
               pg.locator("#ra-nodep-month").input_value() == time.strftime("%Y%m"),
               pg.locator("#ra-nodep-month").input_value())
            ck(f"{tag}3 阶段1可见/阶段2隐藏",
               vis("#ra-nodep-stage1") and not vis("#ra-nodep-stage2"), "")

            # 触发第一阶段：fail 场景用非法 abc 验「重置为当月」并提交；ok 场景直接填 202606
            if SCEN == "fail":
                pg.fill("#ra-nodep-month", "abc")
                pg.click("#ra-nodep-btn")
                pg.wait_for_timeout(300)
                ck("FAIL4 非法账期点击后重置为当月202612",
                   pg.locator("#ra-nodep-month").input_value() == FAIL_MONTH,
                   pg.locator("#ra-nodep-month").input_value())
            else:
                pg.fill("#ra-nodep-month", month)
                pg.click("#ra-nodep-btn")
                pg.wait_for_timeout(300)
                ck("OK4 输入202606并提交(进度展开+按钮禁用)",
                   (not btn_enabled()) and vis("#ra-nodep-progress"), "")

            if SCEN == "fail":
                ck("FAIL4b 提交后进度展开+按钮禁用", (not btn_enabled()) and vis("#ra-nodep-progress"), "")

            kind, detail = wait_report_terminal()
            ck(f"{tag}5 第一阶段交付月报生成成功100%", kind == "ok", f"{kind}:{detail}")
            pg.wait_for_timeout(1300)  # 等 loadPeriods() 重对账
            to_b = (not vis("#ra-nodep-stage1")) and vis("#ra-nodep-stage2") and vis("#ra-nodep-warn-b")
            btn_m = pg.locator("#ra-nodep-ra-month").inner_text() if pg.locator("#ra-nodep-ra-month").count() else ""
            ck(f"{tag}6 自动切态B(stage2按钮={month})", to_b and btn_m == month, f"态B={to_b} 按钮月={btn_m}")
            pg.screenshot(path=str(SHOT / f"{tag}_02_stateB.png"), full_page=True)

            open_ra()  # F5
            persist_b = (vis("#ra-nodep") and not vis("#ra-nodep-stage1") and vis("#ra-nodep-stage2")
                         and pg.locator("#ra-nodep-ra-month").inner_text() == month)
            ck(f"{tag}7 F5刷新持久化(态B/报告在RA无)", persist_b, f"持久={persist_b}")

            # 第二阶段：生成确收分析
            pg.click("#ra-nodep-ra-btn")
            rkind, rdetail = wait_ra_terminal()
            if SCEN == "fail":
                ck("FAIL8 第二阶段RA对202612 fail-closed(宽表缺失)且停留态B",
                   rkind == "err" and "宽表数据缺失" in rdetail and vis("#ra-nodep"),
                   f"{rkind}:{rdetail}")
                # ra_period 仍应 0
                import sqlite3
                nra = sqlite3.connect(DB).execute("select count(*) from ra_period").fetchone()[0]
                ck("FAIL8b ra_period未登记(仍0) & 0 JS异常/0 5xx",
                   nra == 0 and not js_errs and not api5,
                   f"ra_period={nra} JS={len(js_errs)} 5xx={len(api5)} {(js_errs+api5)[:1]}")
            else:
                ck("OK8 第二阶段RA对202606生成成功→态C(引导卡隐藏)",
                   rkind == "ok" and not vis("#ra-nodep"), f"{rkind}:{rdetail} nodep={vis('#ra-nodep')}")
                sel = pg.locator("#ra-period").inner_text()
                open_ra()  # F5
                ck("OK8b 下拉含2026年06月 & F5保持态C & 0 JS/0 5xx",
                   ("2026年06月" in sel) and not vis("#ra-nodep") and not js_errs and not api5,
                   f"下拉={sel[:20].replace(chr(10),' ')} JS={len(js_errs)} 5xx={len(api5)}")
                pg.screenshot(path=str(SHOT / f"{tag}_03_stateC.png"), full_page=True)

            b.close()
    finally:
        proc.terminate()
        try: proc.wait(timeout=10)
        except Exception: proc.kill()

    passed = sum(1 for _, ok, _ in results if ok)
    print(f"\n==== [{tag}] 两阶段闭环 E2E：{passed}/{len(results)} ====", flush=True)
    fails = [n for n, ok, _ in results if not ok]
    if fails:
        print("FAIL:", fails, flush=True); sys.exit(1)
    print("ALL PASS", flush=True)


if __name__ == "__main__":
    main()

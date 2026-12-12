"""BDMS 全 9 页真实浏览器人工操作验收（手动/slow，不入默认回归）。

模拟人工逐页操作：自起当前代码 uvicorn（随机端口）+ Playwright Chromium，
对一份含真实数据的 BDMS 库【副本】走 9 页全渲染（首页/月报/确收汇总/对比/
收入预估/确收分析/基础数据/看板/设置），每页断言标题、0 JS 异常、/api 无 4xx5xx、
核心控件与真实数据非空；确收分析页走「选账期→生成/读取→双口径金额/归因/分桶」。

前置（重要）：
  export BDMS_E2E_DB=/path/to/bdms_含202606数据的副本.db   # 必须是副本，脚本会 regenerate 写库
  python3 tests/e2e_all_pages.py
无 BDMS_E2E_DB 或文件不存在 → skip。库须含 202606 delivery/ra 数据（参照正式库）。

2026-11-30 全功能人工测试沉淀；本轮借此发现并修复 2 个 API 测试抓不到的真缺陷：
  ① stat_card HTML 被 Jinja autoescape 转义（汇总卡空白+归因不渲染）
  ② summary 元单位误用 fmtWan（应 fmtYuan /10000，金额放大 1 万倍）
"""
import os, socket, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
DB = os.environ.get("BDMS_E2E_DB", "/tmp/ra_reg/ui_full.db")
if not Path(DB).exists():
    print("skip: 未设置 BDMS_E2E_DB 或库副本不存在"); sys.exit(0)
SHOT = ROOT / "tmp" / "pages_full"
SHOT.mkdir(parents=True, exist_ok=True)


def main():
    def free_port():
        s=socket.socket(); s.bind(("127.0.0.1",0)); p=s.getsockname()[1]; s.close(); return p
    def wait_up(url,t=30):
        end=time.time()+t
        while time.time()<end:
            try: urllib.request.urlopen(url,timeout=2); return True
            except Exception: time.sleep(0.3)
        return False

    port=free_port()
    env=dict(os.environ, BDMS_DB=DB, PYTHONPATH=str(SRC))
    proc=subprocess.Popen([sys.executable,"-m","uvicorn","bdms.web.main:app",
        "--host","127.0.0.1","--port",str(port),"--log-level","warning"],
        cwd=str(ROOT),env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
    base=f"http://127.0.0.1:{port}"
    results=[]
    def ck(name,ok,detail=""):
        results.append((name,bool(ok),detail))
        print(("✅" if ok else "❌"),name,"—",detail)

    try:
        assert wait_up(base+"/api/health"), "uvicorn 未启动"
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            pg=b.new_page(viewport={"width":1440,"height":1000})
            js_errs=[]; api_bad=[]
            pg.on("pageerror",lambda e: js_errs.append(str(e)))
            def on_resp(r):
                if "/api/" in r.url and r.status>=400:
                    api_bad.append(f"{r.status} {r.url.replace(base,'')}")
            pg.on("response",on_resp)

            def open(path):
                js_errs.clear(); api_bad.clear()
                pg.goto(base+path,wait_until="networkidle",timeout=20000)
                pg.wait_for_timeout(700)

            # 1 系统首页（经营驾驶舱）
            open("/")
            tb=pg.locator(".topbar-title").first
            ck("首页 标题=经营驾驶舱", tb.count()>0 and "经营驾驶舱" in tb.inner_text(), tb.inner_text()[:20] if tb.count() else "无")
            ck("首页 总览卡5张", pg.locator("#cards .card").count()==5, str(pg.locator("#cards .card").count()))
            ck("首页 KPI15行", pg.locator("#kpis tbody tr").count()==15, str(pg.locator("#kpis tbody tr").count()))
            pg.screenshot(path=str(SHOT/"01_home_cockpit.png"))

            # 1b 系统概览（旧首页）
            open("/overview")
            h=pg.locator(".page-header h1").first
            ck("概览 标题", h.count()>0 and "首页概览" in h.inner_text(), h.inner_text()[:20] if h.count() else "无h1")
            sub=pg.locator(".page-header p").first
            ck("概览 当前账期文案", sub.count()>0 and "账期" in sub.inner_text(), sub.inner_text()[:30] if sub.count() else "")
            st=pg.locator("#sys-status").first
            ck("概览 服务状态", st.count()>0 and "正常" in st.inner_text(), st.inner_text()[:30] if st.count() else "")
            pg.screenshot(path=str(SHOT/"01b_overview.png"))

            # 2 交付月报
            open("/report")
            h=pg.locator(".page-header h1").first
            ck("月报 标题", "交付月报" in h.inner_text(), h.inner_text()[:20])
            pg.click('.tabs-tab[data-tab="calibrate"]')
            rows=0
            for _ in range(20):
                rows=pg.locator("#data-table-container table tbody tr").count()
                if rows>0: break
                pg.wait_for_timeout(500)
            ck("月报 数据校准表有行(真实41088)", rows>0, f"{rows} 行")
            pg.click('.tabs-tab[data-tab="issues"]'); pg.wait_for_timeout(1000)
            irows=pg.locator("#review-issues-list table tbody tr").count()
            ck("月报 问题清单有行", irows>0, f"{irows} 行")
            pg.screenshot(path=str(SHOT/"02_report.png"))

            # 3 确收汇总
            open("/revenue")
            body=pg.locator("main, .main-content, body").first.inner_text()
            ck("确收汇总 渲染", len(body)>50, f"{len(body)} 字符")
            pg.screenshot(path=str(SHOT/"03_revenue.png"))

            # 4 对比分析
            open("/revenue/compare")
            ck("对比分析 渲染", pg.locator("body").inner_text().__len__()>50, "")
            pg.screenshot(path=str(SHOT/"04_compare.png"))

            # 5 收入预估（h2 + 上传控件）
            open("/forecast")
            h2=pg.locator("h2").first
            ck("收入预估 标题", h2.count()>0 and "收入预估" in h2.inner_text(), h2.inner_text()[:16] if h2.count() else "无h2")
            ck("收入预估 上传控件", pg.locator("#fc-file").is_visible(), "#fc-file")
            pg.screenshot(path=str(SHOT/"05_forecast.png"))

            # 6 确收分析（新功能，选 202606 真实数据）
            open("/revenue-analysis")
            h=pg.locator(".page-header h1").first
            ck("确收分析 标题", "确收分析" in (h.inner_text() if h.count() else ""), h.inner_text()[:16] if h.count() else "无h1")
            # 显式选 202606（正式库 RA 数据期）+ 模拟人工点「生成/读取」regenerate 强制重算
            sel=pg.locator("#ra-period")
            if sel.count()>0:
                try: sel.select_option("202606")
                except Exception: pass
            pg.wait_for_timeout(300)
            pg.select_option("#ra-mode", "regenerate")
            pg.click("#ra-gen-btn")
            # 等 job 完成（进度 100% / status 就绪，最长 300s）
            done=False
            for _ in range(600):
                pct=pg.locator("#ra-progress-pct").inner_text() if pg.locator("#ra-progress-pct").count() else ""
                st=pg.locator("#ra-status").inner_text() if pg.locator("#ra-status").count() else ""
                if "数据就绪" in st or "导出" in st: done=True; break
                if "已提交" not in st and pct.strip()=="0%" and _>5: break
                pg.wait_for_timeout(500)
            ck("确收分析 生成/读取任务完成", done, f"status={st[:30]} pct={pct}")
            # 模拟真人：等面板真正渲染出数据（最长 40s），而非睡固定时长
            pg.wait_for_function(
                "() => { const e=document.getElementById('ra-stat-locked');"
                " return e && e.textContent.trim()!=='' && e.textContent.trim()!=='-'; }",
                timeout=40000)
            pg.wait_for_selector("#ra-attribution table tbody tr", timeout=40000)
            pg.wait_for_function(
                "() => (document.getElementById('ra-buckets').innerText||'').includes('之前年度已确收')",
                timeout=40000)
            # 双口径金额（真实 ID：ra-stat-locked/ra-stat-dynamic）
            lt=pg.locator("#ra-stat-locked").inner_text()
            dt=pg.locator("#ra-stat-dynamic").inner_text()
            ck("确收分析 双口径金额", lt not in ("","-") and any(c.isdigit() for c in lt), f"锁={lt[:16]} 动={dt[:16]}")
            # 归因面板：行数 + D4 规则/人工冲突计数=3
            attr_rows=pg.locator("#ra-attribution table tbody tr").count()
            conflict=pg.locator("#ra-stat-conflict").inner_text()
            auto=pg.locator("#ra-stat-auto").inner_text()
            pend=pg.locator("#ra-stat-pending").inner_text()
            ck("确收分析 归因面板(A2)", attr_rows>0 and conflict=="3",
               f"归因行={attr_rows} 自动={auto} 待人工={pend} 冲突={conflict}")
            bkt=pg.locator("#ra-buckets").inner_text()
            ck("确收分析 分桶面板(A1)", "之前年度已确收" in bkt, bkt[:60].replace(chr(10),' '))
            pg.screenshot(path=str(SHOT/"06_ra.png"), full_page=True)

            # 7 基础数据
            open("/master-data")
            h=pg.locator(".page-header h1").first
            ck("基础数据 标题", h.count()>0, h.inner_text()[:20] if h.count() else "无h1")
            pg.screenshot(path=str(SHOT/"07_master.png"))

            # 8 看板
            open("/dashboard")
            pg.wait_for_timeout(1500)
            n=pg.locator("#kpi-grid .stat-card").count()
            ck("看板 KPI 卡=8", n==8, f"{n} 卡")
            pg.screenshot(path=str(SHOT/"08_dash.png"))

            # 9 设置
            open("/settings")
            body=pg.locator("body").inner_text()
            ck("系统设定 渲染", ("设定" in body or "设置" in body), "")
            pg.screenshot(path=str(SHOT/"09_settings.png"))

            # 汇总每页 JS 异常/坏 API（在最后统一报，按页清空过；这里再做一次全局巡检）
            b.close()

        # 第二轮：专门逐页采集 pageerror/api_bad（前面 per-page 已 clear，这里独立统计）
        with sync_playwright() as pw:
            b=pw.chromium.launch(headless=True,args=["--no-sandbox"])
            pg=b.new_page(viewport={"width":1440,"height":1000})
            perr=[]; pbad=[]
            pg.on("pageerror",lambda e: perr.append(str(e)))
            pg.on("response",lambda r: pbad.append(f"{r.status} {r.url.replace(base,'')}") if ("/api/" in r.url and r.status>=400) else None)
            for path in ["/","/overview","/report","/revenue","/revenue/compare","/forecast",
                         "/revenue-analysis","/master-data","/dashboard","/settings","/cockpit/"]:
                try:
                    pg.goto(base+path,wait_until="networkidle",timeout=20000); pg.wait_for_timeout(600)
                except Exception as e:
                    pbad.append(f"NAVFAIL {path}: {str(e)[:50]}")
            ck("全站 JS 异常=0", len(perr)==0, "; ".join(perr[:5]))
            ck("全站 /api 无 4xx/5xx", len(pbad)==0, "; ".join(pbad[:8]))
            b.close()
    finally:
        proc.terminate()
        try: proc.wait(timeout=8)
        except Exception: proc.kill()

    p=sum(1 for _,ok,_ in results if ok); t=len(results)
    print(f"\n{'='*60}\n通过 {p}/{t}")
    sys.exit(0 if p==t else 1)


if __name__ == "__main__":
    main()

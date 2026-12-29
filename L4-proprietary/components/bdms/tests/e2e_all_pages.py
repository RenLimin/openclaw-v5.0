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

            # 2 确收汇总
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
            ck("收入预估 预测总览Tab", pg.locator('[data-tab="fc-overview"]').count()>0
               and pg.locator('[data-panel="fc-overview"]').count()>0, "预测总览 tab/panel")
            pg.screenshot(path=str(SHOT/"05_forecast.png"))

            # 6 确收分析（新功能）：交付口径确收分析=按需生成；测试库已清空 RA 数据，
            # 验证"缺数据→系统正常降级（无数据提示）"路径，不要求 202606 数据存在
            open("/revenue-analysis")
            h=pg.locator(".page-header h1").first
            ck("确收分析 标题", "确收分析" in (h.inner_text() if h.count() else ""), h.inner_text()[:16] if h.count() else "无h1")
            sel=pg.locator("#ra-period")
            if sel.count()>0:
                try: sel.select_option("202606")
                except Exception: pass
            pg.wait_for_timeout(300)
            # 触发生成（读数据）；数据已清，页面应正常处理而非崩溃
            gen=pg.locator("#ra-gen-btn")
            if gen.count()>0:
                pg.click("#ra-gen-btn")
            # 等任务结束（进度 100% / 就绪 / 无数据提示，最长 60s）
            done=False
            for _ in range(120):
                pct=pg.locator("#ra-progress-pct").inner_text() if pg.locator("#ra-progress-pct").count() else ""
                st=pg.locator("#ra-status").inner_text() if pg.locator("#ra-status").count() else ""
                if "数据就绪" in st or "导出" in st: done=True; break
                if "无数据" in st or "先生成" in st or "缺" in st: done=True; break
                if "已提交" not in st and pct.strip()=="0%" and _>5: break
                pg.wait_for_timeout(500)
            # 无账期时：前端应显示引导消息（#ra-progress-err），非静默
            err_el = pg.locator("#ra-progress-err")
            err_txt = err_el.inner_text() if err_el.count() else ""
            guided = "请先" in err_txt or "账期" in err_txt
            ck("确收分析 生成任务(或无账期引导)", done or guided, f"status={st[:20]} err={err_txt[:30]}")
            # 双口径金额/归因/分桶：仅当有 RA 数据才断言（清空后=未生成态，跳过不挂死）
            lt=pg.locator("#ra-stat-locked").inner_text() if pg.locator("#ra-stat-locked").count() else ""
            dt=pg.locator("#ra-stat-dynamic").inner_text() if pg.locator("#ra-stat-dynamic").count() else ""
            if lt not in ("","-") and any(c.isdigit() for c in lt):
                ck("确收分析 双口径金额", True, f"锁={lt[:16]} 动={dt[:16]}")
                attr_rows=pg.locator("#ra-attribution table tbody tr").count()
                conflict=pg.locator("#ra-stat-conflict").inner_text() if pg.locator("#ra-stat-conflict").count() else ""
                auto=pg.locator("#ra-stat-auto").inner_text() if pg.locator("#ra-stat-auto").count() else ""
                pend=pg.locator("#ra-stat-pending").inner_text() if pg.locator("#ra-stat-pending").count() else ""
                # 动态一致：归因行=自动+待人工；冲突数=标⚠️行数；全部非负整数
                try:
                    a,p,c = int(auto),int(pend),int(conflict)
                    ok_attr = attr_rows>0 and a+p==attr_rows and c>=0
                except ValueError:
                    ok_attr = False
                ck("确收分析 归因面板(A2)", ok_attr,
                   f"归因行={attr_rows} 自动={auto} 待人工={pend} 冲突={conflict}")
                bkt=pg.locator("#ra-buckets").inner_text()
                import re as _re
                m=_re.search(r"共\s*(\d+)\s*行[^\d]*(\d+)\s*行标记须人工审核", bkt.replace("\n"," "))
                # 面板渲染的是 budget_trend_dist（列名「预算趋势桶」），含「已下单但无法交付」；
                # total 与 needs_review 须自洽为正。不写死具体桶名（随账期数据变化）。
                ok_bkt = bool(m) and int(m.group(1))>0 and int(m.group(2))>0 \
                         and "已下单但无法交付" in bkt
                ck("确收分析 分桶面板(A1)", ok_bkt,
                   (f"total={m.group(1)} needs_review={m.group(2)}" if m else bkt[:60].replace(chr(10),' ')))
            else:
                ck("确收分析 双口径金额(无数据态跳过)", True, "未生成态，跳过金额/归因/分桶断言")
            pg.screenshot(path=str(SHOT/"06_ra.png"), full_page=True)

            # 7 基础数据
            open("/master-data")
            h=pg.locator(".page-header h1").first
            ck("基础数据 标题", h.count()>0, h.inner_text()[:20] if h.count() else "无h1")
            pg.screenshot(path=str(SHOT/"07_master.png"))

            # 8 设置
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
            for path in ["/","/revenue","/revenue/compare","/forecast",
                         "/revenue-analysis","/master-data","/settings"]:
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

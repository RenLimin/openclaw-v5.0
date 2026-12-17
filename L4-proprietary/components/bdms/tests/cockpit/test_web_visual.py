"""驾驶舱真实浏览器视觉/渲染自测（AC9 人工浏览器路径的自动化版）。

用 headless Chrome（Selenium）加载真实 HTTP 页面，断言：
- 关键区块按真实数据渲染（卡片/九级9行/KPI15行/风险行）
- 无水平溢出、无 JS 加载失败
- 截图落盘供人工/模型视觉复核（output 已 gitignore，不入库）
无 Chrome/selenium 时 skip，不阻塞无浏览器环境。
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path

import pytest

COMP = Path(__file__).resolve().parents[2]
SRC = COMP / "src"

pytest.importorskip("selenium")
chrome = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
if not chrome.exists():
    pytest.skip("无系统 Chrome，跳过视觉测试", allow_module_level=True)
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def _wait_ready(port):
    end = time.time() + 15
    while time.time() < end:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/cockpit/api/health", timeout=2).read()
            return
        except OSError:
            time.sleep(0.3)
    raise RuntimeError("server not ready")


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("cockpitvis")
    db_path, csv_path = tmp / "t.db", tmp / "ones.csv"
    header = ("BI-履约ID,标题,所属项目,项目状态,责任销售所属团队,负责人,客户名称,"
              "最终用户名称,状态,履约项异常/变更备注,预算-预估交付完成日期,"
              "预算-预估验收完成日期,基线-预估结项日期,ID\n")
    csv_path.write_text(header + (
        "B1,逾期交付服务,【SSXM-2026-1-1】P,实施已完成,交付部,张三,代理,最终X,实施已完成,,2026-05-01,,,#1\n"
        "B2,交付异常项,【SSXM-2026-1-2】P,实施进行中,交付部,李四,代理,最终Y,实施进行中,履约项交付异常,,,,#2\n"
        "B3,正常履约项,【SSXM-2026-1-3】P,实施未开始,交付部,王五,代理,最终Z,实施未开始,,,,,,#3\n"),
        encoding="utf-8")
    env = dict(os.environ, PYTHONPATH=str(SRC), BDMS_DB=str(db_path))
    setup = (
        "from datetime import date;"
        "import sqlite3;"
        "from bdms.modules.cockpit.schema import COCKPIT_SCHEMA;"
        "from bdms.modules.cockpit.kpi_registry import seed_registry;"
        "from bdms.modules.cockpit.importer import import_ones_snapshot;"
        "from bdms.modules.cockpit import risk_engine as R;"
        f"c=sqlite3.connect(r'{db_path}');c.row_factory=sqlite3.Row;"
        "c.executescript(COCKPIT_SCHEMA);seed_registry(c);"
        f"import_ones_snapshot(c,r'{csv_path}',date(2026,6,30));R.regenerate_for_cutoff(c,'2026-06-30');c.close()")
    subprocess.run([sys.executable, "-c", setup], env=env, check=True, cwd=str(COMP))
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bdms.web.main:app",
         "--host", "127.0.0.1", "--port", str(port), "--log-level", "warning"],
        env=env, cwd=str(COMP), stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        _wait_ready(port)
        yield port
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


@pytest.fixture(scope="module")
def driver():
    opts = Options()
    opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1440,1000")
    opts.binary_location = str(chrome)
    d = webdriver.Chrome(options=opts)
    yield d
    d.quit()


def test_renders_real_data_no_overflow(server, driver, tmp_path_factory):
    driver.get(f"http://127.0.0.1:{server}/")
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "#risks tbody tr")))
    assert "2026-06-30" in driver.find_element(By.ID, "cutoff").text
    cards = driver.find_elements(By.CSS_SELECTOR, "#cards .card")
    assert len(cards) == 5
    assert len(driver.find_elements(By.CSS_SELECTOR, "#dist tbody tr")) == 9
    assert len(driver.find_elements(By.CSS_SELECTOR, "#kpis tbody tr")) == 15
    assert len(driver.find_elements(By.CSS_SELECTOR, "#risks tbody tr")) >= 2
    # 无水平溢出（不出现横向滚动）
    sw = driver.execute_script("return document.documentElement.scrollWidth")
    cw = driver.execute_script("return document.documentElement.clientWidth")
    assert sw <= cw + 2, f"水平溢出 scrollWidth={sw} clientWidth={cw}"
    # 占位 pill 必须存在（缺值不假色）
    na = {p.text for p in driver.find_elements(By.CSS_SELECTOR, "#kpis .pill.na")}
    assert {"待接入", "待填报"} <= na
    # 重点客户候选区块渲染（临时库无财报→候选0，但区块/切换须正常不报错）
    ka = driver.find_elements(By.CSS_SELECTOR, "#ka tbody tr")
    seg_btns = driver.find_elements(By.CSS_SELECTOR, "#yaSeg button")
    assert len(seg_btns) == 2
    seg_btns[1].click(); time.sleep(0.5)
    seg_btns[0].click(); time.sleep(0.5)
    # 汇总文案应已填充（不报"加载失败"）
    assert "候选" in driver.find_element(By.ID, "kasummary").text
    assert isinstance(len(ka), int)
    # 截图落盘
    shot_dir = COMP / "output" / "cockpit-visual"
    shot_dir.mkdir(parents=True, exist_ok=True)
    driver.save_screenshot(str(shot_dir / "regression.png"))


def test_risk_action_click_ack_real_browser(server, driver):
    """AC9 人工操作路径：真实点击「确认」→填原因→提交→状态变更并留痕。"""
    driver.get(f"http://127.0.0.1:{server}/")
    WebDriverWait(driver, 10).until(
        EC.presence_of_element_located((By.CSS_SELECTOR, "#riskbody tr .rabtn.ack")))
    row = driver.find_element(By.CSS_SELECTOR, "#riskbody tr")
    def latest_toast():
        # 统一框架 toast.js 渲染到 #toastContainer。
        # headless Chrome 下元素 .text 可能因动画时机返回空串，用 textContent 取值。
        els = driver.find_elements(By.CSS_SELECTOR, "#toastContainer .toast")
        if not els:
            return ""
        return driver.execute_script("return arguments[0].textContent", els[-1])

    # 空原因提交被前端拦截（不发请求）
    row.find_element(By.CSS_SELECTOR, ".rabtn.ack").click()
    time.sleep(0.2)
    row.find_element(By.CSS_SELECTOR, ".inlineform .go").click()
    time.sleep(0.2)
    assert "原因" in latest_toast(), f"空原因应提示，实际 toast={latest_toast()!r}"
    # 填原因提交（写入隔离临时库）
    row.find_element(By.CSS_SELECTOR, ".inlineform .reason").send_keys("已线下跟进")
    row.find_element(By.CSS_SELECTOR, ".inlineform .go").click()
    time.sleep(0.8)
    assert "已确认" in latest_toast(), f"提交成功应提示，实际 toast={latest_toast()!r}"
    # 列表刷新后该行状态变 ack，操作列不再显示 open 动作按钮
    status_txt = driver.find_element(By.CSS_SELECTOR, "#riskbody tr .rstatus").text
    assert "ack" in status_txt

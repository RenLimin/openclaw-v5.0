"""I-01: ONES 连接器 — Playwright 统一浏览器自动化。

对齐 DESIGN-DETAIL-INTEGRATION-v2.1.md §6.1。
替代旧的 osascript 方案（ones_adapter.py → deprecated）。
"""
from __future__ import annotations

import csv
import logging
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..base import BaseConnector, ConnectorRegistry
from .local_import_connector import LocalImportConnector
from ..adapters.browser_adapter import (
    BrowserAdapter, login_iam, ensure_logged_in, ONES_BASE,
)

logger = logging.getLogger(__name__)

DOWNLOAD_DIR = Path.home() / ".openclaw" / "data" / "ones_exports"

# 专用实例端口：与 registry `browser-isolated-chrome` 及 ensure_chrome.py 一致（9333）。
# 历史错值 9222 会导致「连不上专用实例 → 静默另起浏览器」，复用失效（2026-11-23 修）。
CDP_URL = os.environ.get("ONES_CDP_URL", "http://127.0.0.1:9333")


def _ensure_chrome_script() -> Optional[Path]:
    """定位权威启动器（以 AGENTS.md 为锚点找 workspace 根，兼容 sandbox 副本层级）。"""
    here = Path(__file__).resolve()
    for base in here.parents:
        if (base / "AGENTS.md").exists():
            cand = base / "L2-infra" / "components" / "browser-automation" / "scripts" / "ensure_chrome.py"
            return cand if cand.is_file() else None
    return None


def ensure_dedicated_instance() -> bool:
    """确保 OA/ONES 专用 Chrome 实例可用（幂等，已跑则复用）。

    被触发即可用：不再要求调用方自己拼 Chrome 命令行（缺口 2026-11-23）。
    失败返回 False，由调用方显式失败——**不得静默另起浏览器**。
    """
    script = _ensure_chrome_script()
    if script is None:
        logger.error("未找到 ensure_chrome.py（专用实例启动器）")
        return False
    py = sys.executable or "python3"
    try:
        proc = subprocess.run(
            [py, str(script), "ensure"],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        logger.error("ensure_chrome.py 超时")
        return False
    if proc.returncode != 0:
        logger.error(f"ensure_chrome.py 失败: {(proc.stderr or proc.stdout).strip()}")
        return False
    return True

# view_id 来自筛选器库稳定 href（2026-12-06 实测枚举）。
# 历史 tab_index 已漂移：tab_index=8 实际是「全部工作项」11 列任务表，
# 曾把 POC 误导成全量任务并删空缓存，故改为按 view_id 直接导航 + 列校验。
FILTERS = {
    "sign": {
        "label": "2026周报-签约项目统计",
        "view_id": "5wY9X4m8",
        "tab_index": 7,
        "output_csv": "2026周报-签约项目统计.csv",
        "require_header": "BI-履约ID",
        "min_cols": 30,
    },
    "poc": {
        "label": "2026周报-POC&提前实施统计",
        "view_id": "KxnjPRY7",
        "tab_index": 8,
        "output_csv": "2026周报-POC&提前实施统计.csv",
        "require_header": "BI履约ID",
        "min_cols": 30,
    },
    "abnormal": {
        "label": "2026-签约项目异常处置",
        "view_id": "NWPaa48w",
        "tab_index": 9,
        "output_csv": "2026-签约项目异常处置.csv",
        "require_header": "BI-履约ID",
        "min_cols": 30,
    },
}


def validate_export_header(header: list, cfg: dict) -> Optional[str]:
    """校验导出 CSV 表头是否符合目标筛选器。返回错误描述，None=通过。

    防 2026-12-06 事故：导出弹窗默认模板仅 11 个通用任务字段，
    模板被重置时会下成全量任务表并可能删空正确缓存。
    """
    if len(header) < cfg.get("min_cols", 30):
        return (f"导出列数异常 {len(header)}<{cfg.get('min_cols',30)}，"
                f"疑似默认任务模板")
    req = cfg.get("require_header")
    if req and req not in header:
        return f"导出缺必需列 {req!r}（表头前6 {header[:6]}），疑似视图/模板错误"
    return None


@ConnectorRegistry.register
class OnesConnector(BaseConnector):
    """I-01: ONES 连接器 — 浏览器自动化 + 本机导入降级。"""

    name = "ones"
    data_source = "ONES 项目管理"
    target_modules = ["project_management", "delivery_report"]
    auth_type = "browser_cookie"
    default_frequency = "manual"

    def authenticate(self) -> bool:
        return ensure_logged_in()

    def fetch(self, filter_name: str = "sign", month: str = "",
              use_cache: bool = True, file_path: str = "",
              **params) -> List[Dict[str, Any]]:
        """获取 ONES 数据。

        优先级：本机文件 > 缓存 CSV > 浏览器自动化
        """
        # 1. 本机文件
        if file_path and Path(file_path).exists():
            lc = LocalImportConnector(db_path=self.db_path)
            return lc.fetch(file_path=file_path)

        # 2. 缓存 CSV
        if use_cache:
            csv_path = self._find_cached_csv(filter_name, month)
            if csv_path:
                logger.info(f"使用缓存: {csv_path}")
                return self._read_csv(csv_path)

        # 3. 浏览器自动化
        if not self.authenticate():
            raise RuntimeError("Cookie 过期，请先调用 login_iam() 登录")

        result = self._export_via_browser(filter_name, month)
        if result:
            return result

        raise RuntimeError(f"ONES {filter_name} {month} 数据不可用")

    def normalize(self, raw: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """ONES CSV → 标准字段格式"""
        normalized = []
        for row in raw:
            # 提取标准字段，但是保留所有原始数据
            normalized_data = {}
            normalized_data['履约项异常/变更类型'] = row.get('履约项异常/变更备注')
            for key in [
                "BI履约ID", "销售合同编号", "合同名称", "所属产线", 
                "状态", "负责人", "事业部（区域）"
            ]:
                if key in row:
                    normalized_data[key.replace('BI-', '')] = row.get(key)
            record = {
                "source_id": str(row.get("BI履约ID", row.get("BI-履约ID", ""))),
                "source_data": row,
                "normalized_data": normalized_data,
                "target_module": "delivery_report",
                "target_table": "dr_sheet_row",
            }
            normalized.append(record)
        return normalized

    # ─── 内部方法 ───

    def _find_cached_csv(self, filter_name: str, month: str) -> Optional[Path]:
        """查找缓存 CSV"""
        if filter_name not in FILTERS:
            return None
        base = DOWNLOAD_DIR
        filter_config = FILTERS[filter_name]
        output_csv = filter_config["output_csv"]
        
        # 优先匹配带月份前缀的文件
        month_prefix = filter_config.get("month_prefix", True)
        if month_prefix:
            # 如果 output_csv 已经包含月份相关前缀，只需要补月份到最前面
            if output_csv.startswith("2026"):
                # output_csv 已经有 2026，替换年份月份
                # e.g. "2026周报-签约项目统计.csv" → "{month}周报-签约项目统计.csv"
                output_csv = f"{month}{output_csv[4:]}"
            else:
                # 正常添加月份前缀
                if filter_name == 'abnormal':
                    output_csv = f"{month}-{output_csv}"
                else:
                    output_csv = f"{month}{output_csv}"
        
        month_file = base / output_csv
        if month_file.exists():
            return month_file
        
        # 通用名回退：找不带月份的
        if filter_name == 'abnormal' and (output_csv.endswith('-异常处置.csv')):
            generic = base / '异常处置.csv'
            if generic.exists():
                return generic
        
        generic = base / FILTERS[filter_name]['output_csv']
        if generic.exists():
            return generic
        
        # 回退到简化文件名
        if filter_name == 'abnormal':
            simple_generic = base / '异常处置.csv'
            if simple_generic.exists():
                return simple_generic
        
        return None

    def _read_csv(self, path: Path) -> List[Dict[str, Any]]:
        """读取 CSV"""
        import datetime
        with open(path, newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            rows = []
            for row in reader:
                for k, v in row.items():
                    # 将 "YYYY-MM-DD 00:00:00" 转换为 datetime
                    if isinstance(v, str) and len(v) == 19 and v.endswith(' 00:00:00'):
                        try:
                            dt = datetime.datetime.strptime(v, "%Y-%m-%d %H:%M:%S")
                            row[k] = dt
                        except:
                            pass
                rows.append({k: row.get(k, "") for k in reader.fieldnames})
            return rows

    def _export_via_browser(self, filter_name: str, month: str) -> Optional[List[Dict[str, Any]]]:
        """通过 Playwright 浏览器自动化导出（按稳定 view_id 导航 + 列校验，防毁缓存）。"""
        if filter_name not in FILTERS:
            logger.error(f"未知筛选器: {filter_name}")
            return None

        cfg = FILTERS[filter_name]
        output_csv = cfg["output_csv"]
        view_id = cfg.get("view_id")

        try:
            if not ensure_dedicated_instance():
                return None
            adapter = BrowserAdapter(headless=False)
            adapter.launch(cdp_url=CDP_URL)
            adapter.ones_ensure_tab()
            time.sleep(3)

            if view_id:
                if not adapter.ones_open_filter_view(view_id):
                    logger.error(f"未能打开筛选器视图 {view_id}")
                    return None
            else:
                adapter.ones_click_filter_tab(label=cfg["label"],
                                              tab_index=cfg.get("tab_index", -1))
            time.sleep(3)

            adapter.ones_click_reset()
            time.sleep(10)
            adapter.ones_click_more_menu()
            adapter.ones_click_export_item()
            time.sleep(3)

            DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
            cached = DOWNLOAD_DIR / output_csv
            tmp = cached.with_suffix(cached.suffix + ".part")
            tmp.unlink(missing_ok=True)
            with adapter._page.expect_download(timeout=600000) as di:
                adapter.ones_click_confirm()
                download = di.value
            download.save_as(tmp)

            # 列结构校验：导出弹窗默认模板仅 11 个通用任务字段，一旦模板被重置
            # 会下成全量任务表（2026-12-06 事故），硬性拦截、绝不覆盖好缓存。
            with open(tmp, encoding="utf-8-sig", newline="") as f:
                header = next(csv.reader(f), [])
            err = validate_export_header(header, cfg)
            if err:
                logger.error(f"{err}，已拒绝并保留原缓存：{output_csv}")
                tmp.unlink(missing_ok=True)
                return None

            tmp.replace(cached)
            logger.info(f"导出成功并通过列校验: {cached} ({cached.stat().st_size:,} bytes, {len(header)} 列)")
            return self._read_csv(cached)
        except Exception as e:
            logger.error(f"浏览器自动化导出失败: {e}")
            return None

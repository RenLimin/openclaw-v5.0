"""路径解析 — 统一管理所有外部数据源与输出路径。"""

from pathlib import Path
import os
import re

# ─── 组件根目录 ───
COMPONENT_DIR = Path(__file__).resolve().parent.parent.parent.parent
CONFIG_DIR = COMPONENT_DIR / "config"
DATA_DIR = COMPONENT_DIR / "data"
OUTPUT_DIR = COMPONENT_DIR / "output"

DB_PATH = Path(os.environ.get("BDMS_DB", DATA_DIR / "bdms.db"))


def ensure_dirs() -> None:
    """确保必要目录存在。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


# ─── 外部数据源 ───

# 本机专属目录根：优先环境变量覆盖，回退 Path.home()（2026-12-31 P2 可移植性整改，M5 同口径）
def _home_root(env_var: str, rel: str) -> Path:
    """按 env_var 覆盖 → Path.home()/rel 回退解析本机专属根。"""
    return Path(os.environ.get(env_var) or (Path.home() / rel))


def team_report_root() -> Path:
    """业务报表根（Bangcle Workspace/01. Management），支持 env BDMS_TEAM_REPORT_ROOT 覆盖。"""
    return _home_root("BDMS_TEAM_REPORT_ROOT", "Bangcle Workspace/01. Management")


def ones_dir() -> Path:
    """ONES 导出目录（签约/POC/异常 CSV）。"""
    return _home_root("BDMS_ONES_DIR", ".openclaw/data/ones_exports")


def oa_exports_dir() -> Path:
    """OA/ONES 原始导出目录。"""
    return _home_root("BDMS_OA_EXPORTS_DIR", ".openclaw/data/oa_exports")


def reports_dir() -> Path:
    """生成的交付月报目录。"""
    return _home_root("BDMS_REPORTS_DIR", ".openclaw/data/reports")


# 团队报告根目录（按年度 + 按月分目录，含确收对比表）。
# 2026 目录名为「2026团队报告」，2025 为「2025 团队报告」（含空格），
# 2024 为「2024 团队报告」。历史财报跨年后仍按原年度目录存放。
_TEAM_REPORT_DIRS = {
    2026: "2026/2026团队报告",
    2025: "2025/2025 团队报告",
    2024: "2024/2024 团队报告",
}


def team_report_dir(year: int | None = None) -> Path:
    """团队报告根目录（按月分目录，含确收对比表）。

    year=None 时返回 2026（现役默认，兼容既有调用方）。
    """
    if year is None:
        year = 2026
    rel = _TEAM_REPORT_DIRS.get(year)
    if rel is None:
        # 未知年份：按当年目录名约定推断
        rel = f"{year}/{year}团队报告"
    return team_report_root() / rel


def month_dir(month: str, year: int | None = None) -> Path:
    """指定月份的团队报告目录（year=None 时按 month 前 4 位推导）。"""
    if year is None:
        try:
            year = int(str(month)[:4])
        except (ValueError, TypeError):
            year = 2026
    return team_report_dir(year) / str(month)


# ─── ONES 数据文件解析 ───

def find_ones_file(month: str, kind: str) -> Path | None:
    """查找 ONES 数据文件。

    优先级：
    1. 精确匹配 {YYYYMM}周报-{kind}.csv
    2. 月份回退：搜索前N个月的正确文件（YYYYMM周报-xxx.csv）
    3. 最后回退到通用文件名
    """
    year_prefix = month[:4]
    month_num = int(month[4:6])
    base = ones_dir()

    # 1. 精确匹配当月文件
    month_patterns = {
        "sign": f"{month}周报-签约项目统计.csv",
        "poc": f"{month}周报-POC&提前实施统计.csv",
        "exception": f"{month}-签约项目异常处置.csv",
    }
    p = base / month_patterns.get(kind, "")
    if p.exists():
        return p

    # 2. 月份回退：搜索前N个月的正确文件
    fb_templates = {
        "sign": f"{year_prefix}" + "{mm}" + "周报-签约项目统计.csv",
        "poc": f"{year_prefix}" + "{mm}" + "周报-POC&提前实施统计.csv",
        "exception": f"{year_prefix}" + "{mm}" + "-签约项目异常处置.csv",
    }
    tmpl = fb_templates.get(kind)
    if tmpl:
        for offset in range(1, 12):
            prev_num = month_num - offset
            if prev_num <= 0:
                break
            prev_mm = str(prev_num).zfill(2)
            candidate = base / tmpl.format(mm=prev_mm)
            if candidate.exists():
                return candidate

    # 3. 最后回退到通用文件名
    fallback_names = {
        "sign": "签约项目统计.csv",
        "poc": "poc_提前实施.csv",
        "exception": "异常处置.csv",
    }
    fallback = fallback_names.get(kind)
    if fallback:
        p = base / fallback
        if p.exists():
            return p

    return None


def find_revenue_source(month: str) -> Path | None:
    """查找确收对比表（差异分析 xlsx）。

    布局差异：
    - 2026/2025：月份子目录（2026/2026团队报告/<YYYYMM>/，2025/2025 团队报告/<YYYYMM>/）
    - 2024：年度目录**根**（无月份子目录），文件为累计表
      「2024年预计确收&实际确收对比表202401-0731-0808 - 差异分析 v1.1.xlsx」
      （文件名含覆盖区间 YYYYMM-YYYYMM 或 YYYYMM-DDMM-DDMM）
    优先查找当月目录，若不存在则回退到前一月份目录。
    """
    try:
        year = int(str(month)[:4])
        month_int = int(str(month))
    except (ValueError, TypeError):
        year, month_int = 2026, 0

    # 1. 2024 及更早：年度目录根累计表布局
    if year <= 2024:
        d = team_report_dir(year)
        if d.exists():
            candidates = [p for p in d.glob("*确收*对比表*.xlsx")
                          if not p.name.startswith("~$")]
            if candidates:
                return _pick_cumulative(candidates, month_int)

    # 2. 当月目录（按 month 年份定位历史目录，2025 财报在「2025 团队报告」）
    d = month_dir(month)
    if d.exists():
        for p in sorted(d.glob("*确收*对比表*.xlsx")):
            if p.name.startswith("~$"):
                continue
            return p
        for p in sorted(d.glob("*确收*.xlsx")):
            if p.name.startswith("~$"):
                continue
            return p

    # 3. 回退：按月份降序查找最近的确收源文件
    try:
        for offset in range(1, 3):
            prev_month = str(month_int - offset).zfill(6)
            prev_dir = month_dir(prev_month)
            if not prev_dir.exists():
                continue
            for p in sorted(prev_dir.glob("*确收*对比表*.xlsx")):
                if p.name.startswith("~$"):
                    continue
                return p
            for p in sorted(prev_dir.glob("*确收*.xlsx")):
                if p.name.startswith("~$"):
                    continue
                return p
    except ValueError:
        pass

    return None


def _pick_cumulative(candidates: list, month_int: int) -> Path | None:
    """从累计表候选中选覆盖 month 且截止最贴近该月末的一张。

    文件名形如「2024年预计确收&实际确收对比表202401-0731-0808 - 差异分析 v1.1.xlsx」、
    「...202401-1130-1206 - 差异分析v20241231.xlsx」、跨年「...202401-1231-0121 - 差异分析 v1.1.xlsx」。
    语义：起始 YYYYMM，随后「DDMM」或「MM」+「DDMM」为统计截止日期；第二段月份小于
    第一段月份即跨年（截止在次年）。另支持文件名内版本号 vYYYYMMDD 区分同截止多版。

    选择规则：绝对截止 >= 目标月末 的候选中，取截止最早者（最贴近当月快照）；
    同截止取版本最新。
    """
    import calendar as _cal
    target_year, target_month = month_int // 100, month_int % 100
    target_eom = _cal.monthrange(target_year, target_month)[1]
    target_abs = (target_year, target_month, target_eom)

    parsed = []  # (end_abs, version, path)
    for p in candidates:
        m = re.search(r"(\d{6})-(\d{2,4})(?:-(\d{4}))?", p.name)
        if not m:
            continue
        start_ym = int(m.group(1))
        start_year, start_month = start_ym // 100, start_ym % 100
        seg1 = m.group(2)      # MM 或 DDMM
        seg2 = m.group(3)      # DDMM（截止）
        first_month = int(seg1[:2])
        second_month = int(seg2[:2]) if seg2 else first_month
        second_day = int(seg2[2:4]) if seg2 else 1
        # 跨年判定：第二段月份 < 第一段月份（如 1231-0121：12 月 -> 次年 1 月）
        end_year = start_year + (1 if second_month < first_month else 0)
        end_abs = (end_year, second_month, second_day)
        # 版本号 vYYYYMMDD（可选）
        vm = re.search(r"v(\d{8})", p.name)
        version = int(vm.group(1)) if vm else 0
        parsed.append((end_abs, version, p))

    covering = [(e, v, p) for (e, v, p) in parsed if e >= target_abs]
    if not covering:
        return None
    # 截止最早 -> 版本最新
    covering.sort(key=lambda t: (t[0], -t[1]))
    return covering[0][2]


def output_dir() -> Path:
    """输出目录（wecom 导出等中间产物）。"""
    ensure_dirs()
    return OUTPUT_DIR


def output_path(filename: str) -> Path:
    """输出文件路径。"""
    ensure_dirs()
    return OUTPUT_DIR / filename

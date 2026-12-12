"""构建 202606 确收黄金对账夹具（脱敏，可复现）。

为什么需要：tests/test_revenue_projector.py 是「宽表→语义表」黄金对账，
原本直接读活库 data/bdms.db + data/revenue.db。2026-12-10 全量 reload 后
活库前进到 202610、且台账 sheet（月度/履约汇总记录）未再摄入，活库基准
漂移导致 3 个用例恒红。黄金门禁的基准必须不可变，故冻结 202606 快照。

脱敏口径（owner 2026-12-11 拍板 B 方案）：
  - 数值 / 日期 / 期间 / 空值：原样保留（对账只校验相等与数值精度）。
  - 两张合同主表（预算执行表、计划确收底稿）的所有「文本列」：全局稳定
    令牌化（同一原文→同一 token，跨两表/跨字段共享命名空间，保注入性，
    宽表↔投影语义表的相等关系不丢）。覆盖客户名、最终用户、合同号、
    履约/项目 ID、项目名/产品名、备注、验收/付款/定价条款等商业敏感文本。
  - 台账两页（月度/履约汇总记录）：仅汇总数字 + 业务类别枚举（如「预算完成」），
    无客户/合同标识，原样保留。
  - 语义黄金表 plan_draft/monthly_summary/performance_summary 不拷贝原库，
    而是用 RevenueSemanticProjector 从「脱敏后宽表」重新投影生成 → 宽表与
    语义表单一变换源，必然逐列自洽。

源快照（owner 全量 reload 前手动备份，未入库）：
  archive/backup_20261210_112816_pre_prod_reload/bdms.db
对应黄金：plan_draft 36397(202606) / monthly_summary 264 / performance_summary 125。

产物：tests/fixtures/golden_202606.db.gz（.gz 不命中 .gitignore 的 *.db）。
用法：python tests/fixtures/build_golden_202606.py [源宽表库]
"""
from __future__ import annotations

import gzip
import json
import shutil
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMPONENT = HERE.parents[1]
sys.path.insert(0, str(COMPONENT / "src"))

DEFAULT_SRC_WIDE = (COMPONENT / "archive" / "backup_20261210_112816_pre_prod_reload"
                    / "bdms.db")
OUT_DB = HERE / "golden_202606.db"
OUT_GZ = HERE / "golden_202606.db.gz"
PERIOD = "202606"
SHEET_BUDGET = "预算执行表"
SHEET_DRAFT = "计划确收底稿"
LEDGER_SHEETS = ("月度汇总记录", "履约汇总记录")

# 预算执行表需令牌化的宽表字母/扩展键（映射到 BUDGET_TEXT_FIELDS 的文本位）
BUDGET_TEXT_KEYS = [
    "B", "C", "E", "F", "G",          # 合同号/签约主体/履约ID/履约明细
    "M", "N", "O",                     # plan_start/end/done（文本日期，一并令牌化）
    "AR", "AS",                        # disappear_note / rebuild_perf
    "C_calib", "customer", "end_user", # 202606 扩展键
]
# 202606 原始布局独有扩展列（实测含合同号/客户名的自由文本）：
#   AV 绩效说明、BZ 消失说明、CM/CN 重拆、BP 预算趋势、CI 交付过程备注、
#   BJ/BR 其他备注。任何含「敏感形态」的字符串都兜底令牌化。
BUDGET_SENSITIVE_FALLBACK_KEYS = [
    "AV", "BZ", "CM", "CN", "BP", "CI", "BJ", "BR",
]
# A=category、H=rev_method 为稳定枚举，保留可读性，不脱敏。
# 计划确收底稿：所有投影到文本字段的字母位全脱敏（DRAFT_TEXT_FIELDS 对应）
DRAFT_TEXT_KEYS = [
    "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M",
    "N", "O", "Q", "R", "S", "U", "V", "W", "X", "Y", "Z", "AA",
    "AB", "AC", "AD", "AE", "AF", "AG", "AH", "AI", "AJ", "AS",
]


class Tokenizer:
    """全局稳定令牌化：同一字符串值→同一 token（跨表/跨字段共享）。"""

    def __init__(self) -> None:
        self.map: dict[str, str] = {}

    def tok(self, value) -> str:
        if value is None:
            return None  # type: ignore[return-value]
        s = value if isinstance(value, str) else str(value)
        if s not in self.map:
            self.map[s] = f"T{len(self.map) + 1:06d}"
        return self.map[s]


def _looks_sensitive(v) -> bool:
    """兜底判据：非空字符串且不是「纯数字/纯日期/纯期间/短枚举」→ 视为敏感文本。"""
    if v is None:
        return False
    if not isinstance(v, str):
        return False
    s = v.strip()
    if not s:
        return False
    # 纯数字、YYYYMM、YYYY-MM-DD、小数 → 非敏感
    if s.replace(".", "").replace("-", "").isdigit():
        return False
    # 已知稳定业务枚举/单位，保留可读性
    if s in ("时点法", "递延", "合同消失", "本年度正常可确收", "未来可确收",
             "已下单但无法交付", "已交付但无法确收", "已归档但未下单",
             "提前", "滞后", "正常", "新增", "减少", "无", "个", "元",
             "次", "年", "月", "项", "套", "台", "人"):
        return False
    return True


def anonymize(data: str, keys: list[str], tz: Tokenizer,
              fallback_keys: list[str] | None = None) -> str:
    d = json.loads(data)
    for k in keys:
        if k in d and d[k] is not None and not (isinstance(d[k], str) and not d[k].strip()):
            d[k] = tz.tok(d[k])
    for k in fallback_keys or []:
        if k in d and _looks_sensitive(d[k]):
            d[k] = tz.tok(d[k])
    return json.dumps(d, ensure_ascii=False)


def main(src_wide: Path = DEFAULT_SRC_WIDE) -> None:
    if not src_wide.exists():
        sys.exit(f"源宽表快照缺失：{src_wide}")
    if OUT_DB.exists():
        OUT_DB.unlink()

    sb = sqlite3.connect(f"file:{src_wide}?mode=ro", uri=True)
    o = sqlite3.connect(OUT_DB)
    tz = Tokenizer()
    try:
        o.execute(
            "CREATE TABLE rr_sheet_row ("
            "period TEXT, sheet TEXT, row_index INTEGER, contract_no TEXT, "
            "archive_month TEXT, data TEXT)"
        )
        plan = {SHEET_BUDGET: BUDGET_TEXT_KEYS, SHEET_DRAFT: DRAFT_TEXT_KEYS}
        for sheet in (SHEET_BUDGET, SHEET_DRAFT, *LEDGER_SHEETS):
            rows = sb.execute(
                "SELECT period,sheet,row_index,contract_no,archive_month,data "
                "FROM rr_sheet_row WHERE period=? AND sheet=? ORDER BY row_index",
                (PERIOD, sheet),
            ).fetchall()
            keys = plan.get(sheet)
            fkeys = (BUDGET_SENSITIVE_FALLBACK_KEYS
                     if sheet == SHEET_BUDGET else None)
            out_rows = []
            for period, sh, ri, cno, am, data in rows:
                if keys:
                    data = anonymize(data, keys, tz, fkeys)
                    # 顶层冗余列同步令牌化，保持与 data 内合同号一致
                    cno = tz.tok(cno) if cno is not None else None
                out_rows.append((period, sh, ri, cno, am, data))
            o.executemany("INSERT INTO rr_sheet_row VALUES (?,?,?,?,?,?)", out_rows)
            print(f"{sheet}: {len(out_rows)} 行"
                  f"{'（已脱敏）' if keys else '（台账原样）'}")
        o.commit()
    finally:
        sb.close(); o.close()

    # 用脱敏宽表重新投影生成语义黄金表（单一变换源，保证逐列自洽）
    from bdms.modules.revenue.projector import RevenueSemanticProjector
    proj = RevenueSemanticProjector(wide_db=OUT_DB, semantic_db=OUT_DB)
    d = proj.project_draft(PERIOD)
    m = proj.project_monthly_summary(PERIOD)
    p = proj.project_performance_summary(PERIOD)
    print(f"投影黄金：plan_draft={d['rows']} "
          f"monthly={m['rows']} performance={p['rows']}")
    assert d["rows"] == 36397 and m["rows"] == 264 and p["rows"] == 125, \
        "脱敏后投影行数偏离黄金，禁止出夹具"

    with open(OUT_DB, "rb") as fi, gzip.open(OUT_GZ, "wb", compresslevel=9) as fo:
        shutil.copyfileobj(fi, fo)
    print(f"脱敏文本令牌种类：{len(tz.map)}")
    print(f"产物：{OUT_GZ.relative_to(COMPONENT)} "
          f"({OUT_GZ.stat().st_size / 1024 / 1024:.1f} MB)")
    OUT_DB.unlink()


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SRC_WIDE)

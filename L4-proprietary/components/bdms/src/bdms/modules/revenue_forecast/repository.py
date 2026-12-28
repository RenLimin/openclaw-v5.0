"""repository — revenue_forecast 持久化层（Phase 3）。

严格按 DESIGN-DETAIL-REVENUE-FORECAST-v1.0 §4 DDL，四张表：
  forecast_period / forecast_line / forecast_monthly / forecast_totals。

职责边界：
  - 只做持久化与查询；不读 Excel、不调 engine、不造新数据结构；
  - 输入为 report_parser.ObligationRow 列表与 engine.ForecastResult；
  - 可注入 sqlite3 连接或 db path（含 :memory:）以便测试，不引连接池/第三方依赖。

事务语义：
  - save_result 全程单事务（SQLite autocommit DML 包在 BEGIN..COMMIT 内）；
  - 版本切换：同事务旧 is_current=0 → 新 period is_current=1，历史版本数据保留；
  - 同期重算：同事务 DELETE 该 period 的 line/monthly/totals 后重插，幂等无重复。
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Optional, Sequence, Union

from .engine import ForecastResult
from .report_parser import ObligationRow

# ─── 常量 ───

BASIS_LOCKED = "locked"
BASIS_DYNAMIC_DUE = "dynamic_due"
BASIS_PIPELINE = "pipeline"
BASIS_VALUES = (BASIS_LOCKED, BASIS_DYNAMIC_DUE, BASIS_PIPELINE)

PIPELINE_MONTH_KEY = "pipeline"   # pipeline 桶在 forecast_monthly 中的 month 值
DEFAULT_SOURCE = "report"         # forecast_line.source，Part B 预留 report|ones

MONTH_KEYS = tuple(f"{m:02d}" for m in range(1, 13))


# ─── DDL（与 DETAIL §4 逐表对齐）───

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS forecast_period (
    period TEXT PRIMARY KEY, forecast_year INTEGER NOT NULL,
    source_file TEXT NOT NULL, is_current INTEGER NOT NULL DEFAULT 0,
    locked_total REAL NOT NULL, dynamic_total REAL NOT NULL,
    actual_ytd REAL NOT NULL, line_count INTEGER NOT NULL, created_at TEXT NOT NULL,
    last_predicted_at TEXT
);
CREATE TABLE IF NOT EXISTS forecast_line (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL, obligation_id TEXT NOT NULL,
    budget_id TEXT, contract_no TEXT, contract_name TEXT, customer TEXT, end_user TEXT,
    category_group TEXT NOT NULL, revenue_method TEXT,
    locked_year REAL NOT NULL, actual_ytd REAL NOT NULL,
    raw_due TEXT, due_date TEXT, dyn_category TEXT NOT NULL,
    amount_future REAL NOT NULL, dyn_in_plan INTEGER NOT NULL, dyn_counted REAL NOT NULL,
    source TEXT NOT NULL DEFAULT 'report',
    bi_obligation_id TEXT, product_code TEXT, archive_month TEXT,
    match_key TEXT, match_status TEXT, dyn_month INTEGER,
    confidence TEXT, basis TEXT, human_review TEXT,
    -- source 隔离 + 一条义务拆多月（时段法）不撞约束
    UNIQUE(period, source, obligation_id, dyn_month)
);
CREATE INDEX IF NOT EXISTS idx_fl_cat ON forecast_line(period, dyn_category);
CREATE INDEX IF NOT EXISTS idx_fl_source ON forecast_line(period, source);
CREATE INDEX IF NOT EXISTS idx_fl_contract ON forecast_line(period, contract_no);
CREATE TABLE IF NOT EXISTS forecast_monthly (
    period TEXT NOT NULL, basis TEXT NOT NULL,
    month TEXT NOT NULL, category_group TEXT NOT NULL DEFAULT 'all',
    amount REAL NOT NULL,
    PRIMARY KEY(period, basis, month, category_group)
);
CREATE TABLE IF NOT EXISTS forecast_line_note (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source TEXT NOT NULL,
    obligation_id TEXT NOT NULL,
    note TEXT,
    created_by TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(period, source, obligation_id)
);
CREATE TABLE IF NOT EXISTS forecast_suggestion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source TEXT NOT NULL,
    obligation_id TEXT NOT NULL,
    suggestion TEXT,
    reason TEXT,
    action TEXT,
    status TEXT NOT NULL DEFAULT 'suggested',
    created_at TEXT NOT NULL,
    UNIQUE(period, source, obligation_id)
);
CREATE TABLE IF NOT EXISTS forecast_verdict (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source TEXT NOT NULL,
    obligation_id TEXT NOT NULL,
    contract_no TEXT,
    verdict TEXT,
    review_date TEXT,
    reviewer TEXT,
    note TEXT,
    counted INTEGER NOT NULL DEFAULT 1,
    verdict_status TEXT NOT NULL DEFAULT 'active',
    basis_snapshot TEXT,
    stale_reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(period, source, obligation_id)
);
CREATE TABLE IF NOT EXISTS forecast_summary_expect (
    period TEXT PRIMARY KEY,
    expect_new REAL NOT NULL DEFAULT 0,
    expect_defer REAL NOT NULL DEFAULT 0,
    expect_total REAL NOT NULL DEFAULT 0,
    source_row_count INTEGER NOT NULL DEFAULT 0,
    source_sheet TEXT NOT NULL DEFAULT '汇总',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS forecast_totals (
    period TEXT PRIMARY KEY, forecast_year INTEGER,
    locked_total REAL, locked_by_group_json TEXT,
    dynamic_total REAL, dynamic_by_group_json TEXT,
    dynamic_pipeline REAL, actual_ytd REAL, gap REAL
);
-- 人工 Pipeline 决策（叠加层，绝不写 forecast_line：repredict 会 DELETE report 行重插）。
-- decision: scheduled（排定 scheduled_month 1..12）| keep_pipeline（留待未排定）| excluded（剔除本年）
CREATE TABLE IF NOT EXISTS forecast_pipeline_decision (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'report',
    obligation_id TEXT NOT NULL,
    decision TEXT NOT NULL,
    scheduled_month INTEGER,
    confidence TEXT,
    reviewer TEXT,
    review_date TEXT,
    note TEXT,
    verdict_status TEXT NOT NULL DEFAULT 'active',
    stale_reason TEXT NOT NULL DEFAULT '',
    basis_snapshot TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE(period, source, obligation_id)
);
CREATE INDEX IF NOT EXISTS idx_fpd_period ON forecast_pipeline_decision(period, source);

-- 履约义务确收公式实例（DESIGN-FORECAST-SOURCETRACE-RECOGFORMULA-v1.0 §2）
-- 一行 = 一个合同/履约义务在某账期的确收公式派生（只读引用财报，不复制原始数据）
CREATE TABLE IF NOT EXISTS revenue_recognition_rule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    contract_no TEXT,
    perf_id TEXT NOT NULL,
    category_group TEXT,
    method TEXT,
    formula_type TEXT NOT NULL,           -- point | over_time_straight
    amount_contract REAL NOT NULL,        -- R 义务合同额(I)
    prior_recognized REAL NOT NULL DEFAULT 0,  -- P 截止上年已确(J)
    ytd_recognized REAL NOT NULL DEFAULT 0,    -- AD 本年已确
    service_start TEXT,
    service_end TEXT,
    service_months INTEGER,               -- N
    monthly_amount REAL NOT NULL DEFAULT 0,    -- R/N
    formula_expr TEXT,
    calc_expected REAL NOT NULL DEFAULT 0,    -- 公式派生本年应确
    calc_actual REAL NOT NULL DEFAULT 0,      -- 财报 AD
    variance REAL NOT NULL DEFAULT 0,
    variance_flag INTEGER NOT NULL DEFAULT 0,
    variance_note TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(period, perf_id)
);
CREATE INDEX IF NOT EXISTS idx_rrr_period ON revenue_recognition_rule(period);
"""


class ForecastRepository:
    """双口径预估结果的 SQLite 仓储（仅持久化/查询）。

    构造：
        ForecastRepository(sqlite3_conn)   —— 调用方管理连接生命周期
        ForecastRepository("/path/x.db")   —— 仓储自建连接，close() 时关闭
        ForecastRepository(":memory:")
    """

    def __init__(self, conn_or_path: Union[sqlite3.Connection, str, Path]):
        if isinstance(conn_or_path, sqlite3.Connection):
            self._conn = conn_or_path
            self._owns_conn = False
        else:
            self._conn = sqlite3.connect(str(conn_or_path))
            self._owns_conn = True
        self._conn.row_factory = sqlite3.Row

    # ─── 生命周期 ───

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    def close(self) -> None:
        if self._owns_conn:
            self._conn.close()

    def __enter__(self) -> "ForecastRepository":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ─── Schema ───

    # supplement 扩展列（老库 ALTER 增量升级；新库已在 CREATE 内）
    # forecast_verdict 持续规则扩展列（老库幂等迁移）
    _VERDICT_COLS = (
        ("verdict_status", "TEXT NOT NULL DEFAULT 'active'"),
        ("basis_snapshot", "TEXT"),
        ("stale_reason", "TEXT"),
    )

    # forecast_period 扩展列（老库 ALTER 增量升级；新库已在 CREATE 内）
    # last_predicted_at：最近一次「预测/重新预测」落盘时刻，与 created_at（账期载入时刻）分离
    _PERIOD_COLS = (
        ("last_predicted_at", "TEXT"),
    )

    _SUPPLEMENT_COLS = (
        ("bi_obligation_id", "TEXT"), ("product_code", "TEXT"),
        ("archive_month", "TEXT"), ("match_key", "TEXT"),
        ("match_status", "TEXT"), ("dyn_month", "INTEGER"),
        ("confidence", "TEXT"), ("basis", "TEXT"),
        ("human_review", "TEXT"),
        ("report_plan_month", "TEXT"),
    )

    def ensure_schema(self) -> None:
        """建四张表 + 索引 + supplement 扩展列幂等迁移。"""
        self._conn.executescript(_SCHEMA_SQL)
        existing = {r[1] for r in self._conn.execute(
            "PRAGMA table_info(forecast_line)")}
        for col, decl in self._SUPPLEMENT_COLS:
            if col not in existing:
                self._conn.execute(
                    f"ALTER TABLE forecast_line ADD COLUMN {col} {decl}")
        pcols = {r[1] for r in self._conn.execute(
            "PRAGMA table_info(forecast_period)")}
        for col, decl in self._PERIOD_COLS:
            if col not in pcols:
                self._conn.execute(
                    f"ALTER TABLE forecast_period ADD COLUMN {col} {decl}")
        vcols = {r[1] for r in self._conn.execute(
            "PRAGMA table_info(forecast_verdict)")}
        for col, decl in self._VERDICT_COLS:
            if col not in vcols:
                self._conn.execute(
                    f"ALTER TABLE forecast_verdict ADD COLUMN {col} {decl}")
        # 老库 UNIQUE(period,obligation_id) 与 supplement 拆多月冲突；生产库已为
        # 新约束（period,source,obligation_id,dyn_month），此处仅对缺失索引的库补
        # 一个 source 范围索引，不重建表（重建风险大且生产已是目标态）。
        self._conn.commit()

    # ─── 写入 ───
    # ─── 确收公式落盘（§2）───

    def save_recognition_rules(self, period: str, rows: Sequence[dict]) -> dict:
        """同期重建 revenue_recognition_rule（幂等，调用方事务内调用）。

        rows：recognition_rule.build_rules 产物。返回 {deleted, inserted, flagged}。
        同 perf_id 去重保留首条。
        """
        conn = self._conn
        deleted = conn.execute(
            "DELETE FROM revenue_recognition_rule WHERE period=?", (period,)
        ).rowcount
        seen: set = set()
        inserted = flagged = 0
        for r in rows:
            key = r.get("perf_id") or f"__no_pid__{r.get('contract_no','')}#{inserted}"
            if key in seen:
                continue
            seen.add(key)
            conn.execute(
                """INSERT INTO revenue_recognition_rule
                   (period, contract_no, perf_id, category_group, method, formula_type,
                    amount_contract, prior_recognized, ytd_recognized,
                    service_start, service_end, service_months, monthly_amount,
                    formula_expr, calc_expected, calc_actual, variance,
                    variance_flag, variance_note, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,
                           datetime('now','localtime'))""",
                (period, r.get("contract_no"), key, r.get("category_group"),
                 r.get("method"), r.get("formula_type"),
                 float(r.get("amount_contract") or 0.0),
                 float(r.get("prior_recognized") or 0.0),
                 float(r.get("ytd_recognized") or 0.0),
                 r.get("service_start") or None, r.get("service_end") or None,
                 r.get("service_months"), float(r.get("monthly_amount") or 0.0),
                 r.get("formula_expr"), float(r.get("calc_expected") or 0.0),
                 float(r.get("calc_actual") or 0.0), float(r.get("variance") or 0.0),
                 int(r.get("variance_flag") or 0), r.get("variance_note") or ""),
            )
            inserted += 1
            if int(r.get("variance_flag") or 0):
                flagged += 1
        return {"deleted": deleted, "inserted": inserted, "variance_flagged": flagged}

    def recognition_rule_reconcile(self, period: str) -> dict:
        """公式派生 Σcalc_expected 与财报 AD 对账（容差由派生行 variance_flag 承载）。"""
        row = self._conn.execute(
            """SELECT COUNT(*) AS n,
                      COALESCE(SUM(calc_expected),0) AS exp,
                      COALESCE(SUM(calc_actual),0) AS act,
                      COALESCE(SUM(variance_flag),0) AS flagged,
                      COALESCE(SUM(CASE WHEN formula_type='point' THEN 1 ELSE 0 END),0) AS n_point,
                      COALESCE(SUM(CASE WHEN formula_type='over_time_straight' THEN 1 ELSE 0 END),0) AS n_over
               FROM revenue_recognition_rule WHERE period=?""",
            (period,),
        ).fetchone()
        exp, act = float(row["exp"]), float(row["act"])
        return {
            "period": period, "row_count": row["n"],
            "n_point": row["n_point"], "n_over_time": row["n_over"],
            "sum_calc_expected": exp, "sum_calc_actual": act,
            "sum_variance": act - exp,
            "variance_flagged": row["flagged"],
        }

    def query_recognition_rules(self, period: str, only_flagged: bool = False,
                                page: int = 1, page_size: int = 50) -> dict:
        """公式实例明细分页（可只看超差异常行）。"""
        page = max(int(page), 1); page_size = max(int(page_size), 1)
        where = "period=?" + (" AND variance_flag=1" if only_flagged else "")
        params: list = [period]
        total = self._conn.execute(
            f"SELECT COUNT(*) AS c FROM revenue_recognition_rule WHERE {where}",
            params).fetchone()["c"]
        rows = self._conn.execute(
            f"SELECT * FROM revenue_recognition_rule WHERE {where} "
            f"ORDER BY variance_flag DESC, ABS(variance) DESC "
            f"LIMIT ? OFFSET ?",
            params + [page_size, (page - 1) * page_size],
        ).fetchall()
        return {"total": int(total), "items": [dict(r) for r in rows],
                "reconcile": self.recognition_rule_reconcile(period)}


    def save_result(
        self,
        period: str,
        rows: Sequence[ObligationRow],
        result: ForecastResult,
        source_file: str,
    ) -> None:
        """单事务写四表：版本切换 + 同期重建幂等。

        - 同事务先把全部 period 的 is_current 置 0，再 UPSERT 当前 period 为 1；
        - 当前 period 的 line/monthly/totals 先 DELETE 再重插，无重复行；
        - 其他 period 的明细数据原样保留。
        """
        if not period:
            raise ValueError("period 不能为空")
        conn = self._conn
        with conn:  # 单事务：成功 commit / 异常 rollback
            # 1) 版本切换：旧版本全部取消 current
            conn.execute("UPDATE forecast_period SET is_current = 0")

            # 2) period 行：存在则更新（保留 created_at），不存在则插入
            conn.execute(
                """
                INSERT INTO forecast_period
                    (period, forecast_year, source_file, is_current,
                     locked_total, dynamic_total, actual_ytd, line_count, created_at,
                     last_predicted_at)
                VALUES (?, ?, ?, 1, ?, ?, ?, ?, datetime('now','localtime'),
                     datetime('now','localtime'))
                ON CONFLICT(period) DO UPDATE SET
                    forecast_year = excluded.forecast_year,
                    source_file   = excluded.source_file,
                    is_current    = 1,
                    locked_total  = excluded.locked_total,
                    dynamic_total = excluded.dynamic_total,
                    actual_ytd    = excluded.actual_ytd,
                    line_count    = excluded.line_count
                """,
                (
                    period, result.forecast_year, source_file,
                    result.locked_total, result.dynamic_total,
                    result.actual_ytd_total, result.line_count,
                ),
            )

            # 3) 同期重算：只清理 report 明细（收窄 source，绝不误删 supplement）；
            #    monthly/totals 为 report 汇总口径，合并视图实时从 line 聚合 supplement。
            conn.execute(
                "DELETE FROM forecast_line WHERE period = ? AND source = 'report'",
                (period,))
            conn.execute("DELETE FROM forecast_monthly WHERE period = ?", (period,))
            conn.execute("DELETE FROM forecast_totals WHERE period = ?", (period,))

            conn.executemany(
                """
                INSERT INTO forecast_line
                    (period, obligation_id, budget_id, contract_no, contract_name,
                     customer, end_user, category_group, revenue_method,
                     locked_year, actual_ytd, raw_due, due_date, dyn_category,
                     amount_future, dyn_in_plan, dyn_counted, source,
                     report_plan_month)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        period, r.obligation_id, r.budget_id, r.contract_no,
                        r.contract_name, r.customer, r.end_user,
                        r.category_group, r.revenue_method,
                        r.locked_year, r.actual_ytd, r.raw_due, r.due_date,
                        r.dyn_category, r.amount_future,
                        1 if r.dyn_in_plan else 0, r.dyn_counted,
                        DEFAULT_SOURCE, getattr(r, 'report_plan_month', ''),
                    )
                    for r in rows
                ],
            )

            # 4) 逐月：locked / dynamic_due 各 12 行 + pipeline 桶 1 行（category_group='all'）
            monthly_rows = []
            for mk in MONTH_KEYS:
                monthly_rows.append(
                    (period, BASIS_LOCKED, mk, "all", result.locked_monthly[mk])
                )
                monthly_rows.append(
                    (period, BASIS_DYNAMIC_DUE, mk, "all",
                     result.dynamic_due_monthly[mk])
                )
            monthly_rows.append(
                (period, BASIS_PIPELINE, PIPELINE_MONTH_KEY, "all",
                 result.dynamic_pipeline)
            )
            conn.executemany(
                """
                INSERT INTO forecast_monthly (period, basis, month, category_group, amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                monthly_rows,
            )

            # 5) 汇总（by_group 以 JSON 落库）
            conn.execute(
                """
                INSERT INTO forecast_totals
                    (period, forecast_year, locked_total, locked_by_group_json,
                     dynamic_total, dynamic_by_group_json,
                     dynamic_pipeline, actual_ytd, gap)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    period, result.forecast_year, result.locked_total,
                    json.dumps(result.locked_by_group, ensure_ascii=False),
                    result.dynamic_total,
                    json.dumps(result.dynamic_by_group, ensure_ascii=False),
                    result.dynamic_pipeline, result.actual_ytd_total,
                    result.gap_dynamic_minus_locked,
                ),
            )

    SUPPLEMENT_SOURCE = "ones_supplement"
    ADJUST_SOURCE = "ones_adjust"

    def save_supplement_result(
        self,
        period: str,
        lines: Sequence,
    ) -> dict:
        """只写 source='ones_supplement' 明细，单事务 source 隔离，幂等。

        见 save_source_result(period, lines, self.SUPPLEMENT_SOURCE)。
        """
        return self.save_source_result(period, lines, self.SUPPLEMENT_SOURCE)

    def save_adjust_result(
        self,
        period: str,
        lines: Sequence,
    ) -> dict:
        """只写 source='ones_adjust' 明细，单事务 source 隔离，幂等。

        见 save_source_result(period, lines, self.ADJUST_SOURCE)。
        """
        return self.save_source_result(period, lines, self.ADJUST_SOURCE)

    def save_source_result(
        self,
        period: str,
        lines: Sequence,
        source: str,
    ) -> dict:
        """通用 source 隔离持久化（supplement/adjust 共用），幂等。

        - 只 DELETE period + 指定 source，绝不碰 report 行；
        - 一条义务拆多月（dyn_month 不同）共存，依赖
          UNIQUE(period, source, obligation_id, dyn_month)；
        - 不写 forecast_monthly/totals（那两张表为 report 汇总口径），
          合并预算由 get_combined_* 实时从 forecast_line 聚合。
        lines: 鸭子类型行（只读属性），字段见 INSERT。
        返回 {deleted, inserted, due_total, placeholder_total}。
        """
        if not period:
            raise ValueError("period 不能为空")
        records = []
        for l in lines:
            amt = float(getattr(l, "amount", 0.0))
            # adjust 行 amount_future 存「被覆盖的财报原金额」，供调整后口径扣除
            orig = getattr(l, "original_amount", None)
            amt_future = float(orig) if orig is not None else amt
            records.append((
                period, getattr(l, "obligation_id", ""),
                getattr(l, "bi_obligation_id", None) or getattr(l, "obligation_id", ""),
                getattr(l, "contract_no", ""), getattr(l, "contract_name", ""),
                None, None, getattr(l, "category_group", "新签"),
                getattr(l, "revenue_method", ""), 0.0, 0.0, None, None,
                getattr(l, "dyn_category", ""), amt_future,
                1, amt, source,
                getattr(l, "product_code", ""), period, None, None,
                getattr(l, "dyn_month", None),
                getattr(l, "confidence", ""), getattr(l, "basis", ""),
                getattr(l, "human_review", None),
            ))
        # 2026-12-28 修复：records 内部按 (obligation_id, dyn_month) 去重，
        # 防止同一义务同一月出现多行时撞 UNIQUE(period,source,obligation_id,dyn_month)
        # （source 隔离重写语义下，后出现者覆盖先出现者）。
        seen: dict[tuple, tuple] = {}
        for rec in records:
            seen[(rec[1], rec[22])] = rec  # obligation_id, dyn_month
        records = list(seen.values())

        conn = self._conn
        with conn:
            cur = conn.execute(
                "DELETE FROM forecast_line WHERE period=? AND source=?",
                (period, source))
            deleted = cur.rowcount
            conn.executemany(
                """
                INSERT INTO forecast_line
                  (period, obligation_id, bi_obligation_id, contract_no, contract_name,
                   customer, end_user, category_group, revenue_method,
                   locked_year, actual_ytd, raw_due, due_date, dyn_category,
                   amount_future, dyn_in_plan, dyn_counted, source,
                   product_code, archive_month, match_key, match_status,
                   dyn_month, confidence, basis, human_review)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                records,
            )
        agg = self._supplement_aggregates(period, source)
        return {"deleted": deleted, "inserted": len(records), **agg}

    def _supplement_aggregates(self, period: str, source: Optional[str] = None) -> dict:
        src = source or self.SUPPLEMENT_SOURCE
        row = self._conn.execute(
            """
            SELECT
              COALESCE(SUM(CASE WHEN dyn_category='DUE_2026'
                                THEN dyn_counted ELSE 0 END),0) AS due,
              COALESCE(SUM(CASE WHEN dyn_category='DUE_2026' AND dyn_month IS NOT NULL
                                THEN dyn_counted ELSE 0 END),0) AS due_monthly,
              COALESCE(SUM(CASE WHEN dyn_category<>'DUE_2026'
                                THEN dyn_counted ELSE 0 END),0) AS placeholder,
              COUNT(*) AS n
            FROM forecast_line
            WHERE period=? AND source=?
            """,
            (period, src),
        ).fetchone()
        return {
            "supplement_due_total": row["due"],
            "supplement_placeholder_total": row["placeholder"],
            "line_count": row["n"],
        }

    # ─── 合并预算（report + ones_supplement），实时聚合，零写入 ───

    def contract_revenue_methods(self, period: str) -> dict:
        """B 组优先级1：从 report 行按合同聚合「收入确认方法」。

        - 每行方法串可能含多个「时段法/时点法」（顿号拼接）；
        - 合同内所有行方法**统一**（且单行不含混合）→ 返回该方法；
        - 合同内混合 / 单行自相矛盾 / 缺失 → 不入 dict（不覆盖 ONES 判定）。
        report 无 product_code，只能合同级匹配。
        """
        rows = self._conn.execute(
            """
            SELECT contract_no, revenue_method
            FROM forecast_line
            WHERE period=? AND source='report' AND contract_no IS NOT NULL
            """,
            (period,),
        ).fetchall()
        by_contract: dict[str, set] = {}
        for r in rows:
            text = r["revenue_method"] or ""
            has_period = "时段法" in text
            has_point = "时点法" in text
            if has_period and has_point:
                by_contract.setdefault(r["contract_no"], set()).update(
                    {"时段法", "时点法"})  # 单行混合 → 强制不一致
            elif has_period:
                by_contract.setdefault(r["contract_no"], set()).add("时段法")
            elif has_point:
                by_contract.setdefault(r["contract_no"], set()).add("时点法")
        return {ht: next(iter(v)) for ht, v in by_contract.items() if len(v) == 1}

    def supplement_monthly(self, period: str) -> dict:
        """supplement DUE_2026 按 dyn_month 聚合，返回 {"01".."12": amt}。"""
        out = {mk: 0.0 for mk in MONTH_KEYS}
        rows = self._conn.execute(
            """
            SELECT dyn_month, SUM(dyn_counted) AS amt
            FROM forecast_line
            WHERE period=? AND source=? AND dyn_category='DUE_2026'
              AND dyn_month BETWEEN 1 AND 12
            GROUP BY dyn_month
            """,
            (period, self.SUPPLEMENT_SOURCE),
        ).fetchall()
        for r in rows:
            out[f"{int(r['dyn_month']):02d}"] = float(r["amt"] or 0.0)
        return out

    def supplement_pipeline(self, period: str) -> float:
        """supplement 占位（IN_PIPELINE/PENDING_REVERSE 等非 DUE）合计。"""
        row = self._conn.execute(
            """
            SELECT COALESCE(SUM(dyn_counted),0) AS p
            FROM forecast_line
            WHERE period=? AND source=? AND dyn_category<>'DUE_2026'
            """,
            (period, self.SUPPLEMENT_SOURCE),
        ).fetchone()
        return float(row["p"] or 0.0)

    def get_combined_dynamic_monthly(self, period: str) -> dict:
        """合并动态逐月 = report dynamic_due + supplement DUE_2026；
        pipeline = report pipeline + supplement 占位。零写入。
        """
        report_m = self.get_monthly(period, BASIS_DYNAMIC_DUE)
        sup_m = self.supplement_monthly(period)
        months = {mk: report_m.get(mk, 0.0) + sup_m.get(mk, 0.0)
                  for mk in MONTH_KEYS}
        report_pipe = self.get_monthly(period, BASIS_PIPELINE)["pipeline"]
        sup_pipe = self.supplement_pipeline(period)

        # ─── 调整后合并逐月（v1.7 覆盖层 source='ones_adjust'）───
        # 被覆盖原额按「对应 report 行的原 dyn_month」归集（adjust 行只存金额不存原月，
        # 用 obligation_id join report 反查）。
        # report 引擎按 due_date 归月（report 行 dyn_month 可能为 NULL），
        # 故被覆盖原额按 report 行 due_date（兜底 raw_due）的月份归集。
        orig_rows = self._conn.execute(
            """
            SELECT
              CAST(COALESCE(SUBSTR(rp.due_date,6,2), SUBSTR(rp.raw_due,6,2)) AS INT) AS om,
              COALESCE(SUM(a.amount_future),0) AS amt
            FROM forecast_line a
            JOIN forecast_line rp
              ON rp.period=a.period AND rp.source='report'
             AND rp.obligation_id=a.obligation_id
            WHERE a.period=? AND a.source='ones_adjust'
              AND CAST(COALESCE(SUBSTR(rp.due_date,6,2), SUBSTR(rp.raw_due,6,2)) AS INT)
                  BETWEEN 1 AND 12
            GROUP BY om
            """,
            (period,),
        ).fetchall()
        orig_by_month = {f"{int(r['om']):02d}": float(r["amt"] or 0.0) for r in orig_rows}
        # 调整行调整后 DUE 按「新 dyn_month」归集
        adj_rows = self._conn.execute(
            """
            SELECT dyn_month AS nm, COALESCE(SUM(dyn_counted),0) AS amt
            FROM forecast_line
            WHERE period=? AND source='ones_adjust' AND dyn_category='DUE_2026'
              AND dyn_month BETWEEN 1 AND 12
            GROUP BY dyn_month
            """,
            (period,),
        ).fetchall()
        adj_due_by_month = {f"{int(r['nm']):02d}": float(r["amt"] or 0.0) for r in adj_rows}
        # 调整行移出/红冲（非 DUE）的金额
        adj_nondue = self._conn.execute(
            """
            SELECT
              COALESCE(SUM(CASE WHEN dyn_category='IN_PIPELINE' THEN dyn_counted ELSE 0 END),0) AS moved,
              COALESCE(SUM(CASE WHEN dyn_category='PENDING_REVERSE' THEN dyn_counted ELSE 0 END),0) AS rev
            FROM forecast_line WHERE period=? AND source='ones_adjust'
            """,
            (period,),
        ).fetchone()
        adjusted_months = {
            mk: months.get(mk, 0.0) - orig_by_month.get(mk, 0.0)
            + adj_due_by_month.get(mk, 0.0)
            for mk in MONTH_KEYS
        }
        adjusted_pipeline = (
            report_pipe + sup_pipe
            + float(adj_nondue["moved"] or 0.0)
            + float(adj_nondue["rev"] or 0.0)
        )
        # ─── 人工 Pipeline 决策（DESIGN-PIPELINE-DRILL-v1.0）───
        # 只作用于「调整后」口径，原始 months/pipeline（自动落库快照）保持不动可对比。
        # 排定：按 scheduled_month 从 pipeline 桶移入对应月（桶减、月增，总额守恒）；
        # 剔除：从 pipeline 桶移出本年（桶减，全口径减少）。stale 决策不生效（仍在桶）。
        manual = self.pipeline_buckets(period, "report")
        sched_m = manual["scheduled_by_month"]
        adjusted_months = {
            mk: adjusted_months.get(mk, 0.0) + float(sched_m.get(mk, 0.0))
            for mk in MONTH_KEYS
        }
        adjusted_pipeline = (
            adjusted_pipeline
            - float(manual["scheduled_total"])
            - float(manual["excluded_total"])
        )
        return {
            "period": period,
            "months": months,
            "pipeline": report_pipe + sup_pipe,
            "report_pipeline": report_pipe,
            "supplement_pipeline": sup_pipe,
            "supplement_due_total": sum(sup_m.values()),
            "combined_due_total": sum(months.values()),
            # 调整后合并（财报为基 + ONES 补充 + ONES 调整覆盖层）
            "adjusted_months": adjusted_months,
            "adjusted_pipeline": adjusted_pipeline,
            "adjusted_due_total": sum(adjusted_months.values()),
            "adjusted_moved_pipeline": float(adj_nondue["moved"] or 0.0),
            "adjusted_reverse": float(adj_nondue["rev"] or 0.0),
            # 人工 Pipeline 决策分桶（调整后口径）
            "manual_scheduled_months": sched_m,
            "manual_scheduled_total": float(manual["scheduled_total"]),
            "manual_excluded_total": float(manual["excluded_total"]),
            "manual_pipeline_unsigned": float(manual["unsigned"]),
            "manual_stale_count": manual["stale_count"],
        }

    def get_combined_overview(self, period: str) -> dict:
        """report / supplement / 合并 / 调整后 四口径总览（动态确收 DUE + pipeline）。

        report 口径取自 forecast_totals（财报原始）；supplement 与合并实时聚合；
        adjust（source='ones_adjust'，v1.7）为财报覆盖层：按 ONES 预估交付日期与
        异常备注调整预计可确收金额，不改任何 report 行。
        """
        totals = self.get_totals(period)
        if totals is None:
            return None
        sup = self._supplement_aggregates(period)
        adj = self._supplement_aggregates(period, self.ADJUST_SOURCE)
        comb_m = self.get_combined_dynamic_monthly(period)
        report_due_total = (totals["dynamic_total"] or 0.0) - (
            totals["dynamic_pipeline"] or 0.0)
        # 调整后财报 DUE = 财报 DUE + 调整行净额（调整行 amount 已含取消归0/移桶）
        # 调整行 DUE 部分（dyn_category=DUE_2026 且金额>0）并入；PENDING_REVERSE 为红冲。
        adj_due = self._conn.execute(
            """
            SELECT
              COALESCE(SUM(CASE WHEN dyn_category='DUE_2026'
                                THEN dyn_counted ELSE 0 END),0),
              COALESCE(SUM(CASE WHEN dyn_category='PENDING_REVERSE'
                                THEN dyn_counted ELSE 0 END),0),
              COALESCE(SUM(CASE WHEN dyn_category='IN_PIPELINE'
                                THEN dyn_counted ELSE 0 END),0)
            FROM forecast_line
            WHERE period=? AND source=?
            """,
            (period, self.ADJUST_SOURCE),
        ).fetchone()
        adj_due_amt, adj_rev, adj_pipe = adj_due[0], adj_due[1], adj_due[2]
        # 被覆盖的财报原金额（adjust 行 amount_future）
        adj_original = self._conn.execute(
            "SELECT COALESCE(SUM(amount_future),0) FROM forecast_line "
            "WHERE period=? AND source=?",
            (period, self.ADJUST_SOURCE),
        ).fetchone()[0]
        # 调整后 DUE = 财报 DUE − 被覆盖原金额 + 调整行 DUE 部分
        # （跨年/取消行的原金额从 DUE 移出；重排行的 DUE 金额保留）
        report_due_adjusted = report_due_total - adj_original + adj_due_amt
        # 调整后 pipeline = 财报 pipeline + 移出(IN_PIPELINE) + 红冲(PENDING_REVERSE)
        pipeline_adjusted = (totals["dynamic_pipeline"] or 0.0) + adj_pipe + adj_rev
        return {
            "period": period,
            "forecast_year": totals.get("forecast_year"),
            "report": {
                "locked": totals["locked_total"],
                "dynamic_total": totals["dynamic_total"],
                "dynamic_due": report_due_total,
                "pipeline": totals["dynamic_pipeline"],
                "actual": totals["actual_ytd"],
            },
            "supplement": {
                "due": sup["supplement_due_total"],
                "placeholder": sup["supplement_placeholder_total"],
                "line_count": sup["line_count"],
            },
            "adjust": {
                "due": adj["supplement_due_total"],
                "placeholder": adj["supplement_placeholder_total"],
                "line_count": adj["line_count"],
                "canceled": adj_rev,       # 取消/红冲金额（PENDING_REVERSE）
                "moved_pipeline": adj_pipe,  # 跨年移出金额（IN_PIPELINE）
            },
            "combined": {
                "dynamic_due": comb_m["combined_due_total"],
                "pipeline": comb_m["pipeline"],
                "dynamic_total": comb_m["combined_due_total"] + comb_m["pipeline"],
            },
            "combined_adjusted": {
                "dynamic_due": report_due_adjusted + sup["supplement_due_total"],
                "pipeline": pipeline_adjusted + sup["supplement_placeholder_total"],
                "dynamic_total": (
                    report_due_adjusted + sup["supplement_due_total"]
                    + pipeline_adjusted + sup["supplement_placeholder_total"]
                ),
            },
        }

    # ─── 查询：period ───

    def get_period(self, period: str) -> Optional[dict]:
        """返回指定 period 行（forecast_period，含 actual_ytd 权威值）。"""
        row = self._conn.execute(
            "SELECT * FROM forecast_period WHERE period = ?", (period,)
        ).fetchone()
        return dict(row) if row else None

    def mark_predicted(self, period: str) -> str:
        """写 last_predicted_at=当前时刻（不动 created_at）。返回写入的时间串。

        「上次预测日期」语义修正：created_at 是账期载入时刻，repredict 不更新它；
        本方法单独记录最近一次预测落盘时刻。
        """
        with self._conn:
            self._conn.execute(
                "UPDATE forecast_period "
                "SET last_predicted_at=datetime('now','localtime') WHERE period=?",
                (period,),
            )
            row = self._conn.execute(
                "SELECT last_predicted_at FROM forecast_period WHERE period=?",
                (period,),
            ).fetchone()
        return row[0] if row else ""

    def get_current_period(self) -> Optional[dict]:
        """返回当前 period 行；无 current 返回 None。"""
        row = self._conn.execute(
            "SELECT * FROM forecast_period WHERE is_current = 1 "
            "ORDER BY period DESC LIMIT 1"
        ).fetchone()
        return dict(row) if row else None

    def list_periods(self) -> list[dict]:
        """全部账期，按 period 降序（含历史版本）。"""
        rows = self._conn.execute(
            "SELECT * FROM forecast_period ORDER BY period DESC"
        ).fetchall()
        return [dict(r) for r in rows]

    # ─── 查询：汇总/逐月 ───

    def get_totals(self, period: str) -> Optional[dict]:
        """读 totals；by_group JSON 解析回 dict。不存在返回 None。"""
        row = self._conn.execute(
            "SELECT * FROM forecast_totals WHERE period = ?", (period,)
        ).fetchone()
        if row is None:
            return None
        d = dict(row)
        d["locked_by_group"] = json.loads(d.pop("locked_by_group_json") or "{}")
        d["dynamic_by_group"] = json.loads(d.pop("dynamic_by_group_json") or "{}")
        return d

    def get_monthly(self, period: str, basis: str) -> dict:
        """读逐月。

        - locked / dynamic_due：返回 {"01".. "12": amount}（缺月补 0）；
        - pipeline：返回 {"pipeline": amount}。
        """
        if basis not in BASIS_VALUES:
            raise ValueError(f"basis 必须 ∈ {BASIS_VALUES}，实际: {basis!r}")
        rows = self._conn.execute(
            "SELECT month, amount FROM forecast_monthly "
            "WHERE period = ? AND basis = ? AND category_group = 'all'",
            (period, basis),
        ).fetchall()
        data = {r["month"]: r["amount"] for r in rows}
        if basis == BASIS_PIPELINE:
            return {PIPELINE_MONTH_KEY: data.get(PIPELINE_MONTH_KEY, 0.0)}
        return {mk: data.get(mk, 0.0) for mk in MONTH_KEYS}

    # ─── 查询：明细分页 ───

    def query_lines(
        self,
        period: str,
        category: Optional[str] = None,
        in_plan: Optional[bool] = None,
        page: int = 1,
        page_size: int = 20,
        source: Optional[str] = DEFAULT_SOURCE,
    ) -> dict:
        """明细分页查询，返回 {"total": int, "items": [dict, ...]}。

        - category：按 dyn_category 精确过滤（十类标签）；
        - in_plan：True/False 按 dyn_in_plan 过滤；
        - source：默认 'report'（财报口径，避免 supplement 污染旧导出）；
          传 None 取全部来源、传 'ones_supplement' 取补充行；
        - page 从 1 起；按 obligation_id 稳定排序。
        """
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        where = ["period = ?"]
        params: list = [period]
        if source is not None:
            where.append("source = ?")
            params.append(source)
        if category is not None:
            where.append("dyn_category = ?")
            params.append(category)
        if in_plan is not None:
            where.append("dyn_in_plan = ?")
            params.append(1 if in_plan else 0)
        where_sql = " AND ".join(where)

        total = self._conn.execute(
            f"SELECT COUNT(*) AS c FROM forecast_line WHERE {where_sql}", params
        ).fetchone()["c"]

        offset = (page - 1) * page_size
        rows = self._conn.execute(
            f"SELECT * FROM forecast_line WHERE {where_sql} "
            f"ORDER BY obligation_id LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()
        items = [self._line_to_dict(r) for r in rows]
        _decorate_source(items, source)
        return {"total": total, "items": items}

    # ─── 明细备注 + AI 建议（owner 2026-12-24：人机互动，备注不改金额） ───

    def upsert_note(self, period: str, source: str, obligation_id: str,
                    note: str, created_by: str = "local") -> dict:
        """备注幂等 upsert（按 period+source+obligation_id）。"""
        self._conn.execute(
            """INSERT INTO forecast_line_note
               (period, source, obligation_id, note, created_by, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, datetime('now','localtime'), datetime('now','localtime'))
               ON CONFLICT(period, source, obligation_id) DO UPDATE SET
               note=excluded.note, updated_at=datetime('now','localtime')""",
            (period, source, obligation_id, note, created_by),
        )
        self._conn.commit()
        return {"period": period, "source": source, "obligation_id": obligation_id, "note": note}

    def list_notes(self, period: str, source: Optional[str] = None) -> list[dict]:
        """该账期全部备注（可筛选 source）。"""
        if source:
            rows = self._conn.execute(
                "SELECT * FROM forecast_line_note WHERE period=? AND source=? ORDER BY updated_at DESC",
                (period, source),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM forecast_line_note WHERE period=? ORDER BY updated_at DESC", (period,),
            ).fetchall()
        return [dict(r) for r in rows]

    # ─── 人工裁决（structured verdict）───

    VERDICT_ENUM = ("确认计入本年", "剔除本年", "转人工再核", "待议")

    def upsert_verdict(self, period: str, source: str, obligation_id: str,
                       verdict: str, review_date: str = "", reviewer: str = "",
                       note: str = "", counted: Optional[int] = None,
                       basis_snapshot: str = "", verdict_status: str = "active",
                       stale_reason: str = "", created_by: str = "local") -> dict:
        """人工裁决幂等 upsert（period+source+obligation_id）。

        counted 缺省由 verdict 推导：剔除本年=0，其余=1。
        basis_snapshot：裁决时底层条件指纹（如 ONES 交付日|状态|异常备注），
                        供 repredict 后判断条件是否变化（持续规则、不静默沿用）。
        verdict_status：active 生效 / stale 条件已变需重核（stale 不参与聚合扣减）。
        """
        if counted is None:
            counted = 0 if verdict == "剔除本年" else 1
        row = self._conn.execute(
            "SELECT contract_no FROM forecast_line WHERE period=? AND obligation_id=? AND source=? LIMIT 1",
            (period, obligation_id, source)).fetchone()
        contract_no = (row["contract_no"] if row and row["contract_no"] else "") or ""
        self._conn.execute(
            """INSERT INTO forecast_verdict
               (period, source, obligation_id, contract_no, verdict, review_date,
                reviewer, note, counted, verdict_status, basis_snapshot, stale_reason,
                created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                       datetime('now','localtime'), datetime('now','localtime'))
               ON CONFLICT(period, source, obligation_id) DO UPDATE SET
               contract_no=excluded.contract_no,
               verdict=excluded.verdict, review_date=excluded.review_date,
               reviewer=excluded.reviewer, note=excluded.note,
               counted=excluded.counted, verdict_status=excluded.verdict_status,
               basis_snapshot=excluded.basis_snapshot, stale_reason=excluded.stale_reason,
               updated_at=datetime('now','localtime')""",
            (period, source, obligation_id, contract_no, verdict, review_date,
             reviewer, note, counted, verdict_status, basis_snapshot, stale_reason),
        )
        self._conn.commit()
        return {"period": period, "source": source, "obligation_id": obligation_id,
                "verdict": verdict, "counted": counted,
                "verdict_status": verdict_status}

    def active_excluded_keys(self, period: str, source: Optional[str] = None) -> set:
        """当前生效（active）的剔除行键集 (source, obligation_id)。

        仅 verdict=剔除本年 且 verdict_status=active 参与；
        stale（条件已变待重核）不剔除——回归自动规则，绝不静默沿用旧裁决。
        """
        if source:
            rows = self._conn.execute(
                "SELECT source, obligation_id FROM forecast_verdict "
                "WHERE period=? AND source=? AND verdict='剔除本年' "
                "AND verdict_status='active'",
                (period, source)).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT source, obligation_id FROM forecast_verdict "
                "WHERE period=? AND verdict='剔除本年' AND verdict_status='active'",
                (period,)).fetchall()
        return {(r["source"], r["obligation_id"]) for r in rows}

    def adjust_basis_fingerprints(self, period: str) -> dict:
        """当前 ones_adjust 层每行的条件指纹（供持续规则对账）。

        指纹编码 ONES 交付日（human_review 后缀）、置信度（综合状态/异常/备注）、
        分类/月份/净金额——任一底层条件变化都会导致指纹变化。
        返回 {(source, obligation_id): fingerprint}。
        """
        rows = self._conn.execute(
            "SELECT source, obligation_id, human_review, confidence, "
            "dyn_category, dyn_month, dyn_counted, amount_future "
            "FROM forecast_line WHERE period=? AND source='ones_adjust'",
            (period,)).fetchall()
        out = {}
        for r in rows:
            net = round(float(r["dyn_counted"] or 0.0)
                        - float(r["amount_future"] or 0.0), 2)
            fp = "|".join(str(x) for x in (
                r["human_review"] or "", r["confidence"] or "",
                r["dyn_category"] or "", r["dyn_month"] if r["dyn_month"] is not None else "",
                net))
            out[(r["source"], r["obligation_id"])] = fp
        return out

    def reconcile_verdicts_after_repredict(self, period: str,
                                            current_basis: dict) -> dict:
        """repredict 重建调整层后对账（持续规则核心）。

        current_basis: {(source, obligation_id): basis_fingerprint}
                       由 service 从最新 forecast_line 计算；不在调整层用
                       哨兵 NOT_IN_ADJUST 表示。指纹编码 ONES 交付日（human_review
                       后缀）、置信度（综合状态/异常/备注/PMO）、分类/月份/金额。
        规则（固定规则、数据每次重判，绝不静默沿用过期裁决）：
          - 行在、指纹变 → stale；行从无到有（NOT_IN→行指纹）→ stale；
          - 行从有到无（行指纹→NOT_IN）→ stale；
          - 行在指纹相同 / 持续不在（NOT_IN→NOT_IN）→ 持续生效 unchanged；
          - 旧快照为空（首轮导入）不具可比性 → 不置 stale。
        返回 {unchanged, stale, stale_ids}。
        """
        NOT_IN = "NOT_IN_ADJUST"
        # 持续规则只对账「剔除」裁决：唯有剔除影响金额；确认/待议本就计入，
        # 其条件变化由置信度排序与人工复核体现，不在此制造 171 行 stale 噪声。
        rows = self._conn.execute(
            "SELECT source, obligation_id, basis_snapshot FROM forecast_verdict "
            "WHERE period=? AND verdict_status='active' AND verdict='剔除本年'",
            (period,)).fetchall()
        stale_ids, unchanged = [], 0
        for r in rows:
            new_basis = current_basis.get((r["source"], r["obligation_id"]), NOT_IN)
            old_snap = r["basis_snapshot"] or ""
            changed = False
            if not old_snap:
                changed = False                      # 首轮无快照，不判 stale
            elif new_basis != old_snap:
                changed = True
            if changed:
                if new_basis == NOT_IN:
                    reason = "重算后该行不再产生调整（条件已变，如补了交付日），裁决待重核"
                elif old_snap == NOT_IN:
                    reason = f"该行本期进入调整层（{new_basis}），原剔除裁决待重核"
                else:
                    reason = f"底层条件变化：{old_snap} → {new_basis}"
                stale_ids.append(r["obligation_id"])
                self._set_stale(period, r["source"], r["obligation_id"], reason)
            else:
                unchanged += 1
        self._conn.commit()
        return {"unchanged": unchanged, "stale": len(stale_ids),
                "stale_ids": stale_ids}

    def _set_stale(self, period: str, source: str, obligation_id: str,
                   reason: str) -> None:
        self._conn.execute(
            "UPDATE forecast_verdict SET verdict_status='stale', stale_reason=?, "
            "updated_at=datetime('now','localtime') "
            "WHERE period=? AND source=? AND obligation_id=?",
            (reason, period, source, obligation_id))

    def list_verdicts(self, period: str, source: Optional[str] = None) -> list[dict]:
        """裁决列表（join forecast_line 带金额/合同/状态/置信度）。"""
        where = "v.period=?"
        params: list = [period]
        if source:
            where += " AND v.source=?"
            params.append(source)
        rows = self._conn.execute(
            f"""SELECT v.*, l.contract_no AS l_contract_no, l.contract_name,
                       l.dyn_counted, l.amount_future, l.confidence, l.human_review,
                       l.dyn_category, l.dyn_month
                  FROM forecast_verdict v
                  LEFT JOIN forecast_line l
                    ON l.period=v.period AND l.obligation_id=v.obligation_id
                   AND l.source=v.source
                 WHERE {where}
                 ORDER BY v.counted ASC, v.updated_at DESC""",
            params,
        ).fetchall()
        return [dict(r) for r in rows]

    def verdict_summary(self, period: str, source: Optional[str] = None) -> dict:
        """结论分布（行数/金额）+ 时效告警（缺反馈日期）。"""
        where = "period=?"
        params: list = [period]
        if source:
            where += " AND source=?"
            params.append(source)
        dist = {}
        for r in self._conn.execute(
            f"""SELECT verdict, counted, COUNT(*) AS n,
                       COALESCE(SUM((SELECT dyn_counted FROM forecast_line l
                          WHERE l.period=forecast_verdict.period
                            AND l.obligation_id=forecast_verdict.obligation_id
                            AND l.source=forecast_verdict.source)),0) AS amt
                  FROM forecast_verdict WHERE {where}
                 GROUP BY verdict""", params):
            dist[r["verdict"] or "(未填)"] = {
                "count": r["n"], "amount": float(r["amt"] or 0.0),
                "counted": r["counted"]}
        missing_date = int(self._conn.execute(
            f"SELECT COUNT(*) FROM forecast_verdict WHERE {where} AND (review_date IS NULL OR review_date='')",
            params).fetchone()[0])
        stale = int(self._conn.execute(
            f"SELECT COUNT(*) FROM forecast_verdict WHERE {where} AND verdict_status='stale'",
            params).fetchone()[0])
        return {"period": period, "distribution": dist,
                "missing_review_date": missing_date, "stale_count": stale}

    def save_suggestion(self, period: str, source: str, obligation_id: str,
                        suggestion: str, reason: str, action: str) -> dict:
        """AI 建议落库（status=suggested，默认不自动应用）。"""
        self._conn.execute(
            """INSERT INTO forecast_suggestion
               (period, source, obligation_id, suggestion, reason, action, status, created_at)
               VALUES (?, ?, ?, ?, ?, ?, 'suggested', datetime('now','localtime'))
               ON CONFLICT(period, source, obligation_id) DO UPDATE SET
               suggestion=excluded.suggestion, reason=excluded.reason,
               action=excluded.action, status='suggested', created_at=datetime('now','localtime')""",
            (period, source, obligation_id, suggestion, reason, action),
        )
        self._conn.commit()
        return {"period": period, "source": source, "obligation_id": obligation_id,
                "suggestion": suggestion, "action": action, "status": "suggested"}

    def apply_suggestion(self, period: str, source: str, obligation_id: str,
                         accept: bool) -> dict:
        """采纳/忽略 AI 建议（只更新状态，不自动改 forecast_line 金额）。"""
        status = "applied" if accept else "rejected"
        self._conn.execute(
            "UPDATE forecast_suggestion SET status=? WHERE period=? AND source=? AND obligation_id=?",
            (status, period, source, obligation_id),
        )
        self._conn.commit()
        return {"period": period, "source": source, "obligation_id": obligation_id, "status": status}

    # ─── 人工 Pipeline 决策（forecast_pipeline_decision 叠加层） ───
    # 设计：DESIGN-FORECAST-PIPELINE-DRILL-v1.0。人工排月/剔除绝不写 forecast_line
    # （repredict 会 DELETE report 行重插），独立叠加，读时 LEFT JOIN。

    PIPELINE_DECISION_ENUM = ("scheduled", "keep_pipeline", "excluded")

    def upsert_pipeline_decision(
        self, period: str, obligation_id: str, decision: str,
        scheduled_month: Optional[int] = None, source: str = "report",
        confidence: Optional[str] = None, reviewer: str = "",
        review_date: str = "", note: str = "",
        basis_snapshot: str = "", verdict_status: str = "active",
        stale_reason: str = "") -> dict:
        """Pipeline 行人工决策幂等 upsert（period+source+obligation_id）。

        decision=scheduled 必须带 1..12 的 scheduled_month；keep_pipeline/excluded
        的 scheduled_month 一律置 NULL。人工（重新）保存即一次重核：重置 active。
        """
        if decision not in self.PIPELINE_DECISION_ENUM:
            raise ValueError(f"decision 必须 ∈ {self.PIPELINE_DECISION_ENUM}")
        if decision == "scheduled":
            scheduled_month = int(scheduled_month)
            if not 1 <= scheduled_month <= 12:
                raise ValueError("scheduled_month 必须在 1..12")
        else:
            scheduled_month = None
        self._conn.execute(
            """INSERT INTO forecast_pipeline_decision
               (period, source, obligation_id, decision, scheduled_month, confidence,
                reviewer, review_date, note, verdict_status, stale_reason,
                basis_snapshot, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                       datetime('now','localtime'), datetime('now','localtime'))
               ON CONFLICT(period, source, obligation_id) DO UPDATE SET
               decision=excluded.decision, scheduled_month=excluded.scheduled_month,
               confidence=excluded.confidence, reviewer=excluded.reviewer,
               review_date=excluded.review_date, note=excluded.note,
               verdict_status='active', stale_reason='',
               basis_snapshot=excluded.basis_snapshot,
               updated_at=datetime('now','localtime')""",
            (period, source, obligation_id, decision, scheduled_month, confidence,
             reviewer, review_date, note, verdict_status, stale_reason, basis_snapshot),
        )
        self._conn.commit()
        return {"period": period, "source": source, "obligation_id": obligation_id,
                "decision": decision, "scheduled_month": scheduled_month,
                "confidence": confidence, "verdict_status": "active"}

    def get_pipeline_decisions(self, period: str, source: str = "report") -> dict:
        """返回 {obligation_id: decision_row(dict)}，仅用于叠加/对账。"""
        rows = self._conn.execute(
            "SELECT * FROM forecast_pipeline_decision WHERE period=? AND source=?",
            (period, source)).fetchall()
        return {r["obligation_id"]: dict(r) for r in rows}

    def pipeline_basis_fingerprints(self, period: str, source: str = "report") -> dict:
        """report IN_PIPELINE 行当前指纹：分类|金额|到期线索|合同号。

        repredict 重解析后任一变化即指纹变，供决策对账（持续规则）。
        返回 {(source, obligation_id): fingerprint}，含全部当前 IN_PIPELINE 行。
        """
        rows = self._conn.execute(
            "SELECT source, obligation_id, dyn_category, dyn_counted, "
            "COALESCE(due_date,''), COALESCE(raw_due,''), COALESCE(contract_no,'') "
            "FROM forecast_line WHERE period=? AND source=? AND dyn_category='IN_PIPELINE'",
            (period, source)).fetchall()
        out = {}
        for r in rows:
            fp = "|".join(str(x) for x in (
                r["dyn_category"] or "", round(float(r["dyn_counted"] or 0.0), 2),
                r[4], r[5], r[6]))
            out[(r["source"], r["obligation_id"])] = fp
        return out

    def reconcile_pipeline_decisions_after_repredict(
            self, period: str, current_basis: dict, source: str = "report") -> dict:
        """repredict 后对账人工 Pipeline 决策（持续规则，绝不静默沿用）。

        只对账影响金额的 scheduled / excluded：行消失/新增/指纹变 → stale；
        keep_pipeline 不挪桶不影响金额，不对账。首轮空快照不判 stale。
        返回 {unchanged, stale, stale_ids}。
        """
        NOT_IN = "NOT_IN_PIPELINE"
        rows = self._conn.execute(
            "SELECT source, obligation_id, basis_snapshot FROM forecast_pipeline_decision "
            "WHERE period=? AND source=? AND verdict_status='active' "
            "AND decision IN ('scheduled','excluded')",
            (period, source)).fetchall()
        stale_ids, unchanged = [], 0
        for r in rows:
            new_basis = current_basis.get((r["source"], r["obligation_id"]), NOT_IN)
            old_snap = r["basis_snapshot"] or ""
            if not old_snap or new_basis == old_snap:
                if old_snap:
                    unchanged += 1
                continue
            if new_basis == NOT_IN:
                reason = "重算后该行不再属于未排定 Pipeline（条件已变），人工决策待重核"
            else:
                reason = f"底层条件变化：{old_snap} → {new_basis}"
            stale_ids.append(r["obligation_id"])
            self._conn.execute(
                "UPDATE forecast_pipeline_decision SET verdict_status='stale', "
                "stale_reason=?, updated_at=datetime('now','localtime') "
                "WHERE period=? AND source=? AND obligation_id=?",
                (reason, period, source, r["obligation_id"]))
        self._conn.commit()
        return {"unchanged": unchanged, "stale": len(stale_ids), "stale_ids": stale_ids}

    def pipeline_decision_stale_count(self, period: str, source: str = "report") -> int:
        return int(self._conn.execute(
            "SELECT COUNT(*) FROM forecast_pipeline_decision "
            "WHERE period=? AND source=? AND verdict_status='stale'",
            (period, source)).fetchone()[0])

    def query_pipeline_detail(
        self, period: str, source: str = "report", page: int = 1,
        page_size: int = 20, kw: str = "",
        decision: Optional[str] = None) -> dict:
        """未排定 Pipeline 合同级明细分页（line LEFT JOIN 决策 + 备注）。

        只取 dyn_category='IN_PIPELINE' 的指定 source 行。
        decision 过滤：'none'（无决策）/scheduled/keep_pipeline/excluded/stale。
        返回 {"total","items"}；自动置信度由 service 层补（line.confidence 通常 NULL）。
        """
        page = max(int(page), 1)
        page_size = max(int(page_size), 1)
        where = "l.period=? AND l.source=? AND l.dyn_category='IN_PIPELINE'"
        params: list = [period, source]
        if kw:
            where += (" AND (l.obligation_id LIKE ? OR l.contract_no LIKE ? "
                      "OR l.contract_name LIKE ? OR l.customer LIKE ?)")
            like = f"%{kw}%"
            params += [like, like, like, like]
        if decision:
            if decision == "none":
                where += " AND d.obligation_id IS NULL"
            elif decision == "stale":
                where += " AND d.verdict_status='stale'"
            else:
                where += " AND d.decision=?"
                params.append(decision)
        base_from = (
            "FROM forecast_line l "
            "LEFT JOIN forecast_pipeline_decision d "
            "  ON d.period=l.period AND d.source=l.source AND d.obligation_id=l.obligation_id "
            "LEFT JOIN forecast_line_note n "
            "  ON n.period=l.period AND n.source=l.source AND n.obligation_id=l.obligation_id "
            f"WHERE {where}")
        total = self._conn.execute(
            f"SELECT COUNT(*) AS c {base_from}", params).fetchone()["c"]
        offset = (page - 1) * page_size
        rows = self._conn.execute(
            f"""SELECT l.obligation_id, l.budget_id, l.contract_no, l.contract_name,
                       l.customer, l.end_user, l.product_code, l.category_group,
                       l.revenue_method, l.dyn_counted, l.due_date, l.raw_due,
                       l.confidence AS line_confidence,
                       d.decision, d.scheduled_month, d.confidence AS manual_confidence,
                       d.reviewer, d.review_date, d.verdict_status, d.stale_reason,
                       n.note
                {base_from}
                ORDER BY CASE WHEN d.verdict_status='stale' THEN 0 ELSE 1 END,
                         l.obligation_id
                LIMIT ? OFFSET ?""",
            params + [page_size, offset]).fetchall()
        items = [dict(r) for r in rows]
        # 来源三列（owner 2026-12-28：Pipeline 行级可追溯）
        for d in items:
            d["source_system"] = "财报·预算执行表"
            d["source_field"] = "raw_due(交付预计完成时间)/dyn_counted"
            d["include_rule"] = "底稿原文含「已提交资料」→ dyn_category='IN_PIPELINE'（口径：财报，非 ONES 缺日期）"
        return {"total": int(total), "items": items}

    def pipeline_buckets(self, period: str, source: str = "report") -> dict:
        """未排定 IN_PIPELINE 经人工决策后的分桶（DESIGN-PIPELINE-DRILL-v1.0 · g2）。

        对 source 下全部 dyn_category='IN_PIPELINE' 行 LEFT JOIN active 决策：
          - active scheduled(m) → scheduled_by_month[m]
          - active excluded     → excluded（移出本年全口径）
          - 其余（无决策 / keep_pipeline / stale 决策）→ unsigned（留待未排定）
        口径守恒：gross = unsigned + scheduled_total + excluded_total。
        stale 的 scheduled/excluded 不生效，金额回归 unsigned（绝不静默沿用过期人工动作）。
        金额恒取 forecast_line.dyn_counted（元）。
        """
        rows = self._conn.execute(
            """SELECT l.obligation_id, l.dyn_counted,
                      d.decision, d.scheduled_month, d.verdict_status
               FROM forecast_line l
               LEFT JOIN forecast_pipeline_decision d
                 ON d.period=l.period AND d.source=l.source
                AND d.obligation_id=l.obligation_id
               WHERE l.period=? AND l.source=? AND l.dyn_category='IN_PIPELINE'""",
            (period, source)).fetchall()
        by_month = {m: 0.0 for m in range(1, 13)}
        unsigned = scheduled_total = excluded = 0.0
        n_unsigned = n_scheduled = n_excluded = n_stale = 0
        gross = 0.0
        for r in rows:
            amt = float(r["dyn_counted"] or 0.0)
            gross += amt
            dec, mth, status = r["decision"], r["scheduled_month"], r["verdict_status"]
            active = status == "active"
            if status == "stale":
                n_stale += 1
            if active and dec == "scheduled" and mth in by_month:
                by_month[mth] += amt; scheduled_total += amt; n_scheduled += 1
            elif active and dec == "excluded":
                excluded += amt; n_excluded += 1
            else:
                unsigned += amt; n_unsigned += 1
        return {
            "period": period, "source": source, "unit": "元",
            "gross_pipeline": gross,
            "unsigned": unsigned,
            "scheduled_total": scheduled_total,
            "scheduled_by_month": {f"{m:02d}": round(by_month[m], 2)
                                   for m in range(1, 13)},
            "excluded_total": excluded,
            "row_count": len(rows),
            "n_unsigned": n_unsigned, "n_scheduled": n_scheduled,
            "n_excluded": n_excluded, "stale_count": n_stale,
        }

    def all_lines_for_fivepart(self, period: str) -> list[dict]:
        """五段式聚合取数：取该账期全部 forecast_line 行（含 report/supplement/adjust）。"""
        rows = self._conn.execute(
            "SELECT obligation_id, category_group, actual_ytd, locked_year, dyn_counted, "
            "amount_future, source, human_review FROM forecast_line WHERE period = ?",
            (period,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _line_to_dict(row: sqlite3.Row) -> dict:
        d = dict(row)
        d["dyn_in_plan"] = bool(d["dyn_in_plan"])
        return d


# ①/⑤ 行级来源三列（owner 2026-12-28：财报明细与 ONES 明细逐项可追溯）
def _decorate_source(items: list, source: Optional[str]) -> None:
    """按 forecast_line.source 给每行注入 source_system/source_field/include_rule。"""
    for d in items:
        src = d.get("source") or source
        if src == "report":
            d["source_system"] = "财报·预算执行表"
            d["source_field"] = "AD(202601-账期月已确收)"
            d["include_rule"] = "A 列∈{新签,递延}，按 AD 分组计入①"
        elif src == "ones_supplement":
            d["source_system"] = "ONES·工作项"
            d["source_field"] = "dyn_counted(补充确收额)"
            d["include_rule"] = "ONES 新归档义务，按预估交付完成日期计入⑤"
        elif src == "ones_adjust":
            d["source_system"] = "ONES·工作项"
            d["source_field"] = "dyn_counted/预估交付完成日期"
            d["include_rule"] = "ONES 调整层（重排/跨年/提前调入），计入③/④"
        else:
            d["source_system"] = "未知"
            d["source_field"] = "—"
            d["include_rule"] = "—"

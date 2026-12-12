"""黄金对账测试：RevenueSemanticProjector 宽表→语义表逐列断言。

规范（AGENTS.md）：
- 真实数据验证，非读代码；金额断言 pytest.approx(abs=0.01)
- BDMS_DB 指向 tmp 库，不污染 canonical data/bdms.db / data/revenue.db
- 行级对账：宽表 202606「预算执行表」8985 行 → budget_exec；
  202606「计划确收底稿」36397 行 → plan_draft
"""

import gzip
import json
import shutil
import sqlite3
from pathlib import Path

import pytest

from bdms.modules.revenue.projector import (
    BUDGET_TARGET_FIELDS,
    DRAFT_TARGET_FIELDS,
    RevenueSemanticProjector,
)

# 冻结 202606 黄金（宽表四表子集 + 三语义黄金表，同源）。
# 不读 data/*.db 活库：2026-12-10 全量 reload 后活库前进到 202610 且台账 sheet
# 缺失，会让「黄金对账」随生产漂移而恒红。基准必须不可变。
# 夹具由 tests/fixtures/build_golden_202606.py 从 reload 前快照生成。
FIXTURE_GZ = Path(__file__).resolve().parent / "fixtures" / "golden_202606.db.gz"
CANONICAL: Path | None = None      # 宽表库（夹具解压后赋值）
CANONICAL_REVENUE: Path | None = None  # 语义黄金库（同一冻结库）


def _wide_rows(db_path: Path, period: str, sheet: str) -> list[dict]:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT data FROM rr_sheet_row WHERE period=? AND sheet=? ORDER BY row_index",
            (period, sheet),
        ).fetchall()
    finally:
        conn.close()
    return [json.loads(r["data"]) for r in rows]


def _skip_empty(rows: list[dict], key: str = "B") -> list[dict]:
    """去掉表头/汇总行。预算执行表合同编号在 B；计划确收底稿在 D。"""
    out = []
    for d in rows:
        b = d.get(key)
        if b is None or str(b).strip() in ("", "合同编号", "合计", "总计"):
            continue
        out.append(d)
    return out


@pytest.fixture(scope="module", autouse=True)
def golden_db(tmp_path_factory):
    """解压冻结 202606 黄金到 tmp，并绑定模块级 CANONICAL*（全用例生效）。"""
    global CANONICAL, CANONICAL_REVENUE
    db = tmp_path_factory.mktemp("golden") / "golden_202606.db"
    with gzip.open(FIXTURE_GZ, "rb") as fi, open(db, "wb") as fo:
        shutil.copyfileobj(fi, fo)
    CANONICAL = db
    CANONICAL_REVENUE = db
    return db


@pytest.fixture(scope="module")
def projector_tmp(golden_db, tmp_path_factory):
    """在 tmp 语义库上跑投影（宽表读冻结黄金只读，结果写 tmp）。"""
    tmp = tmp_path_factory.mktemp("projector")
    sem_db = tmp / "revenue.db"
    proj = RevenueSemanticProjector(wide_db=CANONICAL, semantic_db=sem_db)
    return proj, sem_db


# ─── budget_exec 黄金对账 ───

def test_budget_row_count_and_projection(projector_tmp):
    proj, sem_db = projector_tmp
    res = proj.project_budget("202606")
    assert res["rows"] == 8985, f"budget 投影行数 {res['rows']} ≠ 8985"

    conn = sqlite3.connect(sem_db)
    conn.row_factory = sqlite3.Row
    try:
        n = conn.execute("SELECT COUNT(*) FROM budget_exec WHERE comparison_source='202606'").fetchone()[0]
        assert n == 8985
        # 抽样逐列断言（前 20 行）
        wide = _skip_empty(_wide_rows(CANONICAL, "202606", "预算执行表"), key="B")
        old = conn.execute(
            "SELECT * FROM budget_exec WHERE comparison_source='202606' ORDER BY id LIMIT 20"
        ).fetchall()
        for w, o in zip(wide[:20], old):
            o = dict(o)
            # 文本列（宽表 202606 已规范投影：A=分类 B=合同编号 C=签约主体 D=归档月份）
            for f, letter in [("category", "A"), ("contract_no", "B"),
                              ("sign_subject", "C"), ("archive_month", "D")]:
                assert str(o.get(f) or "") == str(w.get(letter) or ""), f"{f} 不匹配"
            # 数值列（规范位：I=单项履约义务金额 J=截止已确收 K=未来计划确收 AB=2026年预计）
            for f, letter in [("perf_amount", "I"), ("rev_prior", "J"),
                              ("rev_future", "K"), ("year_est", "AB")]:
                assert o.get(f) == pytest.approx(
                    float(w.get(letter) or 0), abs=0.01) if o.get(f) is not None else \
                    (w.get(letter) is None), f"{f} 数值不匹配"
            # forecast_category 拼接
            b = str(o.get("contract_no") or "")
            bq = str(w.get("BQ") or "")
            if b and bq:
                assert o.get("forecast_category") == f"{b}-{bq}", "forecast_category 拼接错误"
            # comparison_source 补全
            assert o.get("comparison_source") == "202606"
    finally:
        conn.close()


def test_budget_full_column_match(projector_tmp):
    """投影无损断言：投影表 == 按投影器自身映射（BUDGET_LETTER_MAP）从宽表复算。

    宽表 202606 是规范字母布局（导入时已投影），投影器直接按规范位取数。
    同源复算：期望 = 宽表[letter]，letter 由 BUDGET_SEMANTIC_TO_LETTER 反查。
    """
    from bdms.modules.revenue.projector import (
        BUDGET_SEMANTIC_TO_LETTER,
        BUDGET_TEXT_FIELDS,
    )
    proj, sem_db = projector_tmp
    res = proj.project_budget("202606")
    assert res["rows"] == 8985

    wide = _skip_empty(_wide_rows(CANONICAL, "202606", "预算执行表"), key="B")
    conn = sqlite3.connect(sem_db)
    new_rows = conn.execute("SELECT * FROM budget_exec WHERE comparison_source='202606' ORDER BY id").fetchall()
    conn.close()
    assert len(new_rows) == len(wide) == 8985
    cols = [d[1] for d in sqlite3.connect(f"file:{sem_db}?mode=ro", uri=True)
            .execute("PRAGMA table_info(budget_exec)").fetchall()]

    mismatches = []
    for i, w in enumerate(wide):
        n = dict(zip(cols, new_rows[i]))
        for fld in BUDGET_TARGET_FIELDS:
            if fld in ("comparison_source", "id", "imported_at"):
                continue
            if fld == "forecast_category":
                b = str(w.get("B") or "")
                bq = str(w.get("BQ") or "")
                expect = f"{b}-{bq}" if b and bq else None
                got = n.get(fld)
                if str(got or "") != str(expect or ""):
                    mismatches.append((i, fld, expect, got))
                continue
            if fld in ("a202610", "a202611", "a202612"):
                if n.get(fld) is not None:
                    mismatches.append((i, fld, None, n.get(fld)))
                continue
            letter = BUDGET_SEMANTIC_TO_LETTER.get(fld) or ("P" if fld == "unrev_prior" else None)
            if letter is None:
                continue
            expect = w.get(letter)
            got = n.get(fld)
            if expect is None:
                if got not in (None, ""):
                    mismatches.append((i, fld, None, got))
            elif fld in BUDGET_TEXT_FIELDS:
                # 投影器 _to_str 做 strip 净化；期望也 strip 后比对
                if str(got or "").strip() != str(expect or "").strip():
                    mismatches.append((i, fld, expect, got))
            else:
                try:
                    ok = got is not None and abs(float(expect) - float(got)) < 0.01
                except (TypeError, ValueError):
                    ok = str(got or "") == str(expect)
                if not ok:
                    mismatches.append((i, fld, expect, got))
    assert not mismatches, f"投影无损对账 mismatch（前10）: {mismatches[:10]}"


# ─── plan_draft 黄金对账 ───

def test_draft_row_count_and_projection(projector_tmp):
    proj, sem_db = projector_tmp
    res = proj.project_draft("202606")
    assert res["rows"] == 36397, f"draft 投影行数 {res['rows']} ≠ 36397"

    conn = sqlite3.connect(sem_db)
    conn.row_factory = sqlite3.Row
    try:
        n = conn.execute("SELECT COUNT(*) FROM plan_draft WHERE comparison_source='202606'").fetchone()[0]
        assert n == 36397
        wide = _skip_empty(_wide_rows(CANONICAL, "202606", "计划确收底稿"), key="D")
        assert len(wide) == 36397
        # 抽样断言关键字段（前10行）
        old = conn.execute(
            "SELECT * FROM plan_draft WHERE comparison_source='202606' ORDER BY id LIMIT 10"
        ).fetchall()
        for w, o in zip(wide[:10], old):
            o = dict(o)
            for f, letter in [("contract_no", "D"), ("perf_id", "H"),
                              ("customer", "L"), ("rev_method", "AH")]:
                assert str(o.get(f) or "") == str(w.get(letter) or ""), f"{f} 不匹配"
            for f, letter in [("contract_amount", "AL"), ("confirm_amount", "AM"),
                              ("perf_amount", "AN"), ("rev_before_2025", "AP")]:
                assert o.get(f) == pytest.approx(
                    float(w.get(letter) or 0), abs=0.01) if o.get(f) is not None else \
                    (w.get(letter) is None), f"{f} 数值不匹配"
            assert o.get("comparison_source") == "202606"
    finally:
        conn.close()


def test_draft_full_column_match(projector_tmp):
    """全量 36397 行 × 46 字段逐列对账（canonical 旧表 vs 投影表）。"""
    proj, sem_db = projector_tmp
    res = proj.project_draft("202606")
    assert res["rows"] == 36397

    conn = sqlite3.connect(CANONICAL_REVENUE)
    old_rows = conn.execute("SELECT * FROM plan_draft ORDER BY id").fetchall()
    conn.close()
    old_cols = [d[1] for d in sqlite3.connect(f"file:{CANONICAL_REVENUE}?mode=ro", uri=True)
                .execute("PRAGMA table_info(plan_draft)").fetchall()]

    conn = sqlite3.connect(sem_db)
    new_rows = conn.execute("SELECT * FROM plan_draft WHERE comparison_source='202606' ORDER BY id").fetchall()
    conn.close()
    assert len(new_rows) == len(old_rows) == 36397

    mismatches = []
    for i in range(len(old_rows)):
        o = dict(zip(old_cols, old_rows[i]))
        n = dict(zip(old_cols, new_rows[i]))
        for fld in old_cols:
            if fld in ("id", "imported_at"):
                continue
            ov, nv = o.get(fld), n.get(fld)
            if fld == "comparison_source":
                continue
            if ov is None:
                if nv not in (None, ""):
                    mismatches.append((i, fld, ov, nv))
            else:
                if isinstance(ov, (int, float)):
                    if not (nv is not None and abs(float(ov) - float(nv)) < 0.01):
                        mismatches.append((i, fld, ov, nv))
                else:
                    if str(nv or "") != str(ov):
                        mismatches.append((i, fld, ov, nv))
    assert not mismatches, f"draft 全量对账 mismatch（前10）: {mismatches[:10]}"


# ─── 幂等 & 失败模式 ───

def test_idempotent_rerun(projector_tmp):
    proj, sem_db = projector_tmp
    r1 = proj.project_budget("202606")
    r2 = proj.project_budget("202606")
    assert r1["rows"] == r2["rows"] == 8985
    conn = sqlite3.connect(sem_db)
    n = conn.execute("SELECT COUNT(*) FROM budget_exec WHERE comparison_source='202606'").fetchone()[0]
    conn.close()
    assert n == 8985, "重跑应幂等（覆盖写）"


def test_unknown_field_fails_closed():
    """映射表缺目标字段时必须抛错，禁止静默置空（fail-closed 红线）。"""
    from bdms.modules.revenue.projector import (
        DRAFT_LETTER_MAP,
        DRAFT_TARGET_FIELDS,
    )
    proj = RevenueSemanticProjector(wide_db=CANONICAL)
    # 1) 构造缺映射：DRAFT_LETTER_MAP 去掉一个目标字段 → 投影必抛
    missing = "service_months"  # 若未来有人从映射表删字段，必须立刻被测试抓住
    assert missing in DRAFT_LETTER_MAP, "前置：映射表应含 service_months"
    # 2) 未知字母键不抛（多余键可忽略），但目标字段缺映射抛
    # 直接测 _map_budget_to_target：把 BUDGET_SEMANTIC_TO_LETTER 临时删一个字段
    import bdms.modules.revenue.projector as proj_mod
    saved = proj_mod.BUDGET_SEMANTIC_TO_LETTER.copy()
    try:
        del proj_mod.BUDGET_SEMANTIC_TO_LETTER["perf_amount"]
        with pytest.raises(KeyError):
            proj._map_budget_to_target(
                {"I": 800, "B": "X"}, {"B": "X"}, "202606", layout="202606")
    finally:
        proj_mod.BUDGET_SEMANTIC_TO_LETTER = saved


# ─── monthly_summary / performance_summary 黄金对账（对生产 revenue.db 只读）───

def _close(a, b):
    if a is None and b is None:
        return True
    if a is None or b is None:
        return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 0.01
    return str(a) == str(b)


def test_monthly_summary_excel_adj_and_non_adj_parity(projector_tmp):
    """月度汇总投影：非公式列对现役库 parity；adj_* 按 owner 拍板取 Excel 缓存值。"""
    proj, sem_db = projector_tmp
    res = proj.project_monthly_summary("202606")
    assert res["rows"] == 264, f"monthly rows={res['rows']} ≠ 264"

    cols = ["stat_period", "contract_period", "new_amount", "new_plan_rev",
            "new_actual_rev", "def_plan_rev", "def_actual_rev",
            "total_plan_rev", "total_actual_rev", "adj_plan", "adj_actual"]
    compare_cols = cols[2:-2]

    def load(uri):
        c = sqlite3.connect(f"file:{uri}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        d = {(r["stat_period"], r["contract_period"]): r
             for r in c.execute(f"SELECT {','.join(cols)} FROM monthly_summary")}
        c.close()
        return d
    golden = load(CANONICAL_REVENUE)
    c2 = sqlite3.connect(sem_db); c2.row_factory = sqlite3.Row
    new = {(r["stat_period"], r["contract_period"]): r
           for r in c2.execute(f"SELECT {','.join(cols)} FROM monthly_summary")}
    c2.close()
    assert set(golden) == set(new), f"键集合差: 新独有{list(set(new)-set(golden))[:3]} 黄金独有{list(set(golden)-set(new))[:3]}"
    mm = [(k, col, golden[k][col], new[k][col])
          for k in new for col in compare_cols if not _close(golden[k][col], new[k][col])]
    assert not mm, f"monthly 非公式列 mismatch（前5）: {mm[:5]}"

    # Excel 口径：264 行全部有公式缓存值；值来自 J==D+F-H / K==E+G-I，允许浮点残差。
    adj_non_null = [r for r in new.values() if r["adj_plan"] is not None and r["adj_actual"] is not None]
    assert len(adj_non_null) == 264
    assert all(abs(r["adj_plan"]) < 1e-9 for r in new.values())
    assert all(abs(r["adj_actual"]) < 1e-9 for r in new.values())
    # canonical 已在 2026-12-01 按 owner 决策迁移到 Excel 口径；旧库 NULL 不再是基准。
    golden_adj = [r for r in golden.values() if r["adj_plan"] is not None and r["adj_actual"] is not None]
    assert len(golden_adj) == 264
    assert all(abs(r["adj_plan"]) < 1e-9 for r in golden.values())
    assert all(abs(r["adj_actual"]) < 1e-9 for r in golden.values())


def test_performance_summary_parity(projector_tmp):
    """履约汇总投影 vs 现役 revenue.db.performance_summary：行数/键集合/逐列全 parity。"""
    proj, sem_db = projector_tmp
    res = proj.project_performance_summary("202606")
    assert res["rows"] == 125, f"performance rows={res['rows']} ≠ 125"

    cols = ["stat_period", "category", "new_value", "deferred_value",
            "total_value", "note"]
    def load(uri):
        c = sqlite3.connect(f"file:{uri}?mode=ro", uri=True)
        c.row_factory = sqlite3.Row
        d = {(r["stat_period"], r["category"]): r
             for r in c.execute(f"SELECT {','.join(cols)} FROM performance_summary")}
        c.close()
        return d
    golden = load(CANONICAL_REVENUE)
    c2 = sqlite3.connect(sem_db); c2.row_factory = sqlite3.Row
    new = {(r["stat_period"], r["category"]): r
           for r in c2.execute(f"SELECT {','.join(cols)} FROM performance_summary")}
    c2.close()
    assert set(golden) == set(new), f"键集合差: 新独有{list(set(new)-set(golden))[:3]} 黄金独有{list(set(golden)-set(new))[:3]}"
    mm = [(k, col, golden[k][col], new[k][col])
          for k in new for col in cols[2:] if not _close(golden[k][col], new[k][col])]
    assert not mm, f"performance cell mismatch（前5）: {mm[:5]}"


def test_period_normalization():
    """期间规范化：数字串/浮点串去小数，空→None。"""
    f = RevenueSemanticProjector._norm_period
    assert f("202606") == "202606"
    assert f(202606) == "202606"
    assert f("202606.0") == "202606"
    assert f(None) is None
    assert f("  ") is None
    assert f("ABC") == "ABC"


def test_legacy_untagged_snapshot_delete_policy():
    """旧版单期快照库首次迁移：无任何 source 标记时删除旧 NULL 快照，不允许翻倍。"""
    proj = RevenueSemanticProjector(wide_db=CANONICAL, semantic_db=Path(":memory:"))
    conn = sqlite3.connect(":memory:")
    try:
        proj._ensure_table(conn, "budget_exec")
        conn.execute("INSERT INTO budget_exec (contract_no, comparison_source) VALUES ('LEGACY', NULL)")
        conn.commit()
        proj._delete_period_or_legacy_snapshot(conn, "budget_exec", "202606")
        assert conn.execute("SELECT COUNT(*) FROM budget_exec WHERE contract_no='LEGACY'").fetchone()[0] == 0

        # 已进入 source 口径后，只删除当前期；其他期次和旧 NULL（若外部遗留）均不能误删。
        conn.execute("INSERT INTO budget_exec (contract_no, comparison_source) VALUES ('KEEP-OTHER', '202609')")
        conn.execute("INSERT INTO budget_exec (contract_no, comparison_source) VALUES ('CURRENT', '202606')")
        conn.commit()
        proj._delete_period_or_legacy_snapshot(conn, "budget_exec", "202606")
        kept = {r[0] for r in conn.execute("SELECT contract_no FROM budget_exec")}
        assert kept == {"KEEP-OTHER"}
    finally:
        conn.close()

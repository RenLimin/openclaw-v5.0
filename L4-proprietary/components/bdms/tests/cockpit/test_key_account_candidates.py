"""D17 重点客户候选查询：合同去重聚合 + 核定态 + 中风险将升级预览。"""
import json
import sqlite3
from bdms.modules.cockpit.schema import COCKPIT_SCHEMA
from bdms.modules.cockpit.web import queries as Q


def _db_with_finance(rows):
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    c.executescript(COCKPIT_SCHEMA)
    c.execute("CREATE TABLE rr_sheet_row (period TEXT, sheet TEXT, data TEXT)")
    for d in rows:
        c.execute("INSERT INTO rr_sheet_row VALUES ('202606','预算执行表',?)",
                  (json.dumps(d, ensure_ascii=False),))
    c.commit()
    return c


def _fin(b, eu, bm, arch="202603", cust="代理A"):
    return {"B": b, "end_user": eu, "customer": cust, "BM": bm, "D": arch}


def test_candidates_dedup_and_year_filter():
    rows = [
        _fin("C1", "最终X", 600000), _fin("C1", "最终X", 600000),  # 同合同重复行
        _fin("C2", "最终X", 200000, arch="202605"),                # 合并 80 万
        _fin("OLD", "历年Y", 800000, arch="202501"),               # 历年，当年口径排除
    ]
    c = _db_with_finance(rows)
    d = Q.key_account_candidates(c, year="2026", cutoff=None)
    assert d["candidate_count"] == 1
    item = d["items"][0]
    assert item["end_user_name"] == "最终X" and item["annual_amount"] == 800000
    assert item["contract_count"] == 2 and item["designation_status"] == "candidate"
    # 跨年累计纳入历年 Y
    d2 = Q.key_account_candidates(c, year=None, cutoff=None)
    eus = {i["end_user_name"] for i in d2["items"]}
    assert {"最终X", "历年Y"} <= eus
    c.close()


def test_designated_status_and_escalation_preview():
    rows = [_fin("C1", "最终X", 600000)]
    c = _db_with_finance(rows)
    # 给该最终用户造一条 open 中风险（state 5）
    c.execute(
        """INSERT INTO cockpit_risk_item
           (cutoff_date,risk_key,bi_pob_id,state_code,rule_code,level,title,
            end_user_name,current_status,hit_count)
           VALUES ('2026-06-30','2026-06-30|B1|R_ACCEPT_OVERDUE','B1',5,
                   'R_ACCEPT_OVERDUE','中','t','最终X','open',1)""")
    c.commit()
    d = Q.key_account_candidates(c, year="2026", cutoff="2026-06-30")
    it = d["items"][0]
    assert it["open_risks"] == 1 and it["medium_risks_would_escalate"] == 1
    assert d["medium_risks_would_escalate_total"] == 1
    # 核定后（include_designated=False 默认隐藏，但这里 include 展开看状态）
    d_inc = Q.key_account_candidates(c, year="2026", cutoff="2026-06-30", include_designated=True)
    assert d_inc["items"][0]["designation_status"] == "candidate"
    c.close()


def test_missing_finance_table_returns_empty():
    c = sqlite3.connect(":memory:"); c.row_factory = sqlite3.Row
    c.executescript(COCKPIT_SCHEMA)   # 无 rr_sheet_row
    d = Q.key_account_candidates(c, year="2026", cutoff=None)
    assert d["candidate_count"] == 0 and d["items"] == []
    c.close()

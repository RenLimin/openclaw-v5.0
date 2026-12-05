"""cockpit 模块 schema（cockpit_ 前缀）。DESIGN-DASHBOARD-COCKPIT-v1.0 §3。"""

COCKPIT_SCHEMA = """
-- 导入批次
CREATE TABLE IF NOT EXISTS cockpit_import_batch (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_kind TEXT NOT NULL,          -- ones_weekly / finance_budget / finance_draft / oa_contract
    source_file TEXT,
    file_sha256 TEXT,
    period_label TEXT,
    cutoff_date TEXT NOT NULL,          -- 驾驶舱=当天；月报=期末（D6）
    imported_at TEXT DEFAULT (datetime('now','localtime')),
    imported_by TEXT,
    row_count INTEGER DEFAULT 0,
    status TEXT DEFAULT 'success',      -- success / failed
    check_note TEXT,
    UNIQUE(file_sha256, cutoff_date)
);

-- 逐履约项×截止日 九级状态快照（周期快照事实表）
CREATE TABLE IF NOT EXISTS cockpit_pob_state_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES cockpit_import_batch(id),
    cutoff_date TEXT NOT NULL,
    bi_pob_id TEXT,                     -- BI-履约ID（精确键，可空时用 ones 履约项ID）
    pob_title TEXT,
    project_id TEXT,
    project_status TEXT,                -- I
    dept TEXT,
    owner TEXT,
    customer_name TEXT,
    end_user_name TEXT,
    is_key_account INTEGER DEFAULT 0,
    lifecycle_ab TEXT,
    exception_ac TEXT,
    plan_delivery_af TEXT,
    plan_accept_ak TEXT,
    baseline_close_k TEXT,
    state_code INTEGER NOT NULL,        -- 1..9
    state_name TEXT,
    risk_level TEXT,
    evidence_json TEXT,
    UNIQUE(batch_id, bi_pob_id, cutoff_date)
);

CREATE INDEX IF NOT EXISTS idx_cockpit_snap_cutoff
    ON cockpit_pob_state_snapshot(cutoff_date);
CREATE INDEX IF NOT EXISTS idx_cockpit_snap_pob
    ON cockpit_pob_state_snapshot(bi_pob_id, cutoff_date);
CREATE INDEX IF NOT EXISTS idx_cockpit_snap_state
    ON cockpit_pob_state_snapshot(cutoff_date, state_code);
"""

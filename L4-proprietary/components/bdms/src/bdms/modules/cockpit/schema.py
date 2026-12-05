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

-- 受控指标注册表（D12）：代码/种子内置 15 行，不开放运行时自由 SQL
CREATE TABLE IF NOT EXISTS cockpit_kpi_registry (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kpi_code TEXT NOT NULL UNIQUE,
    kpi_name TEXT NOT NULL,
    weight REAL DEFAULT 0,
    target REAL,
    target_op TEXT NOT NULL,             -- ge / le
    tolerance REAL DEFAULT 0,            -- amber 容差带；初值 Rex 校准、按季复盘
    owner_dept TEXT,
    kpi_type TEXT,
    data_class TEXT NOT NULL,            -- A 现有 / B 待ONES视图 / C 人工填报
    algorithm_ref TEXT,
    caliber_version TEXT,
    unit TEXT DEFAULT 'rate',
    enabled INTEGER NOT NULL DEFAULT 1,
    seed_version TEXT
);

-- KPI×周期 值快照（版本化）
CREATE TABLE IF NOT EXISTS cockpit_kpi_value (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES cockpit_import_batch(id),
    kpi_code TEXT NOT NULL,
    cutoff_date TEXT NOT NULL,
    period_grain TEXT NOT NULL DEFAULT 'month',
    value REAL,
    numerator REAL,
    denominator REAL,
    target REAL,
    status TEXT,                         -- met / partial / miss
    data_status TEXT NOT NULL DEFAULT 'placeholder', -- ok / placeholder / manual
    calc_version TEXT,
    extra_json TEXT,
    UNIQUE(batch_id, kpi_code, cutoff_date, period_grain)
);

CREATE INDEX IF NOT EXISTS idx_cockpit_kpival_code
    ON cockpit_kpi_value(kpi_code, cutoff_date);
CREATE INDEX IF NOT EXISTS idx_cockpit_kpival_batch
    ON cockpit_kpi_value(batch_id);
"""

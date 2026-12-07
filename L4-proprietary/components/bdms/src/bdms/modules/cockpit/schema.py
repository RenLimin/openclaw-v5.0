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

-- 自动风险项（§3.5）：由状态码 2/3/5/6/8 + PROCESS-RISK 规则生成
CREATE TABLE IF NOT EXISTS cockpit_risk_item (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cutoff_date TEXT NOT NULL,
    risk_key TEXT NOT NULL UNIQUE,       -- cutoff + bi_pob_id + rule_code
    bi_pob_id TEXT,
    pob_title TEXT,
    state_code INTEGER,
    rule_code TEXT NOT NULL,
    level TEXT NOT NULL,                 -- 中 / 高
    title TEXT,
    dept TEXT,
    owner TEXT,
    customer_name TEXT,
    end_user_name TEXT,
    evidence_json TEXT,                  -- 判定依据（到期日/异常类型等）
    is_key_account INTEGER DEFAULT 0,
    auto_escalated INTEGER DEFAULT 0,    -- 重点客户是否自动升级
    current_status TEXT NOT NULL DEFAULT 'open', -- open/ack/escalated/suppressed/closed
    hit_count INTEGER NOT NULL DEFAULT 1,
    last_recalc_at TEXT,
    first_seen_cutoff TEXT,
    suppressed_until TEXT,               -- 抑制到期日（=下一周期截止日）
    closed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_cockpit_risk_cutoff
    ON cockpit_risk_item(cutoff_date);
CREATE INDEX IF NOT EXISTS idx_cockpit_risk_status
    ON cockpit_risk_item(current_status, cutoff_date);
CREATE INDEX IF NOT EXISTS idx_cockpit_risk_pob
    ON cockpit_risk_item(bi_pob_id);

-- 人工处置留痕（§3.6，D8/D9）
CREATE TABLE IF NOT EXISTS cockpit_risk_action (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    risk_key TEXT NOT NULL,
    action TEXT NOT NULL,                -- ack / escalate / suppress
    operator TEXT NOT NULL,
    action_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    reason TEXT,
    suppress_until TEXT,                 -- 仅 suppress；=下一周期截止日
    audit_hash TEXT,
    FOREIGN KEY(risk_key) REFERENCES cockpit_risk_item(risk_key)
);

CREATE INDEX IF NOT EXISTS idx_cockpit_risk_action_key
    ON cockpit_risk_action(risk_key, action_at);

-- 重点客户（§3.7，D10/D17）
CREATE TABLE IF NOT EXISTS cockpit_key_account (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT,
    end_user_name TEXT NOT NULL,
    annual_amount REAL DEFAULT 0,        -- 含税金额（D17）
    effective_year TEXT NOT NULL,
    auto_rule_hit INTEGER DEFAULT 0,     -- 年额≥50万（同一最终用户多合同合并计）
    manual_designated INTEGER DEFAULT 0, -- 人工核定
    designated_by TEXT,
    designated_at TEXT,
    status TEXT NOT NULL DEFAULT 'active', -- active / revoked
    note TEXT,
    UNIQUE(customer_name, end_user_name, effective_year)
);

CREATE INDEX IF NOT EXISTS idx_cockpit_keyacct_year
    ON cockpit_key_account(effective_year, status);
-- B class ONES raw snapshots (DESIGN-BCLASS-ONES-SLA §5)
CREATE TABLE IF NOT EXISTS ones_impl_task_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES cockpit_import_batch(id),
    task_number INTEGER NOT NULL,
    task_name TEXT,
    status_category TEXT,
    status_name TEXT,
    plan_start INTEGER,
    plan_end INTEGER,
    actual_start INTEGER,
    actual_finish INTEGER,
    create_time INTEGER,
    extra_json TEXT,
    UNIQUE(batch_id, task_number)
);
CREATE INDEX IF NOT EXISTS idx_ones_impl_snap_batch
    ON ones_impl_task_snapshot(batch_id, status_category);

CREATE TABLE IF NOT EXISTS ones_ticket_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES cockpit_import_batch(id),
    task_number INTEGER NOT NULL,
    task_name TEXT,
    status_category TEXT,
    status_name TEXT,
    priority TEXT,
    product TEXT,
    actual_start INTEGER,
    actual_finish INTEGER,
    create_time INTEGER,
    extra_json TEXT,
    UNIQUE(batch_id, task_number)
);
CREATE INDEX IF NOT EXISTS idx_ones_ticket_snap_batch
    ON ones_ticket_snapshot(batch_id, status_category);

CREATE TABLE IF NOT EXISTS cockpit_mature_product (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_name TEXT NOT NULL,
    match_mode TEXT NOT NULL DEFAULT 'contains',   -- contains / exact
    status TEXT NOT NULL DEFAULT 'active',         -- active / revoked
    designated_by TEXT NOT NULL DEFAULT 'Rex',
    designated_year INTEGER NOT NULL DEFAULT 2026,
    note TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE(product_name, designated_year)
);
CREATE INDEX IF NOT EXISTS idx_cockpit_mature_year
    ON cockpit_mature_product(designated_year, status);
"""

"""BDMS v2.1 新增模块表 — 合同/项目/售后/集成/知识库/看板。

设计约定：
- 所有业务表包含审计字段：created_at, updated_at, created_by, updated_by
- 所有业务表支持软删除：deleted_at（NULL = 未删除）
- 模块前缀：cr_ / pm_ / ct_ / rk_ / as_ / int_ / kb_ / dash_ / ch_
"""

# ===== 合同管理模块 =====



# ===== 项目管理模块 =====



# ===== 成本管理模块 =====




# ===== 利润管理模块 =====


# ===== 风险管理模块 =====



# ===== 售后管理模块 =====



# ===== 变更管理模块 =====



# ===== 数据集成模块 =====

INT_SCHEMA = """
CREATE TABLE IF NOT EXISTS int_staging (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_name TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    source_data TEXT,
    normalized_data TEXT,
    target_module TEXT NOT NULL,
    target_table TEXT,
    error_msg TEXT,
    retry_count INTEGER DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    processed_at TEXT,
    UNIQUE(connector_name, batch_id, source_id)
);
CREATE INDEX IF NOT EXISTS idx_int_staging_lookup
    ON int_staging(connector_name, batch_id, status);
CREATE INDEX IF NOT EXISTS idx_int_staging_target
    ON int_staging(target_module, target_table, status);

CREATE TABLE IF NOT EXISTS int_sync_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_name TEXT NOT NULL,
    batch_id TEXT NOT NULL UNIQUE,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    total_fetched INTEGER DEFAULT 0,
    new_count INTEGER DEFAULT 0,
    updated_count INTEGER DEFAULT 0,
    unchanged_count INTEGER DEFAULT 0,
    error_count INTEGER DEFAULT 0,
    params TEXT,
    started_at TEXT NOT NULL,
    completed_at TEXT,
    error_msg TEXT
);
CREATE INDEX IF NOT EXISTS idx_int_sync_log_connector
    ON int_sync_log(connector_name, started_at DESC);

-- 频率配置表
CREATE TABLE IF NOT EXISTS int_frequency_config (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_name TEXT NOT NULL UNIQUE,
    schedule TEXT NOT NULL DEFAULT 'manual',  -- manual | cron | event
    cron_expr TEXT,
    event_triggers TEXT,                      -- JSON array
    enabled INTEGER DEFAULT 1,
    last_triggered_at TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_int_freq_connector ON int_frequency_config(connector_name);

-- 死信队列表
CREATE TABLE IF NOT EXISTS int_dead_letter (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_name TEXT NOT NULL,
    batch_id TEXT NOT NULL,
    source_id TEXT NOT NULL,
    source_data TEXT,
    error_msg TEXT NOT NULL,
    error_type TEXT,                          -- auth | network | parse | validate | system
    retry_count INTEGER DEFAULT 0,
    max_retries INTEGER DEFAULT 3,
    status TEXT DEFAULT 'pending',            -- pending | retrying | resolved | abandoned
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    resolved_at TEXT,
    resolved_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_int_dl_status ON int_dead_letter(status);
CREATE INDEX IF NOT EXISTS idx_int_dl_connector ON int_dead_letter(connector_name);

-- 字段映射配置表
CREATE TABLE IF NOT EXISTS int_field_mapping (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    connector_name TEXT NOT NULL,
    target_module TEXT NOT NULL,
    target_table TEXT NOT NULL,
    source_field TEXT NOT NULL,
    target_field TEXT NOT NULL,
    transform_rule TEXT,
    is_required INTEGER DEFAULT 0,
    default_value TEXT,
    sort_order INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now', 'localtime')),
    UNIQUE(connector_name, target_module, target_table, source_field, target_field)
);
CREATE INDEX IF NOT EXISTS idx_int_fm_target ON int_field_mapping(target_module, target_table);
"""




# ===== 交付月报 v2.1 新增表 =====


# ===== 人工数据校准覆盖层 v1.0 =====


# ===== 确收分析 v2.1 新增表 =====

RR_EXT_SCHEMA = """
-- 手工调整留痕表
CREATE TABLE IF NOT EXISTS rr_edit_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    sheet TEXT NOT NULL,
    row_index INTEGER NOT NULL,
    column_name TEXT NOT NULL,
    original_value TEXT,
    new_value TEXT,
    edit_type TEXT NOT NULL,           -- dropdown / text / date / auto_fill
    operator TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS idx_rr_edit_month ON rr_edit_history(month, sheet);
CREATE INDEX IF NOT EXISTS idx_rr_edit_row ON rr_edit_history(month, sheet, row_index);

-- 导入校验结果表
CREATE TABLE IF NOT EXISTS rr_import_validation (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    month TEXT NOT NULL,
    sheet TEXT NOT NULL,
    row_index INTEGER NOT NULL,
    column_name TEXT,
    rule_code TEXT NOT NULL,           -- V01 ~ V12
    severity TEXT NOT NULL,            -- ERROR / WARNING
    message TEXT NOT NULL,
    original_value TEXT,
    corrected_value TEXT,
    status TEXT DEFAULT 'pending',     -- pending / confirmed / rejected
    operator TEXT,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    resolved_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_rr_val_month ON rr_import_validation(month, status);
"""

# ===== 确收分析 v3 新增表（ra_period/ra_caliber/ra_trend_row/ra_trend_cell）=====

RA_SCHEMA = """
-- 账期登记
CREATE TABLE IF NOT EXISTS ra_period (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    source_path TEXT,
    generated_at TEXT,
    row_counts TEXT,                  -- JSON: {sheet: count}
    extra TEXT,                       -- JSON: Engine 计算结果缓存
    UNIQUE(period)
);

-- 双口径快照
CREATE TABLE IF NOT EXISTS ra_caliber (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    caliber TEXT NOT NULL,            -- locked / dynamic
    total REAL NOT NULL,
    by_group TEXT,                    -- JSON: {新签: x, 递延: y}
    by_month TEXT,                    -- JSON: {202601: x, ...}
    created_at TEXT,
    UNIQUE(period, caliber)
);

-- 预算趋势分析行
CREATE TABLE IF NOT EXISTS ra_trend_row (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    row_index INTEGER NOT NULL,       -- 4-19
    category_group TEXT,              -- 递延 / 新签
    status TEXT,                      -- 状态描述
    init_count INTEGER,
    init_amount_wan REAL,
    normal_count INTEGER,
    normal_amount_wan REAL,
    exception_count INTEGER,
    exception_amount_wan REAL,
    disappear_count INTEGER,
    disappear_amount_wan REAL,
    future_count INTEGER,
    future_amount_wan REAL,
    check_count INTEGER,
    check_amount REAL,
    note TEXT,
    routing_audit TEXT,               -- JSON 审计
    amount_pending TEXT,
    needs_review INTEGER DEFAULT 0,  -- 1=须人工审核（规则自动产出/已知差额）
    UNIQUE(period, row_index)
);
CREATE INDEX IF NOT EXISTS idx_ra_trend_period ON ra_trend_row(period);

-- 预算趋势分析单元格（R19 等特殊单元格）
CREATE TABLE IF NOT EXISTS ra_trend_cell (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    row_index INTEGER NOT NULL,
    col_index INTEGER NOT NULL,
    value TEXT,
    UNIQUE(period, row_index, col_index)
);

-- ===== 确收分析 v1.1 增量表（DESIGN-DETAIL-REVENUE-ANALYSIS-v1.1 §10.1）=====

-- 偏差归因结果（Q1）
CREATE TABLE IF NOT EXISTS ra_attribution (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    perf_id TEXT NOT NULL,
    trigger_reason TEXT,
    status TEXT,
    reason TEXT,
    auto_filled INTEGER DEFAULT 0,
    context TEXT,
    created_at TEXT,
    UNIQUE(period, perf_id)
);
CREATE INDEX IF NOT EXISTS idx_ra_attr_period ON ra_attribution(period);

-- 分桶结果（Q2/Q3）
CREATE TABLE IF NOT EXISTS ra_bucket (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    perf_id TEXT NOT NULL,
    budget_fill TEXT,
    budget_trend TEXT,
    bucket_source TEXT,
    budget_fill_source TEXT,
    matched_oa INTEGER DEFAULT 0,
    matched_ones INTEGER DEFAULT 0,
    week_status TEXT,
    needs_review INTEGER DEFAULT 0,  -- 1=须人工审核（规则自动产出）
    created_at TEXT,
    UNIQUE(period, perf_id)
);
CREATE INDEX IF NOT EXISTS idx_ra_bucket_period ON ra_bucket(period);

-- 预警清单（Q4 新签消失等）
CREATE TABLE IF NOT EXISTS ra_alert (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    alert_type TEXT,
    perf_id TEXT,
    contract_no TEXT,
    amount REAL,
    context TEXT,
    resolved INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_ra_alert_period ON ra_alert(period);

-- 台账快照（Q6/Q7）
CREATE TABLE IF NOT EXISTS ra_snapshot (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    snapshot_type TEXT,
    data TEXT NOT NULL,
    created_at TEXT,
    UNIQUE(period, snapshot_type)
);

-- 年度目标（Q8）
CREATE TABLE IF NOT EXISTS ra_annual_target (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    year INTEGER NOT NULL,
    amount_wan REAL NOT NULL,
    updated_at TEXT,
    UNIQUE(year)
);
"""

# ===== 知识库模块 =====



# ===== 看板模块 =====



# ===== 领域事件（Outbox） =====

OUTBOX_SCHEMA = """
CREATE TABLE IF NOT EXISTS outbox_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event_type TEXT NOT NULL,
    aggregate_type TEXT NOT NULL,
    aggregate_id TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    published_at TEXT DEFAULT NULL,
    status TEXT NOT NULL DEFAULT 'pending'  -- pending | published | failed
);
CREATE INDEX IF NOT EXISTS idx_outbox_status ON outbox_events(status);
CREATE INDEX IF NOT EXISTS idx_outbox_created ON outbox_events(created_at);
"""


# ===== 系统级：导入校验错误（v2.1 P2，ProjectValidator 依赖）=====

IMPORT_ERRORS_SCHEMA = """
CREATE TABLE IF NOT EXISTS sys_import_errors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_no TEXT NOT NULL,
    sheet TEXT,
    row_index INTEGER,
    field_name TEXT,
    error_type TEXT NOT NULL,             -- missing/invalid/duplicate/format
    error_message TEXT NOT NULL,
    severity TEXT DEFAULT 'error',        -- error/warning
    raw_value TEXT,
    created_at TEXT DEFAULT (datetime('now', 'localtime'))
);
CREATE INDEX IF NOT EXISTS idx_sys_import_errors_batch ON sys_import_errors(batch_no);
"""

"""业务数据表 —— 动态宽表存储。

设计决策：
交付月报的 Sheet 是 83/84/38/23/27 列的宽表，且列定义会随业务演进。
硬编码 83 个字段 → schema 迁移噩梦。因此采用「宽表 JSON 行」模式：

优点：
- 列定义变化无需 DDL
- Excel 导出直接还原原始列序
- 统计查询用 SQLite json_extract（够用）

确收模块同理：rr_sheet_row(sheet, period, row_index, data JSON)
但确收有明确的强类型关键字段（contract_no 等），因此额外建索引列。
"""

# 业务表 schema（追加到 core/db.py 的 SCHEMA 之外，按模块加载）。
# 2026-12-18 组件精简后仅保留确收(RR)；DR/看板 schema 随死模块下线。

RR_SCHEMA = """
-- ===== 确认收入模块（模块2）=====

-- 确收报表 Sheet 行存储（含索引列便于查询）
CREATE TABLE IF NOT EXISTS rr_sheet_row (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,              -- YYYYMM
    sheet TEXT NOT NULL,
    row_index INTEGER NOT NULL,
    contract_no TEXT,                  -- 索引列：合同编号
    category TEXT,                     -- 索引列：分类（递延/新签）
    archive_month TEXT,                -- 索引列：归档月份
    perf_id TEXT,                      -- 索引列：履约ID
    data TEXT NOT NULL,
    UNIQUE(period, sheet, row_index)
);
CREATE INDEX IF NOT EXISTS idx_rr_sheet ON rr_sheet_row(period, sheet);
CREATE INDEX IF NOT EXISTS idx_rr_contract ON rr_sheet_row(contract_no);
CREATE INDEX IF NOT EXISTS idx_rr_archive ON rr_sheet_row(archive_month);

CREATE TABLE IF NOT EXISTS rr_sheet_meta (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    period TEXT NOT NULL,
    sheet TEXT NOT NULL,
    columns TEXT NOT NULL,
    row_count INTEGER DEFAULT 0,
    UNIQUE(period, sheet)
);
"""


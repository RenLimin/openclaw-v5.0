"""受控指标注册表（D12）+ KPI 值快照写入 + 三态判定。

- registry 只存元数据与 algorithm_ref，**绝不存可执行自由 SQL**；每个指标唯一纯函数。
- 15 个 KPI 种子代码内置（A 现有 / B 待 ONES 视图 / C 人工填报）。
- tolerance 为 amber 容差带：ge 方向 value>=target 为 met，>=target-tol 为 partial，否则 miss；
  le 方向 value<=target 为 met，<=target+tol 为 partial，否则 miss。
  初值由 Rex 校准、按季复盘（DESIGN §3.3）。
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Optional

SEED_VERSION = "cockpit-kpi-seed-1.0"
CALIBER_VERSION = "v1.0"

# code, 名称, 权重, 目标, 方向, 容差, 责任部门, 类型, 数据类, algorithm_ref, 单位
@dataclass(frozen=True)
class KpiDef:
    code: str
    name: str
    weight: float
    target: Optional[float]
    target_op: str           # ge / le
    tolerance: float
    owner_dept: str
    kpi_type: str
    data_class: str          # A / B / C
    algorithm_ref: str
    unit: str = "rate"


KPI_SEED: list[KpiDef] = [
    KpiDef("K1", "新签确收度", 0.15, 0.56, "ge", 0.05, "交付中心", "确收", "A",
           "cockpit.recognition.compute_k1_k2"),
    KpiDef("K2", "递延确收度", 0.15, 1.00, "ge", 0.05, "交付中心", "确收", "A",
           "cockpit.recognition.compute_k1_k2"),
    KpiDef("K3", "材料合格率", 0.10, 0.98, "ge", 0.02, "交付中心", "材料", "A",
           "cockpit.material_quality.combined_rate"),
    KpiDef("K4", "交付计划偏差率", 0.10, 0.5, "le", 0.1, "项目管理部", "交付", "A",
           "cockpit.deviation.aggregate", unit="month"),
    KpiDef("K5", "实际交付偏差率", 0.10, 0.20, "le", 0.05, "项目管理部", "交付", "A",
           "cockpit.deviation.aggregate"),
    KpiDef("K6", "实施部署及时率", 0.05, 1.00, "ge", 0.05, "交付技术部", "实施", "B",
           "cockpit.ones_sla.implementation_rate"),
    KpiDef("K7", "工单解决及时率", 0.05, 0.95, "ge", 0.03, "交付技术部", "工单", "B",
           "cockpit.ones_sla.ticket_rate"),
    KpiDef("K8", "AI 赋能-项目数", 0.05, 4, "ge", 0, "交付中心", "AI赋能", "C",
           "manual.kpi8", unit="count"),
    KpiDef("K9", "AI 赋能-客户数", 0.03, 2, "ge", 0, "交付中心", "AI赋能", "C",
           "manual.kpi9", unit="count"),
    KpiDef("K10", "AI 赋能-收入", 0.02, 2, "ge", 0, "交付中心", "AI赋能", "C",
           "manual.kpi10", unit="count"),
    KpiDef("K11", "资产沉淀-团队提交", 0.03, 10, "ge", 0, "交付中心", "资产", "C",
           "manual.kpi11", unit="count"),
    KpiDef("K12", "资产沉淀-采纳", 0.02, 10, "ge", 0, "交付中心", "资产", "C",
           "manual.kpi12", unit="count"),
    KpiDef("K13", "客户投诉率(交付项目)", 0.05, 0.01, "le", 0.005, "客户服务部", "投诉", "C",
           "manual.kpi13"),
    KpiDef("K14", "客户投诉率(实施工单)", 0.05, 0.01, "le", 0.005, "客户服务部", "投诉", "C",
           "manual.kpi14"),
    KpiDef("K15", "工单时长下降", 0.05, -0.05, "le", 0.02, "交付技术部", "工单", "B",
           "cockpit.ones_sla.ticket_duration_change"),
]


def seed_registry(conn: sqlite3.Connection, *, replace: bool = False) -> int:
    """幂等写入 15 行种子。默认不覆盖已有校准（tolerance/target）；replace=True 全量刷新。"""
    n = 0
    for d in KPI_SEED:
        if replace:
            conn.execute(
                """INSERT INTO cockpit_kpi_registry
                   (kpi_code,kpi_name,weight,target,target_op,tolerance,owner_dept,
                    kpi_type,data_class,algorithm_ref,caliber_version,unit,enabled,seed_version)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)
                   ON CONFLICT(kpi_code) DO UPDATE SET
                     kpi_name=excluded.kpi_name, weight=excluded.weight,
                     target=excluded.target, target_op=excluded.target_op,
                     tolerance=excluded.tolerance, owner_dept=excluded.owner_dept,
                     kpi_type=excluded.kpi_type, data_class=excluded.data_class,
                     algorithm_ref=excluded.algorithm_ref,
                     caliber_version=excluded.caliber_version, unit=excluded.unit,
                     seed_version=excluded.seed_version""",
                (d.code, d.name, d.weight, d.target, d.target_op, d.tolerance,
                 d.owner_dept, d.kpi_type, d.data_class, d.algorithm_ref,
                 CALIBER_VERSION, d.unit, SEED_VERSION))
        else:
            conn.execute(
                """INSERT OR IGNORE INTO cockpit_kpi_registry
                   (kpi_code,kpi_name,weight,target,target_op,tolerance,owner_dept,
                    kpi_type,data_class,algorithm_ref,caliber_version,unit,enabled,seed_version)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1,?)""",
                (d.code, d.name, d.weight, d.target, d.target_op, d.tolerance,
                 d.owner_dept, d.kpi_type, d.data_class, d.algorithm_ref,
                 CALIBER_VERSION, d.unit, SEED_VERSION))
        n += 1
    conn.commit()
    return n


def classify_status(value: Optional[float], target: Optional[float],
                    target_op: str, tolerance: float) -> Optional[str]:
    """三态：met / partial / miss。value 或 target 缺失（占位）→ None。"""
    if value is None or target is None:
        return None
    if target_op == "ge":
        if value >= target:
            return "met"
        if value >= target - tolerance:
            return "partial"
        return "miss"
    else:  # le
        if value <= target:
            return "met"
        if value <= target + tolerance:
            return "partial"
        return "miss"


def upsert_kpi_value(conn: sqlite3.Connection, *, batch_id: int, kpi_code: str,
                     cutoff_date: str, period_grain: str = "month",
                     value: Optional[float] = None, numerator: Optional[float] = None,
                     denominator: Optional[float] = None, target: Optional[float] = None,
                     data_status: str = "placeholder", calc_version: Optional[str] = None,
                     extra_json: Optional[str] = None,
                     tolerance: float = 0.0, target_op: str = "ge") -> dict:
    """幂等写 KPI 值快照；按 (batch,code,cutoff,grain) upsert，status 由三态规则算。"""
    status = classify_status(value, target, target_op, tolerance)
    conn.execute(
        """INSERT INTO cockpit_kpi_value
           (batch_id,kpi_code,cutoff_date,period_grain,value,numerator,denominator,
            target,status,data_status,calc_version,extra_json)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(batch_id,kpi_code,cutoff_date,period_grain) DO UPDATE SET
             value=excluded.value, numerator=excluded.numerator,
             denominator=excluded.denominator, target=excluded.target,
             status=excluded.status, data_status=excluded.data_status,
             calc_version=excluded.calc_version, extra_json=excluded.extra_json""",
        (batch_id, kpi_code, cutoff_date, period_grain, value, numerator, denominator,
         target, status, data_status, calc_version, extra_json))
    conn.commit()
    return {"kpi_code": kpi_code, "status": status, "data_status": data_status}

# OPERATIONS — 交付经营驾驶舱（Cockpit）验收操作手册 v1.0

> 版本：v1.0（2026-12-07）| 编制：Jerry 🦞
> 配套：`DESIGN-DASHBOARD-COCKPIT-v1.0.md`、`DESIGN-BCLASS-ONES-SLA-v1.0.md`、`KPI-DICTIONARY-v1.0.md`
> 适用：本会话建设范围 —— K6/K7（B 类 SLA）接入驾驶舱 + K15 成熟产品清单 Web 维护
> 数据库：正式库 `data/bdms.db`（B 类快照批次 id=2 实施 / id=3 工单，数据截止 2026-12-06）

---

## 1. 访问入口

| 项 | 值 |
|---|---|
| URL | **http://127.0.0.1:8000/cockpit/** （末尾 `/` 可省略：`/cockpit`） |
| 部署形态 | **方案A 单端口**：驾驶舱路由并入 BDMS 主应用（`bdms.web.main`），全系统只占 8000 一个端口 |
| 进程/自启 | launchd `com.bdms.server`（`~/Library/LaunchAgents/com.bdms.server.plist`），RunAtLoad + KeepAlive，**开机自启/崩溃自动拉起** |
| 健康检查 | http://127.0.0.1:8000/cockpit/api/health → `{"ok":true}` |

服务由 launchd 托管，正常情况无需手动启动。如需手动重启：

```bash
launchctl kickstart -k "gui/$(id -u)/com.bdms.server"
```

> 历史说明：驾驶舱曾以独立子应用单独跑在 8391；2026-12-08 起按方案A并入 8000 主应用，8391 已停用，不再单独起 uvicorn。

---

## 2. 页面分区（自上而下）

1. **九级履约状态分布**（A 类 POB 状态机；无 A 类快照时卡片显示「—」，不影响下方 KPI 表）
2. **受控指标（注册表 15 项）** —— K1…K15 全表，列：编码 / 指标 / 类 / 值 / 目标 / 判定 / 数据态 / 数据截止 / 责任
3. **风险清单（Top 100，高风险优先）** —— 每行可「确认 / 升级 / 忽略」（升级/忽略需填原因）
4. **重点客户候选（D17 · 含税年额≥50万 · 待人工核定）** —— 「当年归档 / 跨年累计」切换
5. **K15 成熟产品清单维护** —— 本期重点，见 §4

---

## 3. 本期 KPI 真值（验收基准，正式库 2026-12-06 派生）

| 指标 | 值 | 分子/分母 | 数据态 | 含义 |
|---|---|---|---|---|
| **K6** 实施计划完成及时率 | **0.2（20%）** | 1 / 5 | live-partial | 13 总数，5 可评，1 及时，8 计划未知不计入；覆盖率 0.385 |
| **K7** 工单响应及时率 | **0.0294（2.94%）** | 1 / 34 | live | 43 总数，34 可评，1 及时，覆盖率 0.791 |
| **K15** 成熟产品交付效率同比 | **—（空）** | 0 / 0 | live-partial | 成熟清单为空，n_current=0/n_baseline=0，**显式留空不冒充** |

> K7 低值含批量补录污染（实施起止 `2025-04-08 → 2026-12-02`，约 14472h）。系统不人为剔除，仅在数据态/口径中披露；后续 ONES 侧核对。
> A 类指标数据截止 `2026-10-23`，B 类 `2026-12-06`，两类不同截止日在同表共存（「数据截止」列分别显示）。

---

## 4. 人工验收操作步骤（K15 成熟产品清单）

### 步骤 0：进入
打开 http://127.0.0.1:8000/cockpit/ ，滚动到 **「K15 成熟产品清单维护」**。初始清单为空，KPI 表 K15 行「值」列为 `—`、数据态 `live-partial`。

### 步骤 1：加入一个成熟产品
- 产品名：输入 `威胁感知`
- 匹配：保持 `包含匹配`（contains；可选 `精确匹配` exact）
- 备注：可留空
- 点击 **「加入清单」**
- 预期：清单表新增一行（状态 active，核定人 Rex，含更新时间），`mpsummary` 计数 +1

### 步骤 2：重算 K6/K7/K15
- 点击 **「重算 K6/K7/K15」**
- 预期：K15 行「值」由 `—` 变为 **+254.3%（2.543，live）**（正式库「威胁感知」命中 n_current=47 / n_baseline=170）；K6/K7 保持 §3 真值不变
- 注：K15 =（2026 中位时长 vs 2025 中位时长）同比，成熟产品应更快，正值越大表示改善越多；具体正负随命中样本变化

### 步骤 3：撤销
- 在该产品行点 **「撤销」**
- 再次点 **「重算 K6/K7/K15」**
- 预期：该产品状态变 revoked；K15 回到 `—` / live-partial

### 边界行为（可顺带验证）
- 同名重复「加入清单」→ 不新增，原记录 **重新生效（reactivate）**，复用原 id
- 对已撤销记录再点撤销 → 接口返回 404
- 产品名留空 / 匹配模式非法 → 接口 400，拒绝写入
- 无 ONES 快照时点「重算」→ 返回 400「尚无 ONES 快照，请先采集」（当前正式库已有快照，不会触发）

---

## 5. HTTP API（供核验，均为真实接口非 mock）

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/cockpit/api/health` | 健康 |
| GET | `/cockpit/api/kpis` | 15 项 KPI（条目键 `kpi_code`/`value_cutoff`） |
| GET | `/cockpit/api/mature-products?year=2026` | 成熟清单 |
| POST | `/cockpit/api/mature-products` | body `{product_name, match_mode, note, designated_by}` |
| POST | `/cockpit/api/mature-products/{id}/revoke` | 撤销 |
| POST | `/cockpit/api/bclass/recompute` | 基于最新 B 类快照重算 K6/K7/K15 |

---

## 6. 每日自动采集（launchd 调度，2026-12-08 起）

- `com.bdms.bclass-daily`（`~/Library/LaunchAgents/com.bdms.bclass-daily.plist`）**每天 06:30** 执行 `scripts/bclass_daily.py`：
  ONES GraphQL 直连（**禁用环境代理**，避免本地 Clash 未运行时误报）→ 落原始快照（cutoff=当天）→ 重算 K6/K7/K15 → 写 KPI 值。
- 同日重复触发幂等：同一 (file_sha256, cutoff) 复用批次，不产生重复快照。
- 数据源不可用（cookie 失效/网络）→ 显式失败 exit 2，日志 `logs/bclass_daily.log`，不静默产占位值。
- 手动触发：`launchctl kickstart -k "gui/$(id -u)/com.bdms.bclass-daily"`。

## 6. 注意事项

- 成熟产品清单只通过 **Web UI 维护**，落库到独立表 `cockpit_mature_product`；**不要手改 yaml**。
- 写正式库前已备份 `data/bdms.db.bak-20261207-pre-bclass`。
- 撤销是软删除（status=revoked），可被同名「加入」重新激活，全程留痕（created_at/updated_at、核定人）。

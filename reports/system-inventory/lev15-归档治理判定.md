# LEV-15 实测判定：归档治理 —— L0-gateway 处置修正

> 2026-12-29 · 整改执行 Wave 2 · 状态：**方案修正完成**（L0-gateway 归档形式与 08 原文不同）

## 实测发现（与 08 方案冲突）

08 Part 3.3 LEV-15 原文：「L0-gateway（29 文件）| ADR-037 拍板不生产 | **移 `.deprecated/`** + registry deprecated，磁盘保留」。

**实测证据链**：

1. **ADR-037（2026-11-27 Rex 拍板，`docs/architecture/adr/ADR-202611-037`）§专门一节已决**：
   - 采纳方案 A = **正式移交运行时原生通道 + 归档为参考设计**
   - 处置动作（150 行）：**`L0-gateway/README.md` / `DESIGN.md` 状态标记改为 📋 架构预留（参考设计）**——**不是物理移动**。
2. **ADR-037 处置已完整落地**：
   - `L0-gateway/README.md:3` 状态已标「📋 架构预留（参考设计）· 已移交运行时原生通道」
   - `01-asset-inventory.md` L0 段已反映该状态
   - `gen_asset_inventory.py` L0 段按 README 组件表据实登记（`auth-gateway/channel-router/session-manager` 三组件）
   - 测试 `test_l0_gateway_section_listed` 固化「三组件入册 + 状态=架构预留」
3. **物理移动的破坏性**（实测验证）：
   - `gen_asset_inventory.py` L0 段硬读 `REPO_ROOT/"L0-gateway"`；移动后 L0 段变「不可用」
   - 测试断言 `L0-gateway/components/{comp}/` 路径 → 必挂
   - 与 ADR-037「保留参考设计」语义冲突（骨架代码作为未来非 OpenClaw 运行时接入层参考）

## 判定：L0-gateway 归档**已完成**（以 ADR-037 形式），不物理移动

| 08 方案 | 实测判定 | 依据 |
|---|---|---|
| 移 `.deprecated/` | **不改**（原地保留） | ADR-037 已决=状态标记，非移动 |
| registry deprecated | **不适用**（L0-gateway 非能力条目，无 registry entry） | registry 无 L0 条目（先例：session-isolation-sharing 归档也无条目） |
| 磁盘保留 | ✅ 保留 | ADR 语义 |

## 08 文档修正

Part 3.3 表格 L0-gateway 行改为：
> L0-gateway（29 文件）| ADR-037 拍板不生产 | **已完成归档（状态标记 📋 架构预留，ADR-037 形式），不物理移动** | 磁盘保留

## 附带修复（本 LEV 顺手完成）

1. `gen_asset_inventory.py render_components` 补**隐藏目录跳过**（`.deprecated` 等不当作组件计数）——修复存量 bug。
2. `test_gen_asset_inventory.py` 断言 `finance-engine | 51` → `25`（顶层 py 口径校准，旧值过时）。

---
*LEV-15 · 实测推翻 08「物理移动」方案，修正为「ADR-037 状态标记已完成，不移动」；附带修复生成器隐藏目录 bug 与过时断言。*

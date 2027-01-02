# W8 设计：可移植性收口与运行时适配收尾（Portability Hardening）

> 状态：**设计待 owner 审核**（2027-01-02，Jerry 起草；未审核不开工）
> 上游：W7（跨层 import 收口，硬违规 0 / ADR-041 例外 15）+ fresh-machine drill 子集实测
> 业务目标（owner 2027-01-02）：夯实系统核心架构
> 事实基线：registry 117 entry；层扫描 1583 文件；runtime_hits 177；deprecated 8

---

## 1. 为什么是 W8

W7 解决了「层与层之间的 import 拓扑」，但层扫描器留下的 **177 个 `runtime_hits`（D03 运行时适配候选）**
尚未分流；fresh-machine drill 子集又证明「clone 出来 ≠ 环境自洽」（git hooks 不随 clone 带入，已补 runbook）。
两者指向同一件事：**系统在「本机/本人账户」之外能否干净重建**。W8 把它收口到可量化、可盲测的程度。

## 2. 177 候选实测分流（已机器分类，非拍脑袋）

| 类别 | 文件数 | 性质 | W8 处置 |
|---|---|---|---|
| `Path.home()`/`expanduser` 可移植 | 58 | ✅ 合理（跨用户自适应） | 登记为「合规直调」，不计债 |
| `/tmp/openclaw/*` 临时目录 | 16 | ✅ 合理（跨平台临时区，建议改 `tempfile`） | 低优先清理 |
| probe/ 一次性调试脚本 | 16 | ⚠️ 噪声（不应在生产树被扫） | 归档或移出（见决策 D-2） |
| 生产代码硬编码 `/Users/bangcle` | 12 | ❌ 真债（换用户即断） | 改 `Path(__file__)`/env/`Path.home()` |
| 测试夹具硬编码 `/Users/bangcle` | 14 | ❌ 真债（同 lifecycle 事故根因） | 改 fixture/相对路径 |
| 端口注释/绑定说明 | — | ✅ 文档性 | 不计债 |

> 真债集中在**未登记资产 `L3-business/webdisk-kb-capture`**（无 registry 条目、无测试、
> `solver/*.py` 写死 `ASSET="/Users/bangcle/..."`、`probe/` 16 个一次性脚本、`downloads/` 数据目录）。

## 3. 范围（波次）

- **W8-A（只读盘点，可自动）**：给 177 候选逐条打「合规/真债/噪声」标签落 JSON；
  扫全部硬编码 `/Users/bangcle`（含 shell/node，不止 Python）；产出未登记资产清单。
- **W8-B（低风险可逆，可自动）**：
  - 测试夹具去硬编码（14 处，改相对路径/fixture）；
  - `/tmp/openclaw` → `tempfile.mkdtemp`/env 覆盖（16 处，保留下沉默认）；
  - 生产 12 处绝对路径改自适应（逐个提交、逐个跑测试）。
- **W8-C（需 owner 裁决）**：
  - webdisk-kb-capture 身份裁决（补登记+测试 vs 归档，见 D-2）；
  - C8 环境侧 `pip install -e office-engine/ocr-engine`（PEP 668，见 D-3）；
  - 完整 fresh-machine S0–S10 盲跑（需空白 macOS 用户 + sudo + 凭据，见 D-4）。

## 4. 机器验收口径（候选 D11–D14，承接 W7-D01…D10）

| 编号 | 检查 | 通过标准 |
|---|---|---|
| W8-D11 | 生产代码硬编码用户主目录 | 0 处 `/Users/<特定用户>`（探针/template 除外，需 allowlist 注释） |
| W8-D12 | 测试夹具可移植 | 0 处硬编码用户主目录；测试在任意 cwd/任意 HOME 通过 |
| W8-D13 | 未登记资产 | 0 个「有代码+被引用但无 registry 条目」的自建资产 |
| W8-D14 | 完整盲跑 | 空白 macOS 按 runbook ≤120min 重建，health 100% 绿，出 `drill-report-2027Q1.md` |

## 5. 待 owner 决策（开工前一次拍板）

- **D-1（收入确认语义）**：独立于 W8，见本汇报正文 `_DESC_PERIOD_KW` 泛词问题——owner 亲自裁决。
- **D-2（webdisk-kb-capture）**：该资产是活的网盘采集工具还是历史一次性项目？
  - 选项 A：补登记 registry + 补 DESIGN/测试 + 去硬编码（作为正式 L3 收口）；
  - 选项 B：整体移入 `archive/`（若已不用），downloads/probe 不入库。
  - 默认（不拍板）：**先不动代码，仅在 W8-A 盘点中登记为「未登记资产」**，不影响他物。
- **D-3（C8 pip install -e）**：系统 Python 受 PEP 668 拦截。
  - 选项 A：建仓内 `.venv`（`python3 -m venv` + `pip install -e`），runbook 固化；
  - 选项 B：`pip install -e --break-system-packages`（简单但污染系统 Python）；
  - 选项 C：暂不装（保留仓内回退，C8 代码已双通道）。
  - 默认：**C**（回退已可用，不急于污染环境；待完整 drill 时在空白用户里用 venv 验证）。
- **D-4（完整盲跑环境）**：新建隔离 macOS 用户需 sudo 密码（headless 无法交互）。
  - 需 owner 在终端执行一次性建号命令（我提供），或指定一台空白 VM；凭据（PAT+4 key）需 owner 重放。
  - 默认：**本轮只跑已验证的隔离 clone 子集，完整 S0–S10 待 owner 给环境**。
- **D-5（probe/ 16 脚本）**：归档还是就地标注 `@deprecated-once`？默认：随 D-2 一并裁决，不单独动。

## 6. 安全边界

- 不改任何收入确认语义（D-1 owner 裁决后单独走）；
- 不删 8 个 deprecated（owner 禁区，只归档）；
- 不碰客户数据/downloads；硬编码改造逐个提交、逐个测试，不用 `git add -A`；
- 生成物（reports/、盘点 JSON）不入库。

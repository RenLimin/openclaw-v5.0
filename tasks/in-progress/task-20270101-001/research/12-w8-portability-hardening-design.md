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

## 2. 177 候选实测分流 + W8-A 精确扫描（2027-01-02 晚，机器实测）

### 2.1 runtime_hits 177 粗分流（W7 扫描器遗留）

| 类别 | 文件数 | 性质 |
|---|---|---|
| `Path.home()`/`expanduser` 可移植 | 58 | ✅ 合理（跨用户自适应） |
| `/tmp/openclaw/*` 临时目录 | 16 | ✅ 合理（建议改 `tempfile`，低优先） |
| probe/ 一次性调试脚本 | 16 | ⚠️ 噪声（未登记资产内） |
| 生产代码硬编码 `/Users/bangcle` | 12 | ⚠️ 初判真债（见下，已被 W8-A 精确扫描修正） |
| 测试夹具硬编码 | 14 | ⚠️ 同上 |
| 端口注释/绑定说明 | — | ✅ 文档性 |

### 2.2 W8-A 精确扫描（按 registry 资产目录 + 排除运行副产物）

> 初判 12 处生产硬编码经精确扫描**修正为 0**——那 12 处是未登记资产 webdisk-kb-capture 的 solver/probe，不属于已登记资产债务。

| 类别 | 处数 | 文件数 | 性质 | 处置 |
|---|---|---|---|---|
| plist launchd 绝对路径 | 126 | 20 | ⚠️ launchd 必需绝对路径，但硬编码用户名 | 生成器改用 `$HOME`/变量（D-6） |
| sh 脚本硬编码 | 55 | 13 | ❌ 真债（换用户即断） | 改 `$HOME`/`$(dirname $0)`（W8-B） |
| Python 测试夹具硬编码 | 44 | ~15 | ⚠️ 初判真债，**W8-B 实测修正为 2 处** | uid 反查真实 HOME（已修 `532ea9e9`） |
| Python 生产代码硬编码 | 0 | 0 | ✅ 无债 | — |
| 运行副产物（logs/data/.venv/.db）被 git 跟踪 | 2879 | — | ⚠️ 仓库卫生债 | 脱管/ignore（D-7） |
| 未登记资产 webdisk-kb-capture | 27 py | 0 tests | ⚠️ 身份待裁决 | D-2 |

> sh 大头：`backlog-clean-b4.sh`（37 处）；plist 大头：20 个 LaunchAgent。
> 运行副产物 2879 处硬编码多为 logs/data 内的路径记录，是仓库卫生问题（git 跟踪了不该跟踪的文件），非代码债。

### 2.3 W8-B 实测修正（2027-01-02 晚）

| 初判 | 实测 | 处置 |
|---|---|---|
| 测试夹具 44 处真债 | **仅 2 处真债**（HOME 硬依赖）；余 35 处是样本输入字符串/断言字面量 | 已修 2 处 `532ea9e9`；余不改（避免无意义 churn） |
| plist 126 处真债 | launchd 绝对路径（平台固有约束），D-6 裁决维持 | 不动 |
| setup_agents.sh 4 处 | openclaw.json 配置生成值（语义上须绝对路径） | 保留 |
| deploy_readiness.py 4 处 | 检查器**故意**匹配 `/Users/bangcle` 以报告检出数（功能本身） | 保留 |
| generate_dr_*.log / .coverage | 未跟踪运行副产物（git 未入库） | 无脱管动作 |

> W8-D12 判据实测方法：`HOME=/tmp/fakehome PYTHONPATH=<user-site> pytest`，
> 真债仅出现在「测试自身依赖真实 HOME」的两处；其余样本字符串不解析 HOME 故通过。

## 3. 范围（波次，W8-A 已执行完毕）

- **W8-A ✅（只读盘点，已跑）**：177 候选打标 + 全量硬编码扫描 + 未登记资产清单；输出 `/tmp/w8-audit.json`。
- **W8-B（低风险可逆，可自动）** ✅ 已完成（2027-01-02 晚）：
  - sh 55 处去硬编码（backlog-clean 37 + 7 运行脚本 $HOME + 4 config 测试 + 4 L2 skill self_test）→ `94007afa`
  - 测试夹具 HOME 硬依赖 3 处修（uid 反查）→ `532ea9e9` `d50b803e`
  - web-common 视觉测试 7 文件 → `f3966c64`
  - L4 skills self_test 3 + reports 盘点脚本 2 → `0e4cd764`
  - 保留（判定非债）：plist launchd 绝对路径、setup_agents 配置生成值、deploy_readiness 检查器功能、样本输入字符串、backups 冻结归档。
- **W8-C（需 owner 裁决）** ✅ D-2=D-3 已裁决并执行（2027-01-02 晚）：
  - **D-2=A** webdisk-kb-capture 补登记收口完成：registry L3 条目 + DESIGN.md + sanity 测试（4 用例）+ 6 文件去硬编码 + 68 产物脱管 → `dd6a3ab9`
  - **D-3=B** office-engine `pip install -e . --break-system-packages --no-build-isolation` 已装（editable 指向 src），组件 65 测试全过；系统 Python 被污染（owner 拍板 B，可接受）
  - **D-4** 待环境：本机非空机无法完整 S0-S10（已登记 blocked 待办，deadline 2027-01-31）；可选项=本机隔离用户半盲跑（局限：测不到空机安装耗时段）。
    - **半盲跑子集已跑（2027-01-02 晚）**：隔离 clone（/tmp/w8-drill，HEAD=dd6a3ab9）→ registry validate 复现「hooks 未装」失败 → install-hooks.sh 修复 → 8 条 health 全过；manifest_reconcile 发现 D-2=A 遗漏（manifest 未重生成）→ 已修 `d52ba5a0`。验证了 runbook S3 修复路径 + S9 对账。
  - D-5（probe 处置）随 D-2 已收口：probe 代码保留、产物脱管
  - D-6（plist）维持 B；D-7（副产物）低优先待续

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
- **D-6（plist 用户名硬编码）**：launchd 需绝对路径，但 20 个 plist 硬编码 `/Users/bangcle`。
  - 选项 A：改由生成器（现有 plist 生成脚本）用 `$HOME` 展开写入；
  - 选项 B：维持现状（launchd 作业本就绑定本机用户，用户名固定合理）；
  - 默认：**B**（launchd 是用户级作业，硬编码用户名是平台固有约束，不算可移植性债；
    fresh-machine 盲跑时会验证生成器在新用户下重装）。
- **D-7（运行副产物入仓）**：logs/data/.venv/.db 被 git 跟踪（2879 处硬编码路径记录）。
  - 默认：**脱管 + `.gitignore`（`git rm --cached` 磁盘保留）**，属仓库卫生债，不删磁盘文件；
    列为 W8-B 低优先项，逐个目录处理避免误伤。

## 6. 安全边界

- 不改任何收入确认语义（D-1 owner 裁决后单独走）；
- 不删 8 个 deprecated（owner 禁区，只归档）；
- 不碰客户数据/downloads；硬编码改造逐个提交、逐个测试，不用 `git add -A`；
- 生成物（reports/、盘点 JSON）不入库。

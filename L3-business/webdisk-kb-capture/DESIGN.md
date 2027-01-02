# DESIGN — webdisk-kb-capture 微盘知识库采集

> 状态：stable（2027-01-02 W8-C D-2=A 补登记收口）
> 层：L3 通用业务（components）
> 权威源：`registry.yaml`（id: webdisk-kb-capture）
> 上游业务：Bangcle 产品知识库更新（企微微盘「安全监测开发部」空间 → 知识库）

## 1. 目标

自动下载企微微盘空间资料（安全监测开发部），解包归档为真实文件，更新 Bangcle 产品知识库。
枚举 4203 条目（唯一文件 947 个），风控窗口短且不规则，需要**探针联动自动续传**而非人工盯守。

## 2. 关键设计（逆向实测结论，2026-12-23/24）

### 2.1 真实下载链

均需 `?sid=<wedrive_sid cookie>&r=<随机>`，form 编码：

| 步骤 | 接口 | 作用 |
|---|---|---|
| 1 | `POST /diskauth/get_auth_info` `func=5` | 权限检查（ret:0） |
| 2 | `POST /webdisk/download` `func=2` | **仅垃圾检查**（293B is_ban），非下载 |
| 3 | `POST /diskfile/batch_down` `func=1` | **真下载**，返回 `body.url`（32 字符 down_code） |

落盘是 POSIX tar 包（文件名 `.tar`），必须 `tarfile` 解包取真实 PDF/DOCX。
落盘目录 = Chrome `default_directory`（实测 `/tmp/openclaw/downloads`；`Browser.setDownloadBehavior` 在 headless 下不生效，勿依赖）。

### 2.2 风控节奏（实测）

- 错误码 `-28092` / `-9410` / `-20003` = 风控/限流
- 解封窗口短且不规则（曾 8h 连续 ret=0，也曾在 1h 内复封）
- **探针联动**：`wd_cooling_probe.py` 探测到 ret=0 自动拉起 `wd_download_batchdown.py --resume`

### 2.3 目录职责

| 目录 | 职责 | 是否入库 |
|---|---|---|
| `solver/` | 核心下载器（探针/续传/批量） | ✅ 代码 |
| `probe/` | 一次性调试/探测脚本 | ✅ 代码（状态产物不入库） |
| `manifest/` | 枚举清单 + 下载状态 | ✅ |
| `mapping/` | 文件→产品映射 | ✅ |
| `downloads/` | 下载原始文件（3.2G） | ❌ gitignore |
| probe/solver 状态产物 | JSON/lock/png | ❌ gitignore（运行时重生成） |

## 3. 可移植性（W8-C D-2=A 收口）

- `ASSET`/`ROOT` 均改 `Path(__file__).resolve().parents[1]` 自推导（2027-01-02）
- 路径口径可用环境变量覆盖：`WD_MANIFEST` / `WD_DL_DIR` / `WD_STATUS`
- 铁律：仅当 `probe/UNBLOCKED.flag` 存在（探针实测 ret=0）才允许跑，否则拒绝启动

## 4. VERIFICATION（实测）

- 2026-12-24 11:14：3 文件真实落盘 + tar 解包出 8/38/34 页 PDF 与 docx
- 端到端闭环已验证；剩 943 个文件待续传（风控窗口驱动）
- 测试：0 用例（采集工具，强依赖外部风控环境；验证靠真实下载链实测）

## 5. 安全边界

- 凭据（cookie/ticket/token/down_code）**禁止入库**（.gitignore 已覆盖）
- 不触碰 downloads 原始文件（gitignore）；风控窗口内严格按间隔限速

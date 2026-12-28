# 设计变更单：标准提取器集成权威转换 + product-kb 调度意图声明

| 项 | 值 |
|---|---|
| 文档 | DESIGN-CHANGE |
| 版本 | v1.0 |
| 日期 | 2026-12-28 |
| 作者 | Jerry |
| 拍板 | Limin Ren「按照你的建议执行」(2026-12-28 17:45) |
| 范围 | P0：① registry scheduling 意图补声明；② OLE2/MIME 权威转换集成回标准提取器 |
| 关联 | VERIFICATION-webdisk-ingest-v1.0.md §8.4（自曝一次性脚本不可复现） |

---

## 1. 背景与根因

微盘 947 资产入库时，45 个历史 `.doc` + 3 个 `.xls` 通过**一次性脚本 + soffice** 入库。
标准提取器 `product_kb/io.py::TextExtractor` 并不含这些路径，全量 rebuild 时这些资产会变哑资产
（实测基线：OLE2 `.doc` 提取 0 字、Confluence RFC822 邮件 0 字、zip 伪装 `.xls` 0 字）。

同类根因即 AGENTS.md「定时任务接线红线」：**可复现路径缺失 = 哑资产**。

真实资产文件头分布（48 个 doc/xls，实测）：

| 文件头 | 数量 | 标准提取器现状 |
|---|---|---|
| OLE2 `D0CF11E0`（24 .doc + 2 .xls） | 26 | 0 字（python-docx/openpyxl 不支持 OLE2） |
| RFC822/Confluence quoted-printable 邮件 | 16 | 0 字（被当纯文本，魔数/密文守卫拦或乱码） |
| HTML 伪装 `<html` | 5 | 已支持（`_html_to_text`） |
| zip(OOXML) 伪装 `.xls` | 1 | 0 字（`.xls` 未路由到 openpyxl） |

另：capability `product-kb` 缺 `scheduling` 键。其组件下 `scripts/oa_sync_pipeline.sh`
已在 scheduler-guard manifest 登记且 plist `ai.openclaw.oa-sync` 真实加载，属真实 scheduled 链路，
但 registry 未表态，违反 2026-12-01 DESIGN-v1.1「登记当下必须回答要不要定时器」。

## 2. 变更设计

### 2.1 registry scheduling（不改代码，改登记册）

`registry.yaml` 的 `product-kb` 增加：

```yaml
    scheduling: scheduled
    schedule_label: ai.openclaw.oa-sync
    notes: "查询/标的匹配=on_demand(CLI/skill)；OA 产品中心文档增量同步=scheduled(每天08:30 oa_sync_pipeline.sh)"
```

对账口径（scheduler-guard `find_unwired_intents`）：
id 剥前缀→`product-kb` → manifest 中 `components/product-kb/scripts/oa_sync_pipeline.sh`
status=scheduled → plist `ai.openclaw.oa-sync` 已加载 → 三要素齐备，通过。

### 2.2 标准提取器集成权威转换（io.py）

新增/修改 `TextExtractor`：

1. `_soffice_bin()`：`shutil.which` + 候选绝对路径（`/opt/homebrew/bin/soffice`）兜底，不靠裸 PATH。
2. `_convert_via_soffice(path, target)`：OLE2 魔数确认后，`mktemp -d` 临时目录（仅转换用），
   `soffice --headonly --convert-to txt:Text|csv --outdir <tmp> <path>`，读输出文件文本后清理。
   soffice 不可用/转换失败返回 ""（fail-closed，不造假文本）。
3. `_extract_rfc822(path)`：检测 `Message-ID:`/`MIME-version`/`multipart/`/`quoted-printable` 头，
   用 `email.parser` 解析多 part，`quopri` 解码，HTML part 走 `_html_to_text`，纯文本 part 直取。
4. 路由更新 `extract_text`：
   - `.doc`：HTML 伪装→现有；OLE2→soffice txt；RFC822→邮件解析；zip→python-docx。
   - `.xls`：先 openpyxl（兼容 zip 伪装的真 xlsx 内容）；空且 OLE2→soffice csv。
   - `.ppt`：python-pptx 优先；空且 OLE2→soffice txt（顺带补全，本轮无该类资产）。

### 2.3 安全边界

- OLE2/soffice 路径**仅在文件头魔数确认**后进入，密文/密钥守卫不被绕过（无 OLE2 魔数的密文仍走原守卫）。
- soffice 一律输出到 mktemp 临时目录，读完即删，不写长期路径，不改 `original_path`。
- 不重切在库内容（chunk 已正确）；本变更只保证**未来全量 rebuild 可复现**。

## 3. 验收标准

1. registry 改动后 `scheduler-guard/audit.py` 不报 product-kb `intent_not_wired`。
2. 标准提取器对 26 OLE2 + 16 RFC822 + 1 zip-xls 代表资产提取非空，45 历史 doc 全量非空率 100%。
3. 6 个密文/密钥资产经标准提取器仍为 0 字（守卫不回退）。
4. `pytest -q tests/` 全绿；新增 OLE2/MIME 路由单测。
5. 仅提交本变更相关文件，不混入并行会话 WIP / DB / 凭据。

## 4. 明确不做（范围控制）

- 不做 doc_type 枚举扩展、不动 DB 体积指标（属 P1 契约变更，待 owner 单独授权）。
- 不重切在库 chunk、不重算 embedding。
- webdisk-probe plist 未加载（scheduler-guard audit 当前 exit 1）属另一独立问题，本单只登记上报，不擅自 bootstrap。

---

## 5. 连带发现并修复（建设中自查，2026-12-28）

声明 `scheduling: scheduled` 后核验定时链路时发现：`ai.openclaw.oa-sync` 虽被 launchd 加载，
但 **last-exit=1**——每日 08:30 管道第 2 步「扫描入库」必崩，属「已加载但跑不通」的假接线。

根因：`db.py` 的 `update_doc_asset` / `update_product` 先用 kwargs 拼 `SET` 占位符、
之后才追加 `updated_at` 键，导致 statement 占位数比绑定参数少 1，
抛 `sqlite3.ProgrammingError: uses 6, supplied 7`。仅在「同路径已存在需 UPDATE」时触发
（手动 MD5 去重入库走 INSERT 未暴露），而 oa-sync 每日扫到同路径必中。

修复：两方法均改为**先补 `updated_at` 再拼 SET 子句**；新增 `tests/test_update_binding.py`
3 个用例复现原崩溃并固定顺序。全量 39 passed。scheduler-guard 只校验 plist 是否加载、
不校验 last-exit，此缺陷此前不可见——建议后续给 scheduler-guard 增加 last-exit≠0 巡检（另单）。

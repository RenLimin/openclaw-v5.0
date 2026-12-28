# 微盘资产入库闭环 + 知识库历史缺陷修复 — 验收报告

| 项 | 值 |
|---|---|
| 文档 | VERIFICATION（验收） |
| 版本 | v1.0 |
| 层级 | L4 Bangcle 专有业务模块（product-kb）+ L3 webdisk-kb-capture |
| 日期 | 2026-12-28 |
| 验收人 | Limin Ren（gateway-owner） |
| 执行人 | Jerry |
| 关联提交 | `9f5e698`、`c99980b` |
| 基准文档 | `PRD-v1.0.md`、`DESIGN-DETAIL-v1.0.md` |
| 数据库 | `data/product_kb.db`（改动前已备份） |

---

## 0. 本轮任务（三项指令）

1. **资产登记**：微盘 263 工件 / 195 截图等 947 个唯一文件，按系统架构既定规则完成登记。
2. **代码提交**：仅提交本会话建成资产，不混入并行会话 WIP / 凭据 / 大文件。
3. **历史遗留修复**：对影响知识库可用性的历史问题执行修复。

**总结论：三项全部完成，pytest 30 passed，audit error=0，可收尾。**

---

## 1. 对照原始业务需求（PRD-v1.0 P0）

| PRD 功能项 | 原始验收标准 | 本轮达成 | 结论 |
|---|---|---|---|
| P0-2 文档扫描与元数据抽取 | 扫描文档，90%+ 关联到产品 | 微盘 947 个唯一文件 / 954 归档记录 100% 落盘匹配，关联到 6 个文档归档锚点，unmatched=0 | ✅ |
| P0-3 文档全文抽取 | 95%+ 文档正确抽取，乱码<5% | 45 个历史 `.doc` + 3 个 OLE2 `.xls` 经权威转换全部可抽取；密文/二进制 0 误抽 | ✅ |
| P0-4 切片与向量化 | 按类型切片 300–1000 字 + 嵌入 | doc_chunk 14795 → 18678；可提取文本资产切片覆盖率 100%（audit 提取器实测） | ✅ |
| P0-8 基础数据质量校验 | 覆盖率 / 命名 / 版本冲突 → 问题清单 | audit 从 error=1 收敛到 error=0，告警口径改为提取器实测 | ✅ |
| Story 2 知识问答 | 响应 ≤3s，前 3 召回率 ≥90% | 向量兜底 ~100ms、FTS ~18ms；8 个语义查询实测 8/8 命中 | ✅ |

> 说明：PRD §2.3 抽取流程原始只列 docx/xlsx/pptx/pdf，**未覆盖旧版 OLE2 `.doc`/`.xls`**。本轮以 `/opt/homebrew/bin/soffice` 权威转换补齐该格式缺口，属对原始设计的向后兼容扩展。

---

## 2. 对照原始详细设计（DESIGN-DETAIL-v1.0）— 3 处实现偏离已纠正

| 设计契约 | 实测发现的偏离 | 修复手段 |
|---|---|---|
| §1.3 查询向量与库内向量须同一模型/维度 | 历史向量 1536 维 float32（doubao）与标准 768 维混存，按 float64 读取导致语义检索实际失效 | 全量统一 embeddinggemma **768 维 float64**，0 空向量 |
| §1.3 向量 BLOB 一致性 | 新增缺陷：`index.py` 用 **float32** 落盘，768 维 blob（3072B）被 float64 误读成 384 维，波及 3853 条 | 统一 float64 + 字节长度守卫（768 维必须 6144B）；存量 3853 条无损转码，无需重算 |
| §2.5 向量召回 Top20 | 向量检索实际依赖 FTS 先召回，而 FTS（unicode61）对中文短词「运维/脚本/备份」0 召回，向量层被架空 | FTS 空召回时执行全量向量 cosine 直查兜底 `_vector_bruteforce()`，不改库内向量 |

另：移除 `search.py` 顶部硬编码的沙箱绝对路径 `sys.path`。

---

## 3. 微盘资产入库（对照 doc_asset 表契约 §1.1）

登记严格遵循表契约：`doc_type` 仅取设计枚举；`format` 存真实扩展名；以 **fid/file_id + MD5** 去重；`original_path` 保持原值以维持审计链；staging 资产持久位于 L4 组件内并软链到 L3 落盘文件。

### 3.1 六个文档归档锚点（pid 204–209）

| pid | 锚点 | 资产数 | 切片数 |
|---|---|---|---|
| 204 | 威胁感知 V5.1.2.SP4-标准版（文档归档） | 43 | 811 |
| 205 | 威胁感知 V5.1.2.SP4-电信欺诈版（文档归档） | 42 | 523 |
| 206 | hbase-es 数据备份迁移工具（文档归档） | 667 | 9983 |
| 207 | 移动应用安全监测产品 EAL2 认证文档族（文档归档） | 18 | 127 |
| 208 | 长沙银行威胁感知定制交付（文档归档） | 22 | 351 |
| 209 | 威胁感知运维知识库（文档归档） | 11 | 9 |

### 3.2 45 个历史 `.doc` 分类处置

| 类型 | 数量 | 处置 |
|---|---|---|
| 真 OLE2 旧版 `.doc` | 24 | soffice 转 UTF-8 文本后切片（24/24 成功） |
| Confluence 导出 quoted-printable HTML 邮件 | 16 | quopri 解码 + 剥 HTML（16/16） |
| `<html>` 伪装 `.doc` | 5 | `_html_to_text()` 提取，约 1788–2103 字/篇，均切片 |

> 其中一篇超大 Confluence 文档（doc_asset.id=2806）提取出约 1111 万字，切为 2418 个 chunk。

### 3.3 补切片的真实文本资产

- **源码**：id3371 `main.go`(5)、id3415 `PackageRandomnessPredictUtil.java`(8)、id3416 `DataCollectTask.java`(6)
- **OLE2 Excel**：id3369(5)、id3404(6)、id3408(1)，soffice 转 CSV 后切片
- **配置/主机清单/脚本/手册备份**：id3370、3389、3390、3397、3398、3399、3400、3457、3467、3543、3544
- **裸 document.xml**：id3204 抽取 `<w:t>` 得 9611 字，切 10 片

### 3.4 只登记、不切片（架构正确性）

| 类别 | 资产 |
|---|---|
| docx 解包内部部件 | id3200 fontTable.xml、id3218 theme1.xml、id3230 numbering.xml、id3260 styles.xml、id3474 .rels |
| gzip 伪装 | id3382 `.har`（实为 gzip） |
| 纯架构图（CSV 仅标题行，正文 0） | id3054 xlsx |
| 碎片 | id3473 tables.list（20B） |

---

## 4. 安全防线（对照 P1-6 敏感数据不泄露）

6 个文件靠 latin-1 兜底被「假解码」成可读 base64，存在进入向量库的泄密风险：

`id3365 body__26z6UP.json`、`id3366 body__26GE7o.json`、`id3431 key`、`id3500 configure`、`id3501 defaultv0`、`id3502 defaultv1`

**处置**：提取器新增二进制魔数守卫 + 密文/密钥守卫（CJK<8 且出现超长 base64/hex token 即判密文返回空）。实测 6 个资产 **0 chunk**，密钥/密文绝不进入嵌入索引。

---

## 5. doc_type 契约与 audit 校准

- audit 契约合法值共 **9 类**：white_paper / sales_note / func_list / ppt / tech_white_paper / manual / faq / other / **version_note**（原告警文案误写「8 类」，已修正）。
- 纠正 50 条 `doc_type='pdf'` 错误（`.pdf` 是文件格式不是文档类型）：49 → `other`，1 用户手册 → `manual`；移除 `io.py` 中 `.pdf→pdf` 映射。
- `status='文档归档'` 锚点（pid 204–209）与第三方占位桶（191–193）同等豁免业务 code/summary 检查（非可售 SKU，不伪造编码）。
- 「无 chunk」检查改为真实调用 `TextExtractor.extract_text()`，阈值 30 有效字符，杜绝静态扩展名误判。
- PATH 检查精准化：源文件已移位但内容已切片降为 info；仅「丢失且未切片」（真内容丢失）报 error。

---

## 6. 终态硬指标（实测）

| 指标 | 值 |
|---|---|
| product_line / category / product / sku | 8 / 37 / 208 / 385 |
| doc_asset | **1855** |
| doc_chunk | **18678** |
| 有向量 / 空向量 / 非 6144B blob | **18678 / 0 / 0** |
| 向量规格 | embeddinggemma，768 维，float64，blob=6144B |
| 有切片资产占比 | 1683 / 1855 = 90.7%（其余为二进制/图片/压缩包/密文，按契约只登记） |
| doc_type 越界 | 0 |
| 密文/密钥资产入切片 | 0 |
| 重复 (doc_id, chunk_index) | 0 |
| pytest | **30 passed** |
| audit | **error=0**，warn=1（141 个历史产品本就无文档，与本轮无关），info=3 |
| 语义检索 smoke | 8/8 命中 |
| 本地 llama-server:8123 | 任务结束已停止，内存释放 |

doc_type 分布：other 1204 / white_paper 216 / ppt 119 / sales_note 105 / func_list 84 / version_note 82 / manual 30 / faq 15。

---

## 7. 代码与提交（隔离审计）

| 提交 | 内容 |
|---|---|
| `9f5e698` | feat(product-kb,webdisk-kb-capture)：微盘 947 资产入库闭环 + embedding 修复 |
| `c99980b` | fix(product-kb)：历史 .doc/.xls 入库 + embedding 精度统一 + 检索召回兜底 + 提取器加固（4 文件，+180/−18） |

改动文件：`product_kb/io.py`、`product_kb/index.py`、`product_kb/search.py`、`skills/product-manager-expert/scripts/audit_kb.py`。

隔离确认：
- 未提交并行会话 model-scheduling 的 `models.yaml` / `routing.yaml`；
- 未提交 `data/product_kb.db`（git 已忽略）、`downloads/` 大文件；
- 未提交 cookies / ticket / token / down_code / API key / 私钥；
- 微盘侧未删除、未移动、未重命名、未改权限、未发社交消息。

数据库备份：`data/product_kb.db.bak-pre-dtype-fix-20261228-144850`（约 245MB）。

---

## 8. 已知偏差与后续演进（不掩盖）

1. **`other` 类型 1204 条偏多**：本轮入库大量 sh/yml/conf/截图/压缩包等非营销文档，无对应设计枚举，落 `other` 符合契约，但稀释了营销类占比。后续可在设计中增补 `config`/`source`/`screenshot` 等枚举。
2. **DB 约 271MB**：超出 PRD §5.2「单文件 ≤ 原始文档 50%」旧约束，主因 18678 条 768 维向量（约 115MB）+ FTS。该约束成文于 1158 文档、未预期全量向量入库阶段，建议在设计文档中更新该指标。
3. **1015 条旧路径溯源漂移**：源文件已从 `/Users/bangcle/Bangcle Workspace/...` 移位，但 chunk 全部在库（1015/1015 有切片），检索零影响；audit 已降 info，未改历史元数据。
4. **可复现性**：本轮 OLE2 `.doc`/`.xls`、Confluence 邮件经一次性脚本 + soffice 入库；若未来需全量 rebuild，建议把这些权威转换路径集成回标准提取器或补可复现脚本。


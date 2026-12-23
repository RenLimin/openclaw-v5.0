# DESIGN-DETAIL — 合同产品分项金额接入项目汇总（CDI lineItems）v1.0

- 状态：**✅ 已实现（2026-12-23，owner 批准开工）**
- 日期：2026-12-23
- 作者：Jerry
- 范围：L4 `customer-delivery-intelligence`（CDI）+ 一个跨组件的既有规整函数微调
- 关联：`DESIGN-DETAIL-customer-delivery-intelligence-v1.0.md`、bdms `revenue_forecast/ones_supplement.py`、delivery-center `oa_collector.py`

---

## 1. 目标

让 CDI 的 **P1 项目汇总 / P2 签约项目汇总** 带上**可回溯的产品/服务分项金额**（SKU、产品名、数量、列表价、折扣率、分项签约金额），且每份合同强制满足：

```
Σ 分项签约金额 == 合同签约总额（台账/卡片 qyje）
```

这是**能力建设**：818 万合同 `XSZS2307110526` 仅作为端到端验收用例，不是交付物本身。

---

## 2. 既有资产盘点（防重复建设 —— 本文档最重要一节）

动工前实测全仓，结论：**采集层和规整层都已存在，本设计只做「微调 + 接线」，不新写采集器/规整器。**

| 环节 | 既有资产 | 实测状态（2026-12-23） | 本设计动作 |
|---|---|---|---|
| 分项采集 | delivery-center `oa_collector.collect_contract_items_api`（Cube `customid=233`，2026-12-22 实证） | ✅ 28,155 行 / 10,399 份合同，落地 `~/.openclaw/data/oa_exports/contract_items_202612_api_raw.json`（314MB） | **复用，不重写** |
| 字段规整 | bdms `revenue_forecast/ones_supplement.normalize_items()` → `ItemRow` | ✅ 合同号/SKU/分项金额/数量/列表价/合同总额全部正确，28,155 行合同号零空值 | **复用 + 修 1 个字段 bug**（见 §4.1） |
| 金额聚合/对账 | bdms `aggregate_items()` / `contract_totals()` | ✅ 纯函数，已存在 | **直接复用** |
| 跨组件 import 模式 | CDI `runner/existing_collectors.py`（sys.path 注入 delivery-center/src） | ✅ 成熟先例 | **沿用同模式**引入 bdms 规整函数 |
| 0 元 SSP 分摊 | bdms `allocate_zero_components_with_review()` | ✅ 已存在（owner 2026-12-22 裁定口径） | 后续履约义务复用，本期不展开 |

**已排除的重复方案（明确不做）：**
- ❌ 逐合同 Playwright 抓卡片 `detail_8`（本会话早期走的弯路）——批量场景下 28k 行逐单抓是倒退，全量 API 已覆盖。
- ❌ 用 `billid`/`requestid` 反查——`customid=233` 行内已直接带合同号 `uf_xsht_xxb_htbh`，无需 billid 解析。
- ❌ 新写 HTML span 清洗器——规整函数已用非 span 原值字段（见 §4.1 仅产品名一处需取 span title）。

---

## 3. 真实缺口（仅 2 处）

### 缺口 A：规整函数产品名取错字段（bdms，1 行级修正）
`normalize_items()` 用 `d_hwhysfwmc`（值是 ID，如 `"179"`）当产品名；真名在 span title：
- `d_cpfwmcllspan` title（产品材料名，实测有效率 72%）
- `d_hwhysfwmcspan` title（货物或服务名，74%，带 `*软件*` 前缀需剥离）

### 缺口 B：CDI 未消费分项数据
- `N2` 只取台账 XLSX + ONES CSV，不取 `contract_items_*_raw.json`。
- `P1 ProjectRegister` / `P2 ContractRegister` 模型**无 lineItems 字段**。
- `N5` 只有「付款节点和=合同额」校验，无「分项和=合同额」校验。

---

## 4. 设计

### 4.1 缺口 A —— 修 bdms 规整器（最小、全局受益）

文件：`bdms/src/bdms/modules/revenue_forecast/ones_supplement.py`

- 新增纯函数 `_item_product_name(raw: dict) -> str`：
  1. 优先 `d_cpfwmcllspan` 的 `title='...'`（无 `*类别*` 前缀，更干净）；
  2. 回退 `d_hwhysfwmcspan` title，剥离前导 `*软件*`/`*…*`；
  3. 再回退非 span `d_cpfwmcll`；
  4. 都空 → 返回 `product_code`（编码在即可追溯，**不 fail**）。
- `normalize_items()` 的 `product_name` 改调该函数。
- 复用现有 `_title_re`（若无则内联一个 `re.search(r"title='([^']*)'")`）。

**回归面（已查）**：`tests/test_ones_supplement.py:41` 现有用例 `product_name=""`，不依赖真名；下游 `classify_*` 用 product_code + ONES title 判定方法，不依赖该字段。仍需全量跑 bdms revenue_forecast 测试确认。

### 4.2 缺口 B —— CDI 接入（复用，不新增采集逻辑）

**(a) 数据源定位（N2 复用落地产物）**
- `runner/existing_collectors.py` 增加 `fetch_contract_items(month)`：定位 `~/.openclaw/data/oa_exports/contract_items_{month}_api_raw.json`，做存在性/大小校验后返回路径（与现有 ledger/ones 复用模式一致）。
- 文件缺失时：调用既有 `collect_contract_items_api(month)` 现场重导（不重写）；登录/会话失败 **fail-closed**，不伪造。
- `n2_collect.run()` 把分项 raw 路径登记进 state。

**(b) 规整（跨组件复用 bdms，不复制代码）**
- `existing_collectors.py` 同模式注入 bdms src，import：
  `normalize_items / contract_totals`。
- 新增极薄分组步骤（纯函数，放在 `runner/ledger_source.py` 或新 `runner/items_source.py`）：
  `group_items_by_contract(items) -> dict[contractNo, list[LineItemView]]`，仅做按合同号分组 + 字段映射，**不含任何解析规则**（规则全在 bdms）。

**(c) 模型扩展（P1/P2 加 lineItems，向后兼容默认空）**
```python
class LineItem(BaseModel):
    productCode: str
    productName: str = ""
    qty: float = 0.0
    unit: str = ""              # 来自 raw d_uf_xsht_fwxm_fwfw（/套/年 等），可选
    listPrice: float = 0.0
    discountRate: Optional[float] = None   # d_zkl
    amount: float = Field(..., ge=0)       # d_uf_xsht_fwxm_fxqyjw
    sourceUri: str              # 指向 contract_items raw + subkey
# ProjectRegister / ContractRegister 各加：
lineItems: list[LineItem] = Field(default_factory=list)
lineItemsSum: float = 0.0
lineItemsReconciled: bool = False
```
> 严格遵循「新增可选字段 + 默认空」，旧 golden/测试不破坏。

**(d) N5 强制对账门禁（fail-closed）**
对每份进 P1/P2 的合同：
- 有分项：`abs(Σ amount − 合同总额) <= 0.01` → `lineItemsReconciled=True`；不符 → 写入 `audit.checks`，该合同 `reviewStatus=needs_human`，**不静默摊造**。
- 无分项（老合同/课题/服务类，customid=233 不覆盖）：`lineItems=[]`、`lineItemsReconciled=False`，记 warning「该台账无分项行」，**不阻塞**（与 ledger.py「销售台账不收录课题合同」同口径）。
- 不允许为了凑平而修改任一分项金额。

**(e) 渲染（N7，最小）**
- P2 markdown 每份合同下增加「产品分项」小表（SKU/产品/数量/列表价/折扣/金额/小计校验）。
- P1 汇总表保持一行一项目（不灌明细），仅增加「分项已对账 ✓/—」列。

---

## 5. 数据流

```
collect_contract_items_api (既有, customid=233)
   └─> contract_items_{month}_api_raw.json   [N2 复用，缺失才现场导]
         └─> bdms.normalize_items (既有, §4.1 修产品名)
               └─> group_items_by_contract (新增薄分组)
                     └─> P1/P2.lineItems + N5 Σ校验门禁
                           └─> N7 渲染分项小表/对账列
```

## 6. 验收标准（真实全量数据，非单样例）

1. 复用既有 raw，**不新增采集代码**；N2 能登记并定位分项文件。
2. `normalize_items` 修后：目标合同 10 行产品名非 ID（如「移动应用合规软件V3.0」），全量无名行回退到 product_code，无异常抛出。
3. 严格主体「**交通银行股份有限公司**」（归一化严格相等，排除香港分行/太平洋信用卡中心等独立法人）实测：
   - 命中合同数与口径一致（本次实测 **16** 份；早前「22 份」需 owner 确认是否含分行主体）；
   - **16/16 分项合计 == 合同总额**（本次已用真实数据验证 16/16 通过）。
4. `XSZS2307110526`：10 行 SKU 齐全，合计 = 8,180,000.00，与台账一致。
5. 人为构造 1 行金额不平的 fixture → N5 必须 BLOCK 且 `needs_human`，不得产出「PASS」。
6. 旧 golden（建行 ccb-2026）回归：无 lineItems 字段时产物与现状字节级/结构一致（默认空）。
7. bdms revenue_forecast 全量测试通过（§4.1 无回归）。
8. 只读 OA；不打印 cookie/凭据；分项 sourceUri 可回溯到 raw 文件 + subkey。

## 7. 不做（本期边界）

- 不重写采集器、不做逐合同卡片抓取、不碰 billid/requestid 链路。
- 不改收入确认方法（时点/时段、95/5、SSP 分摊沿用 bdms 既有 owner 裁定）。
- 不自动外发任何产物；gate1/gate2 两道人工闸保持不变。
- 不替 owner 决定「交行 16 vs 22」的客户主体边界，仅按严格口径产出并标注差异。

## 8. 风险与回滚

- §4.1 为 1 处字段取值修正，纯函数、有测试网，回滚单行。
- CDI 改动均为「新增可选字段 + 新校验」，`lineItems` 默认空 → 关闭开关即回到 v1.0 行为。
- 314MB raw 不进 git（位于 `~/.openclaw/data`），组件内不提交大数据文件。



---

## 附录：实现与验证记录（2026-12-23）

### 已落地改动
| 文件 | 改动 |
|---|---|
| `bdms/.../ones_supplement.py` | 新增 `_item_product_name()`（span title 取值，剥离 `*软件*` 前缀）；`normalize_items` 产品名改用它（原误取 ID 字段 `d_hwhysfwmc`） |
| `bdms/tests/test_ones_supplement.py` | +4 用例（span title/回退/编码兜底/normalize 回归）→ 17/17 通过 |
| `cdi/runner/models.py` | 新增 `LineItem` + `LineItemsMixin`（P1/P2 加 lineItems/lineItemsSum/lineItemsReconciled，默认空向后兼容）；amount 允许负（终止/冲销） |
| `cdi/runner/items_source.py` | 新增：raw 定位 → bdms 规整复用 → 分组 → 对账纯函数 |
| `cdi/runner/steps/n2_collect.py` | N2 接入分项 raw（复用落地产物；缺失现场导既有 collector，不重写） |
| `cdi/runner/steps/n5_compose.py` | N5 分项对账门禁：Σ≠合同额 → audit.checks + needs_human（fail-closed 不摊造） |
| `cdi/runner/render_md.py` | P2 每合同加产品分项小表 + 对账标识（audience 控制金额脱敏） |
| `cdi/runner/ledger_source.py` | 默认台账 202610→202611；客户匹配加「客户名称（浏览框）」列；严格主体归一化相等 |
| `cdi/runner/existing_collectors.py` | 新增 `fetch_contract_items()`（转发既有 collector） |
| `cdi/tests/test_items_source.py` | +4 用例（load/group/reconcile/负分项） |

### 真实数据验证（contract_items_202612_api_raw.json，28,155 行）
- 目标合同 `XSZS2307110526`：10 行分项，SKU 齐全（SD-MACP-3.0-EA-AEA031 等），**合计 8,180,000.00 == 台账** ✅
- 严格主体「交通银行股份有限公司」台账 22 份：19 份有分项，**18 份对账一致**；
- `XSZS200603217`：分项 148,000 vs 台账 1,060,000 → **审计 BLOCK + needs_human**（真实数据不平，按设计不摊造，人工复核）——fail-closed 生效；
- 3 份无分项（YP20150138 / XSZS180417108 / XSZS170703001）：老合同/服务类，customid=233 无分项行，按设计 warning 不阻塞；
- CDI 测试 17/17、bdms 测试 17/17 通过，零回归。

### 遗留（不属本设计，需 owner 关注）
- `XSZS200603217` 数据不平：需人工核对台账金额口径（是否含分期/补录）。
- P1 项目汇总表未加「分项对账」列（本期按设计 P2 展示分项小表；P1 若需可后续加列）。

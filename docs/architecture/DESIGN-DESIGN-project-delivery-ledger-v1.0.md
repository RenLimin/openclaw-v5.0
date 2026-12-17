# DESIGN-DETAIL — 项目交付台账方法论（PDL）v1.0（待评审 · 勘误 r1）

- 状态：**DESIGN detail，已按独立评审 REVIEW v1.0 勘误（B2/C1/C3/C4/C5/C6/C10/C11/E-1）** · 2026-12-16 · Jerry🦞
- 上游：`DESIGN-OUTLINE-project-delivery-ledger-v1.0.md`；评审：`REVIEW-customer-project-register-and-pdl-v1.0.md`
- 落层：L3 `L3-business/skills/project-delivery-ledger/`
- 范围：**契约 + 纯逻辑校验器**（不含渲染、不含任何 IO/端点）
- 下游契约：本文件定义的端口与 schema 是 L4 CPR DETAIL 的强制输入

> 本文只定 **WHAT（契约/不变式）**，不定 Bangcle 取数 HOW。签名用 Python `Protocol`/`TypedDict` 表达意图。L3 代码**禁止 import requests/httpx/playwright/pandas.io 等任何 IO 库**（静态扫描门 AC-L3-2）。

---

## 1. 包结构与依赖方向

```
L3-business/skills/project-delivery-ledger/
├── SKILL.md
├── contracts/
│   ├── ledger-schema.json        # §3 数据模型（唯一权威 JSON Schema）
│   └── source-ports.md           # §2 端口契约（人类可读）
├── pdl/
│   ├── __init__.py
│   ├── models.py                 # §3 类型，零 IO
│   ├── ports.py                  # §2 ProjectSource/ContractSource Protocol
│   ├── enums.py                  # 证据档/置信度/状态/dedup 枚举
│   ├── invariants.py             # §4 纯函数校验器（核心，唯一位置）
│   ├── scoring.py                # §5 模糊匹配打分纯函数（无厂商权重表）
│   ├── normalize.py              # §6 纯字符串归一（默认值全部厂商中性）
│   └── errors.py
└── tests/                        # §7 纯单测，全部无 IO / 无网络
```
依赖方向：`pdl/*` 仅依赖标准库；L4 `CPR adapters → implements pdl.ports`、`aggregator → calls pdl.invariants`。L3 不得 import L4。**不设 rules/ 兼容 re-export 双路径**（评审 C11：首版无旧消费者，单一位置 `pdl/invariants.py`）。

## 2. 抽象源端口（L4 必须实现）

```python
from typing import Protocol, Iterable
from .models import CustomerEntity, Project, WorkItem, PerformanceObligation, Contract
from .models import FetchProof, AmbiguityReport

class ProjectSource(Protocol):
    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]: ...
        # 候选主体；多个不可合并主体 → 随附 AmbiguityReport，上游进 gate0
    def enumerate_projects(self, customer: CustomerEntity) -> Iterable[Project]: ...
        # 必须覆盖 formal/poc/pre_sales/supplement，不得只取"签约/周报"
    def enumerate_work_items(self, project: Project) -> Iterable[WorkItem]: ...
    def enumerate_obligations(self, project: Project) -> Iterable[PerformanceObligation]: ...
    def snapshot_proof(self) -> FetchProof: ...

class ContractSource(Protocol):
    def resolve_candidates(self, customer_ref: str) -> list[CustomerEntity]: ...
    def enumerate_contracts(self, client) -> Iterable[Contract]: ...
    def snapshot_proof(self) -> FetchProof: ...
```

**端口→CPR 实现映射（评审 B-1 闭合，消除"实现了未回链"缝）**：

| PDL 端口方法 | CPR 实现函数 |
|---|---|
| `*.resolve_candidates` | `identity/resolver.py::resolve_candidates`（OA/ONES 两源共用主体消歧） |
| `ProjectSource.enumerate_projects/work_items/obligations` | `adapters/ones_client.py` 同名 |
| `ProjectSource.snapshot_proof` | `adapters/ones_client.py::snapshot_proof`（source_id=`"ones"`） |
| `ContractSource.enumerate_contracts` | `adapters/oa_ledger.py::enumerate_contracts` |
| `ContractSource.snapshot_proof` | `adapters/oa_ledger.py::snapshot_proof`（source_id=`"oa"`） |

**端口契约约束（L4 实现必须满足，L3 用后置校验保证）**：
- P-cov-1 `enumerate_projects` 不得按"已签约"预过滤；类型缺失归 `unknown` 而非丢弃。
- P-cov-2 **fail-toward-capped（评审 E-3/C2 闭合）**：仅当源显式给出末页信号（`has_next=false` 或本页返回数 < page_size）才允许 `page_capped=false`；无法证明取全（满页但无末页信号）一律 `page_capped=true` → 该源判缺陷，禁止出账。
- P-cov-3 时间字段转 Asia/Shanghai 并带来源时区；快照时间必填。
- P-cov-4 适配器不得吞异常；取不到必须抛 `SourceUnavailable`，禁止静默空集冒充成功。

## 3. 数据模型（ledger-schema.json 字段级，源无关）

> 全部运行时无关基础字段；L4 在 `vendor_ext: object` 追加专有字段（SSXM/billid 等），基础语义不可改。

```python
EvidenceGrade    = Literal["verified","inferred","missing"]
ResolveState     = Literal["resolved","ambiguous"]
ProjectType      = Literal["formal","poc","pre_sales","supplement","unknown"]
LinkConfidence   = Literal["exact","fuzzy","none"]
ObligationState  = Literal["done","open"]      # 各源状态名由 L4 归一，原值入 vendor_ext
DedupStatus      = Literal["unique","duplicate_of"]   # 评审 C4：重复建档表达

class Evidenced:
    grade: EvidenceGrade; source: str|None; observed_at: str|None; note: str|None

CustomerEntity = { canonical_name, aliases:[str], exclude:[str],
                   resolve_state: ResolveState, evidence: Evidenced }

# 评审 B-5/C3 闭合：gate0 歧义清单的契约
AmbiguityReport = {
  customer_ref: str,
  candidates: [CustomerEntity],          # 互不相同的候选主体
  reasons: [str],                        # 不可自动合并原因
  exclude_hits: [str],                   # 命中的同名排除项
  evidence: Evidenced }

Contract = {
  contract_no: str, name, buyer, seller, end_user,
  amount: float|None, currency: str, status: str,
  service_start, service_end: str|None,
  dedup_status: DedupStatus, duplicate_of: str|None,   # C4：重复建档指向主件
  evidence: Evidenced, vendor_ext: object }

Project = { project_no, name, ptype: ProjectType, status_raw, year: int|None,
            evidence, vendor_ext }
WorkItem = { number, project_no, name, status_raw, owner: str|None,
             issue_type, attachment_count:int, discussion_count:int, evidence }
PerformanceObligation = { obligation_no, project_no, name,
             product_line: str|None, product_line_grade: EvidenceGrade,
             state: ObligationState, status_raw: str, evidence }
Link = { contract_no: str|None, project_no: str|None,
         confidence: LinkConfidence, score: float|None,
         evidence: Evidenced, matched_by: [str], gate1_decided: bool }

Ledger = {
  customer: CustomerEntity,
  ambiguity: AmbiguityReport|None,
  generated_at, spec_version,
  contracts:[Contract], projects:[Project],
  work_items:[WorkItem], obligations:[PerformanceObligation], links:[Link],
  proofs: dict[str, FetchProof],     # 评审 B2 闭合：key=source id 由 L4 命名(如 ones/oa/jira)，L3 不钉死
  referenced_sources: [str],         # 本台账事实实际引用的 source id 集合
  metrics: dict, quality: dict }

FetchProof = { source:str, source_id:str, fetched_at:str,
               page_capped:bool, last_page_size:int, page_size:int,
               has_next_explicit: bool|None, uri:str }
```

## 4. 不变式校验器（核心，纯函数 fail-closed）

`pdl/invariants.py`：`validate_ledger(ledger, *, now: datetime, thresholds: Thresholds) -> Report`。
**`now` 与阈值由调用方注入（评审 E-1 闭合）**，校验器不读系统时钟，保证纯函数可重放/幂等。任一 **error** Violation → 调用方禁止渲染交付。

| 代码 | 不变式（ERROR 级，违反即阻断） |
|---|---|
| I-ENTITY | `customer.resolve_state==resolved`；ambiguous 时只允许产出伴随 `AmbiguityReport` 的歧义清单，禁止正式台账 |
| I-WI-COUNT | `len(work_items)` = 按 project 分组计数之和；每个工作项恰属一个存在的 project_no |
| I-OBL-SUM | 每项目及全局 `obligations 总数 == done + open` |
| I-LINK-BUCKET | **对账单位 = Link 行（评审 C1 闭合）**：①每条参与配对的 contract_no/project_no 的出现次数，与 Link 行中两侧引用计数分别相等；②一个 project_no 可对应多条 Link（1项目:N合同）；③每条 Link 恰一个 confidence；exact/fuzzy/none 行数之和 == Link 总数 |
| I-EXACT-KEY | `confidence=exact` 必须由**高置信键命中**产生（`matched_by` 含合同号键）且该 contract_no 在 contracts 中、evidence=verified；否则降 fuzzy。**分数永不能产生 exact（评审 C10 闭合）** |
| I-FUZZY-GATE | `confidence=fuzzy` 必须 `gate1_decided=true`；未决不得出正式台账 |
| I-NONE-EXPLICIT | **双侧化（评审 C5/B-7 闭合）**：①未参与任何非 none Link 的 project（POC/pre_sales/无号）必须有 `confidence=none、contract_no=null` 占位；②未参与任何非 none Link 的 contract（如历史合同无项目）必须有 `confidence=none、project_no=null` 占位。两侧都不允许"台账里消失" |
| I-NO-DUP-PROJ | project_no 唯一；台账项目行数 == projects 数 |
| I-PROOF | **按 referenced_sources 校验（评审 B2 闭合）**：`referenced_sources` 中每个 source_id 在 `proofs` 有对应 FetchProof 且 `page_capped=false`；缺 proof 或触顶 → 该源数据 ERROR（缺陷非降级）。source_id 取值任意（不含 ones/oa 字面量假设） |
| I-EVIDENCE | verified 必须带 source+observed_at；inferred 必须带 note；缺要素 → ERROR |
| I-AMOUNT | 金额聚合=明细之和（按币种分桶）；`status∈{作废,无效}` 与 `dedup_status=duplicate_of` 的合同**不计入有效金额**，但必须单列剔除/去重清单（评审 C4/B-8：山东重复件不得双计也不得静默丢弃）；有效金额 = unique 且非作废无效之和 |

WARN（不阻断，进质量信号）：
- W-STALE-SOURCE：任两源 `fetched_at` 差 > 阈值（注入，默认 7 天）→ 必须渲染降级声明。
- W-PRODUCT-INFERRED：产品线 grade=inferred 占比 > 阈值（默认 20%）。
- W-OWNER-MISSING：owner 空/占位占比。
- W-DEDUP：存在 duplicate_of 合同 → 提示核对去重口径。

## 5. 模糊匹配打分（机制，非厂商规则）

```python
@dataclass LinkSignals:
    end_user_equal: bool; year_equal: bool; product_overlap: float  # 0..1
    name_similarity: float                                          # 0..1
def score_link(s: LinkSignals, weights: Weights|None=None) -> float: ...
def bucket(score, t_confirm=0.85, t_reject=0.55) -> Literal["fuzzy","none"]: ...
    # 评审 C10 闭合：bucket 只产出 fuzzy/none，永不产出 exact
```
- **exact 唯一来源 = 高置信键路径**（合同号命中且 verified），独立于 score/bucket；`bucket` 仅在无键时把对分入 fuzzy（必人工 gate1）或 none。
- `score_link` 纯函数、同输入同输出、不调 LLM。LLM 在 L4 只能"建议"，结果必须回写为 signals 再过 `bucket`，不得绕过。

## 6. 归一化辅助（纯字符串，厂商中性默认）

`pdl/normalize.py`：公司后缀剥离、全半角括号/空白归一。
**评审 C6/A-1 闭合**：合同号 pattern **默认置空（None，不内置任何厂商样例）**；`extract_contract_no(text, pattern: str|None)` 要求 L4 显式注入 pattern（CPR 注入 `XSZS[0-9A-Za-z-]+`）。pattern 为 None 时不做抽取。静态扫描门因此无需为默认值开口子。

## 7. 测试策略（运行时无关可证）

- 全内存 Ledger fixture，无网络/无文件 IO（schema 加载除外）。
- 每条 I-* 至少 1 正例 1 反例；重点：I-FUZZY-GATE 未决阻断、I-NONE-EXPLICIT 双侧（漏无号项目 / 漏无项目合同）各一反例、I-PROOF 触顶阻断、**I-PROOF 用非 Bangcle 源 id（jira/salesforce）夹具证明源无关（B2）**、I-LINK-BUCKET 一项目两合同正例 + 错配反例、I-AMOUNT 重复件去重（山东 9028/9113 模型）。
- scoring 黄金分对（fuzzy/none 边界 + "高分也不得 exact"反例）；阈值边界；幂等。
- 纯度：注入固定 `now`，重放两次 Report 完全一致。
- AC-L3-2 静态扫描：grep 禁 `requests|httpx|playwright|selenium|ones.bangcle.com|localStorage|Ones-Auth-Token|XSZS`，命中即失败（评审 C6 后 XSZS 也不得出现在 L3）。
- import-linter：L3 包不得 import 任何 L4 模块（评审 A-4 机器化）。

## 8. 与 CPR（L4）的接口交付清单
1. ones/oa 两 adapter 实现 §2 Protocol 全部方法（含 resolve_candidates），满足 P-cov-1..4。
2. Bangcle 状态名→ObligationState 归一表（done 集合 config，先 dump OA/ONES 状态列真值再配，评审 E-7/C12）。
3. 主体消歧产出 CustomerEntity；ambiguous→AmbiguityReport→gate0。
4. 注入合同号 pattern、scoring weights/阈值、now、stale 阈值；聚合后必须调 validate_ledger，ERROR 即停。

## 9. 不做（边界）
不渲染 MD/Excel；不取数/鉴权/浏览器/网络/文件读；不定义厂商主体白名单/产品权重/合同号 pattern（全部 L4 注入）；不做复盘/画像/回款/验收结论。

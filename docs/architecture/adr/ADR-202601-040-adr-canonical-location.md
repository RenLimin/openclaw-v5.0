---
type: adr
id: ADR-202601-040
status: accepted
date: 2027-01-01
deciders: [Rex]
layers: [L0, L1, L2, L3, L4]
stage: manage
tags: [adr, governance, architecture, knowledge-base, reconciliation, canonical-location]
supersedes: null
superseded_by: null
---
# ADR-202601-040：ADR 权威目录归并——architecture/adr 为唯一权威

> 状态：**accepted**（2027-01-01 Rex 拍板：「ADR 如果是系统规则，应该以 architecture 为准；KB 如果是知识库，应该是经验积累，其沉淀下来的结果应该入 architecture」）
> 提案人：Jerry 🦞 · 关联：`docs/architecture/00-system-architecture.md` §8/§11/§14、ADR-202612-039（知识体系对账）

## 背景

全库 ADR 曾分处三目录（`docs/knowledge-base/by-category/project-experience/adr/` 32 份、
`docs/architecture/adr/` 9 份、组件本地 1 份），编号体系混编（`ADR-YYYYMM-NNN` 与短号），
且 `ADR-202610-035` 双稿内容分叉（5229B 镜像 vs 7499B 权威超集）。架构文档 §14 曾标注
「双目录分裂待归并」。ADR 本属**系统规则**，落在「知识库/经验积累」目录属放置错位。

## 决策

- **D1 唯一权威目录**：`docs/architecture/adr/` 为全库 ADR 唯一权威目录；KB 定位为
  **经验积累**（EXP 卡片、业务知识），不再承载系统规则类 ADR。
- **D2 物理归位保审计链**：KB/adr 32 篇全部 `git mv` 至 architecture/adr（保 rename 历史，
  完整序列号 `ADR-YYYYMM-NNN` **一律不改**，编码即身份）；`ADR-202610-035` 以 KB 权威超集版
  为准，删除 architecture 残缺镜像副本。
- **D3 KB 留指针**：KB/adr 保留 README 指针索引（40 篇编号→新址映射，落库后共 41 篇），历史引用可追溯；
  tasks/done 与 memory 等历史快照**不回改**（保审计链，与 ADR-202612-039 D4 同则）。
- **D4 机器依赖改道**：`gen_asset_inventory.py`、`system-assets.yaml` 的 ADR 路径指向
  architecture/adr；`kb_index.py` 扫描根不变（kb 根 rglob 对 README 无害，保持 KB 覆盖完整性）。
- **D5 活引用改道**：全仓 24 个文件 ~60 处 KB/adr 引用重写为 architecture/adr 相对路径，
  锚文本不变；链接目标 0 失效（脚本校验）。

## 备选与拒绝

- **「KB 为权威，architecture 改镜像」**：拒绝——ADR 是系统规则，按 Rex 定位应归 architecture；
  KB 装经验，规则放知识库是放置错位。
- **保持双目录 + 声明镜像**：拒绝——门禁虽可 fail-closed，但双目录持续制造 035 式分叉
  与 39 处路径引用维护负担；单目录消除歧义源。
- **重编号连续化**：拒绝——ADR 完整序列号是不可变身份（架构 §10.1「编码标识身份」），
  重编号会破坏 39 处引用、tasks/done 历史与门禁测试；撞号靠 `canonical/copy_of` 声明消解。

## 影响

- 新增/修改：本 ADR；architecture/adr（40 篇迁移 + 本篇 = 41）；KB/adr/README.md；gen_asset_inventory.py；
  system-assets.yaml；架构文档 §8（补全 41 行）/§11/§14；24 个活引用文件；01-asset-inventory.md。
- 不变：ADR 编号体系；tasks/done、memory 历史；KB 其余内容（EXP/业务知识）。
- 门禁：`kb_index.py --adr-audit`（arch 40 + component 1，exit 0）；`gen_asset_inventory --check`。

## 后果复核

- 迁移后 arch/adr=41 篇（40 迁移 + 本篇）、KB/adr 仅 README；`--adr-audit` 无 hard 错误。
- 若未来新增 ADR：一律落 `docs/architecture/adr/`；KB 侧只留经验卡片（EXP-*）。
- 引用方迁移完成 24 文件；遗留的 bdms ADR-202610-001（从未落库的预留编号）已在引用处注明。

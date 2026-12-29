# DESIGN-CHANGE embedding-on-demand-v1.0

| 项 | 值 |
|---|---|
| 类型 | DESIGN-CHANGE（对 v1.0/v1.1 的接线补充） |
| 作者 | Jerry |
| 日期 | 2026-12-28 |
| 拍板依据 | Limin Ren 2026-12-28「同意，继续」并授权收尾自查可优化项 |
| 关联 | DESIGN-DETAIL-oa-sync-v1.1、PRD-v1.0、VERIFICATION-webdisk-ingest-v1.0 §8.4 |

## 1. 问题（收尾自查发现，比占位符更深的假接线）

`ai.openclaw.oa-sync` 每日 08:30 管道 `scripts/oa_sync_pipeline.sh` 第 3 步：

```
python3 -m product_kb.cli --db "$DB_PATH" build-index || exit 1
```

- **launchd 环境无任何 embedding 通道**：plist `EnvironmentVariables` 只有 HOME/PATH，
  未设 `OPENAI_EMBEDDING_BASE_URL`；launchd 下 `import openclaw` 失败（无 openclaw 模块）；
  llama-server 为按需服务，08:30 时刻未运行（8123 无监听）。
- `cli.cmd_build_index` 拿不到 embedder 时**正确地 fail-closed 返回 2**（拒绝写无向量哑切片），
  管道 `|| exit 1` → **管道 exit 1**。
- 日志实证：`oa-sync.stdout.log` 中**唯一一次** embedder 行即失败行（603 行），
  即定时 embedding **从未成功工作过**。 scheduler-guard 只验 plist 加载、不验 last-exit，
  故此缺陷长期不可见。

结论：这不是改 env 即可，需给定时管道接一个**按需 embedding 供给**（on_demand）。

## 2. 目标

- 定时 build-index 在 embedding 服务未运行时**按需拉起 → 注入端点 → 完成向量化**。
- 复用既有 llama.cpp 二进制与 embeddinggemma GGUF，不新增模型下载。
- 维度契约不变：embeddinggemma / 768 维 / float64 / blob 6144B。

## 3. 方案（推荐：B）

### 方案 A（否决）：常驻 launchd llama 服务
- 否决理由：embedding 是低频按需能力，常驻浪费资源；与既有 on_demand 语义冲突。

### 方案 B（推荐）：pipeline 内按需拉起 llama-server + 健康门 + 注入 --embedder

在 `oa_sync_pipeline.sh` 第 3 步前插入「embedding 供给」步骤（封装为
`scripts/ensure_embedding.sh`），逻辑：

1. **探测**：`curl -s http://127.0.0.1:8123/health`（或 TCP 探活）；已就绪则跳过启动。
2. **按需启动**（未运行时）：
   ```
   /Users/bangcle/.openclaw/tools/llama.cpp/b10534/macos-arm64/llama-server \
     -m /Users/bangcle/.node-llama-cpp/models/hf_ggml-org_embeddinggemma-300m-qat-Q8_0.gguf \
     --port 8123 --embedding &
   ```
   日志落 `logs/llama-embedding.log`。
3. **健康门**：`until curl -s 127.0.0.1:8123/health` 成功，最多等 60s；超时则**fail-closed 跳过第 3 步**（exit 0 但显式告警），**绝不写无向量切片**。
4. **注入并执行**：
   ```
   OPENAI_EMBEDDING_BASE_URL=http://127.0.0.1:8123/v1 \
   python3 -m product_kb.cli --db "$DB_PATH" build-index \
     --embedder http://127.0.0.1:8123/v1 --embed-model embeddinggemma --embed-dim 768
   ```
5. **收尾**：转换完成后**是否停服**为可选项（见 §5 决策点）。

### 关键约束（继承既有红线）
- llama-server 二进制用**绝对路径兜底**（`shutil.which` 不可靠，plist 无 PATH 之外 PATH 差异）。
- 维度锁 `--embed-dim 768` 显式传，异维一律拒绝（index.py:110 字节+形状双校验）。
- embedding 服务为 **on_demand** 生命周期，须登记进 capability-registry（含 `manager` 探针），
  避免沦为未登记哑资产。
- 转换失败/超时 fail-closed，**不得伪造向量、不得写空向量切片**。

## 4. 验收标准

- [ ] 停掉 8123 后 kickstart oa-sync，日志出现「按需启动 llama-server」→「健康门通过」→
      第 3 步成功，管道 last-exit=0。
- [ ] 本次 OA 增量新增文档（若有）chunk 均有 768 维向量、blob 6144B、无空向量、无混维。
- [ ] embedding 服务未就绪时，管道跳过索引并显式告警，不写哑切片、不静默 exit 0。
- [ ] capability-registry 登记 embedding 服务（on_demand + manager 探针）。
- [ ] 全量 pytest 仍 39 passed。

## 5. 待 owner 拍板

1. **完事即停 vs 保活**：embedding 服务转换完成后是否立即停（省内存）或保活 N 分钟（避免频繁冷启）？
   推荐：**按需起 + 空闲 N 分钟后自停**（简单起见先「用后即停」，后续可加 idleStop）。
2. **无增量时是否仍起服务**：本次候选 0，build-index 无文档可建 → 可跳过起服（推荐）。
3. **是否授权我把该 embedding 服务登记为独立 capability**（on_demand 生命周期）。

## 6. 影响面

- 改动：`scripts/oa_sync_pipeline.sh`、新增 `scripts/ensure_embedding.sh`、
  capability-registry 增 embedding 服务条目、pllist 可选加日志路径。
- 不改：io.py 提取器、DB schema、向量契约、chunk 既有数据。

## 7. 实现验证记录（2026-12-29 线上实测）

### 7.1 llama.cpp batch 参数（该版本不支持 --ubatch）

实测 `llama-server --help`：**正确参数是 `-b`/`--batch-size` 与 `-ub`/`--ubatch-size`**；
`--ubatch` 参数名不存在（报 `error: invalid argument: --ubatch`）。
默认 `-b 2048 -ub 512`：单请求 token 上限 = ubatch（512），
大 chunk（如 2691/7802 tokens）直接 `HTTP 500`：
`input (N tokens) is too large ... (current batch size: 512)`。
调 `-b 2048 -ub 2048` 可提升到 2048，但仍有上限。

### 7.2 结论：任何 embedder 都有请求长度上限，调用方必须切分

不能只靠扩大 batch（治标不治本）。最终修复在**调用方通用层**：
`cli.py _http_embed_one` 对超长文本按 ≤1500 字符分段请求、逐段取向量后按维平均合并
（对 embedder 无感知，OpenAI 兼容端点同样适用）。`ensure_embedding.sh` 使用 `-b 2048 -ub 2048` 启动。

### 7.3 线上验收（launchd kickstart 实测）

- 8123 停服态 → kickstart oa-sync → `ensure_embedding.sh start` 2s 就绪 → build-index 167 文档全成功
  → `stop` 用后即停 → 管道 exit 0，`last-exit=0`。
- 全库 18719 chunks、0 空向量、768 维 float64 blob 6144B 契约不变。
- 新增 5 文档（Android 加固 V8.5.0 系列）chunk 全部带向量（5/16/3/5/7）。

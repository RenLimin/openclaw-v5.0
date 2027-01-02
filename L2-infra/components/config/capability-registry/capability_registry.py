#!/usr/bin/env python3
"""能力注册表引擎 — 查询已建能力 + 防重复建设门禁。

定位：让**任何会话**动手前先查到「能力是否已建成、权威入口在哪」。
配套数据：`registry.yaml`（唯一权威索引，人工维护）。

用法:
    # 可发现性
    capability_registry.py --query ones
    capability_registry.py --query oa
    capability_registry.py --list
    capability_registry.py --json
    capability_registry.py --explain <capability_id>

    # 门禁（扫描新增/改动脚本，判定是否重复建设）
    capability_registry.py --check                      # 扫工作树改动
    capability_registry.py --check --staged             # 只扫暂存区（pre-commit 用）
    capability_registry.py --check --all                # 扫全部高危目录

设计约束:
  - 只读注册表；门禁只报告不自动改文件
  - 判定依据：文件名家族正则 + supersedes 路径 + 同名脚本
  - 命中即指出**权威入口**，让 agent 有路可走（不是只报错）
  - 白名单 allow 显式登记，避免误伤一次性合法脚本
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field, asdict
from pathlib import Path

import yaml

# 本文件在 L2-infra/components/config/capability-registry/ 下 → 需上溯 5 层到仓库根
REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
REGISTRY = Path(__file__).resolve().parent / "registry.yaml"


# -----------------------------------------------------------

@dataclass
class Capability:
    id: str
    name: str
    layer: str
    interfaces: list[str] = field(default_factory=list)
    entry: list[str] = field(default_factory=list)
    # 文档指针（可外部引用架构级文档；生命周期门禁把它与资产目录扫描合并判定）
    docs: list[str] = field(default_factory=list)
    notes: str = ""
    supersedes: list[str] = field(default_factory=list)
    ssot: str = ""
    state_file: str = ""
    cdp: str = ""
    profile: str = ""
    auth: str = ""
    # 可执行健康探针（health gate）：entry 声称可用但探针失败 = 阻断提交。
    # 只登记**离线、无副作用、状态感知**的探针（如 `status --probe`）。
    health: list[str] = field(default_factory=list)
    # 新增资产强制要求 health 探针；确无稳定入口时填豁免理由（可审计，不得留空绕过）。
    health_exempt: str = ""
    # 版本号（2026-12-15 系统级版本与变更管理规范）：唯一权威源，SemVer 裁剪。
    # 文档头 `> 版本：vX.Y.Z`、文件名 `-vX.Y` 必须与此对齐（三源一致，见 version_consistency_check.py）。
    version: str = ""
    # 能力域（domain）：同域存在多个入口时用于**权威性仲裁**。
    # 空字符串 = 未声明域（不参与重叠判定；P7 只统计声明了域的条目）。
    domain: str = ""
    # 权威性（authority）：
    #   authoritative — 该域的权威入口（默认，缺省/非法值均归一化到此）
    #   overlap       — 同域次要入口，查询时降权并指向权威 id
    #   deprecated    — 已被取代（被取代物已物理删除的 supersedes 条目）
    authority: str = "authoritative"
    # 调度意图（scheduling）：登记当下必须回答「这个能力要不要定时器」，
    # 根治 memory-promotion-gate「建了没接线」事故（2026-12-01，DESIGN-v1.1）。
    #   on_demand（缺省）— 按需调用（CLI/skill/MCP/会话触发），不需要定时器
    #   scheduled        — 需要 OS 级周期触发（launchd/cron），scheduler-guard 强制对账
    #   event            — 由 gateway 插件 / automation 事件触发，非 launchd
    scheduling: str = "on_demand"
    # scheduled 时建议填的 launchd job label（如 ai.openclaw.memory-promotion），精确定位。
    schedule_label: str = ""
    # 生命周期（lifecycle）：资产当前状态（2026-12-16 批量补齐，根治「规则只在设计稿」）。
    #   stable     — 正常服役（基线）
    #   deprecated — 已废弃但条目保留备查（通常 authority 也=deprecated）
    #   draft      — 设计/建设中，尚未交付
    #   archived   — 归档下线
    lifecycle: str = "stable"
    lifecycle_explicit: bool = False
    # 该键是否在 yaml 中**显式写出**（加载时从原始字典判定，不来自 yaml）。
    # 关键：缺字段 = 作者从没回答过调度问题（新增资产门禁阻断）；
    #       显式 on_demand = 作者确认按需（通过）。两者必须可区分。
    scheduling_explicit: bool = False
    # 发布门禁契约（可选，2026-12-27 DESIGN-RELEASE-GATE-v1.0）：带 Web UI 的能力
    # 声明 release-gate.yaml 路径；validate 校验"声明即存在"，缺契约不阻塞存量。
    release_gate: str = ""
    # 发布门禁豁免理由（第①道门禁）：确无 Web UI 时可显式豁免，不得留空绕过。
    release_gate_exempt: str = ""
    # 运行时绑定度（runtime_binding，2026-12-29 LEV-01）：能力对 OpenClaw 运行时
    # 的直接依赖级别，移植系统前据此预判"换基座成本"。
    #   none      — 零直接依赖（纯库/脚本，自包含），移植成本最低
    #   path_cli  — 依赖运行时所在路径或 CLI（openclaw/node/python3/subprocess）
    #   runtime_api — 直接 import/调用 OpenClaw 运行时 API（sessions*/gateway/statedir）
    #   plugin    — 官方/第三方插件件（本分依赖，经 L1 抽象接入，不替换自研逻辑）
    runtime_binding: str = "none"
    # 原生依赖（native_deps）：该能力在 OpenClaw 之外依赖的外部运行时/服务/CLI
    # （如 node、sqlite3、soffice、tavily API、企微 API）。无则留空列表。
    # 与 runtime_binding 的区别：native_deps 指**外部依赖**，runtime_binding 指**对本基座**。
    native_deps: list = field(default_factory=list)


# 合法 authority 取值；加载时非法/缺失一律归一化为 authoritative（fail-safe：
# 新字段缺失不得让既有条目变成「次要入口」而把权威入口挤出首屏）。
AUTHORITY_VALUES = ("authoritative", "overlap", "deprecated")

# 调度意图合法三态；非法/缺失归一 on_demand（fail-safe：未知标签不得凭空
# 把能力升级成「需定时」而触发误红）。
SCHEDULING_VALUES = ("on_demand", "scheduled", "event")

# 运行时绑定度合法四态（2026-12-29 LEV-01）；非法/缺失归一 none（fail-safe：
# 未知标签不得凭空把能力标成"高移植成本"而阻塞盘点）。
RUNTIME_BINDING_VALUES = ("none", "path_cli", "runtime_api", "plugin")


def _normalize_authority(value: object) -> str:
    s = str(value or "").strip().lower()
    return s if s in AUTHORITY_VALUES else "authoritative"


def _normalize_domain(value: object) -> str:
    return str(value or "").strip()


def _normalize_scheduling(value: object) -> str:
    s = str(value or "").strip().lower()
    return s if s in SCHEDULING_VALUES else "on_demand"


def _normalize_runtime_binding(value: object) -> str:
    s = str(value or "").strip().lower()
    return s if s in RUNTIME_BINDING_VALUES else "none"


@dataclass
class Registry:
    version: int
    updated: str
    high_risk_dirs: list[str]
    duplicate_family_patterns: list[str]
    capabilities: list[Capability]
    allow: list[dict]
    # 显式豁免登记的范围（如 L1 运行时适配层）：不参与覆盖率/生命周期口径，
    # 但在报告中显性声明，避免后续会话把边界当缺口重复排查。
    scope_exemptions: list[dict] = field(default_factory=list)


def load_registry(path: Path = REGISTRY) -> Registry:
    if not path.is_file():
        sys.exit(f"注册表不存在: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    fields = Capability.__dataclass_fields__
    caps = []
    for c in raw.get("capabilities", []):
        d = {k: v for k, v in c.items() if k in fields}
        # 容错：缺省/非法 authority → authoritative；domain 统一为去空字符串。
        d["authority"] = _normalize_authority(d.get("authority"))
        d["domain"] = _normalize_domain(d.get("domain"))
        # scheduling：记录键是否显式出现（区分「未表态」与「显式按需」），再归一。
        d["scheduling_explicit"] = "scheduling" in c
        d["scheduling"] = _normalize_scheduling(c.get("scheduling"))
        d["schedule_label"] = str(c.get("schedule_label", "") or "").strip()
        d["release_gate"] = str(c.get("release_gate", "") or "").strip()
        d["release_gate_exempt"] = str(c.get("release_gate_exempt", "") or "").strip()
        # runtime_binding（LEV-01）：归一化，缺失/非法 → none（fail-safe）。
        d["runtime_binding"] = _normalize_runtime_binding(c.get("runtime_binding"))
        # native_deps（LEV-01）：统一为字符串列表（兼容标量写法）。
        nd = c.get("native_deps", [])
        if nd is None:
            d["native_deps"] = []
        elif isinstance(nd, str):
            d["native_deps"] = [nd] if nd.strip() else []
        elif isinstance(nd, (list, tuple)):
            d["native_deps"] = [str(x).strip() for x in nd if str(x).strip()]
        else:
            d["native_deps"] = [str(nd).strip()]
        # lifecycle：记录键是否显式出现（存量可能缺，新增资产必须显式声明）。
        d["lifecycle_explicit"] = "lifecycle" in c
        caps.append(Capability(**d))
    return Registry(
        version=int(raw.get("version", 0)),
        updated=str(raw.get("updated", "")),
        high_risk_dirs=list(raw.get("high_risk_dirs", [])),
        duplicate_family_patterns=list(raw.get("duplicate_family_patterns", [])),
        capabilities=caps,
        allow=list(raw.get("allow", [])),
        scope_exemptions=list(raw.get("scope_exemptions", [])),
    )


# -----------------------------------------------------------

def match_score(cap: Capability, term: str) -> int:
    """粗排打分：命中 id/name/interfaces/notes。"""
    t = term.lower().strip()
    if not t:
        return 0
    score = 0
    if t == cap.id.lower():
        score += 100
    elif cap.id.lower().startswith(t):
        score += 60
    elif t in cap.id.lower():
        score += 50
    if t in cap.name.lower():
        score += 40
    for iface in cap.interfaces:
        if t == iface.lower():
            score += 30
        elif t in iface.lower():
            score += 10
    if t in cap.notes.lower():
        score += 5
    # 下划线/连字符归一（ones_export ↔ ones export）
    norm = re.sub(r"[-_]", " ", t)
    if norm and norm in cap.name.lower():
        score += 20
    return score


def query(reg: Registry, term: str) -> list[tuple[int, Capability]]:
    scored = [(match_score(c, term), c) for c in reg.capabilities]
    return sorted([x for x in scored if x[0] > 0], key=lambda x: -x[0])


def render_cap(cap: Capability, verbose: bool = False, annotation: str = "") -> str:
    lines = [f"[{cap.layer}] {cap.id} — {cap.name}{annotation}"]
    for e in cap.entry:
        lines.append(f"    入口: {e}")
    if cap.ssot:
        lines.append(f"    SSOT: {cap.ssot}")
    if cap.state_file:
        lines.append(f"    状态: {cap.state_file}")
    if cap.cdp:
        lines.append(f"    CDP:  {cap.cdp}  profile: {cap.profile}")
    if verbose and cap.notes:
        lines.append(f"    说明: {cap.notes}")
    if verbose and cap.supersedes:
        lines.append(f"    已取代: {', '.join(Path(p).name for p in cap.supersedes)}")
    if verbose and cap.domain:
        lines.append(f"    能力域: {cap.domain}  权威: {cap.authority}")
    return "\n".join(lines)


# -----------------------------------------------------------

def _git_changed_files(staged: bool = False, base: str | None = None,
                       head: str | None = None,
                       files_from: str | None = None) -> list[str]:
    """取改动文件（相对仓库根）。

    staged=True:   取暂存区（pre-commit 默认，隔离 index 的共享暂存区不可用）。
    base+head:     提交区间三点 diff（CI PR 用；三点=merge base，只含本分支改动）。
    files_from:    从文件逐行读显式路径清单（safe_commit 隔离 index 用）。
    其余:          工作树相对 HEAD（默认）。
    """
    if files_from:
        try:
            txt = Path(files_from).read_text(encoding="utf-8")
        except OSError:
            return []
        return [ln.strip() for ln in txt.splitlines()
                if ln.strip() and not ln.startswith("#")]
    if base and head:
        args = ["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}...{head}"]
    elif staged:
        args = ["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"]
    else:
        args = ["git", "diff", "HEAD", "--name-only", "--diff-filter=ACMR"]
    try:
        out = subprocess.run(args, cwd=REPO_ROOT, capture_output=True, text=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return []
    if out.returncode != 0:
        return []
    return [ln for ln in out.stdout.splitlines() if ln.strip()]


def _scan_all_files(reg: Registry) -> list[str]:
    """扫高危目录下所有 .py。"""
    files: list[str] = []
    for rel in reg.high_risk_dirs:
        base = REPO_ROOT / rel
        if not base.is_dir():
            continue
        files += [str(p.relative_to(REPO_ROOT)) for p in base.rglob("*.py")]
    return sorted(files)


def _is_allowed(reg: Registry, rel: str) -> str | None:
    for item in reg.allow:
        if str(item.get("path", "")) == rel:
            return str(item.get("reason", ""))
    return None


def detect_duplicates(reg: Registry, files: list[str]) -> list[dict]:
    """判定重复建设嫌疑。返回 [{file, reason, suggestion}]。"""
    patterns = [re.compile(p, re.I) for p in reg.duplicate_family_patterns]
    hits: list[dict] = []
    for rel in files:
        name = Path(rel).name
        reason = ""
        suggestion = ""
        for pat in patterns:
            if pat.search(name):
                reason = f"命中重复家族正则 `{pat.pattern}`"
                break
        if not reason:
            continue
        # 找最贴切的能力 → 给出权威入口
        stem = re.sub(r"^\d{6}[-_]?", "", name)
        term = re.sub(r"\.py$", "", stem)
        term = re.sub(r"^(re_?export|export|refetch|auto_refetch|diag|login|selftest)_?", "", term)
        # 剥日期/版本尾缀（_202609 / _2026_09 / _v2 / _20260920）
        term = re.sub(r"[_-]?(\d{4}[_-]?\d{2}|\d{6,8}|v\d+)$", "", term)
        term = re.sub(r"[_-]+(all|fixed|with_reset|missing|poc_abnormal|single|abnormal_osascript)$", "", term)
        term = term.strip("_- ")
        best = query(reg, term)
        if not best:
            # 回退 1：用原始 stem 再试（保留信息）
            best = query(reg, re.sub(r"\.py$", "", stem))
        if not best:
            # 回退 2：从原始文件名抽关键词（ones / iam / oa / sso / browser）
            keywords = [k for k in ("iam", "ones", "oa", "sso", "browser", "todo", "ledger")
                         if k in name.lower()]
            for kw in keywords:
                cand = query(reg, kw)
                if cand:
                    best = cand
                    break
        if best:
            cap = best[0][1]
            suggestion = f"{cap.id}: {cap.entry[0] if cap.entry else '(见注册表)'}"
        allowed = _is_allowed(reg, rel)
        hits.append({
            "file": rel,
            "reason": reason,
            "suggestion": suggestion,
            "allowed": allowed,
        })
    return hits


# -----------------------------------------------------------

def rank_query_hits(results: list[tuple[int, Capability]]) -> tuple[list[tuple[int, Capability]], dict[str, str]]:
    """按能力域做权威性仲裁排序。

    规则：同一 domain 命中 ≥2 条且其中存在 authoritative 条目时，
    非 authoritative（overlap/deprecated）条目一律降权排后，并返回
    {能力 id: 权威 id} 映射供渲染标注 `[overlap→权威:<id>]`。
    无 domain 或同域仅 1 条命中 → 原序返回（向后兼容）。
    """
    by_domain: dict[str, list[Capability]] = {}
    for _, cap in results:
        if cap.domain:
            by_domain.setdefault(cap.domain, []).append(cap)
    demoted: dict[str, str] = {}
    for dom_caps in by_domain.values():
        if len(dom_caps) < 2:
            continue
        auths = [c for c in dom_caps if c.authority == "authoritative"]
        if not auths:
            continue  # 无权威条目 → 无从标注，保持原序
        auth = auths[0]
        for c in dom_caps:
            if c is not auth and c.authority != "authoritative":
                demoted[c.id] = auth.id
    if not demoted:
        return results, {}
    ordered = sorted(results, key=lambda x: (1 if x[1].id in demoted else 0, -x[0]))
    return ordered, demoted


def cmd_query(args, reg: Registry) -> int:
    results = query(reg, args.query)
    strict = bool(getattr(args, "strict", False))
    if strict:
        results = [x for x in results if x[1].authority == "authoritative"]
    results, demoted = rank_query_hits(results)
    if not results:
        if strict:
            print(f"未命中 authoritative 能力: {args.query}")
            print("提示: 去掉 --strict 可查看同域次要入口（overlap/deprecated）。")
        else:
            print(f"未命中能力: {args.query}")
            print("提示: 先跑 `--list` 看全量；确认能力缺失后才允许新建。")
        return 1
    mode = "（--strict 仅 authoritative）" if strict else ""
    print(f"命中 {len(results)} 个能力 — {args.query}{mode}")
    print()
    for score, cap in results:
        note = f"  [overlap→权威:{demoted[cap.id]}]" if cap.id in demoted else ""
        print(render_cap(cap, verbose=args.verbose, annotation=note))
        print()
    return 0


def cmd_list(args, reg: Registry) -> int:
    print(f"能力注册表 v{reg.version}（{reg.updated}）— 共 {len(reg.capabilities)} 项")
    print()
    by_layer: dict[str, list[Capability]] = {}
    for c in reg.capabilities:
        by_layer.setdefault(c.layer, []).append(c)
    for layer in sorted(by_layer):
        print(f"### {layer}")
        for c in by_layer[layer]:
            print(f"- `{c.id}` — {c.name}")
            if args.verbose and c.entry:
                print(f"    {c.entry[0]}")
        print()
    return 0


def cmd_explain(args, reg: Registry) -> int:
    for c in reg.capabilities:
        if c.id == args.id:
            print(render_cap(c, verbose=True))
            return 0
    print(f"未知能力 id: {args.id}")
    return 1


# ── 覆盖率校验：所有组件/skill 是否都已登记 ──

def _discover_assets(root: Path | None = None) -> dict[str, list[str]]:
    """扫描资产目录名，**口径唯一来源是 enumerate_assets()**。

    历史问题：本函数曾自造 iterdir() 匹配规则（只看 . 开头），与
    enumerate_assets() 的 ASSET_EXCLUDED_NAMES（含 .deprecated）不一致——
    这正是「两套口径长期说谎」的病根（事故 2026-11-25/26）。现仅做形状转换。
    返回 {"components": [...], "skills": [...]}（目录名，已排序去重）。
    """
    rows = enumerate_assets(root=root)
    return {
        kind: sorted({d.name for _, k, d in rows if k == kind})
        for kind in ("components", "skills")
    }


def _registered_names(reg: Registry) -> set[str]:
    """注册表已覆盖的资产名（能力 id 去掉 skill- 前缀后的目录名）。"""
    names = set()
    for c in reg.capabilities:
        if c.id.startswith("skill-"):
            names.add(c.id[len("skill-"):])
        else:
            names.add(c.id)
    return names


def _cap_by_asset_name(reg: Registry) -> dict[str, Capability]:
    """资产目录名 → 能力条目（与 _registered_names 同口径：去掉 skill- 前缀）。"""
    out: dict[str, Capability] = {}
    for c in reg.capabilities:
        name = c.id[len("skill-"):] if c.id.startswith("skill-") else c.id
        out.setdefault(name, c)
    return out


def cmd_coverage(args, reg: Registry) -> int:
    assets = _discover_assets()
    registered = _registered_names(reg)

    unreg_comp = [c for c in assets["components"] if c not in registered]
    unreg_skill = [s for s in assets["skills"] if s not in registered]

    total = len(assets["components"]) + len(assets["skills"])
    covered = total - len(unreg_comp) - len(unreg_skill)
    pct = (covered / total * 100) if total else 0

    print(f"能力覆盖率: {covered}/{total} ({pct:.1f}%)")
    print(f"  组件 {len(assets['components'])} 个 / skill {len(assets['skills'])} 个")
    print(f"  注册表能力条目: {len(reg.capabilities)}")
    # 显性声明范围边界：L1 运行时适配层不参与能力登记（ADR-202608-001）。
    # 不列出来，后续会话会把这 4 个目录当「未登记缺口」重复排查。
    if reg.scope_exemptions:
        print(f"  范围豁免（不参与登记口径）: {len(reg.scope_exemptions)}")
        for x in reg.scope_exemptions:
            reason = (x.get("reason") or "").strip()
            print(f"     ↳ {x.get('path')}：{reason}" if reason else f"     ↳ {x.get('path')}")

    if unreg_comp or unreg_skill:
        print()
        print("❌ 未登记资产（动手前会被误判为「能力缺失」→ 重复建设）:")
        for c in unreg_comp:
            print(f"  [组件] {c}")
        for s in unreg_skill:
            print(f"  [skill] {s}")
        print()
        print("处理: 在 registry.yaml 补条目（entry 必须可直接调用），")
        print("      或确认为废弃资产后从目录移除。")

    # 跨 domain 语料重叠探针（ADR-202612-039 D5）：retiring pair 只报告，active pair 交集非零阻断
    overlap_fail = 0
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import corpus_overlap as _co
        results, overlap_fail = _co.run(REGISTRY)
        if results:
            print()
            for r in results:
                rate = (r.overlap / r.replica_total * 100) if r.replica_total else 0
                if r.error:
                    print(f"❌ 语料重叠探针 [{r.name}] 执行失败: {r.error}")
                elif r.overlap:
                    tag = "（retiring 过渡期，不阻断）" if r.status == "retiring" else ""
                    mark = "⚠️ " if r.status == "retiring" else "❌"
                    print(f"{mark} 语料双写 [{r.name}] 交集 {r.overlap} 篇（{rate:.1f}%）{tag}")
                else:
                    print(f"✅ 语料无重叠 [{r.name}]")
    except Exception as exc:
        print(f"❌ 语料重叠探针无法执行（fail-closed）: {exc}")
        overlap_fail = 1

    if unreg_comp or unreg_skill or overlap_fail:
        return 1

    print("\n✅ 全部组件与 skill 均已登记，无覆盖缺口、无语料双写。")
    return 0


# ── 注册表自校验：entry 可执行性 + 文档闭环（业界 fitness function）──

_ENTRY_PATH_RE = re.compile(r"(L[234]-[a-z-]+/[A-Za-z0-9_./-]+)")

# health 探针单条超时（秒）。探针必须离线、无副作用；超时即视为失败（fail-closed）。
HEALTH_TIMEOUT = float(os.environ.get("REGISTRY_HEALTH_TIMEOUT", "60"))


def _run_health_probe(cmd: str, timeout: float) -> tuple[bool, str]:
    """执行一条 health 探针命令。返回 (ok, 摘要)。

    约束：只在仓库根执行；超时/无法执行均判失败（不静默放行）。
    """
    try:
        proc = subprocess.run(
            cmd, shell=True, cwd=REPO_ROOT,
            capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"探针超时（>{timeout:.0f}s）"
    except OSError as exc:
        return False, f"无法执行: {exc}"
    out = (proc.stdout or "").strip()
    err = (proc.stderr or "").strip()
    tail = (out or err).splitlines()[-1] if (out or err) else ""
    return proc.returncode == 0, tail[:200]


def _entry_paths(entry: str) -> list[str]:
    """从一条 entry 描述里抽出仓库相对路径（去掉占位符/参数）。"""
    out = []
    for m in _ENTRY_PATH_RE.finditer(entry):
        p = m.group(1).rstrip(".")
        if ".." in p:
            continue
        out.append(p)
    return out


def cmd_validate(args, reg: Registry) -> int:
    """校验注册表自身质量（防止「声称可调用但路径不存在」的孤儿 entry）。

    对应业界实践：
      - Backstage catalog validation（实体字段必填 + 引用完整性）
      - Archgate fitness function（决策文档 + 可执行规则双表达）
    """
    problems: list[str] = []
    checked = 0

    for c in reg.capabilities:
        if not c.entry:
            problems.append(f"{c.id}: 缺 entry")
            continue
        for e in c.entry:
            if "见文档" in e or re.search(r"见 [A-Za-z]", e):
                problems.append(f"{c.id}: entry 不可执行 → {e}")
                continue
            paths = _entry_paths(e)
            for p in paths:
                checked += 1
                if not (REPO_ROOT / p).exists():
                    problems.append(f"{c.id}: 路径不存在 → {p}\n      (原 entry: {e})")

    # ── release_gate 契约引用完整性（2026-12-27）：声明了就必须真实存在 ──
    bad_rg = [(c.id, c.release_gate) for c in reg.capabilities
              if getattr(c, "release_gate", "") and not (REPO_ROOT / c.release_gate).exists()]
    if bad_rg:
        print()
        print("❌ release_gate 契约路径不存在（声明即必须存在）:")
        for cid, rp in bad_rg:
            print(f"  • {cid}: {rp}")
        return 1

    print(f"注册表自校验: 检查 {checked} 条 entry 路径")
    if problems:
        print()
        print(f"❌ 发现 {len(problems)} 个问题（孤儿 entry 会让后续会话调用失败）:")
        for p in problems:
            print(f"  • {p}")
        print()
        print("处理: 修正 registry.yaml 中对应 entry 为真实路径；")
        print("      路径确已废弃 → 更新 entry 或移除该能力条目。")
        return 1

    # ── lifecycle 必填 + 枚举校验（2026-12-16 新增，根治「规则只在设计稿」）──
    LEGAL_LIFECYCLE = {"stable", "deprecated", "draft", "archived"}
    missing_lc: list[str] = []
    illegal_lc: list[str] = []
    for c in reg.capabilities:
        lc = getattr(c, "lifecycle", None)
        if not lc:
            missing_lc.append(c.id)
        elif lc not in LEGAL_LIFECYCLE:
            illegal_lc.append(f"{c.id}: {lc}")
    if missing_lc or illegal_lc:
        print()
        print(f"❌ lifecycle 字段校验失败（缺 {len(missing_lc)} / 非法值 {len(illegal_lc)}）:")
        for mid in missing_lc[:10]:
            print(f"  • 缺失: {mid}")
        if len(missing_lc) > 10:
            print(f"  …还有 {len(missing_lc) - 10} 个")
        for ill in illegal_lc[:10]:
            print(f"  • 非法: {ill}")
        if len(illegal_lc) > 10:
            print(f"  …还有 {len(illegal_lc) - 10} 个")
        print()
        print(f"合法值: {sorted(LEGAL_LIFECYCLE)}")
        print("处理: 给 registry.yaml 对应 entry 补齐 lifecycle: <合法值>")
        return 1
    print(f"✅ lifecycle 字段：{len(reg.capabilities)}/{len(reg.capabilities)} 全填写且合法")

    # ── runtime_binding / native_deps 枚举校验（2026-12-29 LEV-01，移植成本预判）──
    LEGAL_BINDING = {"none", "path_cli", "runtime_api", "plugin"}
    missing_rb: list[str] = []
    illegal_rb: list[str] = []
    for c in reg.capabilities:
        rb = getattr(c, "runtime_binding", None)
        if not rb:
            missing_rb.append(c.id)
        elif rb not in LEGAL_BINDING:
            illegal_rb.append(f"{c.id}: {rb}")
    if missing_rb or illegal_rb:
        print()
        print(f"❌ runtime_binding 字段校验失败（缺 {len(missing_rb)} / 非法值 {len(illegal_rb)}）:")
        for mid in missing_rb[:10]:
            print(f"  • 缺失: {mid}")
        if len(missing_rb) > 10:
            print(f"  …还有 {len(missing_rb) - 10} 个")
        for ill in illegal_rb[:10]:
            print(f"  • 非法: {ill}")
        if len(illegal_rb) > 10:
            print(f"  …还有 {len(illegal_rb) - 10} 个")
        print()
        print(f"合法值: {sorted(LEGAL_BINDING)}")
        print("处理: 给 registry.yaml 对应 entry 补齐 runtime_binding: <合法值>；")
        print("      官方/第三方件标 plugin；纯库/脚本标 none；CLI/路径标 path_cli；")
        print("      直接 import 运行时 API 标 runtime_api。")
        return 1
    # 统计分布，供盘点报告引用
    from collections import Counter
    dist = Counter(getattr(c, "runtime_binding", "none") for c in reg.capabilities)
    print(f"✅ runtime_binding 字段：{len(reg.capabilities)}/{len(reg.capabilities)} 合法"
          f"（分布 {dict(dist)}）")

    # ── health 探针：entry 路径存在 ≠ 能力可用（可调用性硬指标）──
    # 只执行显式登记在 `health:` 的离线探针；超时/无法执行均 fail-closed。
    if getattr(args, "skip_health", False):
        print("⏭️  已跳过 health 探针（--skip-health）")
        return 0

    probed = 0
    failed: list[str] = []
    for c in reg.capabilities:
        for h in getattr(c, "health", []) or []:
            probed += 1
            ok, tail = _run_health_probe(h, HEALTH_TIMEOUT)
            if ok:
                print(f"  ✅ {c.id}: {tail}")
            else:
                failed.append(f"{c.id}: 探针失败 → {h}\n      ({tail})")
                print(f"  ❌ {c.id}: {tail}")

    if failed:
        print()
        print(f"❌ {len(failed)}/{probed} 条 health 探针失败（能力不可调用）:")
        for f in failed:
            print(f"  • {f}")
        print()
        print("处理: 修复能力使其可用，或修正 health 探针命令；")
        print("      确属环境依赖（需网络/登录态）→ 从 health 移除，改用 entry + notes 说明。")
        return 1

    print(f"✅ 全部 entry 路径真实存在（{checked} 条），health 探针通过（{probed} 条）。")
    return 0


# ── 资产生命周期闭环：设计 → 验收 文档门禁（业界 DoD / ADR Guard / OWASP shift-left）──

def _git_tracked_under(asset_dir: Path) -> set[str] | None:
    """返回该资产目录下【git 已跟踪】文件的仓库相对路径集合。

    根治事故 2026-12-28（DESIGN-UI-GOVERNANCE-v1.0 机制洞 A）：
    设计文档存在性此前用 os.walk 读工作树，未入库文件也让"生命周期·设计"门变绿
    （五段 UI 设计 v3.0/v3.3 生成后长期未跟踪，门却判 bdms 有设计）。门禁只认
    已入库的设计——写在工作树不提交的设计对 CI / 其他会话 / 审计不可见，不算数。

    git 不可用（仓库外调用）时返回 None，调用方回退到磁盘判定（不因工具缺失误杀）。
    """
    try:
        # 仓库外/假 REPO_ROOT（测试 monkeypatch）→ 磁盘回退，不用 git 判定。
        # 真仓库子目录也会被 git 认作 work tree，故必须比对 show-toplevel == REPO_ROOT。
        top = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, timeout=30)
        if top.returncode != 0:
            return None
        try:
            if Path(top.stdout.strip()).resolve() != REPO_ROOT.resolve():
                return None
        except OSError:
            return None
        r = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "ls-files",
                str(asset_dir.relative_to(REPO_ROOT))],
            capture_output=True, text=True, timeout=30)
        if r.returncode != 0:
            return None
        return set(r.stdout.splitlines())
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None


def _asset_docs(asset_dir: Path) -> dict:
    """检查单个资产目录的设计/验收文档（递归 docs/ 子目录，排除缓存）。

    仓库惯例：部分资产把文档放在根级，部分放在 docs/ 子目录；
    只扫根级会把 docs/ 下的 DESIGN/PRD/VERIFICATION 误判为缺失。

    只统计 git 已跟踪文件（2026-12-28）：未 `git add` 的设计文档不得让设计门变绿。
    """
    design: list[str] = []
    verify: list[str] = []
    if not asset_dir.is_dir():
        return {"design": design, "verify": verify}
    tracked = _git_tracked_under(asset_dir)
    for dirpath, dirnames, filenames in os.walk(asset_dir):
        depth = len(Path(dirpath).relative_to(asset_dir).parts)
        if depth > 2:
            dirnames[:] = []
            continue
        dirnames[:] = [x for x in dirnames if x not in (".git", "node_modules", "__pycache__", ".pytest_cache", ".deprecated")]
        for fn in filenames:
            n = fn.upper()
            rel = f"{Path(dirpath).relative_to(asset_dir)}/{fn}"
            # git 跟踪判定：能算出仓库相对路径且 tracked 集合存在时，未跟踪文件直接跳过。
            if tracked is not None:
                try:
                    repo_rel = str((Path(dirpath) / fn).relative_to(REPO_ROOT))
                except ValueError:
                    continue
                if repo_rel not in tracked:
                    continue
            if re.match(r"^(DESIGN|PRD|SKILL)", n):
                design.append(rel)
            elif n.startswith("VERIFICATION"):
                verify.append(rel)
    return {"design": design, "verify": verify}


def _asset_docs_with_registry(asset_dir: Path, reg: Registry, asset_key: str) -> dict:
    """资产目录扫描 + registry docs: 字段合并判定（架构级文档在 docs/architecture/ 的先例）。

    registry `docs:` 字段登记的是「该能力的权威文档路径」，与资产目录内扫描互补：
    - 目录内找到 DESIGN/PRD/SKILL → 直接达标（既有行为不变）；
    - 目录内没有，但 registry docs: 指向的文档真实存在且命名合规 → 达标。
    门禁口径从「只认目录内」放宽为「目录内 + 登记文档」，符合 BUILD-RULES §7
    （架构级文档允许放 docs/architecture/，组件级 DESIGN 放组件目录内）。
    """
    info = _asset_docs(asset_dir)
    # registry `docs:` 字段与目录内扫描互补：目录内缺 design **或** verify 时，
    # 尝试从 registry docs 补齐（架构级文档放 docs/architecture/ 的先例）。
    # 2026-12-30 修复：原逻辑只在 design/verify **均空**时才 fallback，
    # 导致已补 VERIFICATION 但目录内无 DESIGN 的资产（PDL/CPR）永远补不上 design。
    if info["design"] and info["verify"]:
        return info
    # asset_key: "L3/skills/project-delivery-ledger" → cap id 去 skill- 前缀
    cap_name = asset_key.split("/")[-1]
    for cap in reg.capabilities:
        cid = cap.id[len("skill-"):] if cap.id.startswith("skill-") else cap.id
        if cid != cap_name:
            continue
        for d in cap.docs:
            p = REPO_ROOT / d
            if not p.is_file():
                continue
            n = p.name.upper()
            if re.match(r"^(DESIGN|PRD|SKILL)", n):
                if str(p) not in info["design"]:
                    info["design"].append(str(p))
            elif n.startswith("VERIFICATION"):
                if str(p) not in info["verify"]:
                    info["verify"].append(str(p))
        break
    return info


def _iter_asset_dirs(root: Path | None = None) -> list[tuple[str, str, Path]]:
    base_root = root or REPO_ROOT
    out = []
    for layer in ("L2-infra", "L3-business", "L4-proprietary"):
        for kind in ("components", "skills"):
            base = base_root / layer / kind
            if not base.is_dir():
                continue
            for d in sorted(base.iterdir()):
                if is_real_asset_dir(d):
                    out.append((layer, kind, d))
    return out


# ── 对外公共枚举 API（单一事实源）──
#
# 任何「盘点有哪些资产」的场景（健康检查、全量审计、覆盖率、生命周期）都必须走这里，
# 禁止各脚本自造 iterdir/glob 匹配规则（事故 2026-11-25：health_check 与本表两套
# 口径导致长期误报；2026-11-26：system_full_audit §3 裸 iterdir 又把 .deprecated 算进组件）。
ASSET_EXCLUDED_NAMES = (".git", "node_modules", "__pycache__", ".pytest_cache",
                       ".mypy_cache", ".deprecated", "dist")


def is_real_asset_dir(p: Path) -> bool:
    """是否为「真实资产目录」。

    判定必须过 ASSET_EXCLUDED_NAMES——此前只查 `.`/`__` 前缀，导致
    node_modules/dist 等被算成资产（常量定义了却无人引用 = 两套口径）。

    另需排除**符号链接**：别名链接（如 L3-business/components/finance_engine
    → finance-engine）不是独立资产，否则会被覆盖率门禁当「未登记」反复误报。
    """
    return (p.is_dir()
            and not p.is_symlink()
            and not p.name.startswith((".", "__"))
            and p.name not in ASSET_EXCLUDED_NAMES)


def enumerate_assets(kind: str | None = None, root: Path | None = None) -> list[tuple[str, str, Path]]:
    """返回 [(layer, kind, Path)]；kind ∈ {'components', 'skills'} 或 None=全部。

    root：扫描根（默认仓库根）；调用方（如隔离测试/审计脚本）可显式指定。
    """
    return [x for x in _iter_asset_dirs(root) if kind is None or x[1] == kind]


def _new_asset_dirs(files: list[str] | None = None,
                   exists_ref: str = "HEAD") -> set[str]:
    """推断**真正新增**的资产目录（layer/kind/name）。

    files 缺省时从暂存区取（保持原行为）；CI/safe_commit 传入显式变更集。
    exists_ref 判定「已存在」的 git ref：
      - staged / files_from：HEAD（暂存/待提交内容尚未进 HEAD，HEAD 里有=存量）
      - range（CI）：**base**（区间起点；head 已含区间新增，查 head 必误判存量）
    判定：路径前缀在 exists_ref 中不存在。已存在的资产（哪怕本次改了很多文件）
    不算新资产，避免误伤并行会话对存量资产的正常改动。
    W7-C 增强（2027-01-02）：跨层移动（如 web-common L2→L3）时，新路径在 HEAD
    不存在会误判为「新增资产」。若 registry 已登记同 id 资产（layer 变更但 id
    不变），视为存量资产移动，不算新增。
    """
    if files is None:
        files = _git_changed_files(staged=True)
    dirs = set()
    # 存量 id 集合（跨层移动识别）：registry 所有已登记资产 id（不分层）
    _reg_ids = set()
    try:
        _reg = yaml.safe_load(REGISTRY.read_text(encoding="utf-8"))
        _reg_ids = {c.get("id") for c in _reg.get("capabilities", []) if c.get("id")}
    except Exception:
        pass
    for f in files:
        m = re.match(r"^(L[234]-[a-z-]+)/(components|skills)/([^/]+)/", f)
        if not m:
            continue
        key = f"{m.group(1)}/{m.group(2)}/{m.group(3)}"
        probe = subprocess.run(
            ["git", "cat-file", "-e", f"{exists_ref}:{key}"],
            cwd=REPO_ROOT, capture_output=True,
        )
        if probe.returncode == 0:
            continue  # 已存在于 exists_ref → 存量资产，不是新增
        # W7-C：registry 已登记同 id → 跨层移动/重命名，非新增
        if m.group(3) in _reg_ids:
            continue
        dirs.add(key)
    return dirs


def cmd_lifecycle(args, reg: Registry) -> int:
    """资产生命周期闭环报告：调研/设计文档 + 验收文档。

    对应业界实践：
      - Definition of Done（DoD）：每个交付物统一质量门槛，文档闭环是其中一项
      - ADR Guard：被监视路径变更时若无决策记录则 fail（此处=新增资产无设计文档）
      - OWASP shift-left：最早的门禁在提交时，而非数天后的评审
    """
    new_only = bool(getattr(args, "new_only", False))
    base, head = getattr(args, "changed_base", None), getattr(args, "changed_head", None)
    files_from = getattr(args, "changed_files_from", None)
    if base and head:
        new_keys = _new_asset_dirs(_git_changed_files(base=base, head=head),
                                   exists_ref=base)
    elif files_from:
        new_keys = _new_asset_dirs(_git_changed_files(files_from=files_from))
    else:
        new_keys = _new_asset_dirs()
    new_dirs = new_keys if new_only else set()

    rows = []
    for layer, kind, d in _iter_asset_dirs():
        key = f"{layer}/{kind}/{d.name}"
        if new_only and key not in new_dirs:
            continue
        info = _asset_docs_with_registry(d, reg, key)
        rows.append({"key": key, "name": d.name, "kind": kind, **info})

    if not rows:
        print("✅ 本次无新增资产目录（无需文档闭环检查）")
        return 0

    no_design = [r for r in rows if not r["design"]]
    no_verify = [r for r in rows if r["design"] and not r["verify"]]

    print(f"资产生命周期检查（{len(rows)} 个资产，模式={'新增' if new_only else '全量'}）")
    print(f"  设计/调研文档: {len(rows) - len(no_design)}/{len(rows)}")
    print(f"  验收文档: {len(rows) - len(no_verify)}/{len(rows)}")
    # 显性声明豁免范围，避免把 L1 适配层误判为「缺文档」。
    if reg.scope_exemptions:
        print(f"  范围豁免（不计入上述分母）: {len(reg.scope_exemptions)}")

    if no_design:
        print()
        print("❌ 缺设计/调研文档（违反「禁止跳过设计文档直接写代码」红线）:")
        for r in no_design:
            print(f"  • {r['key']}")
    if no_verify:
        print()
        print("⚠️  缺验收文档（VERIFICATION*.md；建议补，不阻断）:")
        for r in no_verify:
            print(f"  • {r['key']}")

    if no_design and getattr(args, "require_design", False):
        print()
        print("处理: 先补 DESIGN.md/PRD.md/SKILL.md（含调研来源与业界最佳实践引用），")
        print("      再提交；或确属废弃资产 → 从目录移除。")
        return 1

    if no_design:
        print()
        print("⚠️  存在缺设计文档的资产（提醒，不阻断本次提交）")

    # ── 可调用性探针：新增资产默认必须有 health 探针（或显式豁免理由）──
    # 「已登记 ≠ 被触发即可用」：新增资产若只写 entry 不写探针，等于把
    # 「重复探索入口」留给后续会话。门禁强制登记；豁免必须写理由（可审计）。
    if getattr(args, "require_health", False) and not getattr(args, "skip_health_requirement", False):
        by_name = _cap_by_asset_name(reg)
        have, exempt, missing = 0, [], []
        for key in sorted(new_keys):
            cap = by_name.get(key.split("/", 2)[2])
            if cap is None:
                continue  # 未登记由 --coverage 负责
            reason = (getattr(cap, "health_exempt", "") or "").strip()
            if cap.health:
                have += 1
            elif reason:
                exempt.append(f"{key}（{reason}）")
            else:
                missing.append(key)
        total = have + len(exempt) + len(missing)
        if total:
            print(f"  可调用性探针: {have}/{total}" + (f"（豁免 {len(exempt)}）" if exempt else ""))
            for e in exempt:
                print(f"     ↳ 豁免 {e}")
        if missing:
            print()
            print("❌ 新增资产缺可调用性探针（health）—— entry 存在 ≠ 能力可用:")
            for m in missing:
                print(f"  • {m}")
            print()
            print("处理: 在 registry.yaml 该条目补 health: [<离线/只读/无副作用探针命令>]，")
            print("      或补 health_exempt: \"理由\"（纯文档/无稳定入口等），")
            print("      应急跳过: --lifecycle --require-health --skip-health-requirement。")
            return 1

    # ── 调度意图：新增资产必须显式表态「要不要定时器」（DESIGN-v1.1）──
    # 根治「建了没接线」：registry 原本只描述「能力存在」，从不回答「要不要周期触发」，
    # 导致 memory-promotion-gate 既无 plist 也未登记时对一切扫描隐身（事故 2026-12-01）。
    # 意图必须在登记当下拍板（哪怕写 on_demand），不能事后靠文档关键词猜（误报率过高）。
    if getattr(args, "require_scheduling", False):
        by_name = _cap_by_asset_name(reg)
        stated, missing = [], []
        for key in sorted(new_keys):
            cap = by_name.get(key.split("/", 2)[2])
            if cap is None:
                continue  # 未登记由 --coverage 负责
            if getattr(cap, "scheduling_explicit", False):
                stated.append(key)
            else:
                missing.append(key)
        total = len(stated) + len(missing)
        if total:
            print(f"  调度意图声明: {len(stated)}/{total}")
        if missing:
            print()
            print("❌ 新增资产未声明调度意图（registry 条目缺 scheduling 键）—— 「建了没接线」盲区:")
            for m in missing:
                print(f"  • {m}")
            print()
            print("处理: 在 registry.yaml 该条目补 scheduling:（三选一，必须显式写出）")
            print("        on_demand — 按需 CLI/skill/MCP/会话触发，不需要定时器（最常见）")
            print("        scheduled — 需要 launchd/cron 周期触发（scheduler-guard 将强制对账）")
            print("        event     — 由 gateway 插件 / automation 事件触发（非 launchd）")
            return 1

    # ── 生命周期声明：新增资产必须显式写 lifecycle（2026-12-16 新增，根治「规则只在设计稿」）──
    # 设计稿里写了 lifecycle 四态，但从未机器化校验 → 存量 99 个资产全缺字段。
    # 新资产必须显式表态（stable/deprecated/draft/archived 四选一），避免再欠账。
    if getattr(args, "require_lifecycle", False):
        LEGAL = {"stable", "deprecated", "draft", "archived"}
        by_name = _cap_by_asset_name(reg)
        stated, missing, illegal = [], [], []
        for key in sorted(new_keys):
            cap = by_name.get(key.split("/", 2)[2])
            if cap is None:
                continue  # 未登记由 --coverage 负责
            if getattr(cap, "lifecycle_explicit", False):
                if cap.lifecycle in LEGAL:
                    stated.append(key)
                else:
                    illegal.append(f"{key}（{cap.lifecycle}）")
            else:
                missing.append(key)
        total = len(stated) + len(missing) + len(illegal)
        if total:
            print(f"  生命周期声明: {len(stated)}/{total}")
        if missing or illegal:
            print()
            print("❌ 新增资产未声明 lifecycle 或值非法 —— 「规则只在设计稿」欠账模式:")
            for m in missing:
                print(f"  • 缺失: {m}")
            for ill in illegal:
                print(f"  • 非法: {ill}")
            print()
            print("处理: 在 registry.yaml 该条目补 lifecycle:（四选一，必须显式写出）")
            print("        stable     — 正常服役（基线，绝大多数资产）")
            print("        deprecated — 已废弃但条目保留备查")
            print("        draft      — 设计/建设中，尚未交付")
            print("        archived   — 归档下线")
            return 1

    # ── 发布门禁契约：新增带 Web 资产必须声明 release_gate 或显式豁免（DESIGN-RELEASE-GATE-v1.0 第①道）──
    # 「装了护栏没通电」事故（2026-12-27）：五段 UI 有坏 JS/按钮死，但没有任何机器门禁。
    # 设计第①道强制：带 Web 能力的 registry 条目必须声明契约，否则阻断提交。
    # 判定信号：registry 条目 release_gate 已声明=通过；未声明但资产目录存在
    # release-gate.yaml=漏声明（阻断）；目录存在 web/templates 且未声明=无契约（阻断，
    # 或补 release_gate_exempt 理由）；纯后端/CLI 组件（无 web/templates）不强制。
    if getattr(args, "require_release_gate", False):
        by_name2 = _cap_by_asset_name(reg)
        declared, exempt, missing_gate = [], [], []
        for key in sorted(new_keys):
            cap = by_name2.get(key.split("/", 2)[2])
            if cap is None:
                continue
            layer, kind, name = key.split("/", 2)
            asset_dir = REPO_ROOT / layer / kind / name
            # 该资产是否带 Web UI（templates 目录）
            has_web = (asset_dir / "src").is_dir() and any(
                (asset_dir / "src").rglob("templates"))
            if not has_web:
                continue  # 纯后端/CLI 组件不强制
            rg = getattr(cap, "release_gate", "") or ""
            reason = (getattr(cap, "release_gate_exempt", "") or "").strip()
            if rg:
                declared.append(key)
            elif reason:
                exempt.append(f"{key}（{reason}）")
            else:
                missing_gate.append(key)
        total = len(declared) + len(exempt) + len(missing_gate)
        if total:
            print(f"  发布门禁契约: {len(declared)}/{total}" + (f"（豁免 {len(exempt)}）" if exempt else ""))
            for e in exempt:
                print(f"     ↳ 豁免 {e}")
        if missing_gate:
            print()
            print("❌ 新增带 Web 资产未声明 release_gate 契约（第①道强制）:")
            for m in missing_gate:
                print(f"  • {m}")
            print()
            print("处理: 在 registry.yaml 该条目补 release_gate: \"<组件>/release-gate.yaml\"")
            print("      （契约模板见 L4-proprietary/components/bdms/release-gate.yaml），")
            print('      或补 release_gate_exempt: "理由"（确无 Web UI 的稳定理由）。')
            return 1

    return 0


def cmd_check(args, reg: Registry) -> int:
    base, head = getattr(args, "changed_base", None), getattr(args, "changed_head", None)
    files_from = getattr(args, "changed_files_from", None)
    if base and head:
        files = _git_changed_files(base=base, head=head)
        mode = f"range {base}...{head}"
    elif files_from:
        files = _git_changed_files(files_from=files_from)
        mode = "explicit-paths"
    elif args.staged:
        files = _git_changed_files(staged=True)
        mode = "staged"
    elif args.all:
        files = _scan_all_files(reg)
        mode = "all"
    else:
        files = _git_changed_files(staged=False)
        mode = "working-tree"

    files = [f for f in files if f.endswith(".py")]
    hits = detect_duplicates(reg, files)
    blocked = [h for h in hits if not h["allowed"]]
    allowed_hits = [h for h in hits if h["allowed"]]

    if not hits:
        print(f"✅ 防重复建设检查通过（扫描 {len(files)} 个 .py，模式={mode}）")
        return 0

    print(f"⚠️  防重复建设检查（模式={mode}，扫描 {len(files)} 个 .py）")
    for h in blocked:
        print(f"  ❌ {h['file']}")
        print(f"     原因: {h['reason']}")
        if h["suggestion"]:
            print(f"     改用: {h['suggestion']}")
    for h in allowed_hits:
        print(f"  ℹ️  {h['file']}（白名单: {h['allowed']}）")
    print()
    if blocked:
        print("处理方式: 复用上方权威入口；确需新建 → 先补 registry.yaml 条目，")
        print("          或把该脚本登记到 allow 并写明理由。不要直接提交重复脚本。")
        return 1
    print("✅ 命中项均为白名单，放行。")
    return 0


# -----------------------------------------------------------

def cmd_emit_architecture_view(reg: Registry, output: str | None = None) -> int:
    """生成 Mermaid 架构全景图（B4 决策：结构图由 registry 生成，不手画）。

    v8.0 14-portability §2：总纲 §2 系统全景图为生成视图，图注标生成命令 + 时间 + registry sha。
    （§3.4 归属图谱为设计图，只画文档↔资产↔入口校验静态关系，不由本器重绘。）
    output 缺省 → stdout；指定文件 → 以标记区间（<!-- ARCH-VIEW:BEGIN --> …
    <!-- ARCH-VIEW:END -->）替换写入（生成物不手工合并，防漂移）。
    """
    import hashlib
    import datetime

    registry_sha = hashlib.sha256(REGISTRY.read_bytes()).hexdigest()[:12]
    now = datetime.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %Z")

    by_layer: dict[str, list[Capability]] = {}
    for c in reg.capabilities:
        by_layer.setdefault(c.layer, []).append(c)

    lines = [
        "```mermaid",
        "flowchart TB",
        '  subgraph EXT["外部通道 / 依赖"]',
        '    CH["消息通道<br/>WebChat·WeCom·Telegram…"]',
        '    SVC["外部服务<br/>OA·GitHub·Tavily…"]',
        "  end",
    ]
    # L4 → L3 → L2 → L1 → L0（registry layer 分组）
    layer_order = ["L4", "L3", "L2", "L1", "L0"]
    for layer in layer_order:
        caps = by_layer.get(layer, [])
        label = f"{layer}（{len(caps)} 个 entry）"
        lines.append(f'  subgraph {layer}["{label}"]')
        # 每层最多展示 12 个节点，超则合并为「…等 N 个」
        shown = caps[:12]
        for c in shown:
            safe = c.name.replace('"', "'")
            lines.append(f'    {layer}_{c.id}["{safe}"]')
        if len(caps) > 12:
            lines.append(f'    {layer}_more["…等 {len(caps)-12} 个"]')
        lines.append("  end")
    for i in range(len(layer_order) - 1):
        a, b = layer_order[i], layer_order[i + 1]
        lines.append(f"  {a} --> {b}")
    lines.append("  CH --> L1")
    lines.append("  L2 -.只读.-> SVC")
    lines.append('  subgraph X["横切关注点"]')
    lines.append('    XC["安全·合规·可观测·成本<br/>知识管理·Prompt 治理·建设方法论"]')
    lines.append("  end")
    lines.append("  X -.贯穿.-> L4 & L3 & L2 & L1 & L0")
    lines.append("```")
    lines.append("")
    lines.append(" > 生成视图（registry 生成，不手画）：`capability_registry.py --emit-architecture-view`")
    lines.append(f" > 生成时间：{now} · registry sha：`{registry_sha}` · 层内 entry 数：{sum(len(v) for v in by_layer.values())}")
    block = "\n".join(lines)
    if not output:
        print(block)
        return 0
    # 落盘：标记区间替换（生成物不手工合并；区间外手写内容保留）
    out = Path(output)
    if not out.exists():
        print(f"❌ 目标文档不存在: {output}", file=sys.stderr)
        return 1
    doc = out.read_text(encoding="utf-8")
    begin = "<!-- ARCH-VIEW:BEGIN -->"
    end = "<!-- ARCH-VIEW:END -->"
    if begin not in doc or end not in doc:
        print(f"❌ 目标文档缺少生成区间标记 {begin} … {end}（需先在文档中落位）", file=sys.stderr)
        return 1
    head, _, tail = doc.partition(begin)
    _, _, tail = tail.partition(end)
    new_doc = head + begin + "\n\n" + block + "\n\n" + end + tail
    out.write_text(new_doc, encoding="utf-8")
    print(f"✅ 架构视图已写入 {output}（registry sha {registry_sha}）")
    return 0


def cmd_emit_manifest(reg: Registry, output: str | None = None) -> int:
    """生成 system-manifest.yaml（应然态清单，registry 视图）。

    v8.0 14-portability §3：schema system-manifest/v1；生成物不手写；
    含 components（registry 全量）+ credentials_slots（槽位）+ scheduling。
    """
    import datetime

    now = datetime.datetime.now().astimezone().strftime("%Y-%m-%dT%H:%M:%S%z")
    manifest = {
        "schema": "system-manifest/v1",
        "generated_from": "L2-infra/components/config/capability-registry/capability_registry.py",
        "generated_at": now,
        "baseline": {
            "architecture_version": "8.0",
        },
        "components": [],
        "credentials_slots": [
            {"name": "TAVILY_API_KEY", "source": "secret_store",
             "replay": "openclaw secrets store set TAVILY_API_KEY <value>"},
            {"name": "DEEPSEEK_API_KEY", "source": "secret_store",
             "replay": "openclaw secrets store set DEEPSEEK_API_KEY <value>"},
            {"name": "LONGCAT_API_KEY", "source": "secret_store",
             "replay": "openclaw secrets store set LONGCAT_API_KEY <value>"},
            {"name": "CODING_PLAN_API_KEY", "source": "secret_store",
             "replay": "openclaw secrets store set CODING_PLAN_API_KEY <value>"},
        ],
        "scheduling": [],
    }
    for c in reg.capabilities:
        # path 推导：layer 目录 + 组件名（entry 首行路径取目录前缀，兜底 layer 目录）
        path_guess = ""
        if c.entry:
            first = c.entry[0]
            # bash L2-infra/.../script.sh 或 python3 -m pkg → 取脚本目录或包名
            for tok in first.split():
                if ("/" in tok or tok.startswith("L2-infra") or tok.startswith("L3-business") or tok.startswith("L4-proprietary")):
                    path_guess = tok.rsplit("/", 1)[0] if "/" in tok else tok
                    break
        entry = {
            "id": c.id,
            "name": c.name,
            "layer": c.layer,
            "lifecycle": c.lifecycle,
            "path": path_guess or c.ssot or c.docs[0] if c.docs else path_guess or c.ssot,
            "scheduling": c.scheduling,
        }
        if c.entry:
            entry["entry"] = c.entry
        manifest["components"].append(entry)
        if c.scheduling and c.scheduling not in ("none", "on_demand"):
            manifest["scheduling"].append({"id": c.id, "scheduling": c.scheduling})

    text = "# system-manifest.yaml（生成物，不手写；手写视为漂移）\n" + yaml.safe_dump(
        manifest, allow_unicode=True, sort_keys=False
    )
    if output:
        Path(output).parent.mkdir(parents=True, exist_ok=True)
        Path(output).write_text(text, encoding="utf-8")
        print(f"✅ manifest 已写入 {output}")
    else:
        print(text)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="能力注册表：查询已建能力 + 防重复建设门禁")
    ap.add_argument("--query", help="按关键词查能力（如 ones / oa / browser）")
    ap.add_argument("--list", action="store_true", help="列出全部能力")
    ap.add_argument("--explain", dest="id", help="查看单个能力详情")
    ap.add_argument("--check", action="store_true", help="防重复建设检查")
    ap.add_argument("--coverage", action="store_true", help="覆盖率校验：所有组件/skill 是否已登记")
    ap.add_argument("--validate", action="store_true", help="注册表自校验：entry 路径存在性 + health 探针可调用性")
    ap.add_argument("--lifecycle", action="store_true", help="资产生命周期：设计/验收文档闭环")
    ap.add_argument("--new-only", action="store_true", help="配合 --lifecycle：只查本次新增资产")
    ap.add_argument("--require-design", action="store_true", help="配合 --lifecycle：缺设计文档即阻断")
    ap.add_argument("--require-health", action="store_true", help="配合 --lifecycle：新增资产必须有 health 探针或显式豁免理由")
    ap.add_argument("--require-scheduling", action="store_true",
                    help="配合 --lifecycle：新增资产必须显式写 scheduling: 键（on_demand/scheduled/event），根治「建了没接线」")
    ap.add_argument("--require-lifecycle", action="store_true",
                    help="配合 --lifecycle：新增资产必须显式写 lifecycle: 键（stable/deprecated/draft/archived），根治「规则只在设计稿」")
    ap.add_argument("--require-release-gate", action="store_true",
                    help="配合 --lifecycle：新增带 Web 资产必须声明 release_gate 契约路径或显式豁免理由（DESIGN-RELEASE-GATE-v1.0 第①道）")
    ap.add_argument("--skip-health-requirement", action="store_true", help="配合 --lifecycle：跳过新增资产探针强制要求（应急）")
    ap.add_argument("--skip-health", action="store_true", help="配合 --validate：跳过 health 探针（仅验路径）")
    ap.add_argument("--staged", action="store_true", help="只扫暂存区（配 pre-commit）")
    ap.add_argument("--all", action="store_true", help="扫全部高危目录")
    ap.add_argument("--changed-base", default=None,
                    help="变更来源: 区间起点 ref（CI PR 用；三点 diff 取 merge base）")
    ap.add_argument("--changed-head", default=None,
                    help="变更来源: 区间终点 ref（CI PR 用）")
    ap.add_argument("--changed-files-from", default=None,
                    help="变更来源: 显式路径清单文件，逐行相对仓库根（safe_commit 隔离 index 用）")
    ap.add_argument("--strict", action="store_true",
                    help="配合 --query：只返回 authoritative 条目（过滤 overlap/deprecated）")
    ap.add_argument("--verbose", "-v", action="store_true", help="显示说明/入口细节")
    ap.add_argument("--json", action="store_true", help="结构化输出（--query/--list 时生效）")
    ap.add_argument("--emit-architecture-view", action="store_true",
                    help="生成 Mermaid 架构全景图（v8.0 14-portability §2，B4 决策：图不手画）")
    ap.add_argument("--architecture-view-output", default=None,
                    help="--emit-architecture-view 落盘目标文档（标记区间替换；缺省 stdout）")
    ap.add_argument("--emit-manifest", action="store_true",
                    help="生成 system-manifest.yaml 应然态清单（v8.0 14-portability §3，registry 视图）")
    ap.add_argument("--manifest-output", default=None,
                    help="--emit-manifest 输出路径（默认 stdout）")
    args = ap.parse_args(argv)

    reg = load_registry()

    if args.query:
        results = query(reg, args.query)
        if getattr(args, "strict", False):
            results = [x for x in results if x[1].authority == "authoritative"]
        results, _demoted = rank_query_hits(results)
        if args.json:
            print(json.dumps([asdict(c) for _, c in results], ensure_ascii=False, indent=2))
            return 0 if results else 1
        return cmd_query(args, reg)
    if args.list:
        if args.json:
            print(json.dumps([asdict(c) for c in reg.capabilities], ensure_ascii=False, indent=2))
            return 0
        return cmd_list(args, reg)
    if args.id:
        return cmd_explain(args, reg)
    if args.check:
        return cmd_check(args, reg)
    if args.coverage:
        return cmd_coverage(args, reg)
    if args.validate:
        return cmd_validate(args, reg)
    if args.lifecycle:
        return cmd_lifecycle(args, reg)
    if args.emit_architecture_view:
        return cmd_emit_architecture_view(reg, args.architecture_view_output)
    if args.emit_manifest:
        return cmd_emit_manifest(reg, args.manifest_output)

    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

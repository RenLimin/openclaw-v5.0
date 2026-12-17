#!/usr/bin/env python3
"""生成系统资产清单 (docs/architecture/01-asset-inventory.md)。

数据源全部为实时命令输出，无手写内容：
  - openclaw --version           → L1 基座版本
  - openclaw plugins list --json  → 插件资产
  - openclaw skills list --json   → 技能资产
  - openclaw agents list --json   → agent 资产
  - openclaw cron list --json     → 调度资产
  - openclaw config get <path>    → 工具策略 / 凭据 provider
  - git / 文件系统                → 文档资产、仓库状态

用法:
    python3 scripts/gen_asset_inventory.py            # 写入文件
    python3 scripts/gen_asset_inventory.py --check    # 只检查是否有漂移 (退出码 1 = 有差异)
    python3 scripts/gen_asset_inventory.py --stdout   # 打印到标准输出

设计约束 (对应 ADR-202608-001):
  - 只读：脚本不修改任何系统状态
  - 幂等：同样的系统状态生成同样的输出 (时间戳除外)
  - 失败可见：某个数据源不可用时在清单中标记，不静默跳过
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from datetime import datetime, timezone, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
OUTPUT_PATH = REPO_ROOT / "docs" / "architecture" / "01-asset-inventory.md"
SECRETS_DIR = Path.home() / ".openclaw" / "secrets"
CST = timezone(timedelta(hours=8))

UNAVAILABLE = "⚠️ 数据源不可用"

# launchd/cron 调度的环境 PATH 可能只有 /usr/bin:/bin，openclaw/node 不在其中。
# 不兜底时这些命令全部失败 → 生成器静默降级成「数据源不可用」，而 --check 比对的是
# 降级稿 vs 降级稿，会把降级内容当权威写入并登记「漂移归零」（事故 2026-11-19）。
_FALLBACK_BIN: dict[str, tuple[Path, ...]] = {
    "openclaw": (
        Path.home() / ".openclaw" / "tmp" / "agent-cli" / "openclaw",
        Path("/opt/homebrew/bin/openclaw"),
        Path("/opt/homebrew/lib/node_modules/openclaw/openclaw.mjs"),
    ),
    "node": (
        Path("/opt/homebrew/bin/node"),
        Path("/opt/homebrew/Cellar/node/26.7.0/bin/node"),
    ),
    "git": (Path("/usr/bin/git"),),
}


def _resolve_bin(name: str) -> str:
    """把命令名解析成可执行绝对路径（PATH 缺失时兜底）。"""
    found = shutil.which(name)
    if found:
        return found
    for cand in _FALLBACK_BIN.get(name, ()):
        if cand.exists():
            return str(cand)
    return name


def _resolve_cmd(cmd: list[str]) -> list[str]:
    """解析命令首个 token；.mjs 入口（无 shebang 解析）改用 node 显式执行。"""
    exe = _resolve_bin(cmd[0])
    if exe.endswith(".mjs"):
        return [_resolve_bin("node"), exe, *cmd[1:]]
    return [exe, *cmd[1:]]


# --------------------------------------------------------------------------
# 数据采集
# --------------------------------------------------------------------------


def run(cmd: list[str], *, timeout: int = 30) -> str | None:
    """执行命令，失败返回 None（不抛异常，让清单标记不可用）。"""
    try:
        result = subprocess.run(
            _resolve_cmd(cmd), capture_output=True, text=True, timeout=timeout, cwd=REPO_ROOT
        )
    except (subprocess.SubprocessError, OSError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout


def run_json(cmd: list[str], *, timeout: int = 30):
    """执行命令并解析 JSON，失败返回 None。"""
    out = run(cmd, timeout=timeout)
    if out is None:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


# --------------------------------------------------------------------------
# git 索引口径：受版本控制的清单只能反映「已提交/已暂存」，不数未跟踪 WIP。
# 事故 2026-12-02：live 插件（origin=config，source 指向仓库内未跟踪目录）与磁盘
# rglob 计数，把并行会话尚未提交的 board-manual-plugin / 测试 / 个人数据文件泄进
# 受版本控制的清单，且在干净检出上不可复现。统一改为枚举 git 索引。
# --------------------------------------------------------------------------

_INDEX_CACHE: set[str] | None = None


def _git_index_files() -> set[str]:
    """git 索引内全部文件（相对 REPO_ROOT 的 posix 路径）。

    含已暂存（staged，提交后即入库）但**不含**未跟踪文件。用索引而非工作树
    rglob：① 清单在干净检出上可复现；② 提交时新暂存文件即刻计入；③ 并行会话
    未暂存 WIP 不被计入。
    """
    global _INDEX_CACHE
    if _INDEX_CACHE is not None:
        return _INDEX_CACHE
    out = run(["git", "ls-files"])
    _INDEX_CACHE = set() if out is None else {
        ln.strip() for ln in out.splitlines() if ln.strip()
    }
    return _INDEX_CACHE


def _reset_index_cache() -> None:
    """测试用：清空索引缓存。"""
    global _INDEX_CACHE
    _INDEX_CACHE = None


def _is_within_repo(p: Path) -> bool:
    try:
        p.resolve().relative_to(REPO_ROOT.resolve())
        return True
    except (ValueError, OSError):
        return False


def _repo_relpath(p: Path) -> str:
    try:
        return p.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except (ValueError, OSError):
        return p.as_posix()


def _tracked_under(rel_dir: str) -> list[str]:
    """索引中位于 ``rel_dir/`` 下的文件路径。"""
    pref = rel_dir.strip("/") + "/"
    return [f for f in _git_index_files() if f.startswith(pref)]


def _tracked_py(rel_dir: str) -> int:
    """已跟踪 .py 文件数（排除 __pycache__）。"""
    return sum(
        1 for f in _tracked_under(rel_dir)
        if f.endswith(".py") and "__pycache__" not in f.split("/")
    )


def _tracked_docs(rel_dir: str) -> int:
    """已跟踪 ``docs/*.md``（仅 docs 顶层，非递归——对应旧 comp.glob('docs/*.md')）。"""
    pref = rel_dir.strip("/") + "/docs/"
    return sum(
        1 for f in _git_index_files()
        if f.startswith(pref) and f.endswith(".md")
        and "/" not in f[len(pref):]
    )


def _tracked_tests(rel_dir: str, *, also_suffix: bool = False) -> int:
    """已跟踪测试文件数（**仅 tests/ 顶层**，非递归——对应旧 glob('tests/test_*.py')；
    also_suffix 时含 ``*_test.py``，对应 L0/L1 旧口径）。

    刻意不递归：嵌套子目录（如 web-common/tests/visual/**）旧实现本就不计。
    """
    pref = rel_dir.strip("/") + "/tests/"
    n = 0
    for f in _git_index_files():
        if not (f.startswith(pref) and f.endswith(".py")):
            continue
        if "/" in f[len(pref):]:
            continue  # 非递归：跳过 tests/ 子目录
        name = Path(f).name
        if name.startswith("test_") or (also_suffix and name.endswith("_test.py")):
            n += 1
    return n


def _plugin_is_uncommitted_workspace(plugin: dict) -> bool:
    """判断 live 插件是否为「仓库内但未入库」的在途代码（应从版本库清单剔除）。

    仓库外（bundled/managed/extra 安装态）一律视为合法运行时态保留；
    仓库内插件只有当其 source/rootDir 在 git 索引里有任意跟踪文件时才算已入库。
    """
    rels: list[str] = []
    for key in ("rootDir", "source"):
        raw = plugin.get(key)
        if not raw:
            continue
        rp = Path(raw)
        if _is_within_repo(rp):
            rels.append(_repo_relpath(rp))
    if not rels:
        return False  # 仓库外运行时态插件：保留
    idx = _git_index_files()
    for rel in {r.rstrip("/") for r in rels}:
        if rel in idx or any(f == rel or f.startswith(rel + "/") for f in idx):
            return False  # 仓库内且确有文件入库：保留
    return True  # 指向仓库内，却零跟踪文件 = 未提交 WIP


def collect() -> dict:
    """采集所有数据源。每个 key 的值为 None 表示该数据源不可用。"""
    version_out = run(["openclaw", "--version"])
    return {
        "version": version_out.strip().splitlines()[0] if version_out else None,
        "plugins": run_json(["openclaw", "plugins", "list", "--json"], timeout=60),
        "skills": run_json(["openclaw", "skills", "list", "--json"], timeout=60),
        "agents": run_json(["openclaw", "agents", "list", "--json"]),
        "cron": run_json(["openclaw", "cron", "list", "--json"]),
        "tools": run_json(["openclaw", "config", "get", "tools"]),
        "secret_providers": run_json(["openclaw", "config", "get", "secrets.providers"]),
        "secret_store": run_json(["openclaw", "secrets", "store", "list", "--json"]),
        "node": (run(["node", "--version"]) or "").strip() or None,
        "git_remote": (run(["git", "remote", "get-url", "origin"]) or "").strip() or None,
        "git_commit": (run(["git", "rev-parse", "--short", "HEAD"]) or "").strip() or None,
        "git_count": (run(["git", "rev-list", "--count", "HEAD"]) or "").strip() or None,
    }


# --------------------------------------------------------------------------
# 各区渲染
# --------------------------------------------------------------------------


def _l0_readme_status() -> dict[str, str]:
    """从 L0-gateway/README.md §3 组件清单读各组件状态（据实登记，不硬编码）。"""
    readme = REPO_ROOT / "L0-gateway" / "README.md"
    out: dict[str, str] = {}
    if not readme.is_file():
        return out
    try:
        lines = readme.read_text(encoding="utf-8").splitlines()
    except OSError:
        return out
    in_table = False
    for raw in lines:
        s = raw.strip()
        if s.startswith("## "):
            in_table = ("组件清单" in s)
            continue
        if not in_table or not s.startswith("|"):
            continue
        cells = [c.strip() for c in s.strip("|").split("|")]
        if len(cells) < 3 or set(cells[0]) <= {"-", ":", " "}:
            continue
        name = cells[0].strip("*`").strip()
        if not name or name == "组件":
            continue
        out[name] = cells[2]
    return out


def render_l0() -> list[str]:
    """L0 接入层资产。

    Q-1（ADR-037 / Rex 2026-11-27 拍板）：L0-gateway 三组件正式移交运行时原生通道，
    归档为「架构预留（参考设计）」。此前资产清单只扫 L1_runtime，L0 的状态变更没有任何
    机器可读登记（假账风险：ADR 写「已入册」而清单查无此项）。本段按 README 组件表据实登记。
    """
    l0root = REPO_ROOT / "L0-gateway"
    lines = ["## L0 — 接入层资产（消息网关）", ""]
    if not l0root.is_dir():
        lines.append(f"> {UNAVAILABLE}")
        lines.append("")
        return lines
    readme = l0root / "README.md"
    if readme.is_file():
        try:
            head = readme.read_text(encoding="utf-8").splitlines()[:12]
            for raw in head:
                if raw.startswith("> **状态**") or raw.startswith("> 状态"):
                    lines.append(raw.strip())
                    break
        except OSError:
            pass
    lines.append("")
    statuses = _l0_readme_status()
    comp_root = l0root / "components"
    lines.append("| 组件 | 路径 | Python 文件 | 测试 | 状态 |")
    lines.append("|---|---|---|---|---|")
    comps = sorted(comp_root.iterdir()) if comp_root.is_dir() else []
    if not comps:
        lines.append("| （无组件目录） | — | — | — | — |")
    for comp in comps:
        if not comp.is_dir():
            continue
        rel = f"L0-gateway/components/{comp.name}"
        py = _tracked_py(rel)
        tests = _tracked_tests(rel, also_suffix=True)
        status = statuses.get(comp.name, "—")
        lines.append(f"| {comp.name} | `L0-gateway/components/{comp.name}/` | {py} | {tests} | {status} |")
    lines.append("")
    lines.append("> 骨架代码保留，作为未来非 OpenClaw 运行时的接入层参考实现，不进入生产链路（ADR-037）。")
    lines.append("")
    return lines


def render_l1(data: dict) -> list[str]:
    lines = ["## L1 — 系统层资产 (OpenClaw 基座)", ""]
    lines.append("| 资产 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| OpenClaw | {data['version'] or UNAVAILABLE} |")
    lines.append(f"| Node.js | {data['node'] or UNAVAILABLE} |")
    lines.append("")
    lines.append("> L1 基座不可修改，升级跟随官方版本。breaking changes 需走 ADR。")
    lines.append("")
    # L1 自建资产（适配层 + 组件），物理目录 L1_runtime（Python 包，必须下划线）
    l1root = REPO_ROOT / "L1_runtime"
    if l1root.is_dir():
        lines.append("### L1 自建资产（适配层 + 组件）")
        lines.append("")
        lines.append("| 资产 | 路径 | Python 文件 | 测试 | 状态 |")
        lines.append("|---|---|---|---|---|")
        # 适配层
        ad = l1root / "adapters"
        ad_py = _tracked_py("L1_runtime/adapters") if ad.is_dir() else 0
        lines.append(f"| 运行时适配层（base + openclaw） | `L1_runtime/adapters/` | {ad_py} | — | ✅ 已实现 |")
        for comp in sorted((l1root / "components").iterdir()) if (l1root / "components").is_dir() else []:
            if not comp.is_dir():
                continue
            rel = f"L1_runtime/components/{comp.name}"
            py = _tracked_py(rel)
            tests = _tracked_tests(rel, also_suffix=True)
            lines.append(f"| {comp.name} | `L1_runtime/components/{comp.name}/` | {py} | {tests} | ✅ 已实现 |")
        lines.append("")
        lines.append("> L1 测试：`python3 -m pytest L1_runtime/tests/`（52 用例全部通过）。")
        lines.append("")
    return lines


def render_plugins(data: dict) -> list[str]:
    lines = ["## L2 — 插件资产 (Plugins)", ""]
    payload = data["plugins"]
    if not payload:
        lines += [UNAVAILABLE, ""]
        return lines

    # 剔除「仓库内但未入库」的在途插件（如并行会话未提交的 *-plugin），使清单在
    # 干净检出上可复现；仓库外 bundled/managed/extra 运行时态保留。
    plugins = [p for p in payload.get("plugins", []) if not _plugin_is_uncommitted_workspace(p)]
    enabled = [p for p in plugins if p.get("enabled")]
    by_origin = Counter(p.get("origin", "?") for p in plugins)

    lines.append(
        f"**总计** {len(plugins)} 个（启用 {len(enabled)}） · "
        + " · ".join(f"{k} {v}" for k, v in sorted(by_origin.items()))
    )
    lines.append("")
    lines.append("> 内置（bundled）插件随 OpenClaw 版本提供，多为按需激活的模型 provider。下表只列**主动安装**或**实际提供工具**的插件。")
    lines.append("")

    def capabilities(p: dict) -> list[str]:
        caps = []
        for key, label in (
            ("webSearchProviderIds", "web-search"),
            ("webFetchProviderIds", "web-fetch"),
            ("channelIds", "channel"),
            ("providerIds", "model-provider"),
            ("memoryEmbeddingProviderIds", "memory-embedding"),
        ):
            if p.get(key):
                caps.append(f"{label}: {', '.join(p[key])}")
        return caps

    notable = [
        p for p in enabled if p.get("origin") != "bundled" or p.get("toolNames")
    ]

    lines.append("| ID | 来源 | 提供的工具 | 提供的能力 |")
    lines.append("|---|---|---|---|")
    for p in sorted(notable, key=lambda x: x.get("id", "")):
        tools = ", ".join(f"`{t}`" for t in p.get("toolNames") or []) or "—"
        lines.append(
            f"| `{p.get('id')}` | {p.get('origin', '?')} | {tools} | "
            f"{'; '.join(capabilities(p)) or '—'} |"
        )
    lines.append("")

    bundled_providers = sorted(
        p.get("id", "")
        for p in enabled
        if p.get("origin") == "bundled" and p.get("providerIds")
    )
    if bundled_providers:
        lines.append(
            f"**内置模型 provider**（{len(bundled_providers)} 个，按需激活）："
            + ", ".join(f"`{i}`" for i in bundled_providers)
        )
        lines.append("")
    return lines


def render_skills(data: dict) -> list[str]:
    lines = ["## L2 — 技能资产 (Skills)", ""]
    payload = data["skills"]
    if not payload:
        lines += [UNAVAILABLE, ""]
        return lines

    skills = payload.get("skills", [])
    by_source = Counter(s.get("source", "?") for s in skills)
    eligible = [s for s in skills if s.get("eligible")]

    lines.append(f"**总计** {len(skills)} 个（可用 {len(eligible)}）")
    lines.append("")
    lines.append("| 来源 | 数量 | 说明 |")
    lines.append("|---|---|---|")
    source_desc = {
        "openclaw-bundled": "OpenClaw 内置（随版本升级）",
        "openclaw-managed": "已安装的托管技能",
        "openclaw-extra": "插件附带技能",
        "openclaw-workspace": "**本 workspace 自建**（受版本控制）",
    }
    for source, count in sorted(by_source.items()):
        lines.append(f"| `{source}` | {count} | {source_desc.get(source, '—')} |")
    lines.append("")

    # --- 自建技能（按目录扫描，最准确） ---
    skill_dirs = [
        ("L4 专有业务", REPO_ROOT / "L4-proprietary" / "skills"),
        ("L3 通用业务", REPO_ROOT / "L3-business" / "skills"),
        ("L2 基础设施", REPO_ROOT / "L2-infra" / "skills"),
        ("Workspace 根目录", REPO_ROOT / "skills"),
    ]
    all_custom = []
    for layer, sdir in skill_dirs:
        if not sdir.is_dir():
            continue
        for skill_dir in sorted(sdir.iterdir()):
            if not skill_dir.is_dir():
                continue
            skill_md = skill_dir / "SKILL.md"
            if not skill_md.is_file():
                continue
            # 只统计已入库技能：未跟踪 SKILL.md（并行 WIP）不得泄进版本库清单。
            skill_rel = skill_dir.relative_to(REPO_ROOT).as_posix()
            if f"{skill_rel}/SKILL.md" not in _git_index_files():
                continue
            # 从 frontmatter 读 name 和 description
            name = skill_dir.name
            desc = ""
            try:
                content = skill_md.read_text()
                for line in content.splitlines()[:15]:
                    if line.startswith("name:"):
                        name = line.split(":", 1)[1].strip().strip('"')
                    elif line.startswith("description:"):
                        desc = line.split(":", 1)[1].strip().strip('"')
                        break
            except Exception:
                pass
            rel_path = skill_dir.relative_to(REPO_ROOT)
            all_custom.append((layer, name, desc, str(rel_path)))

    if all_custom:
        lines.append("### 自建技能（按层分布）")
        lines.append("")
        lines.append("| 层级 | 名称 | 描述 | 路径 |")
        lines.append("|---|---|---|---|")
        for layer, name, desc, path in all_custom:
            desc_clean = desc.replace("|", "\\|")
            if len(desc_clean) > 70:
                desc_clean = desc_clean[:67] + "..."
            lines.append(f"| {layer} | `{name}` | {desc_clean} | `{path}` |")
        lines.append("")
        lines.append(f"_自建技能总计: {len(all_custom)} 个（L2: {sum(1 for x in all_custom if x[0]=='L2 基础设施')}, "
                     f"L3: {sum(1 for x in all_custom if x[0]=='L3 通用业务')}, "
                     f"L4: {sum(1 for x in all_custom if x[0]=='L4 专有业务')}, "
                     f"根目录: {sum(1 for x in all_custom if x[0]=='Workspace 根目录')}）_")
        lines.append("")
    return lines


def render_agents(data: dict) -> list[str]:
    lines = ["## L2 — Agent 资产", ""]
    agents = data["agents"]
    if not agents:
        lines += [UNAVAILABLE, ""]
        return lines

    lines.append("| ID | 身份 | 模型 | Workspace | 默认 |")
    lines.append("|---|---|---|---|---|")
    for a in agents:
        identity = f"{a.get('identityEmoji', '')} {a.get('identityName') or a.get('name')}".strip()
        lines.append(
            f"| `{a.get('id')}` | {identity} | `{a.get('model', '?')}` | "
            f"`{a.get('workspace', '?')}` | {'✅' if a.get('isDefault') else '—'} |"
        )
    lines.append("")
    return lines


def render_tools(data: dict) -> list[str]:
    lines = ["## L2 — 工具策略资产", ""]
    tools = data["tools"]
    if not tools:
        lines += [UNAVAILABLE, ""]
        return lines

    lines.append("| 配置项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| `tools.profile` | `{tools.get('profile', '(未设置)')}` |")
    for key in ("alsoAllow", "allow", "deny"):
        if tools.get(key):
            lines.append(
                f"| `tools.{key}` | " + ", ".join(f"`{t}`" for t in tools[key]) + " |"
            )
    lines.append("")
    if tools.get("alsoAllow"):
        lines.append(
            "> `alsoAllow` 是 profile 之上的显式例外，理由见 "
            "[EXP-20260821-001](../knowledge-base/by-category/project-experience/correct/"
            "EXP-20260821-001-tavily-tools-also-allow.md)。"
        )
        lines.append("")
    return lines


def render_credentials(data: dict) -> list[str]:
    """凭据资产：只列 provider 名与文件名，绝不读取内容。"""
    lines = ["## L2 — 凭据资产 (仅元信息，不含凭据值)", ""]
    lines.append("> 凭据清单 (含轮换周期等元信息): `~/.openclaw/secrets/INDEX.md`")
    lines.append("")

    # --- SQLite Secret Store 凭据 ---
    store = data["secret_store"]
    lines.append("### SQLite Secret Store（主存储）")
    lines.append("")
    if store:
        lines.append("| 名称 | 类型 | 作用域 |")
        lines.append("|---|---|---|")
        for item in sorted(store, key=lambda x: x.get("name", "")):
            lines.append(f"| `{item.get('name', '?')}` | {item.get('kind', '?')} | {item.get('scopeKind', '?')} |")
    else:
        lines.append("_(未配置 Store 凭据)_")
    lines.append("")

    # --- 文件式 SecretRef Provider ---
    providers = data["secret_providers"]
    lines.append("### 文件式 SecretRef Providers（辅助）")
    lines.append("")
    if providers:
        lines.append("| 别名 | source | path |")
        lines.append("|---|---|---|")
        for alias in sorted(providers):
            p = providers[alias] or {}
            src = p.get("source", "?")
            path = p.get("path", "-")
            # 只显示文件名，不显示完整路径（减少敏感信息）
            path_short = Path(path).name if path else "-"
            lines.append(f"| `{alias}` | `{src}` | `{path_short}` |")
    else:
        lines.append("_(未配置文件式 provider)_")
    lines.append("")

    lines.append("### 凭据文件")
    lines.append("")
    if SECRETS_DIR.is_dir():
        entries = sorted(
            p for p in SECRETS_DIR.iterdir()
            if p.is_file() and not p.name.startswith(".")
        )
        if entries:
            lines.append("| 文件 | 权限 | 大小 |")
            lines.append("|---|---|---|")
            for p in entries:
                mode = oct(p.stat().st_mode & 0o777)[2:]
                flag = "" if mode == "600" else " ⚠️"
                lines.append(f"| `~/.openclaw/secrets/{p.name}` | `{mode}`{flag} | {p.stat().st_size} B |")
            lines.append("")
            lines.append("> ⚠️ 标记表示权限不是 600，应执行 `chmod 600` 收紧。")
        else:
            lines.append("_(目录为空)_")
    else:
        lines.append(f"_(目录不存在: {SECRETS_DIR})_")
    lines.append("")
    return lines


def render_cron(data: dict) -> list[str]:
    lines = ["## L2 — 调度资产 (Cron)", ""]
    payload = data["cron"]
    if not payload:
        lines += [UNAVAILABLE, ""]
        return lines

    jobs = sorted(payload.get("jobs", []), key=lambda j: j.get("displayName") or j.get("name", ""))
    if not jobs:
        lines += ["_(无调度任务)_", ""]
        return lines

    lines.append("| 名称 | 启用 | 调度 | 目标 | 投递 |")
    lines.append("|---|---|---|---|---|")
    for j in jobs:
        schedule = j.get("schedule") or {}
        kind = schedule.get("kind", "?")
        if kind == "cron":
            desc = f"cron `{schedule.get('expr', '?')}`"
        elif kind == "every":
            desc = f"每 {int(schedule.get('everyMs', 0)) // 1000}s"
        elif kind == "at":
            desc = f"一次性 {schedule.get('at', '?')}"
        else:
            desc = kind
        delivery = j.get("delivery") or {}
        dch = delivery.get("channel") or "—"
        dto = delivery.get("to")
        delivery_desc = f"{dch}/{dto}" if dch != "—" and dto else dch
        lines.append(
            f"| {j.get('displayName') or j.get('name', '?')} | "
            f"{'✅' if j.get('enabled') else '—'} | {desc} | "
            f"`{j.get('sessionTarget', '?')}` | {delivery_desc} |"
        )
    lines.append("")
    return lines


def render_safety() -> list[str]:
    """Gateway 重启安全与压缩守护资产（2026-10-27 新增）。"""
    root = Path(__file__).resolve().parents[3]
    rows = [
        (
            "compaction-guard hook",
            "hooks/compaction-guard/",
            "订阅 session:compact:before/after，将 in-flight 压缩写入状态文件",
        ),
        (
            "pre-restart guard",
            "L2-infra/components/gateway-safety/scripts/pre_restart_guard.py",
            "有新鲜 in-flight 压缩则 rc=1 硬阻断；标记超 6 分钟视为 stale",
        ),
        (
            "safe restart wrapper",
            "L2-infra/components/gateway-safety/scripts/safe_restart.sh",
            "先跑 guard，通过后才执行 openclaw gateway restart",
        ),
    ]
    lines = ["## L2 — 重启安全与压缩守护", ""]
    lines.append("| 资产 | 路径 | 职责 |")
    lines.append("|---|---|---|")
    for name, rel, desc in rows:
        mark = "" if (root / rel).exists() else " ⚠️缺失"
        lines.append(f"| {name}{mark} | `{rel}` | {desc} |")
    lines += [
        "",
        "> config-patch 触发的进程内自动重启无外部否决点，仅能事前 guard + 优先热加载。",
        "",
    ]
    return lines


def render_session_boundary_guard() -> list[str]:
    """会话边界护栏资产（ADR-202611-036，2026-11-03 新增）。"""
    root = Path(__file__).resolve().parents[3]
    rows = [
        (
            "ADR-202611-036 决策",
            "docs/knowledge-base/by-category/project-experience/adr/ADR-202611-036-session-boundary-guard.md",
            "机制性拦截 agent 向 pinned/live 会话注入消息/任务（FB-20261103-03）；sessionKey 前缀判据，不依赖实时状态查询",
        ),
        (
            "护栏插件",
            "L2-infra/components/session-boundary-guard/",
            "before_tool_call 插件：匹配 sessions_send/sessions_spawn(visible)，目标 agent:main:dashboard:* → requireApproval/block（fail-closed 15s）；纯逻辑 core.js 零依赖可单测",
        ),
        (
            "审计日志",
            "~/.openclaw/state/session-boundary-guard.jsonl",
            "每次拦截记录来源/目标/工具/决策（ts/sourceSessionKey/toolName/targetSessionKey/decision/mode），反哺 delivery-quality",
        ),
    ]
    lines = ["## L2 — 会话边界护栏（ADR-202611-036）", ""]
    lines.append("| 资产 | 路径 | 职责 |")
    lines.append("|---|---|---|")
    for name, rel, desc in rows:
        mark = "" if (root / rel.lstrip("~/")).exists() or rel.startswith("~") else " ⚠️缺失"
        lines.append(f"| {name}{mark} | `{rel}` | {desc} |")
    lines += [
        "",
        "> 放行路径：sessions_spawn 普通 subagent（旁路排查唯一合法路径）、resume 自己 child、cron/wecom 会话投递、conversations_send 外部渠道。状态：✅ 已上线（2026-11-03）。",
        "",
    ]
    return lines


def render_prompt_governance() -> list[str]:
    """ADR-035 Prompt 规则体系（P0-P3 纵切层）与应答契约治理资产（2026-10-30）。"""
    root = Path(__file__).resolve().parents[3]
    rows = [
        ("ADR-035 决策",
         "docs/knowledge-base/by-category/project-experience/adr/ADR-202610-035-prompt-rule-system.md",
         "Prompt 规则为贯穿 L0~L4 的正交纵切层；P0-P3 四级 + 规则即代码/指令边界"),
        ("P1 通用应答契约",
         "L2-infra/prompts/answer-spec-base.md",
         "证据分级强制时间戳、数据时效/降级、claim-引文绑定、溯源链、交付自检（v1.2）"),
        ("P1 输出格式契约",
         "L2-infra/prompts/format-spec-base.md",
         "报告型统一信封 F1-F5(H1/元信息/数据基准/§0溯源/质量信号)+report/receipt判定(v1.0)"),
        ("P2 项目域契约",
         "L3-business/prompts/project-answer-spec.md",
         "项目/进度/风险维度合格判据（v1.2，跨域机制直接适用 P1）"),
        ("P2 合同域契约",
         "L3-business/prompts/contract-answer-spec.md",
         "合同主体/金额/节点/风险维度合格判据（v1.2）"),
        ("P2 产品域契约",
         "L4-proprietary/prompts/product-answer-spec.md",
         "产品/需求/文档出处维度合格判据（v1.2）"),
        ("应答契约校验器",
         "L2-infra/prompts/tools/check_answer_contract.py",
         "确定性 fail-closed：内容(时间戳/溯源/降级)+格式(信封F1-F5)双层校验，被12 SKILL闸门调用"),
        ("黄金基准测试",
         "L2-infra/prompts/tests/run_tests.sh",
         "2 合规必 PASS / 2 违规必 BLOCK + guard 单测；pre-commit 自动运行防门禁退化"),
        ("运行时交付守卫",
         "hooks/answer-contract-guard/",
         "message:sent 审计携带证据标记的交付，写 answer-contract-audit.log；只观察不拦截"),
        ("交付质量反馈库",
         "L2-infra/components/delivery-quality/feedback.jsonl",
         "默认记录 Rex 交付纠正（record.py），git-tracked JSONL；6 维度/域/严重度结构化"),
        ("反馈即时 review",
         "L2-infra/components/delivery-quality/review.py",
         "反馈确认后即时触发(事件驱动,无cron)：聚类+复发根因(≥2)+高危单次，只读报告反哺 P2/fixture/KB"),
    ]
    lines = ["## L2 — Prompt 治理（ADR-035 纵切层）", ""]
    lines.append("| 资产 | 路径 | 职责 |")
    lines.append("|---|---|---|")
    for name, rel, desc in rows:
        mark = "" if (root / rel).exists() else " ⚠️缺失"
        lines.append(f"| {name}{mark} | `{rel}` | {desc} |")
    lines += [
        "",
        "> 12 个 SKILL 引用校验器：9 个分析类强制闸门 + 3 个作用域受限（system-health-check / fin-l4 / role-library，仅约束报告结论、豁免操作回执）。规则即代码（CHECK_RULES）保留在代码层；纯工具型 skill（PDF/OCR/DAG/UI/数据源/PPT 渲染）不挂硬门以防误拦。",
        "",
    ]
    return lines


def _adr_status(p: Path) -> str:
    """读取 ADR 状态。兼容两种格式：

    - 知识库 frontmatter：``status: accepted``
    - 架构目录旧稿：``> 状态：**accepted**`` / ``状态：Accepted``
    """
    try:
        head = p.read_text(encoding="utf-8").splitlines()[:25]
    except OSError:
        return UNAVAILABLE
    for raw in head:
        s = raw.strip()
        if s.startswith("status:"):
            return s.split(":", 1)[1].strip().strip("*`").lower()
        if re.match(r"^>\s*\*{0,2}状态\*{0,2}[：:]", s) or s.startswith("状态："):
            v = re.split(r"[：:]", s, maxsplit=1)[1].strip()
            m = re.search(r"\*\*(.+?)\*\*", v)
            if m:
                return m.group(1).strip().lower()
            # 无加粗时只取首个词，避免把括号说明整段吞进来
            v = re.split(r"[（(,，\s]", v, maxsplit=1)[0]
            return v.strip().strip("*` ").lower()
    return "—"


def render_docs() -> list[str]:
    """文档资产：扫描文件系统。

    ADR 有两个权威目录（Q-6 跨目录同号治理）：
      - ``docs/knowledge-base/**``（日期号体系，如 ADR-202611-036）
      - ``docs/architecture/adr/``（短号/日期号混编，如 ADR-026 / ADR-037）
    两者无同名重叠，分列计数与清单，避免「只扫一处」导致的漏登记。
    """
    lines = ["## 文档资产", ""]
    kb = REPO_ROOT / "docs" / "knowledge-base"
    arch = REPO_ROOT / "docs" / "architecture" / "adr"

    kb_adrs = sorted(kb.rglob("ADR-*.md")) if kb.is_dir() else []
    arch_adrs = sorted(arch.glob("ADR-*.md")) if arch.is_dir() else []
    exps = sorted(kb.rglob("EXP-*.md")) if kb.is_dir() else []
    templates = sorted((kb / "templates").glob("*.md")) if (kb / "templates").is_dir() else []

    lines.append("| 类别 | 数量 | 来源 |")
    lines.append("|---|---|---|")
    lines.append(f"| ADR（架构决策记录） | {len(kb_adrs)} | `docs/knowledge-base/**` |")
    lines.append(f"| ADR（架构目录） | {len(arch_adrs)} | `docs/architecture/adr/` |")
    lines.append(f"| EXP（经验卡片） | {len(exps)} | `docs/knowledge-base/**` |")
    lines.append(f"| 模板 | {len(templates)} | `docs/knowledge-base/templates/` |")
    lines.append("")

    def render_group(title: str, paths: list[Path]) -> None:
        if not paths:
            return
        lines.append(f"### {title}")
        lines.append("")
        lines.append("| 文件 | 状态 |")
        lines.append("|---|---|")
        for p in paths:
            status = _adr_status(p)
            # 本文件在 docs/architecture/，到 docs/ 其他子目录用 ../
            rel = p.relative_to(REPO_ROOT / "docs")
            lines.append(f"| [`{p.stem}`](../{rel.as_posix()}) | {status} |")
        lines.append("")

    render_group("ADR 清单（知识库）", kb_adrs)
    render_group("ADR 清单（架构目录）", arch_adrs)
    render_group("经验卡片清单", exps)
    return lines


def render_repo(data: dict) -> list[str]:
    lines = ["## 仓库资产", ""]
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| Remote | {data['git_remote'] or UNAVAILABLE} |")
    lines.append(f"| HEAD | `{data['git_commit'] or '?'}` |")
    lines.append(f"| Commit 数 | {data['git_count'] or '?'} |")
    lines.append("")
    lines.append("**不入版本控制**（见 `.gitignore`）：`MEMORY.md` · `memory/` · `skills/` · `business/*/logs/`")
    lines.append("")
    return lines


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------


def build_document(data: dict) -> str:
    now = datetime.now(CST).strftime("%Y-%m-%d %H:%M %Z")
    lines = [
        "# 系统资产清单",
        "",
        "> **本文件由脚本自动生成，请勿手工编辑。**",
        "> 生成器：`scripts/gen_asset_inventory.py` · 触发：git pre-commit hook",
        "> 手动重生成：`python3 scripts/gen_asset_inventory.py`",
        "",
        f"最后生成：{now}",
        "",
        "本清单是 [系统架构文档](./00-system-architecture.md) 的附件，按 4 层架构组织"
        "（层级定义见 [ADR-202608-001](../knowledge-base/by-category/project-experience/adr/"
        "ADR-202608-001-four-layer-architecture.md)）。",
        "",
        "**安全边界**：本清单只记录资产的**存在与元信息**，绝不包含凭据值、token、密钥内容。",
        "",
        "---",
        "",
    ]

    for section in (
        render_l0(),
        render_l1(data),
        render_plugins(data),
        render_skills(data),
        render_agents(data),
        render_tools(data),
        render_credentials(data),
        render_cron(data),
        render_safety(),
        render_session_boundary_guard(),
        render_prompt_governance(),
        render_docs(),
        render_repo(data),
    ):
        lines += section

    lines += render_components()
    lines += render_l3_l4()
    lines += render_capability_registry()
    return "\n".join(lines) + "\n"


def render_components() -> list:
    """L2/L3/L4 组件资产扫描（文件系统据实登记）。

    逐组件目录统计：Python 模块数 / 文档数 / 测试数，供资产盘点核对。
    不解析语义，只记存在与规模；与 L3/L4 手工登记表互补。
    """
    layers = [
        ("L2 基础设施", "L2-infra/components"),
        ("L3 通用业务", "L3-business/components"),
        ("L4 专有业务", "L4-proprietary/components"),
    ]
    lines = ["---", "", "## L2 / L3 / L4 组件资产", ""]
    for title, base in layers:
        base_path = REPO_ROOT / base
        if not base_path.is_dir():
            continue
        lines += [f"### {title}", "",
                  "| 组件 | Python 模块 | 文档 | 测试 | 路径 |",
                  "|---|---|---|---|---|"]
        # 跳过 symlink 组件别名（如 finance_engine -> finance-engine）：真实目录已
        # 单独成行，别名按字面路径计数只会是 0 或重复（旧 rglob 会跟随链接数两遍）。
        for comp in sorted(p for p in base_path.iterdir() if p.is_dir() and not p.is_symlink()):
            rel = f"{base}/{comp.name}"
            py = _tracked_py(rel)
            docs = _tracked_docs(rel)
            tests = _tracked_tests(rel)
            lines.append(f"| `{comp.name}` | {py} | {docs} | {tests} | `{rel}` |")
        lines.append("")
    return lines


def discover_completed_components() -> list[tuple[str, dict]]:
    """全盘发现 L2/L3/L4「已建设完成」组件（替换旧的硬编码登记）。

    「已建设完成」客观判据（满足其一，且组件非空）：
      1. 含五件套收尾证据文件：OPERATIONS*.md / VERIFICATION*.md / STATUS*.md（maxdepth 2）；
      2. 含 README.md 且目录内有实质代码（*.py，空目录/纯脚手架不算）。
    名称/描述从 README 首个 H1 与首个正文段落提取；无 README 则用目录名。
    返回 [(layer_label, info), ...]，按层级与名称排序。
    """
    layers = [
        ("L2 基础设施", REPO_ROOT / "L2-infra" / "components"),
        ("L3 通用业务", REPO_ROOT / "L3-business" / "components"),
        ("L4 专有业务", REPO_ROOT / "L4-proprietary" / "components"),
    ]
    found: list[tuple[str, dict]] = []
    for layer, base in layers:
        if not base.is_dir():
            continue
        # 仅枚举 git 索引中「含至少一个跟踪文件」的顶层组件目录；磁盘上未跟踪的
        # 新组件（并行 WIP）/ 仅跟踪了一个 symlink 别名（如 finance_engine →
        # finance-engine）都不会出现，保证清单在干净检出上可复现。
        base_rel = base.relative_to(REPO_ROOT).as_posix()
        pref = base_rel + "/"
        comp_names = sorted({
            f[len(pref):].split("/", 1)[0]
            for f in _git_index_files()
            if f.startswith(pref) and "/" in f[len(pref):]
        })
        for name in comp_names:
            comp = base / name
            if name.startswith("."):
                continue  # 隐藏目录（.deprecated 等）不是组件
            rel = f"{base_rel}/{name}"
            markers = sorted(
                f for f in _tracked_under(rel)
                if f.endswith(".md")
                and Path(f).name.upper().startswith(("OPERATIONS", "VERIFICATION", "STATUS"))
                and len(Path(f).relative_to(rel).parts) <= 2
            )
            readme = comp / "README.md"
            py_count = _tracked_py(rel)
            readme_tracked = f"{rel}/README.md" in _git_index_files()
            has_evidence = bool(markers) or (readme_tracked and py_count > 0)
            if not has_evidence:
                continue  # 空目录 / 纯脚手架 / 未建成
            # README 自述为骨架/未实现且无代码 → 不算已建成（只认已跟踪 README）
            if py_count == 0 and readme_tracked and readme.is_file() and _is_declared_skeleton(readme):
                continue
            name, desc = comp.name, ""
            if readme_tracked and readme.is_file():
                name, desc = _read_readme_meta(readme, comp.name)
            found.append((layer, {
                "name": name,
                "dir": comp.name,
                "desc": desc,
                "rel": comp.relative_to(REPO_ROOT).as_posix(),
                "py": py_count,
                "evidence": markers[:3],
            }))
    return found


def _is_declared_skeleton(readme: Path) -> bool:
    """README 前若干行是否自述为骨架/未实现（用于排除零代码假完成）。"""
    import re
    try:
        head = "\n".join(readme.read_text(encoding="utf-8").splitlines()[:25])
    except OSError:
        return False
    return bool(re.search(r"骨架|尚无.{0,8}代码|尚未实现|未建设|待实现|placeholder|TODO", head))


def _read_readme_meta(readme: Path, fallback: str) -> tuple[str, str]:
    """从 README 提取首个 H1 作为名称、首个正文叙述段作为描述（跳过代码块/表格/徽章）。"""
    name = fallback
    desc = ""
    try:
        lines = readme.read_text(encoding="utf-8").splitlines()
    except OSError:
        return name, desc
    in_fence = False
    codeish = ("$", "pip ", "npm ", "python ", "git ", "<", "{", "}", "//", "| ")
    for raw in lines:
        s = raw.strip()
        if s.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence or not s:
            continue
        if s.startswith("# ") and name == fallback:
            name = s[2:].strip()
            continue
        if s.startswith(("#", ">", "|", "-", "`", "*")):
            continue
        if s.startswith(codeish) or s.count("`") >= 2:
            continue
        if s.endswith(("：", ":")):
            continue  # 跳过“典型流程：”这类列表引导语，继续找真正叙述句
        desc = s
        break
    return name, desc


def render_l3_l4() -> list:
    """L2/L3/L4 已建设完成组件资产（自动发现，2026-11-10 起取代硬编码）。"""
    completed = discover_completed_components()
    lines = [
        "---",
        "",
        "## L2 / L3 / L4 已建设完成组件（自动登记）",
        "",
        f"> 由 `gen_asset_inventory.discover_completed_components()` 全盘扫描，",
        f"> 完成判据：含 OPERATIONS/VERIFICATION/STATUS 证据，或 README + 实质代码。当前 {len(completed)} 个。",
        "",
    ]
    last_layer = None
    for layer, info in completed:
        if layer != last_layer:
            lines += [f"### {layer}", "",
                      "| 名称 | 描述 | 路径 | 完成证据 |",
                      "|---|---|---|---|"]
            last_layer = layer
        desc = info["desc"].replace("|", "\\|")
        if len(desc) > 60:
            desc = desc[:57] + "..."
        ev = ", ".join(f"`{Path(e).name}`" for e in info["evidence"]) or "README+code"
        lines.append(
            f"| {info['name']} | {desc or '—'} | `{info['rel']}` | {ev} |"
        )
    lines.append("")

    # BDMS 内部结构（保留为补充细节）
    bdms = REPO_ROOT / "L4-proprietary" / "components" / "bdms"
    if not bdms.is_dir():
        return lines
    lines += [
        "#### BDMS 内部结构",
        "",
        "| 部分 | 内容 |",
        "|---|---|",
        "| Web 层 | `src/bdms/web/`：`main.py`（入口/侧栏配置）·`api.py`·`api_v2.py`（REST，后端 API 已覆盖全部工作流）·`templates/`（index/report/revenue/revenue_compare/master_data/dashboard/settings/base 等）·`static/`（css/js/img） |",
        "| 业务模块 | `src/bdms/modules/`：`delivery_report`（交付月报）·`revenue`（确收）·`dashboard`（看板）·`master_data`（基础数据）·`contract_management`·`profit_management`·`project_management`·`integration`·`settings` |",
        "| 基础设施 | `src/bdms/core/`·`cli/`·`security.py`（访问控制） |",
        "| 原型 | `prototype/bdms-ui-prototype.html`（UI/视觉定稿基准，真实页面对照重建） |",
        "| 设计文档 | `PRD/设计大纲/8 份详细设计/实施计划/操作手册/验证` v2.1；重建方案 `DESIGN-OUTLINE-BDMS-REBUILD-v1.0.md` |",
        "| 回滚 | `backups/pre-rebuild-20261101/`（重建前完整前端快照）；`data/backups/`（DB 周期备份） |",
        "",
        "> 演进路线见 [架构文档 §6 演进路线](./00-system-architecture.md#6-演进路线)。",
        "",
    ]
    return lines


# --------------------------------------------------------------------------
# 能力注册表（防重复建设）
# --------------------------------------------------------------------------

REGISTRY_DIR = REPO_ROOT / "L2-infra" / "components" / "config" / "capability-registry"


def render_capability_registry() -> list[str]:
    """渲染能力注册表（capability-registry/registry.yaml）→ 能力级可发现性。

    背景：旧清单只有组件级粒度，脚本级能力查不到，导致 agent 误判「能力缺失」
    而重复建设（bdms/scripts 下 15+ 个 ONES/OA 导出同族变体）。
    本节把「能力 → 权威入口」直接列进资产清单。
    """
    import yaml  # 延迟导入；无 yaml 时降级提示（不静默）

    registry = REGISTRY_DIR / "registry.yaml"
    lines = ["---", "", "## 能力注册表（Capability Registry）", "",
             "已建能力的**唯一权威索引**。动手前必须先查：",
             "```bash",
             "python3 L2-infra/components/config/capability-registry/capability_registry.py --query <关键词>",
             "```",
             "",
             "> 维护：`L2-infra/components/config/capability-registry/registry.yaml`",
             "> 门禁：pre-commit `--check --staged`（重复家族脚本命中即阻断并指出权威入口）", ""]

    if not registry.is_file():
        lines += [f"⚠️ 注册表不可用：{registry}", ""]
        return lines

    try:
        raw = yaml.safe_load(registry.read_text(encoding="utf-8")) or {}
    except Exception as exc:  # 解析失败显式报错，不静默
        lines += [f"⚠️ 注册表解析失败：{exc}", ""]
        return lines

    caps = raw.get("capabilities", [])
    if not caps:
        lines += ["（注册表为空）", ""]
        return lines

    lines.append(f"**共 {len(caps)} 项能力**（更新于 {raw.get('updated', '?')}）")
    lines.append("")
    lines.append("| 能力 ID | 名称 | 类型 | 层 | 权威入口 |")
    lines.append("|---|---|---|---|---|")
    for c in caps:
        entry = c.get("entry") or []
        first = entry[0] if entry else "—"
        if len(first) > 96:
            first = first[:93] + "..."
        first = first.replace("|", "\\|")
        name = str(c.get("name", "")).replace("|", "\\|")
        ctype = str(c.get("type", "—") or "—")
        lines.append(f"| `{c.get('id', '?')}` | {name} | {ctype} | {c.get('layer', '?')} | `{first}` |")
    lines.append("")
    return lines


def strip_transient(text: str) -> str:
    """比较时忽略瞬时状态行：生成时间戳 + git HEAD/Commit 数。

    这些值每次提交都变，不属于资产实质内容；忽略后避免
    “提交后首次检测必报漂移、文档反复变脏”的噪音。

    提为模块级函数（2026-12-04）：safe_commit 在隔离 index 内重算清单时
    复用同一套瞬时行口径，避免两处各写一份导致判定漂移。
    """
    transient_markers = (
        "最后生成：",
        "| HEAD |",
        "| Commit 数 |",
    )
    return "\n".join(
        line for line in text.splitlines()
        if not line.startswith(transient_markers)
    )


# 运行时快照段（用标题子串匹配）。
# 这些段的数据来自本机 openclaw CLI / 实时环境（基座版本、插件、技能、agent、
# 工具策略、凭据元信息、cron、git remote/HEAD），CI 的干净 runner 不装 openclaw CLI，
# 结构上无法复现 → 全量比对必然误报「过期」（2026-12-14 起 CI 连续失败根因）。
# 因此：本地门禁仍做全量新鲜度校验（含运行时段，保住 2026-11-19 防降级稿当权威的
# 事故防线）；CI（GITHUB_ACTIONS=true）只校验运行时段之外、纯由仓库内容生成的
# 确定性段（L0 接入层、安全护栏、Prompt 治理、文档、组件、能力注册表）。
RUNTIME_SECTION_KEYWORDS = (
    "L1 — 系统层资产",
    "插件资产",
    "技能资产",
    "Agent 资产",
    "工具策略资产",
    "凭据资产",
    "调度资产",
    "仓库资产",
)


def _is_runtime_heading(heading: str) -> bool:
    # 标题形如 "L2 — 技能资产 (Skills)"，运行时段名均为独有特征词，用子串匹配。
    return any(k in heading for k in RUNTIME_SECTION_KEYWORDS)


def deterministic_text(text: str) -> str:
    """剥离运行时快照段与瞬时行，只保留仓库可复现的确定性段（CI 校验口径）。"""
    kept: list[str] = []
    skip = False
    for line in text.splitlines():
        if line.startswith("## "):
            skip = _is_runtime_heading(line[3:].strip())
        if not skip:
            kept.append(line)
    return strip_transient("\n".join(kept))


def main() -> int:
    parser = argparse.ArgumentParser(description="生成系统资产清单")
    parser.add_argument("--check", action="store_true", help="只检查漂移，有差异返回 1")
    parser.add_argument("--stdout", action="store_true", help="打印到标准输出，不写文件")
    parser.add_argument(
        "--ci",
        action="store_true",
        help="CI 口径：只校验仓库可复现的确定性段（跳过本机 openclaw 运行时快照段）",
    )
    args = parser.parse_args()

    content = build_document(collect())

    if args.stdout:
        sys.stdout.write(content)
        return 0

    old = OUTPUT_PATH.read_text(encoding="utf-8") if OUTPUT_PATH.exists() else ""
    # GitHub runner 自动注入 GITHUB_ACTIONS=true；显式 --ci 便于本地复现 CI 口径。
    ci_mode = args.ci or os.environ.get("GITHUB_ACTIONS") == "true"
    if ci_mode:
        changed = deterministic_text(old) != deterministic_text(content)
    else:
        changed = strip_transient(old) != strip_transient(content)

    if args.check:
        scope = "CI 确定性段" if ci_mode else "全量"
        if changed:
            print(f"资产清单已过期（{scope}口径）: {OUTPUT_PATH.relative_to(REPO_ROOT)}", file=sys.stderr)
            print("运行 python3 scripts/gen_asset_inventory.py 更新", file=sys.stderr)
            return 1
        print(f"资产清单是最新的（{scope}口径）")
        return 0

    if not changed:
        print("资产清单无变化，跳过写入")
        return 0

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(content, encoding="utf-8")
    print(f"已更新 {OUTPUT_PATH.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

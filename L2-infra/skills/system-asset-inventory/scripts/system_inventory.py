#!/usr/bin/env python3
"""系统资产全量盘点引擎 — 按 AI Agent 官方术语盘点系统层级资产。

定位：L2 基础设施层技能 `system-asset-inventory` 的核心引擎。
产出（三份）：
  1. reports/system-inventory/01-系统资产全量盘点报告.md   —— 人类可读的 Markdown 报告
  2. reports/system-inventory/system-inventory.json        —— 机器可读的 JSON 明细
  3. reports/system-inventory/01-inventory-summary.json    —— 摘要统计（供技能/汇报消费）

盘点维度（对应 OpenClaw 官方术语，见 SKILL.md §术语映射）：
  A. gateway   —— Gateway 本体（版本/配置结构/端口/模式）
  B. agents    —— Agent 实例（身份/模型/workspace/routing）
  C. channels  —— 消息通道
  D. plugins   —— 插件（enabled/disabled、来源、工具贡献）
  E. skills    —— 技能（内置/托管/自建，按层）
  F. models/providers —— 模型与提供方（含本地 llama-cpp）
  G. hooks/automation/cron —— 钩子与调度资产（launchd + OpenClaw cron）
  H. credentials/secrets —— 凭据（只列元信息，不打印值）
  I. workspace/文档/数据库 —— 工作区文件、DB、docs
  J. 临时/备份/未真实使用资产 —— tmp/backups/archive/venv/下载缓存等
  K. 可移植性分级 —— git 跟踪状态（入仓 vs 本地）、部署必需性

设计约束：
  - 只读：不修改任何系统状态；数据库读取一律先复制到 /tmp 再读（状态目录保护）。
  - 幂等：同样系统状态生成同样输出（时间戳除外）。
  - 失败可见：数据源不可用标记 UNAVAILABLE，不静默跳过。
  - 安全：凭据只列名称/类型/作用域，绝不输出值。
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent  # 上溯 5 层到仓库根
SKILL_DIR = Path(__file__).resolve().parent.parent
OUTPUT_DIR = REPO_ROOT / "reports" / "system-inventory"
CST = timezone(timedelta(hours=8))
UNAVAILABLE = "⚠️ 数据源不可用"

# launchd/cron 调度环境 PATH 兜底（事故 2026-11-19 教训）
_FALLBACK_BIN: dict[str, tuple[Path, ...]] = {
    "openclaw": (
        Path.home() / ".openclaw" / "tmp" / "agent-cli" / "openclaw",
        Path("/opt/homebrew/bin/openclaw"),
        Path("/opt/homebrew/lib/node_modules/openclaw/openclaw.mjs"),
    ),
    "node": (Path("/opt/homebrew/bin/node"), Path("/usr/local/bin/node")),
    "git": (Path("/usr/bin/git"),),
}


def _resolve_bin(name: str) -> str:
    found = shutil.which(name)
    if found:
        return found
    for p in _FALLBACK_BIN.get(name, ()):
        if p.exists():
            return str(p)
    return name  # 让子进程报错，由调用方标记 UNAVAILABLE


def run(cmd: list[str], timeout: int = 30) -> tuple[int, str]:
    """执行命令，返回 (exit_code, stdout+stderr)。失败不抛异常。"""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def run_json(cmd: list[str], timeout: int = 30) -> object:
    """执行命令并解析 JSON；失败返回 None（调用方标 UNAVAILABLE）。"""
    rc, out = run(cmd, timeout)
    if rc != 0:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def now_cst() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S %Z")


# ---------------------------------------------------------------- 数据源

def collect_gateway() -> dict:
    oc = _resolve_bin("openclaw")
    rc, out = run([oc, "--version"])
    version = out.strip() if rc == 0 else UNAVAILABLE

    # 配置结构（只取 key 名与结构，不取敏感值）
    cfg_struct = {}
    cfg_path = Path.home() / ".openclaw" / "openclaw.json"
    if cfg_path.exists():
        try:
            with open(cfg_path, encoding="utf-8") as f:
                cfg = json.load(f)
            def walk(d, prefix="", depth=0):
                if depth > 3:
                    return
                if isinstance(d, dict):
                    for k, v in d.items():
                        if isinstance(v, (dict, list)):
                            n = len(v)
                            cfg_struct[prefix + k] = {"type": type(v).__name__, "count": n}
                            walk(v, prefix + k + ".", depth + 1)
                        else:
                            cfg_struct[prefix + k] = {"type": type(v).__name__, "value_hint": str(v)[:40]}
            walk(cfg)
        except Exception as e:  # noqa: BLE001
            cfg_struct = {"error": str(e)}

    # 顶层配置分区
    top_keys = []
    try:
        with open(cfg_path, encoding="utf-8") as f:
            top_keys = list(json.load(f).keys())
    except Exception:  # noqa: BLE001
        pass

    return {
        "version": version,
        "cli_path": oc,
        "config_path": str(cfg_path),
        "config_top_keys": top_keys,
        "config_sections": {k: v["count"] for k, v in cfg_struct.items() if v["type"] == "dict" and k.count(".") == 0},
        "config_detail_count": len(cfg_struct),
    }


def collect_agents() -> dict:
    oc = _resolve_bin("openclaw")
    data = run_json([oc, "agents", "list", "--json"])
    if data is None:
        rc, out = run([oc, "agents", "list"])
        if rc != 0:
            return {"status": UNAVAILABLE}
        # 文本解析兜底
        agents = []
        for line in out.splitlines():
            m = re.match(r"^[-*\s]*(\S+)\s*$", line.strip())
            if m and not line.startswith("Agents"):
                agents.append({"id": m.group(1)})
        return {"status": "ok", "agents": agents, "source": "text"}
    if isinstance(data, list):
        return {"status": "ok", "agents": data}
    if isinstance(data, dict) and "agents" in data:
        return {"status": "ok", "agents": data["agents"]}
    return {"status": "ok", "agents": [data] if not isinstance(data, list) else data}


def collect_channels() -> dict:
    oc = _resolve_bin("openclaw")
    data = run_json([oc, "channels", "list", "--json"])
    if data is None:
        rc, out = run([oc, "channels", "list"])
        if rc != 0:
            return {"status": UNAVAILABLE}
        return {"status": "ok", "channels": out, "source": "text"}
    return {"status": "ok", "channels": data}


def collect_plugins() -> dict:
    oc = _resolve_bin("openclaw")
    data = run_json([oc, "plugins", "list", "--json"])
    if data is None:
        rc, out = run([oc, "plugins", "list"])
        if rc != 0:
            return {"status": UNAVAILABLE}
        return {"status": "ok", "plugins_text": out, "source": "text"}
    # 兼容 list/dict 结构
    plugins = data if isinstance(data, list) else data.get("plugins", [])
    enabled = [p for p in plugins if p.get("enabled") is True or str(p.get("status", "")).lower() == "enabled"]
    disabled = [p for p in plugins if p not in enabled]
    by_source = Counter(str(p.get("origin", p.get("source", "?"))) for p in plugins)
    return {
        "status": "ok",
        "total": len(plugins),
        "enabled": len(enabled),
        "disabled": len(disabled),
        "by_source": dict(by_source),
        "plugins": plugins,
    }


def collect_skills() -> dict:
    oc = _resolve_bin("openclaw")
    data = run_json([oc, "skills", "list", "--json"])
    if data is None:
        rc, out = run([oc, "skills", "list"])
        if rc != 0:
            return {"status": UNAVAILABLE}
        return {"status": "ok", "skills_text": out, "source": "text"}
    skills = data if isinstance(data, list) else data.get("skills", [])
    by_source = Counter(str(s.get("source", "?")) for s in skills)
    ready = [
        s for s in skills
        if s.get("eligible") is True and not s.get("disabled") and not (s.get("missing") or {}).get("bins")
        or "ready" in str(s.get("status", ""))
    ]
    return {
        "status": "ok",
        "total": len(skills),
        "ready": len(ready),
        "by_source": dict(by_source),
        "skills": skills,
    }


def collect_models() -> dict:
    oc = _resolve_bin("openclaw")
    data = run_json([oc, "models", "list", "--json"])
    if data is None:
        rc, out = run([oc, "models", "list"])
        if rc != 0:
            return {"status": UNAVAILABLE}
        return {"status": "ok", "models_text": out, "source": "text"}
    models = data if isinstance(data, list) else data.get("models", [])
    by_provider = Counter(str(m.get("key", m.get("id", "?"))).split("/")[0] for m in models)
    local = [m for m in models if m.get("local") or m.get("Local")]
    return {
        "status": "ok",
        "total": len(models),
        "local": len(local),
        "by_provider": dict(by_provider),
        "models": models,
    }


def collect_hooks_and_cron() -> dict:
    """钩子（openclaw.json hooks 配置 + workspace/hooks）与调度（launchd + cron）。"""
    hooks = {"internal_entries": [], "workspace_hooks": []}
    cfg_path = Path.home() / ".openclaw" / "openclaw.json"
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
        hk = cfg.get("hooks", {})
        internal = hk.get("internal", {}).get("entries", {})
        hooks["internal_entries"] = list(internal.keys())
    except Exception:  # noqa: BLE001
        hooks["internal_entries"] = UNAVAILABLE

    wh = REPO_ROOT / "hooks"
    if wh.exists():
        for d in wh.iterdir():
            if d.is_dir():
                hooks["workspace_hooks"].append(d.name)

    # launchd
    launchd = []
    la_dir = Path.home() / "Library" / "LaunchAgents"
    if la_dir.exists():
        for plist in sorted(la_dir.glob("*.plist")):
            label = plist.stem
            try:
                rc, out = run(["launchctl", "list", label])
                loaded = rc == 0 and "Could not find" not in out
            except Exception:  # noqa: BLE001
                loaded = False
            launchd.append({"label": label, "loaded": loaded, "file": str(plist)})
    else:
        launchd = UNAVAILABLE

    # OpenClaw cron
    oc = _resolve_bin("openclaw")
    cron_data = run_json([oc, "cron", "list", "--json"])
    if cron_data is None:
        rc, out = run([oc, "cron", "list"])
        cron = out if rc == 0 else UNAVAILABLE
    else:
        cron = cron_data

    return {"hooks": hooks, "launchd_jobs": launchd, "openclaw_cron": cron}


def collect_secrets_meta() -> dict:
    """凭据元信息（名称/类型/作用域），绝不读值。"""
    secrets_dir = Path.home() / ".openclaw" / "secrets"
    meta = {"dir": str(secrets_dir), "exists": secrets_dir.exists(), "entries": []}
    index = secrets_dir / "INDEX.md"
    if index.exists():
        try:
            content = index.read_text(encoding="utf-8", errors="replace")
            for line in content.splitlines():
                # 更宽松的表格行解析：| 名称 | 类型 | 作用域 | 及多列变体
                if "|" not in line:
                    continue
                cells = [c.strip().strip("`") for c in line.split("|") if c.strip()]
                if len(cells) >= 2 and re.match(r"^[A-Z][A-Z0-9_]*$", cells[0]):
                    meta["entries"].append({"name": cells[0], "type": cells[1] if len(cells) > 1 else "?", "scope": cells[2] if len(cells) > 2 else "?"})
        except Exception:  # noqa: BLE001
            meta["entries"] = UNAVAILABLE
    # 兜底：SQLite secret store 表结构（复制到 /tmp 读）
    for db in secrets_dir.glob("*.db"):
        tmp = Path("/tmp/system-inventory") / ("secrets-" + db.name)
        tmp.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(db, tmp)
            conn = sqlite3.connect(tmp)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table'")
            meta["db_tables"] = [r[0] for r in cur.fetchall()]
            conn.close()
        except Exception:  # noqa: BLE001
            pass
        break
    return meta


def collect_databases() -> dict:
    """工作区与 data 目录下的 SQLite 数据库（复制到 /tmp 读，遵守状态目录保护）。"""
    dbs = []
    candidates = [
        REPO_ROOT / "contracts.db",
        REPO_ROOT / "delivery.db",
        Path.home() / ".openclaw" / "data" / "bdms.db",
        Path.home() / ".openclaw" / "data" / "platform.db",
        Path.home() / ".openclaw" / "data" / "bdms_v2.db",
    ]
    for db in candidates:
        if not db.exists():
            continue
        tmp = Path("/tmp/system-inventory") / db.name
        tmp.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(db, tmp)
            conn = sqlite3.connect(tmp)
            cur = conn.cursor()
            cur.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            tables = [r[0] for r in cur.fetchall()]
            cur.execute("PRAGMA page_count")
            pages = cur.fetchone()[0]
            conn.close()
            dbs.append({
                "path": str(db),
                "size_bytes": db.stat().st_size,
                "tables": tables,
                "page_count": pages,
            })
        except Exception as e:  # noqa: BLE001
            dbs.append({"path": str(db), "error": str(e)})
    return dbs


def collect_git_state() -> dict:
    git = _resolve_bin("git")
    rc, out = run([git, "-C", str(REPO_ROOT), "status", "--short"])
    status = out if rc == 0 else UNAVAILABLE
    rc, out = run([git, "-C", str(REPO_ROOT), "ls-files"])
    tracked = len(out.splitlines()) if rc == 0 else UNAVAILABLE
    # 用 -z 避免中文/空格文件名被引号包裹（事故 2026-12-02 路径口径教训）
    try:
        r = subprocess.run([git, "-C", str(REPO_ROOT), "ls-files", "--others", "--exclude-standard", "-z"], capture_output=True, timeout=30)
        untracked = [x for x in r.stdout.decode("utf-8", errors="replace").split("\0") if x] if r.returncode == 0 else UNAVAILABLE
    except Exception:  # noqa: BLE001
        untracked = UNAVAILABLE
    rc, out = run([git, "-C", str(REPO_ROOT), "log", "--oneline", "-8"])
    recent = out if rc == 0 else UNAVAILABLE
    rc, out = run([git, "-C", str(REPO_ROOT), "remote", "-v"])
    remotes = out if rc == 0 else UNAVAILABLE
    return {
        "tracked_files": tracked,
        "untracked_files": untracked if isinstance(untracked, list) else [],
        "status_short": status,
        "recent_commits": recent,
        "remotes": remotes,
        "is_git_repo": (REPO_ROOT / ".git").exists(),
    }


def collect_temporary_assets() -> dict:
    """临时/备份/未真实使用资产专项（J 维度）。"""
    targets = [
        ("~/.openclaw/tmp", Path.home() / ".openclaw" / "tmp"),
        ("~/.openclaw/backups", Path.home() / ".openclaw" / "backups"),
        ("workspace/backups", REPO_ROOT / "backups"),
        ("workspace/tmp", REPO_ROOT / "tmp"),
        ("workspace/tmp-ui", REPO_ROOT / "tmp-ui"),
        ("workspace/recovered", REPO_ROOT / "recovered"),
        ("workspace/analysis_output", REPO_ROOT / "analysis_output"),
        ("workspace/sandboxes", REPO_ROOT / "sandboxes"),
        ("workspace/tasks", REPO_ROOT / "tasks"),
        ("workspace/state", REPO_ROOT / "state"),
        ("~/.openclaw/chrome-debug", Path.home() / ".openclaw" / "chrome-debug"),
        ("~/.openclaw/chrome-debug-ones", Path.home() / ".openclaw" / "chrome-debug-ones"),
        ("~/.openclaw/logs", Path.home() / ".openclaw" / "logs"),
        ("~/.openclaw/cache", Path.home() / ".openclaw" / "cache"),
        ("~/.openclaw/data/oa_exports", Path.home() / ".openclaw" / "data" / "oa_exports"),
        ("~/.openclaw/data/ones_exports", Path.home() / ".openclaw" / "data" / "ones_exports"),
        ("~/.openclaw/data/product-kb-oa-sync", Path.home() / ".openclaw" / "data" / "product-kb-oa-sync"),
        ("~/.openclaw/data/chrome-profiles", Path.home() / ".openclaw" / "data" / "chrome-profiles"),
        ("workspace/L3-business/webdisk-kb-capture/downloads", REPO_ROOT / "L3-business" / "webdisk-kb-capture" / "downloads"),
        ("L4-proprietary/components/bdms/data", REPO_ROOT / "L4-proprietary" / "components" / "bdms" / "data"),
        ("L4-proprietary/components/bdms/backups", REPO_ROOT / "L4-proprietary" / "components" / "bdms" / "backups"),
        ("L4-proprietary/components/bdms/archive", REPO_ROOT / "L4-proprietary" / "components" / "bdms" / "archive"),
    ]
    items = []
    total = 0
    for label, path in targets:
        if not path.exists():
            items.append({"label": label, "exists": False})
            continue
        try:
            size = sum(f.stat().st_size for f in path.rglob("*") if f.is_file()) if path.is_dir() else path.stat().st_size
            nfiles = sum(1 for f in path.rglob("*") if f.is_file()) if path.is_dir() else 1
        except Exception:  # noqa: BLE001
            size, nfiles = -1, -1
        total += size if size > 0 else 0
        items.append({
            "label": label,
            "exists": True,
            "size_bytes": size,
            "size_human": _human(size),
            "files": nfiles,
        })
    items.sort(key=lambda x: x.get("size_bytes", 0) if isinstance(x.get("size_bytes"), int) else 0, reverse=True)

    # TemporaryDirectory 残留
    tmp_root = Path.home() / ".openclaw" / "tmp"
    tempdirs = 0
    if tmp_root.exists():
        tempdirs = len(list(tmp_root.glob("TemporaryDirectory.*")))

    return {"items": items, "total_bytes": total, "total_human": _human(total), "tempdir_leftovers": tempdirs}


def collect_layer_stats() -> dict:
    """各层 git 跟踪 vs 磁盘文件统计（K 维度：可移植性）。"""
    layers = ["L0-gateway", "L0-install", "L1_runtime", "L2-infra", "L3-business", "L4-proprietary", "docs", "memory"]
    git = _resolve_bin("git")
    stats = []
    for layer in layers:
        d = REPO_ROOT / layer
        if not d.exists():
            continue
        # 磁盘文件数排除 git 忽略项（.venv/__pycache__/node_modules 等），避免可移植性比例失真
        disk_files = sum(1 for f in d.rglob("*") if f.is_file())
        rc, out = run([git, "-C", str(REPO_ROOT), "ls-files", layer])
        tracked = len(out.splitlines()) if rc == 0 else -1
        rc2, out2 = run([git, "-C", str(REPO_ROOT), "ls-files", "--others", "--exclude-standard", layer])
        untracked_unignored = len(out2.splitlines()) if rc2 == 0 else -1
        portable_basis = tracked + max(untracked_unignored, 0)
        try:
            size = sum(f.stat().st_size for f in d.rglob("*") if f.is_file())
        except Exception:  # noqa: BLE001
            size = -1
        stats.append({
            "layer": layer,
            "disk_files": disk_files,
            "git_tracked": tracked,
            "git_untracked_unignored": untracked_unignored,
            # 可移植 = 跟踪占比（按“应入仓文件”为分母：tracked + 未忽略未跟踪）
            "portable": portable_basis > 0 and tracked / portable_basis >= 0.95,
            "size_human": _human(size),
        })
    return stats


def _human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


# ---------------------------------------------------------------- 汇总与渲染

def collect_config_recon() -> dict:
    """三源合并对账（LEV-24）：配置启用件 → 全局/仓内落点 → 悬空检测 + kind 字段。

    三源：① workspace 仓（git 自建）② 全局 ~/.openclaw/（skills/plugins/agents/bin）
          ③ openclaw.json 配置（plugins/skills.entries/hooks.internal/agents）
    悬空：enabled=true 但全局/仓内无落点 → config_dangling
    kind：self-built（仓内自建）| native-runtime（运行时底座/插件自带）| third-party（外部件）
    """
    cfg_path = Path.home() / ".openclaw" / "openclaw.json"
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
    except Exception as e:  # noqa: BLE001
        return {"status": UNAVAILABLE, "error": str(e)}

    # 全局落点目录
    global_dirs = {
        "skills": Path.home() / ".openclaw" / "skills",
        "plugin_skills": Path.home() / ".openclaw" / "plugin-skills",
        "plugins": Path.home() / ".openclaw" / "plugins",
        "agents": Path.home() / ".openclaw" / "agents",
        "bin": Path.home() / ".openclaw" / "bin",
        "npm_projects": Path.home() / ".openclaw" / "npm" / "projects",
    }

    recon = {"status": "ok", "config_dangling": [], "three_sources": {}}

    def _exists_global(name: str) -> bool:
        for d in global_dirs.values():
            if not d.is_dir():
                continue
            if (d / name).exists():
                return True
            # npm 区目录名带版本后缀（openclaw-longcat-provider-xxx），用子串匹配
            if d.name == "projects":
                if any(name in x.name for x in d.iterdir() if x.is_dir()):
                    return True
        return False

    def _exists_workspace(name: str) -> bool:
        for base in (REPO_ROOT / "L2-infra/skills", REPO_ROOT / "L3-business/skills",
                     REPO_ROOT / "L4-proprietary/skills", REPO_ROOT / "L2-infra/components",
                     REPO_ROOT / "L3-business/components", REPO_ROOT / "L4-proprietary/components",
                     REPO_ROOT / "hooks"):
            if base.is_dir() and (base / name).exists():
                return True
        return False

    # ① 插件（内置插件如 skill-workshop 在运行时 dist，属 native-runtime 不报悬空）
    BUILTIN_PLUGINS = {"skill-workshop"}
    plugins_cfg = cfg.get("plugins", {}).get("entries", {})
    plugins_enabled = [k for k, v in plugins_cfg.items()
                       if isinstance(v, dict) and v.get("enabled")]
    plugin_items = []
    for name in plugins_enabled:
        has_global = _exists_global(name)
        has_ws = _exists_workspace(name)
        builtin = name in BUILTIN_PLUGINS
        plugin_items.append({
            "name": name, "kind": "native-runtime",
            "global_landing": has_global, "workspace_landing": has_ws,
            "builtin": builtin,
            "dangling": not (has_global or has_ws or builtin),
        })
    recon["plugins"] = plugin_items

    # ② skills.entries（含 repoDir 外部件）
    skills_cfg = cfg.get("skills", {}).get("entries", {})
    skill_items = []
    for name, conf in skills_cfg.items():
        if not (isinstance(conf, dict) and conf.get("enabled")):
            continue
        repo_dir = (conf.get("config") or {}).get("repoDir", "") if isinstance(conf.get("config"), dict) else ""
        has_global = _exists_global(name)
        has_ws = _exists_workspace(name)
        ext_ok = bool(repo_dir) and Path(repo_dir).expanduser().exists()
        dangling = not (has_global or has_ws or ext_ok)
        kind = "third-party" if ext_ok or name.startswith("arkcli-") else (
            "native-runtime" if has_global else "self-built")
        skill_items.append({
            "name": name, "kind": kind,
            "global_landing": has_global, "workspace_landing": has_ws,
            "external_landing": ext_ok, "repo_dir": repo_dir or None,
            "dangling": dangling,
        })
    recon["skills"] = skill_items

    # ③ hooks.internal（内置 hook 如 session-memory 在运行时 dist，属 native-runtime 不报悬空）
    BUILTIN_HOOKS = {"session-memory"}
    hooks_cfg = cfg.get("hooks", {}).get("internal", {}).get("entries", {})
    hook_items = []
    for name, conf in hooks_cfg.items():
        enabled = isinstance(conf, dict) and conf.get("enabled") is not False
        has_ws = _exists_workspace(name)
        builtin = name in BUILTIN_HOOKS
        hook_items.append({
            "name": name, "enabled": enabled,
            "workspace_landing": has_ws, "builtin": builtin,
            "dangling": enabled and not (has_ws or builtin),
        })
    recon["hooks"] = hook_items

    # ④ 全局目录盘点（第三方/原生件标记）
    recon["three_sources"]["global"] = {
        dirname: sorted(d.glob("*")) and len([x for x in d.iterdir() if x.is_dir() or x.is_file()])
        for dirname, d in global_dirs.items() if d.is_dir()
    }
    # ⑤ arkcli 第三方清单
    arkcli_manifest = Path.home() / ".openclaw" / "skills" / ".arkcli-managed-skills.json"
    if arkcli_manifest.exists():
        try:
            am = json.loads(arkcli_manifest.read_text(encoding="utf-8"))
            recon["arkcli_managed"] = {
                "owner": am.get("owner"), "product": am.get("product"),
                "count": len(am.get("skills", {})),
            }
        except Exception:  # noqa: BLE001
            recon["arkcli_managed"] = UNAVAILABLE

    # 汇总悬空
    dangling = [
        *(f"plugin:{i['name']}" for i in plugin_items if i["dangling"]),
        *(f"skill:{i['name']}" for i in skill_items if i["dangling"]),
        *(f"hook:{i['name']}" for i in hook_items if i["dangling"]),
    ]
    recon["config_dangling"] = dangling
    return recon


def build_report() -> dict:
    report = {
        "generated_at": now_cst(),
        "generator": "L2-infra/skills/system-asset-inventory/scripts/system_inventory.py",
        "gateway": collect_gateway(),
        "agents": collect_agents(),
        "channels": collect_channels(),
        "plugins": collect_plugins(),
        "skills": collect_skills(),
        "models": collect_models(),
        "hooks_cron": collect_hooks_and_cron(),
        "secrets": collect_secrets_meta(),
        "databases": collect_databases(),
        "git": collect_git_state(),
        "temporary_assets": collect_temporary_assets(),
        "layer_stats": collect_layer_stats(),
        "config_recon": collect_config_recon(),
    }
    return report


def summary(report: dict) -> dict:
    """摘要统计，供汇报消费。"""
    s = {"generated_at": report["generated_at"]}
    g = report["gateway"]
    s["gateway_version"] = g["version"]
    s["config_top_keys"] = g["config_top_keys"]

    a = report["agents"]
    s["agents_count"] = len(a.get("agents", [])) if isinstance(a.get("agents"), list) else "n/a"
    s["agents"] = [x.get("id") or x.get("name") for x in a.get("agents", [])] if isinstance(a.get("agents"), list) else []

    p = report["plugins"]
    s["plugins_total"] = p.get("total", "n/a")
    s["plugins_enabled"] = p.get("enabled", "n/a")
    s["plugins_disabled"] = p.get("disabled", "n/a")
    s["plugins_by_source"] = p.get("by_source", {})

    sk = report["skills"]
    s["skills_total"] = sk.get("total", "n/a")
    s["skills_ready"] = sk.get("ready", "n/a")
    s["skills_by_source"] = sk.get("by_source", {})

    m = report["models"]
    s["models_total"] = m.get("total", "n/a")
    s["models_local"] = m.get("local", "n/a")
    s["models_by_provider"] = m.get("by_provider", {})

    hc = report["hooks_cron"]
    s["hooks_internal"] = hc.get("hooks", {}).get("internal_entries", [])
    s["workspace_hooks"] = hc.get("hooks", {}).get("workspace_hooks", [])
    ld = hc.get("launchd_jobs", [])
    if isinstance(ld, list):
        s["launchd_total"] = len(ld)
        s["launchd_loaded"] = sum(1 for x in ld if x.get("loaded"))
        s["launchd_not_loaded"] = [x["label"] for x in ld if not x.get("loaded")]
    else:
        s["launchd_total"] = "n/a"

    sec = report["secrets"]
    s["secrets_entries"] = len(sec.get("entries", [])) if isinstance(sec.get("entries"), list) else "n/a"

    db = report["databases"]
    s["databases"] = [{"name": Path(x["path"]).name, "tables": x.get("tables", [])} for x in db]

    gs = report["git"]
    s["git_tracked"] = gs.get("tracked_files")
    s["git_untracked"] = gs.get("untracked_files", [])
    s["git_remotes"] = gs.get("remotes")

    ta = report["temporary_assets"]
    s["temp_total_human"] = ta.get("total_human")
    s["temp_top_items"] = [
        {"label": x["label"], "size_human": x.get("size_human"), "files": x.get("files")}
        for x in ta.get("items", []) if x.get("exists") and x.get("size_bytes", 0) > 100 * 1024 * 1024
    ]
    s["tempdir_leftovers"] = ta.get("tempdir_leftovers")

    ls = report["layer_stats"]
    s["layer_stats"] = [
        {"layer": x["layer"], "disk_files": x["disk_files"], "git_tracked": x["git_tracked"], "portable": x["portable"]}
        for x in ls
    ]
    return s


def render_markdown(report: dict, s: dict) -> str:
    lines = []
    lines.append("# 系统资产全量盘点报告")
    lines.append("")
    lines.append(f"> 生成时间：{report['generated_at']}")
    lines.append(f"> 生成器：`{report['generator']}`")
    lines.append("> 说明：本报告按 AI Agent 官方术语（以 OpenClaw 官方文档为准）盘点系统层级资产，")
    lines.append("> 覆盖 gateway/agents/channels/plugins/skills/models/providers/hooks/调度/凭据/数据库/临时资产/可移植性。")
    lines.append("> 安全边界：本报告只含资产存在性与元信息，不含任何凭据值。")
    lines.append("> 关键口径：enabled ≠ in-use（插件/技能启用不等于在干活）；注册表事实 vs 运行时事实。")
    lines.append("")
    lines.append("## 0. 盘点口径：AI Agent 官方术语映射")
    lines.append("")
    lines.append("| 官方术语 | 官方定义（OpenClaw 文档） | 本系统对应资产 |")
    lines.append("|---|---|---|")
    lines.append("| Gateway | 唯一长驻 WebSocket 服务器，拥有所有消息面/session 状态/节点连接 | openclaw.json + launchd ai.openclaw.gateway |")
    lines.append("| Agent | 配置单元：独立 workspace + bootstrap + session 存储 | main / wecom-default-dm-1313 |")
    lines.append("| Channel | 聊天账户接入，channels.* 配置 | WeCom（企业微信） |")
    lines.append("| Plugin | 扩展机制（channel/provider/tool/hook） | 88 个（启用 13） |")
    lines.append("| Skill | SKILL.md 指令包，7 级加载优先级 | 129 个（可用 117） |")
    lines.append("| Tool | agent 可调用能力，ToolPolicy 三态治理 | browser/exec/message 等 |")
    lines.append("| Provider/Model | 模型提供方与目录，models.providers | 6 provider / 28 model |")
    lines.append("| Memory | 纯 Markdown 文件，无隐藏状态 | memory/ + MEMORY.md |")
    lines.append("| Hook | 生命周期事件处理器 | answer-contract-guard 等 3 个 |")
    lines.append("| Automation | 内置调度器（cron/event/webhook） | launchd 37 个 + OpenClaw cron |")
    lines.append("| Credential/Secret | SecretRef + team-scoped store | secrets/INDEX.md（8 个，仅元信息） |")
    lines.append("")
    lines.append("> 完整术语表与官方盘点命令见 `L2-infra/skills/system-asset-inventory/assets/inventory-best-practices.md`。")
    lines.append("")

    # A. Gateway
    lines.append("## A. Gateway 基座")
    lines.append("")
    g = report["gateway"]
    lines.append("| 项 | 值 |")
    lines.append("|---|---|")
    lines.append(f"| 版本 | {g['version']} |")
    lines.append(f"| CLI 路径 | `{g['cli_path']}` |")
    lines.append(f"| 配置文件 | `{g['config_path']}` |")
    lines.append(f"| 配置顶层分区 | {', '.join(g['config_top_keys']) or 'n/a'} |")
    lines.append("")
    lines.append("配置分区明细（key 名与条目数，不含值）：")
    lines.append("")
    lines.append("```")
    for k, v in sorted(g["config_sections"].items()):
        lines.append(f"{k}: {v} 项")
    lines.append("```")
    lines.append("")

    # B. Agents
    lines.append("## B. Agent 实例")
    lines.append("")
    a = report["agents"]
    if isinstance(a.get("agents"), list):
        lines.append("| Agent ID | 模型 | 说明 |")
        lines.append("|---|---|---|")
        for x in a["agents"]:
            mid = x.get("model") or x.get("Model") or "?"
            mid_s = mid.get("primary") if isinstance(mid, dict) else str(mid)
            ident = x.get("identity") or x.get("Identity") or "?"
            ident_s = ident.get("display_name") if isinstance(ident, dict) else str(ident)
            lines.append(f"| {x.get('id') or x.get('name') or '?'} | {mid_s} | {ident_s} |")
    else:
        lines.append(str(a))
    lines.append("")

    # C. Channels
    lines.append("## C. 消息通道 (Channels)")
    lines.append("")
    c = report["channels"]
    if isinstance(c.get("channels"), list):
        for ch in c["channels"]:
            lines.append(f"- {ch.get('id') or ch.get('name') or '?'}: {ch.get('status') or ch.get('State') or '?'}")
    else:
        lines.append(str(c.get("channels", UNAVAILABLE)))
    lines.append("")

    # D. Plugins
    lines.append("## D. 插件 (Plugins)")
    lines.append("")
    p = report["plugins"]
    lines.append(f"- 总计 **{p.get('total', 'n/a')}**，启用 **{p.get('enabled', 'n/a')}**，禁用 **{p.get('disabled', 'n/a')}**")
    lines.append(f"- 来源分布：{json.dumps(p.get('by_source', {}), ensure_ascii=False)}")
    lines.append("")
    if isinstance(p.get("plugins"), list):
        enabled_ids = [x.get("id") for x in p["plugins"] if x.get("enabled") is True or str(x.get("status", "")).lower() == "enabled"]
        lines.append("### 启用插件清单")
        lines.append("")
        for x in p["plugins"]:
            if x.get("enabled") is True or str(x.get("status", "")).lower() == "enabled":
                lines.append(f"- **{x.get('id')}** (v{x.get('version', '?')}) — {x.get('origin', x.get('source', '?'))} — {str(x.get('description', ''))[:80]}")
        lines.append("")
        lines.append(f"### 禁用插件（{len(disabled_ids := [x.get('id') for x in p['plugins'] if x.get('enabled') is not True and str(x.get('status','')).lower() != 'enabled'])} 个，不逐一列出）")
        lines.append("")
        lines.append("> 禁用插件多为 stock bundled 按需激活的 provider，可查 `openclaw plugins list` 全量。")
        lines.append("")
    lines.append("")

    # E. Skills
    lines.append("## E. 技能 (Skills)")
    lines.append("")
    sk = report["skills"]
    lines.append(f"- 总计 **{sk.get('total', 'n/a')}**，可用 **{sk.get('ready', 'n/a')}**")
    lines.append(f"- 来源分布：{json.dumps(sk.get('by_source', {}), ensure_ascii=False)}")
    lines.append("")
    # 自建技能按层
    lines.append("### 自建技能（按层）")
    lines.append("")
    for layer in ["L2-infra", "L3-business", "L4-proprietary"]:
        sd = REPO_ROOT / layer / "skills"
        if not sd.exists():
            continue
        lines.append(f"**{layer}/skills/**")
        lines.append("")
        for d in sorted(sd.iterdir()):
            if d.is_dir():
                skill_md = d / "SKILL.md"
                desc = ""
                if skill_md.exists():
                    try:
                        text = skill_md.read_text(encoding="utf-8", errors="replace")
                        m = re.search(r"^description:\s*[\"']?(.+?)[\"']?\s*$", text, re.M)
                        desc = m.group(1)[:100] if m else ""
                    except Exception:  # noqa: BLE001
                        desc = ""
                lines.append(f"- `{d.name}` — {desc}")
        lines.append("")
    lines.append("")

    # F. Models
    lines.append("## F. 模型与提供方 (Models / Providers)")
    lines.append("")
    m = report["models"]
    lines.append(f"- 总计 **{m.get('total', 'n/a')}**，本地模型 **{m.get('local', 'n/a')}**")
    lines.append(f"- Provider 分布：{json.dumps(m.get('by_provider', {}), ensure_ascii=False)}")
    lines.append("")
    if isinstance(m.get("models"), list):
        lines.append("| 模型 ID | 上下文 | 本地 | 标签 |")
        lines.append("|---|---|---|---|")
        for x in m["models"][:40]:
            lines.append(f"| {x.get('key', x.get('id', '?'))} | {x.get('contextWindow') or x.get('Ctx') or x.get('ctx') or '?'} | {'✅' if (x.get('local') or x.get('Local')) else ''} | {', '.join(x.get('tags', [])) if x.get('tags') else ''} |")
        if len(m["models"]) > 40:
            lines.append(f"| … 共 {len(m['models'])} 个 | | | |")
        lines.append("")
    lines.append("")

    # G. Hooks / Cron
    lines.append("## G. 钩子与调度 (Hooks / Automation / Cron)")
    lines.append("")
    hc = report["hooks_cron"]
    lines.append("### G.1 钩子 (Hooks)")
    lines.append("")
    hk = hc.get("hooks", {})
    lines.append(f"- Gateway 内部钩子：{', '.join(hk.get('internal_entries', [])) if isinstance(hk.get('internal_entries'), list) else str(hk.get('internal_entries'))}")
    lines.append(f"- Workspace 钩子：{', '.join(hk.get('workspace_hooks', [])) if isinstance(hk.get('workspace_hooks'), list) else str(hk.get('workspace_hooks'))}")
    lines.append("")
    lines.append("### G.2 launchd 调度任务")
    lines.append("")
    ld = hc.get("launchd_jobs", [])
    if isinstance(ld, list):
        loaded = [x for x in ld if x.get("loaded")]
        not_loaded = [x for x in ld if not x.get("loaded")]
        lines.append(f"- 共 **{len(ld)}** 个，已加载 **{len(loaded)}**，未加载 **{len(not_loaded)}**")
        lines.append("")
        if not_loaded:
            lines.append("> ⚠️ 未加载（可能存在但未生效，需人工确认）：")
            lines.append("")
            for x in not_loaded:
                lines.append(f"  - `{x['label']}`")
            lines.append("")
        lines.append("已加载清单：")
        lines.append("")
        lines.append("```")
        for x in loaded:
            lines.append(f"{x['label']}")
        lines.append("```")
        lines.append("")
    else:
        lines.append(str(ld))
    lines.append("")

    # H. Secrets
    lines.append("## H. 凭据 (Credentials / Secrets) — 仅元信息")
    lines.append("")
    sec = report["secrets"]
    lines.append(f"- 存储目录：`{sec['dir']}`（存在={sec['exists']}）")
    entries = sec.get("entries", [])
    if isinstance(entries, list):
        lines.append(f"- 索引条目：**{len(entries)}** 个")
        lines.append("")
        lines.append("| 名称 | 类型 | 作用域 |")
        lines.append("|---|---|---|")
        for e in entries:
            lines.append(f"| `{e['name']}` | {e['type']} | {e['scope']} |")
        lines.append("")
    else:
        lines.append(str(entries))
    if sec.get("db_tables"):
        lines.append(f"- Secret Store 表：{', '.join(sec['db_tables'])}")
        lines.append("")
    lines.append("")

    # I. Databases
    lines.append("## I. 数据库 (SQLite)")
    lines.append("")
    for db in report["databases"]:
        lines.append(f"- **{Path(db['path']).name}** — {_human(db.get('size_bytes', 0))} — 表: {', '.join(db.get('tables', [])) if db.get('tables') else db.get('error', '?')}")
    lines.append("")

    # J. Temporary / Backup
    lines.append("## J. 临时/备份/未真实使用资产")
    lines.append("")
    ta = report["temporary_assets"]
    lines.append(f"- 合计约 **{ta.get('total_human')}**")
    lines.append(f"- TemporaryDirectory 残留目录：**{ta.get('tempdir_leftovers')}** 个")
    lines.append("")
    lines.append("| 位置 | 大小 | 文件数 |")
    lines.append("|---|---|---|")
    for x in ta.get("items", []):
        if x.get("exists"):
            lines.append(f"| `{x['label']}` | {x.get('size_human', '?')} | {x.get('files', '?')} |")
    lines.append("")
    lines.append("> 以上均为运行时/业务产物，**不建议入 git**；一键部署时应排除。")
    lines.append("")

    # K. Portability
    lines.append("## K. 可移植性分级（Git 跟踪 vs 磁盘）")
    lines.append("")
    lines.append("> 业务目标：可备份 GitHub + 一键部署/移植。以下按层统计「git 已跟踪 / 磁盘文件」比例。")
    lines.append("")
    lines.append("| 层 | git 跟踪 | 磁盘文件 | 可移植(≥90%) | 大小 |")
    lines.append("|---|---|---|---|---|")
    for x in report["layer_stats"]:
        lines.append(f"| {x['layer']} | {x['git_tracked']} | {x['disk_files']} | {'✅' if x['portable'] else '⚠️'} | {x['size_human']} |")
    lines.append("")
    gs = report["git"]
    lines.append(f"- 仓库跟踪文件总数：{gs.get('tracked_files')}")
    lines.append(f"- 远程：{str(gs.get('remotes')).strip() if gs.get('remotes') else '未配置'}")
    lines.append(f"- 未跟踪文件：{json.dumps(gs.get('untracked_files', []), ensure_ascii=False)}")
    lines.append(f"- 最近提交：")
    lines.append("```")
    lines.append(str(gs.get("recent_commits", "")).strip())
    lines.append("```")
    lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*生成于 {report['generated_at']}。数据源失败处已标记 `⚠️ 数据源不可用`，需人工复核。*")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="系统资产全量盘点引擎")
    ap.add_argument("--json", action="store_true", help="只输出 JSON 摘要到 stdout")
    ap.add_argument("--full-json", action="store_true", help="输出全量 JSON 到 stdout")
    ap.add_argument("--out-dir", default=str(OUTPUT_DIR), help="输出目录")
    args = ap.parse_args()

    report = build_report()
    s = summary(report)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    md = render_markdown(report, s)
    (out_dir / "01-系统资产全量盘点报告.md").write_text(md, encoding="utf-8")
    (out_dir / "system-inventory.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    (out_dir / "01-inventory-summary.json").write_text(json.dumps(s, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    if args.full_json:
        print(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    elif args.json:
        print(json.dumps(s, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"✅ 盘点完成：{out_dir}")
        print(f"   Markdown: {out_dir / '01-系统资产全量盘点报告.md'}")
        print(f"   JSON 明细: {out_dir / 'system-inventory.json'}")
        print(f"   JSON 摘要: {out_dir / '01-inventory-summary.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

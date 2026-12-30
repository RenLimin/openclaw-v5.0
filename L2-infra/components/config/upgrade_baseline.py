#!/usr/bin/env python3
"""升级前后系统基线采集器（只读 / 幂等 / 失败可见）。

用途：在 OpenClaw 内核 / Node / 插件升级的「前」与「后」各跑一次，
产出结构一致的 JSON 基线，再用 --diff 比对，落盘为升级校验资产。

设计约束（与 gen_asset_inventory.py 一致）：
  - 只读：绝不修改系统状态、不重启、不联网、不触碰活动 state DB。
  - 幂等：同样的系统状态产出同样的输出（capturedAt 除外）。
  - 失败可见：任一数据源不可用，在结果里标 available=false，不静默跳过。
  - 脱敏：openclaw.json 只保留 key 结构 + bool/number；疑似密钥的字符串值
    一律替换为 <redacted:...>，保证产物可安全入库。

用法：
    python3 upgrade_baseline.py --out baseline-post.json
    python3 upgrade_baseline.py --out baseline-pre.json  --config /path/to/pre/openclaw.json
    python3 upgrade_baseline.py --diff baseline-pre.json baseline-post.json --diff-md diff.md
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HOME = Path.home()
OPENCLAW_JSON = HOME / ".openclaw" / "openclaw.json"
WORKSPACE = Path(__file__).resolve().parents[3]  # L2-infra/components/config → workspace

# 命中即脱敏的配置路径片段（小写包含匹配）
SENSITIVE_HINT = (
    "key", "secret", "token", "password", "credential",
    "appid", "aibot", "bot", "client", "apikey", "auth",
)

# 需要探活的关键本地服务端口
PROBE_PORTS = (18789, 3000, 8000, 8100, 8800)


def _run(cmd: list[str], timeout: int = 30) -> tuple[bool, str]:
    """运行命令，返回 (ok, stdout/stderr)。永不抛异常。"""
    try:
        p = subprocess.run(
            cmd, capture_output=True, text=True, timeout=timeout,
        )
        out = (p.stdout or "") + (p.stderr or "")
        return p.returncode == 0, out.strip()
    except FileNotFoundError:
        return False, f"command not found: {cmd[0]}"
    except subprocess.TimeoutExpired:
        return False, f"timeout after {timeout}s: {' '.join(cmd)}"
    except Exception as e:  # noqa: BLE001 - 失败可见
        return False, f"{type(e).__name__}: {e}"


def _json_cmd(cmd: list[str], timeout: int = 30):
    ok, out = _run(cmd, timeout)
    if not ok:
        return {"available": False, "error": out[:500]}
    try:
        return {"available": True, "data": json.loads(out)}
    except json.JSONDecodeError as e:
        return {"available": False, "error": f"JSON parse: {e}", "raw": out[:500]}


def collect_runtime() -> dict:
    node_path = shutil.which("node") or ""
    ok, ver = _run([node_path or "node", "--version"]) if node_path else (False, "node not found")
    abi = None
    if ok:
        ok2, abi_out = _run([node_path, "-e", "console.log(process.versions.modules)"])
        abi = int(abi_out.strip()) if ok2 and abi_out.strip().isdigit() else None
    ok_oc, oc_ver = _run(["openclaw", "--version"])
    return {
        "available": True,
        "node": {
            "version": ver.strip() if ok else None,
            "path": node_path,
            "modules_abi": abi,
            "available": ok,
        },
        "openclaw_cli": {
            "version": oc_ver.strip().splitlines()[0] if ok_oc else None,
            "available": ok_oc,
        },
        "hostname": socket.gethostname(),
        "arch": os.uname().machine if hasattr(os, "uname") else None,
    }


def _scrub(o, path=""):
    if isinstance(o, dict):
        return {k: _scrub(v, f"{path}.{k}") for k, v in o.items()}
    if isinstance(o, list):
        return [_scrub(x, path) for x in o]
    if isinstance(o, bool):
        return o
    if isinstance(o, (int, float)):
        return o
    if o is None:
        return None
    lk = path.lower()
    if any(h in lk for h in SENSITIVE_HINT) and o:
        return f"<redacted:{type(o).__name__}:len{len(str(o))}>"
    return o


def collect_config(config_path: Path) -> dict:
    if not config_path.exists():
        return {"available": False, "error": f"missing {config_path}", "path": str(config_path)}
    try:
        d = json.loads(config_path.read_text())
    except Exception as e:  # noqa: BLE001
        return {"available": False, "error": f"{type(e).__name__}: {e}", "path": str(config_path)}
    scrubbed = _scrub(d)

    def plugins_enabled():
        pls = scrubbed.get("plugins", {})
        allow = pls.get("allow", []) if isinstance(pls, dict) else []
        enabled = pls.get("enabled", []) if isinstance(pls, dict) else []
        return {"allow": allow, "enabled": enabled}

    return {
        "available": True,
        "path": str(config_path),
        "top_level_keys": sorted(scrubbed.keys()),
        "bindings": scrubbed.get("bindings", []),
        "channels_present": sorted(
            (scrubbed.get("channels") or {}).keys()
            if isinstance(scrubbed.get("channels"), dict) else []
        ),
        "plugins": plugins_enabled(),
        "structure": scrubbed,
    }


def collect_plugins() -> dict:
    res = _json_cmd(["openclaw", "plugins", "list", "--json"])
    if not res.get("available"):
        return res
    rows = res["data"]
    if isinstance(rows, dict):
        rows = rows.get("plugins", rows.get("data", []))
    norm = []
    for p in rows:
        if not isinstance(p, dict):
            continue
        norm.append({
            "id": p.get("id") or p.get("name"),
            "version": p.get("version", "?"),
            "enabled": bool(p.get("enabled", False)),
        })
    norm.sort(key=lambda x: (not x["enabled"], x["id"] or ""))
    return {
        "available": True,
        "total": len(norm),
        "enabled": [p["id"] for p in norm if p["enabled"]],
        "plugins": norm,
    }


def collect_agents() -> dict:
    res = _json_cmd(["openclaw", "agents", "list", "--json"])
    if not res.get("available"):
        return res
    rows = res["data"]
    if isinstance(rows, dict):
        rows = rows.get("agents", rows.get("data", []))
    norm = [{
        "id": a.get("id"),
        "model": a.get("model"),
        "bindings": a.get("bindings"),
        "isDefault": a.get("isDefault"),
        "createdVia": a.get("createdVia"),
    } for a in rows if isinstance(a, dict)]
    return {"available": True, "count": len(norm), "agents": norm}


def collect_cron() -> dict:
    res = _json_cmd(["openclaw", "cron", "list", "--json"])
    if not res.get("available"):
        return res
    rows = res["data"]
    if isinstance(rows, dict):
        rows = rows.get("jobs", rows.get("crons", rows.get("data", [])))
    names = sorted({(j.get("name") or j.get("id")) for j in rows if isinstance(j, dict)})
    return {"available": True, "count": len(names), "jobs": names}


def collect_launchd() -> dict:
    ok, out = _run(["launchctl", "list"])
    if not ok:
        return {"available": False, "error": out[:300]}
    jobs = []
    for line in out.splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[2].startswith("ai.openclaw."):
            pid = None if parts[0] == "-" else int(parts[0])
            try:
                last_exit = int(parts[1])
            except ValueError:
                last_exit = parts[1]
            jobs.append({"label": parts[2], "pid": pid, "last_exit": last_exit})
    jobs.sort(key=lambda j: j["label"])
    abnormal = [j["label"] for j in jobs if j["last_exit"] not in (0, None)]
    return {
        "available": True,
        "count": len(jobs),
        "abnormal_exit": abnormal,
        "jobs": jobs,
    }


def _probe(port: int) -> str:
    ok, out = _run(
        ["curl", "-s", "-m", "3", "-o", "/dev/null", "-w", "%{http_code}",
         f"http://127.0.0.1:{port}/"],
        timeout=8,
    )
    return out.strip() if ok and out.strip() else "NA"


def collect_ports() -> dict:
    return {"available": True, "ports": {str(p): _probe(p) for p in PROBE_PORTS}}


def collect_workspace_assets() -> dict:
    base = WORKSPACE
    layers = {
        "L2_components": base / "L2-infra" / "components",
        "L2_skills": base / "L2-infra" / "skills",
        "L3_skills": base / "L3-business" / "skills",
        "L4_components": base / "L4-proprietary" / "components",
        "L4_skills": base / "L4-proprietary" / "skills",
    }
    out = {"available": True}
    for name, d in layers.items():
        if not d.exists():
            out[name] = {"available": False, "count": 0}
            continue
        if name.endswith("components"):
            items = [p.name for p in d.iterdir() if p.is_dir()]
        else:
            items = [p.name for p in d.iterdir() if p.is_dir() and (p / "SKILL.md").exists()]
        out[name] = {"available": True, "count": len(items), "items": sorted(items)}
    # git HEAD（只读）
    ok, head = _run(["git", "-C", str(base), "rev-parse", "HEAD"])
    out["git_head"] = head.strip() if ok else None
    return out


def collect(config_path: Path) -> dict:
    return {
        "schema": "openclaw-upgrade-baseline/v1",
        "capturedAt": datetime.now(timezone.utc).astimezone().isoformat(),
        "runtime": collect_runtime(),
        "config": collect_config(config_path),
        "plugins": collect_plugins(),
        "agents": collect_agents(),
        "cron": collect_cron(),
        "launchd": collect_launchd(),
        "ports": collect_ports(),
        "workspace_assets": collect_workspace_assets(),
    }


# ---------------- diff ----------------

def _flag(name, pre, post, md):
    md.append(f"- **{name}**: `{pre}` → `{post}`")


def diff_baselines(pre: dict, post: dict) -> list[str]:
    md = ["# 升级前后基线差异 (baseline diff)\n"]
    md.append(f"- pre 采集时间: {pre.get('capturedAt')}")
    md.append(f"- post 采集时间: {post.get('capturedAt')}\n")

    # 运行时
    md.append("## 运行时")
    pr, po = pre["runtime"], post["runtime"]
    if pr["node"]["version"] != po["node"]["version"]:
        _flag("Node 版本", pr["node"]["version"], po["node"]["version"], md)
    if pr["node"].get("modules_abi") != po["node"].get("modules_abi"):
        _flag("NODE_MODULE_VERSION(ABI)", pr["node"].get("modules_abi"),
              po["node"].get("modules_abi"), md)
    if pr["openclaw_cli"]["version"] != po["openclaw_cli"]["version"]:
        _flag("OpenClaw CLI", pr["openclaw_cli"]["version"],
              po["openclaw_cli"]["version"], md)
    if not any("**" in l for l in md[-4:]):
        md.append("- 运行时无差异" if pr["node"]["version"] == po["node"]["version"]
                  and pr["openclaw_cli"]["version"] == po["openclaw_cli"]["version"]
                  else "")

    # 插件
    md.append("\n## 插件")
    pe = {p["id"]: p for p in pre["plugins"].get("plugins", [])}
    oe = {p["id"]: p for p in post["plugins"].get("plugins", [])}
    allids = sorted(set(pe) | set(oe))
    changed, added, removed = [], [], []
    for i in allids:
        a, b = pe.get(i), oe.get(i)
        if a and not b:
            removed.append(i)
        elif b and not a:
            added.append(i)
        elif a["version"] != b["version"] or a["enabled"] != b["enabled"]:
            changed.append(f"{i}: {a['version']}/{a['enabled']} → {b['version']}/{b['enabled']}")
    md.append(f"- enabled 总数: {pre['plugins'].get('total','?')} → {post['plugins'].get('total','?')}")
    md.append(f"- 变更: {changed or '无'}")
    md.append(f"- 新增: {added or '无'}")
    md.append(f"- 移除: {removed or '无'}")

    # agents
    md.append("\n## Agents")
    pa = {a["id"]: a for a in pre["agents"].get("agents", [])}
    oa = {a["id"]: a for a in post["agents"].get("agents", [])}
    md.append(f"- agents: {sorted(pa)} → {sorted(oa)}")
    for i in sorted(set(pa) & set(oa)):
        if pa[i].get("model") != oa[i].get("model"):
            _flag(f"agent {i} model", pa[i].get("model"), oa[i].get("model"), md)

    # cron
    md.append("\n## Cron")
    pj, oj = set(pre["cron"].get("jobs", [])), set(post["cron"].get("jobs", []))
    md.append(f"- 新增: {sorted(oj - pj) or '无'}")
    md.append(f"- 移除: {sorted(pj - oj) or '无'}")

    # launchd
    md.append("\n## LaunchAgent")
    pl = {j["label"]: j for j in pre["launchd"].get("jobs", [])}
    ol = {j["label"]: j for j in post["launchd"].get("jobs", [])}
    md.append(f"- 任务数: {len(pl)} → {len(ol)}")
    md.append(f"- post 异常退出码任务: {post['launchd'].get('abnormal_exit') or '无'}")
    newl, gonel = sorted(set(ol) - set(pl)), sorted(set(pl) - set(ol))
    md.append(f"- 新增任务: {newl or '无'}")
    md.append(f"- 消失任务: {gonel or '无'}")

    # ports
    md.append("\n## 服务端口探活 (post)")
    for k, v in post["ports"].get("ports", {}).items():
        md.append(f"- {k}: HTTP {v}")

    # config 结构
    md.append("\n## 配置结构")
    pk, ok_ = set(pre["config"].get("top_level_keys", [])), set(post["config"].get("top_level_keys", []))
    md.append(f"- 顶层 key 新增: {sorted(ok_ - pk) or '无'}")
    md.append(f"- 顶层 key 移除: {sorted(pk - ok_) or '无'}")
    pb = json.dumps(pre["config"].get("bindings", []), sort_keys=True, ensure_ascii=False)
    ob = json.dumps(post["config"].get("bindings", []), sort_keys=True, ensure_ascii=False)
    md.append(f"- bindings 变化: {'有 ⚠️' if pb != ob else '无（一致）'}")

    # 资产
    md.append("\n## 工作区资产计数")
    pw, ow = pre["workspace_assets"], post["workspace_assets"]
    for k in ("L2_components", "L2_skills", "L3_skills", "L4_components", "L4_skills"):
        a, b = pw.get(k, {}).get("count"), ow.get(k, {}).get("count")
        if a != b:
            _flag(k, a, b, md)
    if not any(k in l for k in ("L2_components", "L2_skills", "L3_skills", "L4_components", "L4_skills")
               for l in md[-6:]):
        md.append("- 各层资产计数无变化")

    return md


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--config", default=str(OPENCLAW_JSON))
    ap.add_argument("--diff", nargs=2, metavar=("PRE", "POST"))
    ap.add_argument("--diff-md")
    args = ap.parse_args()

    if args.diff:
        pre = json.loads(Path(args.diff[0]).read_text())
        post = json.loads(Path(args.diff[1]).read_text())
        md = diff_baselines(pre, post)
        text = "\n".join(md) + "\n"
        if args.diff_md:
            Path(args.diff_md).write_text(text)
            print(f"diff written: {args.diff_md}")
        else:
            print(text)
        return 0

    data = collect(Path(args.config))
    text = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    if args.out:
        Path(args.out).write_text(text + "\n")
        print(f"baseline written: {args.out}")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

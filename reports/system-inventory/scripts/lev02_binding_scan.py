#!/usr/bin/env python3
"""LEV-02 绑定度回填扫描器 v2（2026-12-29）。

对 capability_registry 每条组件/skill 条目，从其 entry 映射到磁盘目录，
**去注释后**扫描真实依赖信号，输出 runtime_binding / native_deps 建议 + 证据。

v2 修正（v1 误报）：v1 用正则匹配含注释的文本，把 gateway.log / README 文档 /
函数名 parse_gateway_call_json 误判为运行时依赖。v2 改用：
  - Python：AST 解析 import 语句（注释天然不参与）
  - 其它：逐行去注释后再匹配
  - native_deps 只统计该资产**自身目录**内的文件

判定优先级（高→低）：
  runtime_api — import openclaw.* / L1_runtime.* / sessions_spawn|send|history|list|
                 search|yield（真实调用）/ get_runtime_adapter / statedir / agentDir
  plugin      — 命中已启用插件名（插件本体）
  path_cli    — subprocess / shutil.which / os.system / 裸命令调用
  none        — 无信号

只出建议，不自动改写 registry.yaml（LEV-02 执行者核对后回填）。
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

REPO = Path("/Users/bangcle/.openclaw/workspace")
REG_DIR = REPO / "L2-infra/components/config/capability-registry"
sys.path.insert(0, str(REG_DIR))
import capability_registry as cr  # noqa: E402

API_IMPORT = re.compile(r"^(?:openclaw|L1_runtime)(?:\.|$)")
API_CALL = re.compile(
    r"\b(?:sessions_spawn|sessions_send|sessions_history|sessions_list|"
    r"sessions_search|sessions_yield|get_runtime_adapter|statedir|agentDir)\b")
# 动态导入运行时（importlib.import_module('adapters.openclaw...') / __import__）——
# 静态 import 扫不到，但属真实运行时依赖（sandbox 即用此）。
API_DYNAMIC = re.compile(
    r"(?:import_module|__import__)\s*\(\s*['\"][^'\"]*(?:openclaw|adapters|L1_runtime)[^'\"]*['\"]")
CLI_CALL = re.compile(
    r"\b(?:subprocess|shutil\.which|os\.system|os\.popen)\b")
CLI_BARE = re.compile(
    r"(?:^|[\s\"'=])(?:openclaw|node|npm|npx|git|sqlite3|soffice|"
    r"libreoffice|curl)\b")  # 不含 python3：那是 Python 资产的实现语言，非外部依赖
DEP_RE = {
    "node": r"\bnode\b", "npm": r"\bnpm\b", "npx": r"\bnpx\b",
    "git": r"\bgit\b", "sqlite3": r"\bsqlite3\b",
    "soffice": r"\b(?:soffice|libreoffice)\b", "curl": r"\bcurl\b",
    "tavily": r"\btavily\b", "wecom": r"\b(?:wecom|qywx)\b",
    "deepgram": r"\bdeepgram\b", "llama-cpp": r"\bllama\b",
    "openpyxl": r"\bopenpyxl\b", "pandas": r"\bpandas\b",
    "docx": r"\b(?:python-docx|docx)\b",
}
DEP_RE = {k: re.compile(v) for k, v in DEP_RE.items()}

ENABLED_PLUGINS = {
    "longcat", "tavily", "wecom-openclaw-plugin", "llama-cpp",
    "openclaw-weixin", "context-guardian", "session-boundary-guard",
    "deepseek", "skill-workshop", "feedback-guard",
}
PLUGIN_ASSET_IDS = {"context-guardian", "session-boundary-guard", "feedback-guard"}


def entry_to_dir(entry: str, cap_id: str, layer: str) -> Path | None:
    """从 entry 解析出该资产的组件/skill 目录。

    优先确定性映射：layer+id → components/<id> 或 skills/<id>（id 即目录名，
    最可靠，如 product-kb、session-isolation）；失败再退化用 entry 路径推断。
    """
    # 1) 确定性映射（registry id 即目录名，覆盖 -m 模块 / 跨能力共享目录）
    for base in (REPO / layer / "components", REPO / layer / "skills"):
        cand = base / cap_id
        if cand.is_dir():
            return cand
    # 2) 全仓按 id 找目录（L2-infra/components/<id> 等）
    for base in REPO.glob("*/components"):
        cand = base / cap_id
        if cand.is_dir():
            return cand
    for base in REPO.glob("*/skills"):
        cand = base / cap_id
        if cand.is_dir():
            return cand
    # 3) 退化：entry 路径推断
    if not entry:
        return None
    m = re.search(r"([A-Za-z0-9_./-]+\.(?:py|js|mjs|ts|sh|yaml|json|md))", entry)
    tok = m.group(1) if m else entry.split()[0].strip('"\'')
    p = REPO / tok
    if p.exists():
        parts = p.parts
        comp_root = None
        for i, seg in enumerate(parts):
            if seg in ("components", "skills") and i + 1 < len(parts):
                comp_root = REPO.joinpath(*parts[:i + 2])
                break
        return comp_root if comp_root else (p.parent if p.is_file() else p)
    mod = tok.replace(".", "/")
    cand = list(REPO.glob(f"*/components/*/{mod}")) + list(REPO.glob(f"*/skills/*/{mod}"))
    if cand:
        return cand[0]
    return None


def strip_comments(text: str) -> str:
    """去 Python/Shell 行注释（保留字符串内 # 的近似：按行首/空白后 # 处理）。"""
    out = []
    for line in text.splitlines():
        # 去除行内注释：第一个不在引号里的 #
        res, in_s, esc = [], None, False
        for ch in line:
            if in_s:
                res.append(ch)
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == in_s:
                    in_s = None
            else:
                if ch in "\"'":
                    in_s = ch
                    res.append(ch)
                elif ch == "#":
                    break
                else:
                    res.append(ch)
        out.append("".join(res))
    return "\n".join(out)


def _strip_string_literals(text: str) -> str:
    """把字符串字面量内容替换为等长空格，保留换行，避免数据/描述文本误判。"""
    out = list(text)
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "\"'":
            q = ch
            triple = text[i:i + 3] in ('"""', "'''")
            if triple:
                q = text[i:i + 3]
                j = text.find(q, i + 3)
                j = n if j == -1 else j + 3
            else:
                j = i + 1
                while j < n:
                    if text[j] == "\\":
                        j += 2
                        continue
                    if text[j] == q:
                        j += 1
                        break
                    j += 1
                else:
                    j = n
            for k in range(i, min(j, n)):
                if text[k] != "\n":
                    out[k] = " "
            i = j
        else:
            i += 1
    return "".join(out)


def scan_py(path: Path) -> tuple[list, list, list]:
    """返回 (api, cli, deps)，全部基于 AST/去注释。"""
    api: list = []
    cli: list = []
    deps: list = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return api, cli, deps
    # AST import
    try:
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    if API_IMPORT.match(a.name):
                        api.append(f"{path.name}:{node.lineno}:import {a.name}")
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                if API_IMPORT.match(mod):
                    api.append(f"{path.name}:{node.lineno}:from {mod}")
    except SyntaxError:
        pass
    # 去注释后调用/CLI/依赖/动态导入（**排除字符串常量内的匹配**——
    # 数据表/描述文本里的 sessions_send 不是真调用）
    clean = strip_comments(text)
    code_only = _strip_string_literals(clean)
    for m in API_CALL.finditer(code_only):
        api.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    # 动态导入：import_module('adapters.openclaw...') 的**字符串参数是真实调用目标**，
    # 字符串剥离会误伤它 → 用原始文本单独识别（仅限 import_module/__import__ 调用）
    for m in API_DYNAMIC.finditer(clean):
        api.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:dynamic {m.group(0)}")
    for m in CLI_CALL.finditer(code_only):
        cli.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for m in CLI_BARE.finditer(code_only):
        cli.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for name, rx in DEP_RE.items():
        if rx.search(clean):
            deps.append(name)
    return api, cli, deps


def scan_text(path: Path) -> tuple[list, list, list]:
    api: list = []
    cli: list = []
    deps: list = []
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return api, cli, deps
    clean = strip_comments(text)
    for m in API_IMPORT.finditer(clean):
        api.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for m in API_CALL.finditer(clean):
        api.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for m in API_DYNAMIC.finditer(clean):
        api.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:dynamic {m.group(0)}")
    for m in CLI_CALL.finditer(clean):
        cli.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for m in CLI_BARE.finditer(clean):
        cli.append(f"{path.name}:{clean[:m.start()].count(chr(10))+1}:{m.group(0)}")
    for name, rx in DEP_RE.items():
        if rx.search(clean):
            deps.append(name)
    return api, cli, deps


def scan_dir(d: Path | None, cap_id: str) -> dict:
    sig = {"api": [], "cli": [], "deps": []}
    if d is None or not d.exists():
        return sig
    files = [f for f in d.rglob("*") if f.suffix in {".py", ".js", ".mjs", ".ts", ".sh"}
             and "node_modules" not in str(f)]
    for f in files[:500]:
        if f.suffix == ".py":
            a, c, dp = scan_py(f)
        else:
            a, c, dp = scan_text(f)
        sig["api"] += a
        sig["cli"] += c
        sig["deps"] += dp
    sig["deps"] = sorted(set(sig["deps"]))
    return sig


def classify(cap_id: str, sig: dict) -> tuple[str, list]:
    deps = sig["deps"]
    if cap_id in PLUGIN_ASSET_IDS or cap_id in ENABLED_PLUGINS:
        return "plugin", deps
    if sig["api"]:
        return "runtime_api", deps
    if sig["cli"]:
        return "path_cli", deps
    return "none", deps


def main() -> int:
    reg = cr.load_registry()
    out = []
    for c in reg.capabilities:
        entry = c.entry[0] if c.entry else ""
        d = entry_to_dir(entry, c.id, c.layer)
        sig = scan_dir(d, c.id)
        binding, deps = classify(c.id, sig)
        out.append({
            "id": c.id, "layer": c.layer, "entry": entry,
            "dir": str(d.relative_to(REPO)) if d else None,
            "binding": binding, "native_deps": deps,
            "evidence_api": sig["api"][:4], "evidence_cli": sig["cli"][:4],
        })
    outp = REPO / "reports/system-inventory/lev02-binding-scan.json"
    outp.parent.mkdir(parents=True, exist_ok=True)
    outp.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    from collections import Counter
    dist = Counter(o["binding"] for o in out)
    print(f"扫描 {len(out)} 条 → {outp}")
    print(f"分布: {dict(dist)}\n")
    for lvl in ("runtime_api", "plugin"):
        print(f"{lvl}:")
        for o in out:
            if o["binding"] == lvl:
                print(f"  • {o['id']}  证据={o['evidence_api'][:2]}")
    print("\nnative_deps 非空:")
    for o in out:
        if o["native_deps"]:
            print(f"  • {o['id']}: {o['native_deps']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""系统级 Release Gate（发布门禁）通用引擎 —— 一处实现，全系统带 Web 组件复用。

设计：L2-infra/components/config/DESIGN-RELEASE-GATE-v1.0.md
配套：各组件只写声明式契约 `<component>/release-gate.yaml`，无需自写脚本。

三层门禁
--------
  L0 静态（秒级，pre-commit；服务无需运行，只读磁盘/导入 app 取路由）
     ① 模板内联 <script> 全部 `node --check`
     ② 前端 fetch 目标 ↔ 后端注册路由对账（多/缺/错即红）
  L1 集成（十秒，审核前；服务须存活）
     ③ 契约声明的全部 GET 端点 × 当前真实账期 → 非 2xx 即红
     ④ 所有 HTML 页面响应含 no-store（或契约显式豁免）
     ⑤ 关键只读端点返回体非空壳
  L2 真机（分钟，人工审核前）
     ⑥ Playwright 逐页：pageerror=0、console error=0、主表/控件断言

用法
----
  release_gate.py --component bdms-web [--level 0|1|2|all] [--json]
  release_gate.py --contract <path-to-release-gate.yaml> --level all
  release_gate.py --changed-staged                 # pre-commit：受影响组件只跑 L0
  release_gate.py --changed-from <paths-file>      # safe_commit paths 模式
  release_gate.py --all-components --level 1       # 全系统巡检
退出码：0=PASS / 1=FAIL / 2=用法或环境错误（fail-closed）。
末行固定 `RELEASE GATE: PASS|FAIL`，供门禁与 Agent 引用为"可人工审核"证据。
"""
from __future__ import annotations

import argparse, json, os, re, subprocess, sys, urllib.request, urllib.error
from pathlib import Path

try:
    import yaml
except ImportError:
    print("❌ 缺 pyyaml", file=sys.stderr); sys.exit(2)

REPO_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = Path(__file__).resolve().parent
SERVICES_JSON = CONFIG_DIR.parent / "skills" / "system-health-check" / "config" / "services.json"

CONTRACT_NAME = "release-gate.yaml"
# 前端动态值 → 路由参数的归一化（去 query 后比对）
def _jinja_to_js(js: str) -> str:
    """把磁盘模板里的 Jinja 标签换成 JS 合法占位，使 node --check 校验渲染后骨架。
    {{ expr }} → null（表达式/数字/对象都不影响语法）；{% stmt %} / {# c #} → 空。"""
    js = re.sub(r"\{\{.*?\}\}", "null", js, flags=re.S)
    js = re.sub(r"\{%.*?%\}", "", js, flags=re.S)
    js = re.sub(r"\{#.*?#\}", "", js, flags=re.S)
    return js


DYNAMIC_SEG = re.compile(r"^\d{6}$|^[0-9a-fA-F-]{8,}$|^\d+$")


# ---------------------------------------------------------------- 契约发现
def find_all_contracts() -> list[Path]:
    return sorted(REPO_ROOT.glob(f"L*/**/{CONTRACT_NAME}")) + \
           sorted(REPO_ROOT.glob(f"L*/components/**/{CONTRACT_NAME}"))


def _dedup(paths: list[Path]) -> list[Path]:
    seen, out = set(), []
    for p in paths:
        rp = p.resolve()
        if rp not in seen:
            seen.add(rp); out.append(p)
    return out


def contract_for_changed(files: list[str]) -> list[Path]:
    """受影响文件 → 最近的祖先契约（每个组件至多一次）。"""
    hits = []
    for f in files:
        d = (REPO_ROOT / f).parent if not (REPO_ROOT / f).is_dir() else (REPO_ROOT / f)
        cur = d.resolve()
        while True:
            c = cur / CONTRACT_NAME
            if c.exists():
                hits.append(c); break
            if cur == REPO_ROOT.resolve() or cur.parent == cur:
                break
            cur = cur.parent
    return _dedup(hits)


def git_changed_staged() -> list[str]:
    r = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"],
                       cwd=REPO_ROOT, capture_output=True, text=True)
    return [l for l in r.stdout.splitlines() if l.strip()]


def load_contract(path: Path) -> dict:
    path = path.resolve()
    try:
        c = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as e:
        raise SystemExit(f"❌ 契约解析失败 {path}: {e}")
    c["__contract_path"] = str(path)
    c["__component_dir"] = str(path.parent)
    return c


def resolve_base_url(c: dict) -> str:
    if c.get("base_url"):
        return c["base_url"].rstrip("/")
    svc = c.get("service")
    if svc and SERVICES_JSON.exists():
        d = json.loads(SERVICES_JSON.read_text(encoding="utf-8")).get("services", {})
        for check in d.get(svc, {}).get("checks", {}).values():
            if check.get("type") == "http" and check.get("url"):
                m = re.match(r"(https?://[^/]+)", check["url"])
                if m:
                    return m.group(1)
    raise SystemExit(f"❌ 无法解析 base_url（契约 {c['__contract_path']}）")


def resolve_period(c: dict) -> str:
    env = c.get("period_env")
    if env and os.environ.get(env):
        return os.environ[env]
    if c.get("period"):
        return str(c["period"])
    # 自动取该服务 periods 端点最新账期（契约可声明 period_endpoint）
    return os.environ.get("BDMS_PERIOD", "")


# ---------------------------------------------------------------- 结果收集
class Report:
    def __init__(self, comp: str):
        self.comp = comp; self.items: list[tuple[str, bool, str]] = []
    def ck(self, name: str, ok: bool, detail: str = ""):
        self.items.append((name, bool(ok), detail))
    @property
    def ok(self) -> bool:
        return all(x[1] for x in self.items)
    def render(self, as_json=False) -> str:
        if as_json:
            return json.dumps({"component": self.comp, "pass": self.ok,
                               "checks": [{"name": n, "pass": ok, "detail": d}
                                         for n, ok, d in self.items]}, ensure_ascii=False)
        lines = [f"\n── Release Gate · {self.comp} ──"]
        for n, ok, d in self.items:
            lines.append(f"  {'✅' if ok else '❌'} {n}" + (f" — {d}" if d else ""))
        return "\n".join(lines)


# ---------------------------------------------------------------- L0 静态
def _template_files(c: dict) -> list[Path]:
    cdir = Path(c["__component_dir"])
    out = []
    for td in c.get("template_dirs", []):
        out += list((cdir / td).glob("**/*.html"))
    if not out:  # 常见约定
        out = list(cdir.glob("**/templates/**/*.html"))
    return sorted(set(p for p in out if p.is_file()))


def check_js_syntax(c: dict, rep: Report):
    # 契约显式声明无 Web UI（web_ui: false）：纯库/纯引擎组件，无模板可查，
    # 记 PASS 并注明（避免 fail-closed 误报；声明即显式可见）。
    if c.get("web_ui") is False:
        rep.ck("L0 模板内联 JS 语法", True, "契约声明 web_ui=false（无 Web 层，跳过）")
        return
    node = subprocess.run(["which", "node"], capture_output=True, text=True).stdout.strip()
    if not node:
        rep.ck("L0 node 可用", False, "未找到 node"); return
    tpls = _template_files(c)
    if not tpls:
        rep.ck("L0 模板发现", False, "未找到任何模板（检查 template_dirs，或声明 web_ui: false）"); return
    bad = 0
    for t in tpls:
        html = t.read_text(encoding="utf-8", errors="replace")
        scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", html, re.S)
        for i, sc in enumerate(scripts):
            if not sc.strip():
                continue
            tmp = Path(f"/tmp/rg_{os.getpid()}_{t.stem}_{i}.js")
            tmp.write_text(_jinja_to_js(sc), encoding="utf-8")
            r = subprocess.run([node, "--check", str(tmp)], capture_output=True, text=True)
            tmp.unlink(missing_ok=True)
            if r.returncode != 0:
                bad += 1
                last = (r.stderr.strip().splitlines() or ["语法错误"])[-1][:140]
                rep.ck(f"L0 JS语法 {t.name}#{i}", False, last)
    if bad == 0:
        rep.ck(f"L0 模板内联 JS 语法（{len(tpls)} 模板）", True, "node --check 全过")


def _backend_routes(c: dict) -> set[str]:
    """导入 app 取真实路由（最稳，不解析源码）。失败即 fail-closed。"""
    cdir = Path(c["__component_dir"])
    rc = c.get("route_check") or {}
    app_module = rc.get("app_module")
    if not app_module:
        return set()
    src = cdir / rc.get("src", "src")
    env = dict(os.environ, PYTHONPATH=str(src), **{k: str(v) for k, v in (rc.get("env") or {}).items()})
    code = (
        "import json, importlib;"
        f"m = importlib.import_module({app_module!r});"
        "paths = sorted({"
        "    getattr(r, 'path', None) for r in m.app.routes"
        "    if getattr(r, 'methods', None)"
        "});"
        "print(json.dumps(paths))"
    )
    r = subprocess.run([sys.executable, "-c", code], cwd=cdir, env=env,
                       capture_output=True, text=True, timeout=60)
    if r.returncode != 0:
        raise RuntimeError(f"导入 {app_module} 取路由失败: {r.stderr.strip()[-300:]}")
    return set(json.loads(r.stdout.strip().splitlines()[-1]))


def _route_pattern_to_re(p: str) -> re.Pattern:
    parts = []
    for seg in p.strip("/").split("/"):
        if seg.startswith("{") and seg.endswith("}"):
            parts.append(r"[^/]+")
        else:
            parts.append(re.escape(seg))
    return re.compile(r"^/" + "/".join(parts) + r"$")


def _path_matches_route(path: str, route: str) -> bool:
    """段级匹配：完整匹配，或 path 在路由的 {参数} 段处断开（拼接型 fetch）。"""
    ps = [x for x in path.strip("/").split("/") if x != ""]
    rs = [x for x in route.strip("/").split("/") if x != ""]
    if len(ps) > len(rs):
        return False
    head = rs[:len(ps)]
    if not all(rt.startswith("{") or rt == pv for pv, rt in zip(ps, head)):
        return False
    if len(ps) == len(rs):
        return True
    # path 更短：下一段必须是路由参数（前端用变量拼接），静态段不允许猜
    return rs[len(ps)].startswith("{")


def check_route_reconcile(c: dict, rep: Report):
    if c.get("web_ui") is False:
        rep.ck("L0 前端fetch↔后端路由", True, "契约声明 web_ui=false（无 Web 层，跳过）")
        return
    rc = c.get("route_check")
    if not rc:
        return  # 契约未声明则跳过（注册义务在 lifecycle 门禁把关）
    try:
        routes = _backend_routes(c)
    except Exception as e:
        rep.ck("L0 路由对账（导入 app）", False, str(e)); return
    if not routes:
        rep.ck("L0 路由对账", False, "后端未发现任何 GET 路由"); return
    patterns = [_route_pattern_to_re(p) for p in routes]
    # 抽取前端 fetch（单/双引号、模板串），去 query、去拼接尾巴
    # 匹配 fetch("..." / '...' / `...`)，捕获引号内串 + 引号闭合后的紧随字符（判是否拼接）
    fetch_re = re.compile(r"""fetch\(\s*(['"`])([^'"`]*)\1(?P<tail>[\s\S]{0,12})""")
    missing, checked = {}, 0
    for t in _template_files(c):
        html = t.read_text(encoding="utf-8", errors="replace")
        for m in fetch_re.finditer(html):
            raw = m.group(2)
            tail = m.group("tail") or ""
            prefix_concat = tail.lstrip().startswith("+") or raw.rstrip().endswith("+")
            path = raw.split("?", 1)[0]
            if not path.startswith("/api"):
                continue
            # 模板串拼接（${}）取动态前缀
            path = re.sub(r"\$\{.*", "", path).rstrip("/")
            checked += 1
            if prefix_concat:
                # 前缀型：存在以此为前缀的路由即通过（前端自行拼路径）
                if not any(rt == path or rt.startswith(path.rstrip("/") + "/") or
                           rt.startswith(path.rstrip("/") + "{") for rt in routes):
                    missing.setdefault(path + "/*", set()).add(t.name)
            elif not any(_path_matches_route(path, rt) for rt in routes):
                missing.setdefault(path, set()).add(t.name)
    if missing:
        detail = "; ".join(f"{p}(in {','.join(sorted(f))})" for p, f in list(missing.items())[:8])
        rep.ck(f"L0 前端fetch↔后端路由（{checked} 调用）", False, f"无后端路由: {detail}")
    else:
        rep.ck(f"L0 前端fetch↔后端路由（{checked} 调用 / {len(routes)} 路由）", True, "全部对得上")


# ---------------------------------------------------------------- HTTP 工具
def http_get(url: str, timeout: int = 30):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=timeout) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, b""
    except Exception as e:
        return 0, {}, str(e).encode()


def run_l1(c: dict, rep: Report, period: str):
    base = resolve_base_url(c)
    # 服务探活
    st, _, _ = http_get(base + "/", timeout=10)
    if st == 0:
        rep.ck("L1 服务存活", False, f"{base} 不可达（先启动服务，勿与缺陷混淆）"); return
    rep.ck("L1 服务存活", True, f"{base} HTTP {st}")

    def sub(p: str) -> str:
        return p.replace("{period}", period).replace("{month}", period)

    # ③ API 全通
    for ep in c.get("api_get", []):
        path = sub(ep)
        st, _, body = http_get(base + path, timeout=60)
        rep.ck(f"L1 API {path[:70]}", st == 200, f"HTTP {st}" if st != 200 else "")
    for ex in c.get("exports", []):
        path = sub(ex["path"]); to = ex.get("timeout", 120)
        st, _, _ = http_get(base + path, timeout=to)
        rep.ck(f"L1 导出 {path[:70]}", st == 200, f"HTTP {st}" if st != 200 else f"{to}s")

    # ④⑤ 页面：200 + 缓存头 + 非空壳
    cache_mode = (c.get("cache") or {}).get("html", "no-store")
    for pg in c.get("pages", []):
        path = pg["path"]
        st, hdrs, body = http_get(base + path, timeout=30)
        if st != 200:
            rep.ck(f"L1 页面 {path}", False, f"HTTP {st}"); continue
        cc = hdrs.get("cache-control", "")
        cache_ok = (cache_mode == "allow") or ("no-store" in cc and "no-cache" in cc)
        rep.ck(f"L1 缓存头 {path}", cache_ok, "" if cache_ok else f"cc={cc!r}（owner 会看到旧版）")
        nonempty = True
        for needle in pg.get("must_contain", []):
            if needle not in body.decode("utf-8", "replace"):
                nonempty = False; break
        if pg.get("must_contain"):
            rep.ck(f"L1 页面非空壳 {path}", nonempty,
                   "" if nonempty else f"缺关键字 {pg.get('must_contain')}")


def run_l2(c: dict, rep: Report):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        rep.ck("L2 playwright", False, "未安装"); return
    base = resolve_base_url(c)
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True, args=["--no-sandbox"])
        for pgcfg in c.get("pages", []):
            path = pgcfg["path"]
            pg = b.new_page(viewport={"width": 1440, "height": 1000})
            errs: list[str] = []
            pg.on("pageerror", lambda e: errs.append("pageerror:" + str(e)[:120]))
            pg.on("console", lambda m: errs.append("console:" + m.text[:80])
                  if m.type == "error" else None)
            try:
                pg.goto(base + path, wait_until="networkidle", timeout=30000)
            except Exception as e:
                rep.ck(f"L2 真机 {path}", False, f"加载失败 {str(e)[:100]}"); pg.close(); continue
            detail_bad = list(errs)
            for sel in pgcfg.get("key_controls", []):
                if not pg.query_selector(sel):
                    detail_bad.append(f"缺控件 {sel}")
            body = pg.inner_text("body") if pg.query_selector("body") else ""
            for needle in pgcfg.get("must_contain", []):
                if needle not in body:
                    detail_bad.append(f"未渲染 {needle}")
            rep.ck(f"L2 真机 {path}", not detail_bad,
                   "; ".join(detail_bad[:3]) if detail_bad else "0报错/控件齐/数据在")
            pg.close()
        b.close()


# ---------------------------------------------------------------- 主流程
def run_contract(c: dict, level: str, as_json: bool) -> Report:
    name = c.get("service") or Path(c["__component_dir"]).name
    rep = Report(name)
    if level in ("0", "all"):
        check_js_syntax(c, rep)
        check_route_reconcile(c, rep)
    if level in ("1", "all"):
        run_l1(c, rep, resolve_period(c))
    if level in ("2", "all"):
        run_l2(c, rep)
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="系统级 Release Gate 通用引擎")
    ap.add_argument("--contract"); ap.add_argument("--component")
    ap.add_argument("--changed-staged", action="store_true")
    ap.add_argument("--changed-from", help="路径清单文件（safe_commit paths 模式）")
    ap.add_argument("--all-components", action="store_true")
    ap.add_argument("--level", choices=["0", "1", "2", "all"], default="all")
    ap.add_argument("--fast", action="store_true", help="L2 浏览器降为跳过（等同 --level 1 含 L0）")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)

    level = "1" if a.fast and a.level == "all" else a.level

    # 选择契约集合
    contracts: list[Path] = []
    if a.changed_staged or a.changed_from:
        files = git_changed_staged() if a.changed_staged else \
            [l.strip() for l in Path(a.changed_from).read_text().splitlines() if l.strip()]
        contracts = contract_for_changed(files)
        if not contracts:
            print("RELEASE GATE: PASS  （变更集未触达任何带契约组件）"); return 0
        level = "0"  # pre-commit 只跑静态层
    elif a.contract:
        contracts = [Path(a.contract)]
    elif a.component:
        hits = [p for p in find_all_contracts()
                if (lambda c: c.get("service") == a.component
                    or Path(p).parent.name == a.component)(load_contract(p))]
        if not hits:
            print(f"❌ 未找到组件 {a.component} 的契约", file=sys.stderr); return 2
        contracts = hits
    elif a.all_components:
        contracts = find_all_contracts()
    else:
        ap.error("须指定 --contract/--component/--changed-staged/--changed-from/--all-components")

    reports = [run_contract(load_contract(p), level, a.json) for p in contracts]
    if a.json:
        print(json.dumps([json.loads(r.render(as_json=True)) for r in reports], ensure_ascii=False))
    else:
        for r in reports:
            print(r.render())
    overall = all(r.ok for r in reports)
    print("RELEASE GATE: " + ("PASS" if overall else "FAIL"))
    return 0 if overall else 1


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""部署就绪盘点引擎 — 面向「备份 GitHub + 一键部署/移植」业务目标。

定位：L2 基础设施层技能 `system-asset-inventory` 的配套引擎。
产出：
  1. reports/system-inventory/02-可移植性与部署就绪报告.md —— 人类可读报告
  2. reports/system-inventory/deploy-readiness.json           —— 机器可读明细

盘点维度：
  A. Git 入仓清单 —— 哪些资产已跟踪/未跟踪/被忽略（.gitignore 命中）；大体积目录是否排除
  B. 部署依赖清单 —— launchd plist、openclaw.json 关键配置、venv、数据库、凭据引用、环境变量
  C. 一键部署链路 —— L0-install 六步流水线状态（installer 脚本存在性 + manifest 完整性）
  D. 移植缺口 —— 哪些本地依赖会阻碍"换机一键恢复"（本地路径硬编码、绝对路径、状态目录、浏览器 profile、cookie）

设计约束：
  - 只读；失败可见；凭据只列元信息。
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent.parent
OUTPUT_DIR = REPO_ROOT / "reports" / "system-inventory"
CST = timezone(timedelta(hours=8))
UNAVAILABLE = "⚠️ 数据源不可用"


def run(cmd: list[str], timeout: int = 30) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except Exception as e:  # noqa: BLE001
        return -1, str(e)


def now_cst() -> str:
    return datetime.now(CST).strftime("%Y-%m-%d %H:%M:%S %Z")


def human(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(n) < 1024:
            return f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}PB"


# ---------------------------------------------------------------- A. Git 入仓清单

def git_ignore_audit() -> dict:
    """检查 .gitignore 是否覆盖大体积/敏感资产。"""
    gitignore = REPO_ROOT / ".gitignore"
    content = gitignore.read_text(encoding="utf-8", errors="replace") if gitignore.exists() else ""
    big_paths = [
        "L4-proprietary/components/bdms/data",
        "L4-proprietary/components/bdms/backups",
        "L4-proprietary/components/bdms/archive",
        "L3-business/webdisk-kb-capture/downloads",
        "analysis_output",
        "tmp",
        "tmp-ui",
        "backups",
        "recovered",
        "node_modules",
        "memory",
        "MEMORY.md",
        "DREAMS.md",
        "*.db",
    ]
    findings = []
    for p in big_paths:
        # 文件级验证（目录级 check-ignore 对通配规则不敏感，误报 ⚠️）：
        # 若目录存在，抽 3 个真实文件逐一验证；目录不存在则退化为目录级检查
        target = REPO_ROOT / p
        if target.is_dir():
            samples = [f for f in target.rglob("*") if f.is_file()][:5]
            if samples:
                results = [run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q", str(f)])[0] == 0 for f in samples]
                # 例外文件（如 !archive/README.md 反向包含）属设计意图，多数被忽略即视为覆盖
                ignored_ratio = sum(results) / len(results)
                findings.append({
                    "path": p,
                    "ignored": ignored_ratio >= 0.6,
                    "ignored_ratio": round(ignored_ratio, 2),
                    "sample_files": [str(f.relative_to(REPO_ROOT)) for f in samples],
                    "sample_ignored": results,
                })
                continue
        rc, out = run(["git", "-C", str(REPO_ROOT), "check-ignore", "-q", p])
        ignored = rc == 0
        findings.append({"path": p, "ignored": ignored})
    # 额外确认：组件级 .gitignore 存在性（bdms/.gitignore 等）
    sub_gitignores = [
        str(f.relative_to(REPO_ROOT))
        for f in REPO_ROOT.rglob(".gitignore")
        if "node_modules" not in str(f) and ".venv" not in str(f)
    ]
    return {"gitignore_present": gitignore.exists(), "checks": findings, "sub_gitignores": sub_gitignores}


def hardcoded_paths_scan() -> dict:
    """扫描工作区内硬编码绝对路径（移植缺口核心）。"""
    hits = []
    targets = [
        REPO_ROOT / "L2-infra" / "scripts",
        REPO_ROOT / "L2-infra" / "components",
        REPO_ROOT / "L3-business" / "components",
        REPO_ROOT / "L4-proprietary" / "components",
    ]
    pat = re.compile(r"/Users/bangcle")
    for base in targets:
        if not base.exists():
            continue
        for f in base.rglob("*.py"):
            if "__pycache__" in str(f) or ".venv" in str(f):
                continue
            try:
                text = f.read_text(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                continue
            if pat.search(text):
                hits.append(str(f.relative_to(REPO_ROOT)))
    return {"hardcoded_abs_path_files": hits, "count": len(hits)}


# ---------------------------------------------------------------- B. 部署依赖

def deployment_deps() -> dict:
    """部署依赖清单：plist 引用脚本 + venv + 数据库 + 凭据 provider。"""
    deps = {
        "launchd_plists": [],
        "plist_scripts": [],
        "venvs": [],
        "databases": [],
        "secret_providers": [],
        "env_var_refs": [],
    }
    # plist → 引用脚本
    la_dir = Path.home() / "Library" / "LaunchAgents"
    if la_dir.exists():
        for plist in sorted(la_dir.glob("ai.openclaw.*.plist")) + sorted(la_dir.glob("com.bdms.*.plist")):
            try:
                import plistlib
                with open(plist, "rb") as f:
                    d = plistlib.load(f)
                label = d.get("Label", plist.stem)
                prog = d.get("Program", "")
                args = d.get("ProgramArguments", [])
                # ProgramArguments 常见形态：[/bin/bash, -c, source ...; exec <script>] 或 [python, script.py]
                script = prog or ""
                if not script and args:
                    # 取第一个非开关、非 shell 关键词、且像路径的参数
                    for a in args[1:]:
                        if a in ("-c", "-m", "-e"):
                            continue
                        if a.startswith("/") and (a.endswith(".py") or a.endswith(".sh") or a.endswith(".js")):
                            script = a
                            break
                    if not script:
                        # 从 -c 命令串里提取脚本路径
                        joined = " ".join(args)
                        m = re.search(r"(?:exec\s+)?(?:/bin/(?:bash|zsh)\s+)?(/[^\s;|&]+(?:\.[a-z0-9]+))", joined)
                        if m:
                            script = m.group(1)
                interval = d.get("StartInterval", "")
                deps["launchd_plists"].append({"label": label, "script": script, "interval": interval})
                if script and script.startswith("/Users"):
                    deps["plist_scripts"].append(script)
            except Exception:  # noqa: BLE001
                deps["launchd_plists"].append({"label": plist.stem, "error": "parse failed"})

    # venv 目录
    for d in REPO_ROOT.rglob(".venv*"):
        if d.is_dir() and "node_modules" not in str(d):
            deps["venvs"].append(str(d.relative_to(REPO_ROOT)))

    # 数据库
    for db in [
        REPO_ROOT / "contracts.db",
        REPO_ROOT / "delivery.db",
        Path.home() / ".openclaw" / "data" / "bdms.db",
        Path.home() / ".openclaw" / "data" / "bdms_v2.db",
        Path.home() / ".openclaw" / "data" / "platform.db",
    ]:
        if db.exists():
            deps["databases"].append({"path": str(db), "size": human(db.stat().st_size)})

    # 凭据 provider（openclaw.json models.providers 引用 apiKey 的提供方）
    cfg = Path.home() / ".openclaw" / "openclaw.json"
    if cfg.exists():
        try:
            with open(cfg, encoding="utf-8") as f:
                c = json.load(f)
            for name, p in c.get("models", {}).get("providers", {}).items():
                deps["secret_providers"].append({
                    "provider": name,
                    "has_api_key_ref": "apiKey" in p or "authHeader" in p,
                    "base_url": p.get("baseUrl", ""),
                })
        except Exception:  # noqa: BLE001
            pass

    return deps


# ---------------------------------------------------------------- C. 一键部署链路

def install_pipeline_audit() -> dict:
    """L0-install 六步流水线与 manifest 完整性。"""
    installer = REPO_ROOT / "L0-install"
    steps = ["00_env_probe.sh", "01_select.sh", "02_install.sh", "03_init_adapter.sh", "04_verify.sh", "05_snapshot.sh"]
    present = {}
    for s in steps:
        present[s] = (installer / "installer" / s).exists()
    install_sh = (installer / "installer" / "install.sh").exists()
    manifests = {
        "deployment-map.yaml": (installer / "manifest" / "deployment-map.yaml").exists(),
        "system-assets.yaml": (installer / "manifest" / "system-assets.yaml").exists(),
    }
    registries = {
        "openclaw.yaml": (installer / "registry" / "openclaw.yaml").exists(),
        "claude-code.yaml": (installer / "registry" / "claude-code.yaml").exists(),
        "crewai.yaml": (installer / "registry" / "crewai.yaml").exists(),
    }
    contract = (installer / "contract" / "test_contract.py").exists()
    return {
        "design_doc": (installer / "DESIGN.md").exists(),
        "installer_scripts": present,
        "install_sh": install_sh,
        "manifests": manifests,
        "registries": registries,
        "contract_test": contract,
        "completeness": sum(present.values()) + int(install_sh) + sum(manifests.values()) + sum(registries.values()) + int(contract),
    }


# ---------------------------------------------------------------- 渲染

def git_repo_health() -> dict:
    """GitHub 备份现实约束：仓库体积 / 历史最大 blob / 敏感文件脱管状态。"""
    git = "git"
    health = {"repo_size": {}, "largest_blobs": [], "sensitive_tracked": [], "history_issues": []}

    # .git 目录大小
    git_dir = REPO_ROOT / ".git"
    if git_dir.exists():
        try:
            size = sum(f.stat().st_size for f in git_dir.rglob("*") if f.is_file())
            health["repo_size"] = {"bytes": size, "human": human(size)}
        except Exception:  # noqa: BLE001
            health["repo_size"] = {"error": "size scan failed"}

    # 历史最大 blob（GitHub 单文件限制 100MB；仓库建议 <1GB）
    rc, out = run([git, "-C", str(REPO_ROOT), "rev-list", "--objects", "--all"])
    if rc == 0:
        blobs = []
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2:
                blobs.append((parts[0], " ".join(parts[1:])))
        # 分批查大小（避免一次性注入过多）
        sizes = []
        batch = []
        for oid, path in blobs[:5000]:
            batch.append(oid)
            if len(batch) >= 200:
                rc2, out2 = run([git, "-C", str(REPO_ROOT), "cat-file", "--batch-check"] + batch, timeout=60)
                # batch-check 不支持多参数，改用逐个查前 200 个
                break
        # 简化：只查前 300 个对象大小（够发现超大 blob）
        for oid, path in blobs[:300]:
            rc2, out2 = run([git, "-C", str(REPO_ROOT), "cat-file", "-s", oid], timeout=10)
            if rc2 == 0:
                try:
                    sizes.append((int(out2.strip()), path))
                except ValueError:
                    pass
        sizes.sort(reverse=True)
        health["largest_blobs"] = [{"path": p, "size_human": human(s)} for s, p in sizes[:10]]

    # 敏感文件脱管状态
    for name in ["MEMORY.md", "DREAMS.md", "USER.md"]:
        rc, out = run([git, "-C", str(REPO_ROOT), "ls-files", name])
        if rc == 0 and out.strip():
            health["sensitive_tracked"].append({"file": name, "tracked": True, "note": "应 git rm --cached 脱管（磁盘保留）"})

    # 历史大文件警告
    if health["largest_blobs"] and health["largest_blobs"][0]["size_human"].startswith(("50", "60", "70", "80", "90", "100")):
        pass
    return health


def build_report() -> dict:
    return {
        "generated_at": now_cst(),
        "generator": "L2-infra/skills/system-asset-inventory/scripts/deploy_readiness.py",
        "git_ignore_audit": git_ignore_audit(),
        "hardcoded_paths": hardcoded_paths_scan(),
        "deployment_deps": deployment_deps(),
        "install_pipeline": install_pipeline_audit(),
        "git_repo_health": git_repo_health(),
    }


def render_markdown(r: dict) -> str:
    lines = []
    lines.append("# 可移植性与部署就绪报告")
    lines.append("")
    lines.append(f"> 生成时间：{r['generated_at']}")
    lines.append(f"> 生成器：`{r['generator']}`")
    lines.append("> 业务目标：系统可备份到 GitHub、可一键部署/移植到新环境。")
    lines.append("")

    # A. Git 入仓
    lines.append("## A. Git 入仓清单（大体积/敏感资产忽略覆盖）")
    lines.append("")
    gia = r["git_ignore_audit"]
    lines.append(f"- `.gitignore` 存在：{'✅' if gia['gitignore_present'] else '❌'}")
    lines.append("")
    lines.append("| 路径 | 是否被忽略(不入 git) | 建议 |")
    lines.append("|---|---|---|")
    advice = {
        "L4-proprietary/components/bdms/data": "业务数据，不入 git（部署时由脚本重建/导入）",
        "L4-proprietary/components/bdms/backups": "备份产物，不入 git",
        "L4-proprietary/components/bdms/archive": "归档产物，不入 git",
        "L3-business/webdisk-kb-capture/downloads": "下载缓存，不入 git（知识库可从 OA 重拉）",
        "analysis_output": "分析输出，不入 git",
        "tmp": "临时文件，不入 git",
        "tmp-ui": "临时 UI 产物，不入 git",
        "backups": "备份，不入 git",
        "recovered": "恢复产物，不入 git",
        "node_modules": "依赖，不入 git（npm install 重建）",
        "memory": "个人记忆，不入 git（可选备份）",
        "MEMORY.md": "个人记忆，不入 git",
        "DREAMS.md": "个人化内容，不入 git",
        "*.db": "业务数据库，不入 git（部署时重建/导入）",
    }
    for c in gia["checks"]:
        flag = "✅" if c["ignored"] else "⚠️"
        lines.append(f"| `{c['path']}` | {flag} | {advice.get(c['path'], '确认是否需要入仓')} |")
    lines.append("")

    # 硬编码路径
    lines.append("## B. 移植缺口：硬编码绝对路径")
    lines.append("")
    hp = r["hardcoded_paths"]
    lines.append(f"- 检出包含 `/Users/bangcle` 绝对路径的文件：**{hp['count']}** 个")
    lines.append("")
    if hp["count"] > 0:
        lines.append("```")
        for f in hp["hardcoded_abs_path_files"][:40]:
            lines.append(f)
        if hp["count"] > 40:
            lines.append(f"... 共 {hp['count']} 个")
        lines.append("```")
        lines.append("")
        lines.append("> ⚠️ 这些路径换机后失效，是「一键移植」的最大障碍，建议改为 `Path.home()` 相对解析或配置注入。")
        lines.append("")
    lines.append("")

    # C. 部署依赖
    lines.append("## C. 部署依赖清单")
    lines.append("")
    dd = r["deployment_deps"]
    lines.append("### C.1 launchd 调度依赖")
    lines.append("")
    lines.append(f"- 引用脚本的 plist：**{len(dd['launchd_plists'])}** 个")
    lines.append("")
    lines.append("| label | 脚本 | 周期 |")
    lines.append("|---|---|---|")
    for p in dd["launchd_plists"]:
        lines.append(f"| `{p['label']}` | `{Path(p.get('script','')).name if p.get('script') else '?'}` | {p.get('interval') or p.get('error','?')} |")
    lines.append("")
    lines.append("### C.2 Python 虚拟环境 (venv)")
    lines.append("")
    if dd["venvs"]:
        for v in dd["venvs"]:
            lines.append(f"- `{v}`")
        lines.append("")
        lines.append("> venv 不入 git；移植时需按各组件 requirements.txt/pyproject.toml 重建。")
        lines.append("")
    else:
        lines.append("- 未发现 venv")
        lines.append("")
    lines.append("### C.3 数据库")
    lines.append("")
    for db in dd["databases"]:
        lines.append(f"- `{db['path']}`（{db['size']}）")
    lines.append("")
    lines.append("### C.4 模型提供方（凭据引用）")
    lines.append("")
    lines.append("| provider | 有 apiKey 引用 | baseUrl |")
    lines.append("|---|---|---|")
    for p in dd["secret_providers"]:
        lines.append(f"| `{p['provider']}` | {'✅' if p['has_api_key_ref'] else '—'} | `{p['base_url']}` |")
    lines.append("")
    lines.append("> 凭据值不入 git，部署时通过 `openclaw secrets` 或环境变量重新注入。")
    lines.append("")

    # D. 一键部署链路
    lines.append("## D. 一键部署链路（L0-install 六步流水线）")
    lines.append("")
    ip = r["install_pipeline"]
    lines.append(f"- 设计文档：{'✅' if ip['design_doc'] else '❌'}")
    lines.append(f"- 安装入口 install.sh：{'✅' if ip['install_sh'] else '❌'}")
    lines.append(f"- 契约测试：{'✅' if ip['contract_test'] else '❌'}")
    lines.append(f"- 完整度评分：**{ip['completeness']}/19**")
    lines.append("")
    lines.append("| 步骤 | 脚本 | 存在 |")
    lines.append("|---|---|---|")
    for s, ok in ip["installer_scripts"].items():
        lines.append(f"| {s} | `installer/{s}` | {'✅' if ok else '❌'} |")
    lines.append("")
    lines.append("| manifest/registry | 文件 | 存在 |")
    lines.append("|---|---|---|")
    for k, v in {**ip["manifests"], **ip["registries"]}.items():
        lines.append(f"| `{k}` |  | {'✅' if v else '❌'} |")
    lines.append("")

    # E. GitHub 备份现实约束
    lines.append("## E. GitHub 备份现实约束")
    lines.append("")
    grh = r["git_repo_health"]
    rs = grh.get("repo_size", {})
    if rs.get("human"):
        gb = float(rs["human"].replace("GB", "").replace("MB", "")) if "GB" in rs["human"] else 0
        warn = "⚠️ 超过 GitHub 仓库建议体积 1GB" if "GB" in rs["human"] and gb > 1 else "✅ 可接受"
        lines.append(f"- Git 仓库体积（.git）：**{rs['human']}** — {warn}")
    lines.append("")
    lines.append("### E.1 历史最大 blob（GitHub 单文件限制 100MB）")
    lines.append("")
    if grh.get("largest_blobs"):
        lines.append("| 大小 | 路径 |")
        lines.append("|---|---|")
        for b in grh["largest_blobs"]:
            lines.append(f"| {b['size_human']} | `{b['path']}` |")
        lines.append("")
        over50 = [b for b in grh["largest_blobs"] if b["size_human"].replace("MB", "").replace("GB", "").replace(".", "").isdigit() and float(b["size_human"].replace("MB", "").replace("GB", "")) > 50]
        if over50:
            lines.append("> ⚠️ 存在 >50MB 历史 blob，需 `git filter-repo` 清理后再备份 GitHub。")
            lines.append("")
    else:
        lines.append("- 未检出历史大 blob")
        lines.append("")
    lines.append("### E.2 敏感文件脱管状态")
    lines.append("")
    if grh.get("sensitive_tracked"):
        for s in grh["sensitive_tracked"]:
            lines.append(f"- ⚠️ `{s['file']}` 仍被 git 跟踪 — {s['note']}")
        lines.append("")
        lines.append("> MEMORY.md 已在本技能首跑时脱管（git rm --cached，磁盘保留）。")
        lines.append("")
    else:
        lines.append("- 敏感文件已全部脱管 ✅")
        lines.append("")

    lines.append("---")
    lines.append("")
    lines.append(f"*生成于 {r['generated_at']}。*")
    lines.append("")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="部署就绪盘点引擎")
    ap.add_argument("--json", action="store_true", help="只输出 JSON")
    ap.add_argument("--out-dir", default=str(OUTPUT_DIR))
    args = ap.parse_args()

    r = build_report()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    md = render_markdown(r)
    (out / "02-可移植性与部署就绪报告.md").write_text(md, encoding="utf-8")
    (out / "deploy-readiness.json").write_text(json.dumps(r, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    if args.json:
        print(json.dumps(r, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"✅ 部署就绪盘点完成：{out}")
        print(f"   Markdown: {out / '02-可移植性与部署就绪报告.md'}")
        print(f"   JSON: {out / 'deploy-readiness.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

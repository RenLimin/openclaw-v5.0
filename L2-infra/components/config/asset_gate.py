#!/usr/bin/env python3
"""统一只读门禁入口 — 资产登记 + 提交质量（一处实现，三处调用）。

调用方
------
1. pre-commit（canonical: config/git-hooks/pre-commit）:  --mode staged
2. safe_commit.py（隔离 index 提交）:                    --mode paths --paths-file F
3. CI（.github/workflows/asset-gate.yml）:               --mode range --base origin/main --head <PR head> --skip-health

为什么需要它
------------
资产门禁（防重复 / 强制登记 / 可调用性 / 生命周期 / frontmatter / 生成物）历史上
只活在 pre-commit 的 bash 里。并行会话规范通道 safe_commit.py 绕开 git hook 后
只能手抄门禁，实测只抄了 secret + validate 两条，漏掉强制登记、生命周期等
（事故同型：组件提了但登记门禁没跑到）。CI 则全仓零兜底，--no-verify 可绕过一切。

本入口把**只读**门禁收敛为一处：
  - 不 `git add`、不写 ref、不变更工作树（写动作仍由 pre-commit 的 bash 负责）；
  - 变更集三种来源（staged / 显式路径清单 / 提交区间）全覆盖；
  - pre-commit、safe_commit、CI 三处调用同一套判定，口径单一。

门集合（对应 pre-commit step 5–11，含 2026-12-02 伪 UTC 事故门禁）：
  secret → 明文凭据；inventory → 资产清单新鲜度（只校验不重生）；
  check → 防重复建设；coverage → 强制登记；validate → entry/探针可调用性；
  lifecycle 全量设计文档；lifecycle 新增探针+scheduling 意图；
  frontmatter → SKILL 可见性；tracked → 生成物 force-add；utc → 伪 UTC 时间戳。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

CONFIG_DIR = Path(os.environ.get("ASSET_GATE_CONFIG_DIR", Path(__file__).resolve().parent))
REPO_ROOT = Path(os.environ.get("ASSET_GATE_REPO_ROOT", Path(__file__).resolve().parents[3]))

SECRET_SCAN = CONFIG_DIR / "secret-scan" / "secret_scan.py"
INVENTORY = CONFIG_DIR / "gen_asset_inventory.py"
REGISTRY = CONFIG_DIR / "capability-registry" / "capability_registry.py"
FRONTMATTER = CONFIG_DIR / "skill_frontmatter_check.py"
TRACKED = CONFIG_DIR / "tracked_artifact_check.py"
UTC = CONFIG_DIR / "utc_timestamp_check.py"
VERSION_CONSISTENCY = CONFIG_DIR / "version_consistency_check.py"
CHANGE_MANAGEMENT = CONFIG_DIR / "change_management_check.py"
SHARED_LOCK = CONFIG_DIR / "shared_file_lock.py"
RELEASE_GATE = CONFIG_DIR / "release_gate.py"
UI_CONVENTION = CONFIG_DIR / "web_ui_convention_check.py"


def sh(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(REPO_ROOT), capture_output=True, text=True)


def git_diff_files(base: str, head: str) -> list[str]:
    r = sh(["git", "diff", "--name-only", "--diff-filter=ACMR", f"{base}...{head}"])
    if r.returncode != 0:
        return []
    return [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]


def read_paths_file(p: str) -> list[str]:
    try:
        txt = Path(p).read_text(encoding="utf-8")
    except OSError:
        return []
    return [ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.startswith("#")]


class Gate:
    def __init__(self) -> None:
        self.results: list[tuple[str, bool, str]] = []

    def run(self, name: str, args: list[str]) -> tuple[bool, str]:
        r = sh(args)
        tail = (r.stdout.strip().splitlines() or [""])[-1]
        if r.returncode != 0:
            return False, f"exit={r.returncode} | {tail} | {r.stderr.strip()[-300:]}"
        return True, tail

    def add(self, name: str, ok: bool, detail: str) -> None:
        self.results.append((name, ok, detail))

    def summary(self) -> int:
        print("\n=== 资产统一门禁 ===")
        rc = 0
        for name, ok, detail in self.results:
            mark = "✅" if ok else "❌"
            print(f"{mark} {name}: {detail}")
            if not ok:
                rc = 1
        print("结果: " + ("PASS" if rc == 0 else "FAIL"))
        return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="资产统一只读门禁")
    ap.add_argument("--mode", choices=["staged", "paths", "range", "working-tree", "all"],
                    default="staged", help="变更集来源")
    ap.add_argument("--paths-file", default=None, help="mode=paths: 显式路径清单文件")
    ap.add_argument("--base", default=None, help="mode=range: 区间起点 ref")
    ap.add_argument("--head", default=None, help="mode=range: 区间终点 ref")
    ap.add_argument("--skip-health", action="store_true",
                    help="跳过 health 探针（CI 用：探针验本机可调用性，不搬进 CI）")
    args = ap.parse_args(argv)

    # 变更集解析
    if args.mode == "staged":
        changed: list[str] | None = None          # registry 内部走 staged；secret 走默认
        check_registry_args = ["--check", "--staged"]
        secret_extra: list[str] = []
    elif args.mode == "paths":
        if not args.paths_file:
            print("❌ --mode paths 需要 --paths-file")
            return 2
        changed = read_paths_file(args.paths_file)
        existing = [p for p in changed if (REPO_ROOT / p).exists()]
        check_registry_args = ["--check", "--changed-files-from", args.paths_file]
        secret_extra = ["--files", *existing] if existing else ["--files", "/dev/null"]
    elif args.mode == "range":
        if not args.base or not args.head:
            print("❌ --mode range 需要 --base 与 --head")
            return 2
        changed = git_diff_files(args.base, args.head)
        existing = [p for p in changed if (REPO_ROOT / p).exists()]
        check_registry_args = ["--check", "--changed-base", args.base, "--changed-head", args.head]
        secret_extra = ["--files", *existing] if existing else ["--files", "/dev/null"]
    elif args.mode == "working-tree":
        changed = None
        check_registry_args = ["--check"]
        secret_extra = []
    else:  # all
        changed = None
        check_registry_args = ["--check", "--all"]
        secret_extra = []

    g = Gate()

    def _missing_msg(path: Path) -> str:
        return f"未找到 {path}（fail-closed）"


    # 1. 明文凭据（staged 用默认暂存区；paths/range 用显式文件）
    if SECRET_SCAN.exists():
        ok, d = g.run("明文凭据扫描", [sys.executable, str(SECRET_SCAN), *secret_extra])
        g.add("明文凭据扫描", ok, d if ok else "⚠️ " + d)
    else:
        g.add("明文凭据扫描", False, _missing_msg(SECRET_SCAN))

    # 2. 资产清单新鲜度（只校验，不重生；重生由 pre-commit bash 负责）
    if INVENTORY.exists():
        ok, d = g.run("资产清单新鲜度", [sys.executable, str(INVENTORY), "--check"])
        g.add("资产清单新鲜度", ok, d)
    else:
        g.add("资产清单新鲜度", False, _missing_msg(INVENTORY))

    # 3. 防重复建设（变更集）
    if REGISTRY.exists():
        ok, d = g.run("防重复建设", [sys.executable, str(REGISTRY), *check_registry_args])
        g.add("防重复建设", ok, d)
    else:
        g.add("防重复建设", False, _missing_msg(REGISTRY))

    # 4. 强制登记（全仓：所有组件/skill 必须已登记）
    if REGISTRY.exists():
        ok, d = g.run("强制登记", [sys.executable, str(REGISTRY), "--coverage"])
        g.add("强制登记", ok, d)
    else:
        g.add("强制登记", False, _missing_msg(REGISTRY))

    # 5. 注册表自校验：entry 路径 + health 探针（CI 用 --skip-health）
    if REGISTRY.exists():
        va = [sys.executable, str(REGISTRY), "--validate"]
        if args.skip_health:
            va.append("--skip-health")
        ok, d = g.run("注册表自校验", va)
        g.add("注册表自校验", ok, d)
    else:
        g.add("注册表自校验", False, _missing_msg(REGISTRY))

    # 6. 生命周期·设计文档（全量；76/76 无存量旧账）
    if REGISTRY.exists():
        ok, d = g.run("生命周期·设计", [sys.executable, str(REGISTRY), "--lifecycle", "--require-design"])
        g.add("生命周期·设计", ok, d)
    else:
        g.add("生命周期·设计", False, _missing_msg(REGISTRY))

    # 7. 生命周期·新增资产探针 + scheduling 意图（变更集）
    if REGISTRY.exists():
        lc = [sys.executable, str(REGISTRY), "--lifecycle", "--new-only",
              "--require-health", "--require-scheduling", "--require-lifecycle",
              "--require-release-gate"]
        if args.mode == "staged":
            pass  # 默认走 staged
        elif args.mode == "paths":
            lc += ["--changed-files-from", args.paths_file]
        elif args.mode == "range":
            lc += ["--changed-base", args.base, "--changed-head", args.head]
        ok, d = g.run("生命周期·新增", lc)
        g.add("生命周期·新增", ok, d)
    else:
        g.add("生命周期·新增", False, _missing_msg(REGISTRY))

    # 8. SKILL frontmatter（staged 只扫暂存区；其余全仓）
    if FRONTMATTER.exists():
        fm = [sys.executable, str(FRONTMATTER)]
        if args.mode == "staged":
            fm.append("--staged")
        ok, d = g.run("SKILL frontmatter", fm)
        g.add("SKILL frontmatter", ok, d)
    else:
        g.add("SKILL frontmatter", False, _missing_msg(FRONTMATTER))

    # 9. 生成物 force-add（全仓；range 模式仅问责本次变更集）
    if TRACKED.exists():
        tc = [sys.executable, str(TRACKED)]
        if args.mode == "range" and args.base and args.head:
            tc += ["--changed-base", args.base, "--changed-head", args.head]
        ok, d = g.run("生成物 force-add", tc)
        g.add("生成物 force-add", ok, d)
    else:
        g.add("生成物 force-add", False, _missing_msg(TRACKED))

    # 10. 伪 UTC 时间戳（2026-12-02 事故门禁；staged 用暂存区默认，其余全仓）
    if UTC.exists():
        ut = [sys.executable, str(UTC)]
        if args.mode == "paths" and changed:
            existing = [p for p in changed if (REPO_ROOT / p).exists() and p.endswith(".py")]
            ut += ["--paths", *existing]
        elif args.mode in ("range", "all"):
            ut += ["--all"]
        ok, d = g.run("伪 UTC 时间戳", ut)
        g.add("伪 UTC 时间戳", ok, d)
    else:
        g.add("伪 UTC 时间戳", False, _missing_msg(UTC))

    # 11. 版本三源一致（2026-12-15 系统级版本与变更管理规范；增量门禁，未改版本号不拦）
    if VERSION_CONSISTENCY.exists():
        vc = [sys.executable, str(VERSION_CONSISTENCY)]
        if args.mode == "staged":
            vc.append("--staged")
        elif args.mode == "paths":
            vc += ["--paths-file", args.paths_file]
        elif args.mode == "range":
            vc += ["--base", args.base, "--head", args.head]
        ok, d = g.run("版本三源一致", vc)
        g.add("版本三源一致", ok, d)
    else:
        g.add("版本三源一致", False, _missing_msg(VERSION_CONSISTENCY))

    # 12. 变更管理（2026-12-15：四同步 + 变更史表格，见 version-management.md §2）
    if CHANGE_MANAGEMENT.exists():
        cm = [sys.executable, str(CHANGE_MANAGEMENT)]
        if args.mode == "staged":
            cm.append("--staged")
        elif args.mode == "paths":
            cm += ["--paths-file", args.paths_file]
        elif args.mode == "range":
            cm += ["--base", args.base, "--head", args.head]
        ok, d = g.run("变更管理", cm)
        g.add("变更管理", ok, d)
    else:
        g.add("变更管理", False, _missing_msg(CHANGE_MANAGEMENT))

    # 13. 共享文件锁/CAS（2026-12-15，规范 §3；staged 模式校验暂存区共享文件）
    if SHARED_LOCK.exists() and args.mode == "staged":
        ok, d = g.run("共享文件锁", [sys.executable, str(SHARED_LOCK), "check-staged"])
        g.add("共享文件锁", ok, d)
    else:
        g.add("共享文件锁", True, "（非 staged 模式或脚本缺失，跳过）")

    # 14. Release Gate L0（2026-12-27：模板内联 JS 语法 + 前端fetch↔后端路由对账）
    #     仅当变更集触达"带 release-gate.yaml 契约"的组件才跑；无契约直接 PASS（不影响无关提交）。
    #     只在本机提交通道（staged/paths）强制；range=CI 云端不跑（服务/浏览器不在 CI，见设计非目标）。
    if RELEASE_GATE.exists() and args.mode in ("staged", "paths"):
        rg = [sys.executable, str(RELEASE_GATE)]
        if args.mode == "staged":
            rg.append("--changed-staged")
        else:
            rg += ["--changed-from", args.paths_file]
        ok, d = g.run("Release Gate L0", rg)
        g.add("Release Gate L0", ok, d if ok else "❌ " + d)
    else:
        g.add("Release Gate L0", True, "（非本机提交通道或脚本缺失，跳过）")

    # 15. 前端规范静态门（2026-12-28 DESIGN-UI-GOVERNANCE-v1.0 D2）：
    #     R1 禁手写遮罩弹窗 / R2 禁表面硬编码色 / R3 禁未定义 CSS 变量。纯静态，
    #     三模式 + CI 都可跑（无需服务/浏览器）；存量命中走 web_ui_baseline.yaml 基线，
    #     基线外的新增违规 exit=1 阻断。根治"前端铁律只在 SKILL/ADR 文字里、靠 owner 发现"。
    if UI_CONVENTION.exists():
        uc = [sys.executable, str(UI_CONVENTION), "--mode", args.mode]
        if args.mode == "paths":
            uc += ["--paths-file", args.paths_file]
        elif args.mode == "range":
            uc += ["--base", args.base, "--head", args.head]
        ok, d = g.run("前端规范静态门", uc)
        g.add("前端规范静态门", ok, d if ok else "❌ " + d)
    else:
        g.add("前端规范静态门", False, _missing_msg(UI_CONVENTION))

    return g.summary()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""统一安全提交器（跨会话隔离 index，plumbing 直提）。

为什么需要它
------------
本仓 `.git/index` 是**跨会话共享**的：并行会话 `git add` 的内容会留在 index 里，
任何人的裸 `git commit` 都会把外来改动一起提走；且 pre-commit hook 内部会
`git add` 自动重生的文件，进一步污染（事故见 AGENTS.md §git index 共享红线）。

本工具用**隔离临时 index + plumbing**（read-tree/add/write-tree/commit-tree/update-ref）：
  - 只提交**显式列出**的路径，绝不带入他人 staged 内容；
  - **不触碰共享 `.git/index`**（其 mtime 保持不变）；
  - 绕过 hook 时自动补跑门禁预检（凭据扫描 + registry 校验），门禁不丢。

用法
----
    # 试运行（只看会提什么，不写 ref）
    python3 L2-infra/components/config/safe_commit.py \
        --paths L3-business/skills/x/SKILL.md --dry-run

    # 正式提交（逐条显式列路径；消息用文件避免 shell 转义）
    python3 L2-infra/components/config/safe_commit.py \
        --paths a.md b.py --message-file /tmp/msg.txt

    # 只预检不提交
    python3 L2-infra/components/config/safe_commit.py --paths a.md --preflight-only

规则（与 docs/conventions/commit-and-config.md §3 同步）
------------------------------------------------------
1. 禁止裸 `git commit`、禁止 `git add` 后不带路径提交；
2. 路径必须**逐条显式**给出（zsh 不对无引号变量分词，`-- $FILES` 会静默失败）；
3. 提交前必查 `git show --stat` 非空且清单与预期一致；
4. 分支非 main 或存在并行会话在途时，先 `--dry-run` 复核；
5. push 需单独决定，本工具不 push。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]          # .../workspace
ASSET_GATE = REPO_ROOT / "L2-infra/components/config/asset_gate.py"
SECRET_SCAN = REPO_ROOT / "L2-infra/components/config/secret-scan/secret_scan.py"
REGISTRY = REPO_ROOT / "L2-infra/components/config/capability-registry/capability_registry.py"
CONFIG_DIR = REPO_ROOT / "L2-infra/components/config"
INVENTORY_GEN = CONFIG_DIR / "gen_asset_inventory.py"
INVENTORY_REL = "docs/architecture/01-asset-inventory.md"


def sh(args, cwd=REPO_ROOT, env=None, check=False) -> subprocess.CompletedProcess:
    e = dict(os.environ)
    if env:
        e.update(env)
    # errors="replace"：git 中文/混合字节输出（实测 push 阶段含非 UTF-8 0xef）
    # 不得让提交器在解码时 UnicodeDecodeError 崩溃——提交已成功却报失败、push 未送达。
    # core.quotepath=false：git 默认把非 ASCII 路径输出为八进制转义（\346\224...），
    # 与提交器内原始中文 paths 比对必 mismatch（2026-12-27 实测中文路径提交失败）。
    # 统一在 sh() 层面对所有 git 命令注入 -c，保证 ls-tree/diff/add 输出口径一致。
    if args and os.path.basename(args[0]) == "git":
        args = [args[0], "-c", "core.quotepath=false", *args[1:]]
    return subprocess.run(args, cwd=str(cwd), env=e, check=check,
                          capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def run_preflight(paths: list[str], env: dict | None = None) -> bool:
    """门禁预检：统一只读门禁 asset_gate（secret + 资产登记 + 生命周期 + frontmatter + 生成物）
    + 共享文件锁/CAS 校验（2026-12-15，系统级版本与变更管理规范 §3）。

    历史（2026-12-02）：此处曾手抄 secret+validate 两条，漏掉强制登记/生命周期/
    frontmatter/生成物门禁——隔离通道提交的资产等于不登记也能入库。现改为调统一入口。
    """
    if not ASSET_GATE.exists():
        print(f"❌ 未找到统一门禁入口 {ASSET_GATE.relative_to(REPO_ROOT)}（fail-closed）")
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".paths", delete=False,
                                     encoding="utf-8") as f:
        f.write("\n".join(paths))
        paths_file = f.name
    try:
        r = sh([sys.executable, str(ASSET_GATE),
                "--mode", "paths", "--paths-file", paths_file], env=env)
        print(r.stdout)
        if r.stderr.strip():
            print(r.stderr[-1000:])
        if r.returncode != 0:
            return False
        # 共享文件锁/CAS 校验（规范 §3）
        lock_ok = _check_shared_locks(paths, env)
        return lock_ok
    finally:
        try:
            os.unlink(paths_file)
        except OSError:
            pass


def _check_shared_locks(paths: list[str], env: dict | None = None) -> bool:
    """对变更集中命中 shared-files.yaml 的文件逐一做锁/CAS 校验。

    与 asset_gate 的 read-only 门禁不同，这里是提交通道的强制前置：
    无锁或 CAS 漂移即阻断，防止共享文件丢失更新（lost update）。
    """
    lock_script = CONFIG_DIR / "shared_file_lock.py"
    if not lock_script.exists():
        return True  # 脚本缺失不阻断（fail-open 仅限工具缺失；门禁主体仍在）
    shared = _shared_paths(paths)
    if not shared:
        return True
    ok = True
    for rel in shared:
        r = sh([sys.executable, str(lock_script), "check", rel], env=env)
        print(r.stdout.strip())
        if r.returncode != 0:
            ok = False
    if not ok:
        print("❌ 共享文件锁/CAS 校验失败（见上），提交阻断")
        print("  处置：python3 L2-infra/components/config/shared_file_lock.py acquire <path>")
    return ok


def _shared_paths(paths: list[str]) -> list[str]:
    """过滤出命中 shared-files.yaml 的路径。"""
    try:
        import yaml as _yaml
        sf = CONFIG_DIR / "shared-files.yaml"
        if not sf.is_file():
            return []
        entries = _yaml.safe_load(sf.read_text(encoding="utf-8")) or []
        shared = {e.get("path", "") for e in entries}
        return [p for p in paths if p in shared]
    except Exception:
        return []


def _is_breaking_change(msg: str) -> bool:
    """检测 commit message 是否声明破坏性变更（Conventional Commits）。

    两种形态：
      1. 正文/脚注含 `BREAKING CHANGE:`（连字符 BREAKING-CHANGE 等价）；
      2. type/scope 后跟 `!`（如 feat! / feat(scope)!）。
    """
    m = msg.strip()
    if re.search(r'BREAKING[ -]CHANGE:', m, re.IGNORECASE):
        return True
    # 首行 `<type>(<scope>)!:` 或 `<type>!:`
    if re.match(r'^[a-z]+(?:[-(][^)]*)?!:', m, re.IGNORECASE):
        return True
    return False


def _registry_major_bumped(staged: list[str], env: dict | None = None) -> bool:
    """变更集中 registry.yaml 是否有资产 MAJOR bump。

    判定：registry.yaml 在变更集内，且其 version 字段（`- id:` 条目内）
    MAJOR 位变大（如 v1.x → v2.x）。用 git diff（工作树 vs HEAD）解析。
    """
    reg_rel = "L2-infra/components/config/capability-registry/registry.yaml"
    if reg_rel not in staged:
        return False
    r = sh(["git", "diff", "--", reg_rel], env=env)
    if r.returncode != 0:
        return False
    # 收集版本号变化行（+/-）：取所有 version: vX.Y 的旧值→新值对
    import re as _re
    changes: list[tuple[int, int]] = []
    for line in r.stdout.splitlines():
        if not line.startswith(("+", "-")):
            continue
        mm = _re.search(r'version[:：]\s*["\']?v?(\d+)', line)
        if mm:
            changes.append((int(mm.group(1)), line.startswith("+")))
    # 有任一版本号 MAJOR 位增大（且不是删除行）即为 bump
    for major, is_add in changes:
        if is_add and major > 0:
            # 简化：出现新增 version: vN（N≥2）即视为 MAJOR bump
            if major >= 2:
                return True
    return False


def _strip_transient(text: str) -> str:
    """清单瞬时行口径兜底；优先复用生成器的单一事实源。"""
    try:
        sys.path.insert(0, str(CONFIG_DIR))
        import gen_asset_inventory as gai  # type: ignore
        return gai.strip_transient(text)
    except Exception:
        markers = ("最后生成：", "| HEAD |", "| Commit 数 |")
        return "\n".join(
            ln for ln in text.splitlines() if not ln.startswith(markers)
        )


def refresh_inventory_in_index(repo: Path, env: dict,
                             inventory_gen: Path | None = None,
                             inventory_rel: str = INVENTORY_REL) -> str | None:
    """在隔离临时 index 内重算资产清单并注入（修复"鸡生蛋"）。

    新增文件已 `git add` 进 env[GIT_INDEX_FILE] 后调用：用同一临时 index 跑
    `<inventory_gen> --stdout`（生成器读 git ls-files，继承 GIT_INDEX_FILE），
    得到反映新文件计数的清单；与临时 index 内现有清单比瞬时行，有实质变化才
    `hash-object -w` + `update-index --cacheinfo` 只注入临时 index，并回写工作树
    （保持提交后 git status 干净）。返回注入的清单相对路径；无变更/跳过返回 None。

    默认仅对本工具所属真实仓库（repo==REPO_ROOT）启用；测试可显式传
    inventory_gen 指向临时仓库内的桩生成器来端到端验证。
    """
    gen_path = inventory_gen
    if gen_path is None:
        if repo.resolve() != REPO_ROOT.resolve() or not INVENTORY_GEN.exists():
            return None
        gen_path = INVENTORY_GEN
    if not Path(gen_path).exists():
        return None

    # 临时 index 内现有清单（可能为基线版本）
    show = sh(["git", "show", f":{inventory_rel}"], cwd=repo, env=env)
    old_indexed = show.stdout if show.returncode == 0 else ""

    gen = sh([sys.executable, str(gen_path), "--stdout"], cwd=repo, env=env)
    if gen.returncode != 0:
        print(f"⚠️ 临时 index 内重算清单失败（跳过，不阻断提交）：{gen.stderr[-400:]}")
        return None
    new_content = gen.stdout

    if _strip_transient(old_indexed) == _strip_transient(new_content):
        return None

    # 注入临时 index（不碰共享 index）
    proc = subprocess.run(["git", "hash-object", "-w", "--stdin"],
                          cwd=str(repo), env={**dict(os.environ), **env},
                          input=new_content, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        print(f"⚠️ hash-object 失败（跳过清单注入）：{proc.stderr[-400:]}")
        return None
    blob = proc.stdout.strip()
    upd = sh(["git", "update-index", "--add", "--cacheinfo",
              f"100644,{blob},{inventory_rel}"], cwd=repo, env=env)
    if upd.returncode != 0:
        print(f"⚠️ update-index 失败（跳过清单注入）：{upd.stderr[-400:]}")
        return None

    # 回写工作树清单（与即将提交内容一致，避免提交后假脏）
    try:
        (repo / inventory_rel).write_text(new_content, encoding="utf-8")
    except OSError as e:
        print(f"⚠️ 清单工作树回写失败（不影响提交内容）：{e}")
    print(f"✅ 已在隔离 index 内重算并纳入资产清单（{inventory_rel}）")
    return inventory_rel


def main() -> int:
    ap = argparse.ArgumentParser(description="统一安全提交器（隔离 index）")
    ap.add_argument("--repo", default=str(REPO_ROOT))
    ap.add_argument("--paths", nargs="+", required=True,
                    help="逐条显式列出要提交的路径（相对 repo 根）")
    ap.add_argument("--message", default=None, help="提交信息（单行或含\\n）")
    ap.add_argument("--message-file", default=None, help="从文件读提交信息")
    ap.add_argument("--dry-run", action="store_true", help="只演示，不写 ref")
    ap.add_argument("--preflight-only", action="store_true",
                    help="只跑门禁预检，不提交")
    ap.add_argument("--skip-preflight", action="store_true",
                    help="跳过门禁预检（仅在明确知道后果时使用）")
    ap.add_argument("--author", default=None,
                    help="覆盖 author（默认沿用 git config）")
    ap.add_argument("--push", action="store_true",
                    help="提交成功后自动推送 origin（§1.5 授权；push 前自动跑凭据自检）")
    ap.add_argument("--no-sync-index", action="store_true",
                    help="提交后不同步共享 index 到 HEAD（默认同步，避免 git status 假脏）")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    if not (repo / ".git").exists():
        print(f"❌ 不是 git 仓库：{repo}")
        return 2

    paths = [str(Path(p).relative_to(repo)) if Path(p).is_absolute() else p
             for p in args.paths]

    # 0) 路径有效性：工作树存在，或在 HEAD 中已跟踪（= 本次提交的删除）
    #     事故 2026-11-26：原实现要求磁盘必须存在，导致合法的「删除文件」无法提交；
    #     而 git add 对已删路径实测 rc=0、正确产出 staged D。故改为二者其一即可。
    head_paths = set(sh(["git", "ls-tree", "-r", "--name-only", "HEAD"],
                         cwd=repo).stdout.split())
    missing = [p for p in paths
               if not (repo / p).exists() and p not in head_paths]
    if missing:
        print("❌ 路径不存在（且不在 HEAD 中，非删除操作）：")
        for p in missing:
            print("   ", p)
        return 2

    # 1) --preflight-only：在共享 index 上只读预检后即返回。
    #    正式提交流程的预检延后到「隔离临时 index 建好 + 清单在该 index 内重算」之后，
    #    否则 freshness 用共享 index、新文件却只在临时 index，口径必不一致（鸡生蛋）。
    if args.preflight_only:
        return 0 if run_preflight(paths) else 1

    branch = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo).stdout.strip()
    base = sh(["git", "rev-parse", "HEAD"], cwd=repo).stdout.strip()

    tmpidx = tempfile.mktemp(prefix="safeidx.", dir="/tmp")
    env = {"GIT_INDEX_FILE": tmpidx}
    try:
        sh(["git", "read-tree", base], cwd=repo, env=env)

        # 脱管型删除集合：共享 index 中已 git rm --cached（staged D）且磁盘保留的文件。
        # 这些路径用 add 会重新加回内容（磁盘还在）或撞 ignore——必须用 git rm --cached
        # 在临时 index 里同样记录删除，保持与共享 index 一致。
        shared_d = set(sh(["git", "diff", "--cached", "--name-only", "--diff-filter=D"],
                          cwd=repo).stdout.split())
        for p in paths:
            if (repo / p).exists() and p in head_paths and p in shared_d:
                r = sh(["git", "rm", "--cached", "--", p], cwd=repo, env=env)
                if r.returncode != 0:
                    print(f"❌ git rm --cached 失败：{p}\n{r.stderr}")
                    return 1
                continue
            r = sh(["git", "add", "--", p], cwd=repo, env=env)
            if r.returncode != 0:
                # 已跟踪文件现被 .gitignore 覆盖（如脱管的历史备份）：
                # 删除场景 git add 会被 ignore 拒，但删除本身合法——force 添加删除。
                if p in head_paths:
                    rf = sh(["git", "add", "-f", "--", p], cwd=repo, env=env)
                    if rf.returncode == 0:
                        continue
                print(f"❌ git add 失败：{p}\n{r.stderr}")
                return 1

        staged = sh(["git", "diff", "--cached", "--name-only"],
                    cwd=repo, env=env).stdout.split()
        # diff --cached 对全新 index 需与 base 比：上面已 read-tree base，故有效
        staged = sorted(set(staged))

        print(f"\n=== 分支 {branch}  基线 {base[:8]} ===")
        print(f"=== 将提交 {len(staged)} 项 ===")
        for p in staged:
            print("   ", p)

        extra = [p for p in staged if p not in set(paths)]
        if extra:
            print("❌ staged 里出现未列出的路径（可能是指数污染），中止：")
            for p in extra:
                print("   ", p)
            return 1

        if args.dry_run:
            print("\n[dry-run] 到此为止，未写 ref（未重算清单/未跑门禁/未写 ref）。")
            return 0

        # 新增文件已在临时 index：在 write-tree 前重算资产清单并注入同一 index，
        # 否则提交内清单仍是基线计数，freshness 首次必 FAIL（鸡生蛋）。
        injected_inventory = refresh_inventory_in_index(repo, env)

        # 门禁预检放在临时 index 上下文里跑：freshness 的 gen --check 经 GIT_INDEX_FILE
        # 读到的正是「将被提交的内容」，且工作树清单刚被重写成同一内容 → 一次通过。
        if not args.skip_preflight:
            if not run_preflight(paths, env=env):
                return 1

        tree = sh(["git", "write-tree"], cwd=repo, env=env).stdout.strip()
        if not tree:
            print("❌ write-tree 产出空树")
            return 1

        msg = args.message_file and Path(args.message_file).read_text(encoding="utf-8") \
            or args.message or ""
        if not msg.strip():
            print("❌ 缺少 --message / --message-file")
            return 2

        # BREAKING↔MAJOR 匹配检查（系统级版本与变更管理规范 §2.4，2026-12-15）
        if _is_breaking_change(msg):
            if not _registry_major_bumped(staged, env):
                print("❌ BREAKING CHANGE 声明但 registry 资产版本未 MAJOR bump")
                print("  处置：破坏性变更必须 bump MAJOR（见 docs/conventions/version-management.md §2.4）")
                return 1

        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False,
                                         encoding="utf-8") as f:
            f.write(msg)
            msg_path = f.name
        cmd = ["git", "commit-tree", tree, "-p", base, "-F", msg_path]
        if args.author:
            cmd += ["--author", args.author]
        r = sh(cmd, cwd=repo)
        os.unlink(msg_path)
        if r.returncode != 0:
            print("❌ commit-tree 失败：\n", r.stderr)
            return 1
        commit = r.stdout.strip()

        head_ref = f"refs/heads/{branch}"
        u = sh(["git", "update-ref", head_ref, commit, base], cwd=repo)
        if u.returncode != 0:
            print("❌ update-ref 失败：\n", u.stderr)
            return 1

        # 提交后硬核对账
        stat = sh(["git", "show", "--stat", "--oneline", commit], cwd=repo).stdout
        print("\n=== 新提交 ===")
        print(stat.strip())
        actual = sorted(sh(["git", "show", "--name-only", "--pretty=format:", commit],
                           cwd=repo).stdout.split())
        if not actual:
            print("❌ 空提交！立即核查（不得推送）")
            return 1
        expected = sorted(set(staged) |
                          ({injected_inventory} if injected_inventory else set()))
        if actual != expected:
            print("❌ 实际清单与预期不一致")
            print(f"   预期：{expected}")
            print(f"   实际：{actual}")
            return 1
        print("✅ 对账一致（非空、清单匹配）")
        print(f"新提交：{commit}")

        # 提交后同步共享 index 到 HEAD（避免 git status 假脏/假删除）
        # 事故 2026-11-19/12-04：隔离 index 提交后不回写共享 index →
        # 共享 index 停在旧 HEAD，git status 把新提交文件显示为 D/MM。
        # 默认同步；--no-sync-index 用于极少数并行会话冲突场景。
        if not args.no_sync_index:
            sync = sh(["git", "read-tree", "HEAD"], cwd=repo)
            if sync.returncode != 0:
                print(f"⚠️ 同步共享 index 失败（可手动 git read-tree HEAD）：{sync.stderr}")
            else:
                print("✅ 共享 index 已同步到 HEAD")

        if args.push:
            # push 前凭据自检（幂等，只读）：SSOT token + gh 登录态 + 实测
            cred = REPO_ROOT / "L2-infra/components/credentials/credentials.sh"
            if cred.exists():
                c = sh(["bash", str(cred), "github-sync", "--check"], cwd=repo)
                if c.returncode != 0:
                    print("❌ push 前凭据自检失败，取消推送（修复后重跑）")
                    print(c.stderr[-1000:])
                    return 1
                print("✅ push 前凭据自检通过")
            # 推送当前分支（pre-push hook 会再自动跑一轮凭据+scope 门禁）
            p = sh(["git", "push", "origin", branch], cwd=repo)
            if p.returncode != 0:
                print(f"❌ push 失败：\n{p.stderr[-1500:]}")
                return 1
            print(f"✅ 已推送 origin/{branch}")
            # 推送后核对 ahead 清零
            behind = sh(["git", "rev-list", "--count",
                         f"origin/{branch}..HEAD"], cwd=repo).stdout.strip()
            if behind != "0":
                print(f"⚠️ 推送后仍 ahead {behind}（可能有并发推送）")
        return 0
    finally:
        try:
            os.unlink(tmpidx)
        except OSError:
            pass


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""BDMS 备份保留期（TTL）清理器 —— 根治 ad-hoc 备份反复污染工作区/占盘。

为什么需要它
------------
BDMS 运维在数据清理（purge）、迁移前会手动在两处落"时间点回滚快照"：
  - backups/  下 `bdms_pre_purge_*`、`*_purge_*`、`*_consolidate_*`
  - data/     下 `backup_*`
这些快照平时不用、唯一价值是"出事回滚"。历史上它们曾被 force-add 进 git、
长期占盘（2026-12 实测 backups/ 达 5.9G）。本脚本让它们**带 TTL 自动到期清理**，
保留一个对账窗口（默认 21 天，覆盖月度对账），到期自动删除，不再堆积。

安全设计（删除客户数据，fail-safe 优先）
--------------------------------------
1. 白名单 glob：只认明确的备份命名前缀（见 PATTERN_NAMES）。活库 bdms.db /
   revenue.db 名字不匹配，**结构上不可能被删**。
2. 根目录约束：候选路径 resolve() 后必须仍在所属根之内，防符号链接 / `..` 逃逸。
3. TTL 判定：默认按 mtime，仅当年龄 > RETENTION_DAYS 才删。
4. 默认 dry-run：只打印将删除什么，不落盘；必须显式 --apply 才真删。
5. 退出码：0=正常（含 dry-run / 无可删）；2=参数或环境异常（交 error-scan）。

调度
----
launchd `com.bdms.backup-retention`（每天 04:30，--apply），manifest.yaml 登记，
scheduler-guard 双向对账（声明 scheduled 必须有 plist + 真实加载）。

用法
----
    python3 backup_retention.py                 # dry-run，只报告
    python3 backup_retention.py --apply         # 真删到期备份
    python3 backup_retention.py --retention-days 21
"""
from __future__ import annotations

import argparse
import glob
import shutil
import sys
import time
from pathlib import Path

COMPONENT_ROOT = Path(__file__).resolve().parents[1]

# (子目录, glob) —— 只清理这些明确的备份命名，绝不宽匹配。
PATTERN_NAMES: list[tuple[str, str]] = [
    ("backups", "bdms_pre_purge_*"),     # purge 前整库快照（.db / .db.bak）
    ("backups", "*_purge_*"),            # purge 导出目录（forecast_uploads_purge_* 等）
    ("backups", "*_consolidate_*"),      # launchd 整合临时目录
    ("data", "backup_*"),                # data/ 下迁移/清理前快照目录
]

DEFAULT_RETENTION_DAYS = 21


def build_patterns(component_root: Path) -> list[tuple[Path, str]]:
    return [(component_root / sub, pat) for sub, pat in PATTERN_NAMES]


def _within(root: Path, target: Path) -> bool:
    """resolve 后 target 必须仍在 root 之内（防 symlink / .. 逃逸）。"""
    try:
        target.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def find_expired(retention_days: int,
                 patterns: list[tuple[Path, str]]) -> list[tuple[Path, Path]]:
    """返回命中白名单且 mtime 超过保留期的 (根, 条目)，去重、按路径排序。"""
    cutoff = time.time() - retention_days * 86400
    seen: set[Path] = set()
    expired: list[tuple[Path, Path]] = []
    for root, pattern in patterns:
        if not root.exists():
            continue
        for name in glob.glob(pattern, root_dir=root):
            p = root / name
            if not p.exists() and not p.is_symlink():
                continue
            if not _within(root, p):
                print(f"⚠️ 跳过越界条目: {p}", file=sys.stderr)
                continue
            rp = p.resolve()
            if rp in seen:
                continue
            seen.add(rp)
            try:
                mtime = p.stat().st_mtime
            except OSError:
                continue
            if mtime < cutoff:
                expired.append((root, p))
    return sorted(expired, key=lambda rp: str(rp[1]))


def _du_str(path: Path) -> str:
    try:
        if path.is_file() and not path.is_symlink():
            n = float(path.stat().st_size)
        else:
            n = float(sum(f.stat().st_size for f in path.rglob("*") if f.is_file()))
        for unit in ("B", "K", "M", "G", "T"):
            if n < 1024 or unit == "T":
                return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
            n /= 1024
    except OSError:
        return "?"
    return "?"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="BDMS 备份 TTL 清理（默认 dry-run）")
    ap.add_argument("--apply", action="store_true", help="真正删除（默认只演练）")
    ap.add_argument("--retention-days", type=int, default=DEFAULT_RETENTION_DAYS)
    ap.add_argument("--component-root", type=Path, default=COMPONENT_ROOT,
                    help="组件根（仅隔离测试注入；生产勿传）")
    args = ap.parse_args(argv)

    if args.retention_days < 1:
        print("❌ --retention-days 必须 >= 1", file=sys.stderr)
        return 2

    component_root = args.component_root.resolve()
    backups_root = component_root / "backups"
    data_root = component_root / "data"
    patterns = build_patterns(component_root)

    mode = "APPLY（真删）" if args.apply else "DRY-RUN（只报告）"
    print(f"=== BDMS 备份保留期清理 | {mode} | retention={args.retention_days}d ===")
    print(f"BACKUPS_ROOT={backups_root}")
    print(f"DATA_ROOT={data_root}")

    expired = find_expired(args.retention_days, patterns)
    if not expired:
        print("✅ 无到期备份（全部在保留期内或不存在）")
        return 0

    print(f"\n到期备份 {len(expired)} 项：")
    for root, p in expired:
        size = _du_str(p)
        age = (time.time() - p.stat().st_mtime) / 86400
        print(f"  [{size:>7}] {age:5.1f}d  {p}")
        if args.apply:
            try:
                if p.is_dir() and not p.is_symlink():
                    if not _within(root, p):  # 删除前再次根校验
                        raise RuntimeError("删除前根校验失败")
                    shutil.rmtree(p)
                else:
                    p.unlink()
                print("      🗑 已删除")
            except OSError as e:
                print(f"      ❌ 删除失败: {e}", file=sys.stderr)
                return 2
    print("\n✅ 清理完成" if args.apply else "\n（dry-run：未删除任何文件；加 --apply 执行）")
    return 0


if __name__ == "__main__":
    sys.exit(main())

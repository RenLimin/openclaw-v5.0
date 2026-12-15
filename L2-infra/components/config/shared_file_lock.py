#!/usr/bin/env python3
"""共享文件编辑租约锁（2026-12-15，系统级版本与变更管理规范 §3）。

机制：
  - 对 shared-files.yaml 清单内的文件，编辑前必须 acquire 锁；
  - 锁内记录 baseBlob = HEAD:<file>（取锁时基线）；
  - 提交时 CAS 校验：baseBlob == 当前 HEAD:<file>，不等 = 取锁后被他线推进 → 阻断；
  - TTL 到期自动失效可接管（留痕）；成功提交自动释放。

用法：
  shared_file_lock.py acquire <path>          # 取锁（输出锁文件路径）
  shared_file_lock.py release <path>          # 释放锁
  shared_file_lock.py refresh <path>          # 续期（TTL 重置）
  shared_file_lock.py append-safe <path> --text "..."   # 取锁→读最新→追加→提交→释放（S 层）
  shared_file_lock.py check <path>            # 校验：有锁且持有者匹配且 CAS 通过（供提交门禁用）
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
SHARED_FILES = CONFIG_DIR / "shared-files.yaml"
LOCK_DIR = REPO_ROOT / "state" / "locks"

TTL_SECONDS = 300  # 5 分钟

SESSION_KEY = os.environ.get(
    "OPENCLAW_SESSION_KEY",
    os.environ.get("SESSION_KEY", "unknown-session"),
)


def sh(args: list[str], cwd: Path | None = None, env: dict | None = None,
      check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(cwd or REPO_ROOT), capture_output=True,
                          text=True, env=env, check=check)


def load_shared_files() -> list[dict]:
    if not SHARED_FILES.is_file():
        return []
    return yaml.safe_load(SHARED_FILES.read_text(encoding="utf-8")) or []


def is_shared(rel_path: str) -> dict | None:
    rel = rel_path.lstrip("./")
    for entry in load_shared_files():
        p = entry.get("path", "")
        if p == rel:
            return entry
    return None


def _lock_path(rel_path: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", rel_path)
    return LOCK_DIR / f"{safe}.lock"


def _head_blob(rel_path: str, env: dict | None = None) -> str:
    r = sh(["git", "rev-parse", f"HEAD:{rel_path}"], env=env)
    if r.returncode != 0:
        return ""  # HEAD 无该文件（新增文件）
    return r.stdout.strip()


def acquire(rel_path: str) -> int:
    if not is_shared(rel_path):
        print(f"✅ {rel_path} 不在共享清单，无需锁")
        return 0
    lp = _lock_path(rel_path)
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    now = time.time()

    # 检查现有锁
    if lp.is_file():
        try:
            lock = yaml.safe_load(lp.read_text(encoding="utf-8")) or {}
        except Exception:
            lock = {}
        exp = float(lock.get("expiresAt", 0))
        if exp > now:
            holder = lock.get("holderSession", "?")
            print(f"❌ {rel_path} 已被 {holder} 持锁（至 {time.strftime('%H:%M:%S', time.localtime(exp))}）")
            print("  处置：等待释放，或上报主会话合并；不要直接写盘（会静默覆盖）")
            return 1

    blob = _head_blob(rel_path)
    lock_data = {
        "path": rel_path,
        "holderSession": SESSION_KEY,
        "holderPid": os.getpid(),
        "baseBlob": blob,
        "acquiredAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "expiresAt": now + TTL_SECONDS,
    }
    lp.write_text(yaml.safe_dump(lock_data, sort_keys=False), encoding="utf-8")
    print(f"🔒 已取锁 {rel_path}（holder={SESSION_KEY}，baseBlob={blob[:12]}，TTL={TTL_SECONDS}s）")
    print(f"   锁文件: {lp}")
    return 0


def release(rel_path: str) -> int:
    lp = _lock_path(rel_path)
    if not lp.is_file():
        print(f"✅ {rel_path} 无锁（无需释放）")
        return 0
    try:
        lock = yaml.safe_load(lp.read_text(encoding="utf-8")) or {}
    except Exception:
        lock = {}
    if lock.get("holderSession") != SESSION_KEY:
        print(f"⚠️ {rel_path} 锁持有者不是本会话（{lock.get('holderSession')}），不释放")
        return 1
    lp.unlink()
    print(f"🔓 已释放 {rel_path}")
    return 0


def refresh(rel_path: str) -> int:
    lp = _lock_path(rel_path)
    if not lp.is_file():
        print(f"❌ {rel_path} 无锁，无法续期")
        return 1
    try:
        lock = yaml.safe_load(lp.read_text(encoding="utf-8")) or {}
    except Exception:
        lock = {}
    if lock.get("holderSession") != SESSION_KEY:
        print(f"❌ {rel_path} 锁持有者不是本会话，无法续期")
        return 1
    lock["expiresAt"] = time.time() + TTL_SECONDS
    lp.write_text(yaml.safe_dump(lock, sort_keys=False), encoding="utf-8")
    print(f"🔄 已续期 {rel_path}（新 TTL={TTL_SECONDS}s）")
    return 0


def check(rel_path: str, env: dict | None = None) -> int:
    """提交门禁用：有锁 + 持有者匹配 + CAS 通过。"""
    lp = _lock_path(rel_path)
    if not lp.is_file():
        print(f"❌ {rel_path} 是共享文件但无锁（必须 acquire 后再编辑提交）")
        return 1
    try:
        lock = yaml.safe_load(lp.read_text(encoding="utf-8")) or {}
    except Exception:
        lock = {}
    if lock.get("holderSession") != SESSION_KEY:
        print(f"❌ {rel_path} 锁持有者不是本会话（{lock.get('holderSession')}）")
        return 1
    exp = float(lock.get("expiresAt", 0))
    if exp < time.time():
        print(f"❌ {rel_path} 锁已过期（TTL {TTL_SECONDS}s），请 refresh 或重新 acquire")
        return 1
    base = lock.get("baseBlob", "")
    cur = _head_blob(rel_path, env=env)
    if base != cur:
        print(f"❌ {rel_path} CAS 失败：取锁基线 {base[:12]} ≠ 当前 HEAD {cur[:12]}")
        print("   取锁后该文件已被他线提交推进；直接提交会静默覆盖。")
        print("   处置：release → 重新 acquire（拿最新基线）→ 人工合并 → 再提交")
        return 1
    print(f"✅ {rel_path} 锁有效 + CAS 通过（base={base[:12]}）")
    return 0


def append_safe(rel_path: str, text: str) -> int:
    """S 层追加为主文件：取锁→读最新→追加→释放（锁保持到调用者提交后）。

    注意：追加完成后**保持锁**（不自动释放），调用者随后用 safe_commit 提交，
    提交完成后调用 release 释放。这样 CAS 校验在提交时刻仍有效。
    """
    entry = is_shared(rel_path)
    if not entry or entry.get("mode") != "append-primary":
        print(f"❌ append-safe 仅适用于 mode=append-primary 的共享文件（{rel_path} mode={entry.get('mode') if entry else '未声明'}）")
        return 2
    if acquire(rel_path) != 0:
        return 1
    target = REPO_ROOT / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")
    print(f"📝 已追加 {rel_path}（锁保持中，提交后请 release）")
    return 0


def check_staged(env: dict | None = None) -> int:
    """pre-commit/asset_gate 用：遍历暂存区中命中共享清单的文件逐一 check。"""
    r = sh(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR"], env=env)
    if r.returncode != 0:
        print("❌ 无法读取暂存区")
        return 1
    staged = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    shared = [p for p in staged if is_shared(p)]
    if not shared:
        print("✅ 共享文件锁：暂存区无共享文件")
        return 0
    ok = True
    for p in shared:
        if check(p, env=env) != 0:
            ok = False
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="共享文件编辑租约锁")
    sub = ap.add_subparsers(dest="cmd", required=True)

    acq = sub.add_parser("acquire", help="取锁")
    acq.add_argument("path")
    rel = sub.add_parser("release", help="释放")
    rel.add_argument("path")
    rfr = sub.add_parser("refresh", help="续期")
    rfr.add_argument("path")
    chk = sub.add_parser("check", help="提交门禁校验")
    chk.add_argument("path")
    chks = sub.add_parser("check-staged", help="校验暂存区共享文件（pre-commit 用）")
    apd = sub.add_parser("append-safe", help="安全追加（取锁→追加，锁保持到提交后）")
    apd.add_argument("path")
    apd.add_argument("--text", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "acquire":
        return acquire(args.path)
    if args.cmd == "release":
        return release(args.path)
    if args.cmd == "refresh":
        return refresh(args.path)
    if args.cmd == "check":
        return check(args.path)
    if args.cmd == "check-staged":
        return check_staged()
    if args.cmd == "append-safe":
        return append_safe(args.path, args.text)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

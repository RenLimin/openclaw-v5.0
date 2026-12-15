#!/usr/bin/env python3
"""共享文件编辑租约锁（2026-12-15，系统级版本与变更管理规范 §3）。

机制（数据安全底线 = CAS，锁只是并发软互斥）：
  - TTL 租约：对 shared-files.yaml 清单内的文件，编辑前 acquire 拿锁；锁内记录 baseBlob = HEAD:<file>
  - CAS 校验：提交时 baseBlob == 当前 HEAD:<file>，不等 = 取锁后被他线推进 → 阻断（防 lost update）
  - 持有者凭证：acquire 生成随机 lockToken（16 hex）；release/refresh 必须传 token 才能操作
  - 会话名/PID 仅作留痕（best-effort），不参与授权——真实 exec 环境不注入会话变量，
    依赖 env 会话名做所有权判定是假安全

为什么不用会话名做所有权：
  OpenClaw exec 不向子进程注入 OPENCLAW_SESSION_KEY / SESSION_KEY，
  所有会话调用都 fallback 成 unknown-session，"按会话所有权"形同虚设。
  见文档 §3.5 机制边界。

用法：
  shared_file_lock.py acquire <path>          # 取锁，输出 token + 锁信息
  shared_file_lock.py release <path> --token <tok>  # 释放（token 证明持有者）
  shared_file_lock.py refresh <path> --token <tok>  # 续期（TTL 重置）
  shared_file_lock.py status <path>           # 只读查看锁状态
  shared_file_lock.py append-safe <path> --text "..."   # 取锁→追加，返回 token
  shared_file_lock.py check <path>            # 提交门禁校验：有锁 + TTL + CAS（不验 token）
  shared_file_lock.py check-staged            # 校验暂存区共享文件（pre-commit 用）
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import secrets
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


def _token_path(rel_path: str) -> Path:
    """同会话内 token 持久化路径（给同一 agent 后续 release/refresh 用）。

    注意：这不是强安全——同 OS 用户都能读。它只是"减少敲 token"的便利，
    真正的安全底线是 TTL + CAS，不是 token。
    """
    safe = re.sub(r"[^A-Za-z0-9._-]", "_", rel_path)
    return LOCK_DIR / f"{safe}.token"


def _head_blob(rel_path: str, env: dict | None = None) -> str:
    r = sh(["git", "rev-parse", f"HEAD:{rel_path}"], env=env)
    if r.returncode != 0:
        return ""  # HEAD 无该文件（新增文件）
    return r.stdout.strip()


def _best_effort_holder_label() -> str:
    """会话/进程标识留痕（best-effort，不参与授权）。"""
    session = os.environ.get("OPENCLAW_SESSION_KEY") or os.environ.get("SESSION_KEY")
    if session:
        return f"{session}:{os.getpid()}"
    return f"unknown-session:{os.getpid()}"


def _read_lock(rel_path: str) -> dict | None:
    lp = _lock_path(rel_path)
    if not lp.is_file():
        return None
    try:
        return yaml.safe_load(lp.read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def _write_lock(rel_path: str, data: dict) -> None:
    lp = _lock_path(rel_path)
    LOCK_DIR.mkdir(parents=True, exist_ok=True)
    lp.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")


def acquire(rel_path: str) -> int:
    if not is_shared(rel_path):
        print(f"✅ {rel_path} 不在共享清单，无需锁")
        return 0
    lp = _lock_path(rel_path)
    now = time.time()

    existing = _read_lock(rel_path)
    if existing:
        exp = float(existing.get("expiresAt", 0))
        if exp > now:
            holder = existing.get("holderLabel", "?")
            print(f"❌ {rel_path} 已被持锁（holder={holder}，至 {time.strftime('%H:%M:%S', time.localtime(exp))}）")
            print("  处置：等待释放，或上报主会话合并；不要直接写盘（会静默覆盖）")
            return 1
        # 锁已过期：可以接管（会覆盖旧锁）
        print(f"ℹ️ {rel_path} 旧锁已过期，接管（原 holder={existing.get('holderLabel', '?')}）")

    blob = _head_blob(rel_path)
    token = secrets.token_hex(8)  # 16 hex chars
    lock_data = {
        "path": rel_path,
        "lockToken": token,
        "holderLabel": _best_effort_holder_label(),
        "baseBlob": blob,
        "acquiredAt": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "expiresAt": now + TTL_SECONDS,
    }
    _write_lock(rel_path, lock_data)
    # 写入 token 便利文件（同会话后续 release/refresh 自动读）
    _token_path(rel_path).write_text(token, encoding="utf-8")
    print(f"🔒 已取锁 {rel_path}（TTL={TTL_SECONDS}s，baseBlob={blob[:12]}）")
    print(f"   holderLabel={lock_data['holderLabel']}（仅留痕，不参与授权）")
    print(f"   lockToken={token}（release/refresh 需传入，或从 {_token_path(rel_path)} 读取）")
    print(f"   锁文件: {lp}")
    return 0


def _resolve_token(rel_path: str, token_arg: str | None) -> str | None:
    """按优先级解析 token：显式参数 > 便利文件 > None。"""
    if token_arg:
        return token_arg
    tp = _token_path(rel_path)
    if tp.is_file():
        return tp.read_text(encoding="utf-8").strip()
    return None


def release(rel_path: str, token: str | None = None) -> int:
    existing = _read_lock(rel_path)
    if not existing:
        print(f"✅ {rel_path} 无锁（无需释放）")
        return 0
    tok = _resolve_token(rel_path, token)
    if not tok or tok != existing.get("lockToken"):
        print(f"❌ {rel_path} 无法释放：token 不匹配（你没有持有该锁的凭证）")
        print(f"   锁 holderLabel={existing.get('holderLabel', '?')}")
        print(f"   等待 TTL 过期（剩 {max(0, int(float(existing.get('expiresAt', 0)) - time.time()))}s）或由持有者释放")
        return 1
    _lock_path(rel_path).unlink()
    tp = _token_path(rel_path)
    if tp.is_file():
        tp.unlink()
    print(f"🔓 已释放 {rel_path}")
    return 0


def refresh(rel_path: str, token: str | None = None) -> int:
    existing = _read_lock(rel_path)
    if not existing:
        print(f"❌ {rel_path} 无锁，无法续期")
        return 1
    tok = _resolve_token(rel_path, token)
    if not tok or tok != existing.get("lockToken"):
        print(f"❌ {rel_path} 无法续期：token 不匹配")
        return 1
    existing["expiresAt"] = time.time() + TTL_SECONDS
    _write_lock(rel_path, existing)
    print(f"🔄 已续期 {rel_path}（新 TTL={TTL_SECONDS}s）")
    return 0


def status(rel_path: str) -> int:
    existing = _read_lock(rel_path)
    if not existing:
        print(f"ℹ️ {rel_path} 当前无锁")
        return 0
    now = time.time()
    exp = float(existing.get("expiresAt", 0))
    remaining = int(exp - now)
    if remaining <= 0:
        print(f"ℹ️ {rel_path} 锁已过期（holderLabel={existing.get('holderLabel', '?')}）")
        return 0
    print(f"🔒 {rel_path} 锁有效：")
    print(f"   holderLabel = {existing.get('holderLabel', '?')}（仅留痕）")
    print(f"   baseBlob    = {existing.get('baseBlob', '?')[:12]}")
    print(f"   acquiredAt  = {existing.get('acquiredAt', '?')}")
    print(f"   expiresIn   = {remaining}s")
    return 0


def check(rel_path: str, env: dict | None = None) -> int:
    """提交门禁用：有锁 + TTL 有效 + CAS 通过。

    注意：不校验 token。门禁职责是「确保编辑前取过锁、基线没漂移」，
    不是「验证提交者是不是锁持有者」——后者做不到（exec 无会话身份注入），
    也不重要：CAS 才是数据安全底线。
    """
    existing = _read_lock(rel_path)
    if not existing:
        print(f"❌ {rel_path} 是共享文件但无锁（必须 acquire 后再编辑提交）")
        return 1
    exp = float(existing.get("expiresAt", 0))
    if exp < time.time():
        print(f"❌ {rel_path} 锁已过期（TTL {TTL_SECONDS}s），请 refresh 或重新 acquire")
        return 1
    base = existing.get("baseBlob", "")
    cur = _head_blob(rel_path, env=env)
    if base != cur:
        print(f"❌ {rel_path} CAS 失败：取锁基线 {base[:12]} ≠ 当前 HEAD {cur[:12]}")
        print("   取锁后该文件已被他线提交推进；直接提交会静默覆盖。")
        print("   处置：release → 重新 acquire（拿最新基线）→ 人工合并 → 再提交")
        return 1
    print(f"✅ {rel_path} 锁有效 + CAS 通过（base={base[:12]}）")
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


def append_safe(rel_path: str, text: str) -> int:
    """S 层追加为主文件：取锁→读最新→追加，保持锁到提交后再 release。"""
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


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="共享文件编辑租约锁")
    sub = ap.add_subparsers(dest="cmd", required=True)

    acq = sub.add_parser("acquire", help="取锁")
    acq.add_argument("path")
    rel = sub.add_parser("release", help="释放（需 token）")
    rel.add_argument("path")
    rel.add_argument("--token", default=None, help="acquire 返回的 lockToken；不传则从 token 文件自动读取")
    rfr = sub.add_parser("refresh", help="续期（需 token）")
    rfr.add_argument("path")
    rfr.add_argument("--token", default=None)
    sta = sub.add_parser("status", help="查看锁状态（只读）")
    sta.add_argument("path")
    chk = sub.add_parser("check", help="提交门禁校验（有锁+TTL+CAS）")
    chk.add_argument("path")
    sub.add_parser("check-staged", help="校验暂存区共享文件（pre-commit 用）")
    apd = sub.add_parser("append-safe", help="安全追加（取锁→追加，锁保持到提交后）")
    apd.add_argument("path")
    apd.add_argument("--text", required=True)

    args = ap.parse_args(argv)
    if args.cmd == "acquire":
        return acquire(args.path)
    if args.cmd == "release":
        return release(args.path, args.token)
    if args.cmd == "refresh":
        return refresh(args.path, args.token)
    if args.cmd == "status":
        return status(args.path)
    if args.cmd == "check":
        return check(args.path)
    if args.cmd == "check-staged":
        return check_staged()
    if args.cmd == "append-safe":
        return append_safe(args.path, args.text)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

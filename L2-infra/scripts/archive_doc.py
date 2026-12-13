#!/usr/bin/env python3
"""文档版本归档工具（v2.0 治理补项）。

用法:
  python3 archive_doc.py <相对路径> [--reason "升级到v1.1"] [--apply]
  python3 archive_doc.py --list [--since YYYY-MM-DD]

语义：
- 把 workspace 内的文档复制到 backups/docs-archive/<原路径>，按原始目录结构存放
- 归档记录写入 backups/docs-archive/archive_manifest.json（文件、版本、日期、原因）
- 幂等：同文件 + 同版本号只归档一次，重复调用跳过
- 默认 dry-run，加 --apply 才真正归档

版本号提取：从文件名 (xxx-v1.2.md) 或文件内「版本: v1.2」字段优先。
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parents[2]
ARCHIVE_ROOT = WORKSPACE / "backups" / "docs-archive"
MANIFEST_PATH = ARCHIVE_ROOT / "archive_manifest.json"


def extract_version(path: Path) -> str:
    """从文件名或文件内容提取版本号，取不到返回 'unknown'。"""
    m = re.search(r"-v(\d+\.\d+(?:\.\d+)?)\.md$", path.name)
    if m:
        return f"v{m.group(1)}"
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")[:1000]
    except Exception:
        return "unknown"
    m = re.search(r"版本[：:]\s*v?(\d+\.\d+(?:\.\d+)?)", text)
    if m:
        return f"v{m.group(1)}"
    return "unknown"


def load_manifest() -> list[dict]:
    if not MANIFEST_PATH.exists():
        return []
    try:
        return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def save_manifest(entries: list[dict]) -> None:
    ARCHIVE_ROOT.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def archive_one(rel_path: str, reason: str, apply: bool) -> dict:
    """归档单个文档。返回结果 dict。"""
    src = WORKSPACE / rel_path
    if not src.exists():
        return {"status": "error", "path": rel_path, "reason": "源文件不存在"}
    if not src.is_file():
        return {"status": "error", "path": rel_path, "reason": "不是文件"}

    version = extract_version(src)
    entries = load_manifest()
    # 幂等检查：同路径 + 同版本
    for e in entries:
        if e.get("path") == rel_path and e.get("version") == version:
            return {"status": "skip", "path": rel_path, "version": version,
                    "reason": "同版本已归档"}

    dst = ARCHIVE_ROOT / rel_path
    if apply:
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        entry = {
            "path": rel_path,
            "version": version,
            "archived_at": datetime.now().strftime("%Y-%m-%d"),
            "reason": reason or "",
        }
        entries.append(entry)
        save_manifest(entries)
        return {"status": "archived", "path": rel_path, "version": version,
                "dst": str(dst.relative_to(WORKSPACE))}
    else:
        return {"status": "dry-run", "path": rel_path, "version": version,
                "dst": f"backups/docs-archive/{rel_path}"}


def list_archives(since: str | None = None) -> list[dict]:
    entries = load_manifest()
    if since:
        entries = [e for e in entries if e.get("archived_at", "") >= since]
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description="文档版本归档（v2.0 治理）")
    parser.add_argument("path", nargs="?", help="要归档的文档相对路径")
    parser.add_argument("--reason", default="", help="归档原因")
    parser.add_argument("--apply", action="store_true", help="真正执行（默认 dry-run）")
    parser.add_argument("--list", action="store_true", help="列出归档记录")
    parser.add_argument("--since", help="--list 时按日期过滤 (YYYY-MM-DD)")
    args = parser.parse_args()

    if args.list:
        entries = list_archives(args.since)
        if not entries:
            print("（无归档记录）")
            return 0
        for e in entries:
            print(f"  {e.get('archived_at','?')}  {e.get('version','?'):<8}  "
                  f"{e.get('path','')}  — {e.get('reason','')}")
        print(f"\n共 {len(entries)} 条归档记录")
        return 0

    if not args.path:
        parser.error("需要 path 或 --list")
        return 2

    result = archive_one(args.path, args.reason, args.apply)
    status = result["status"]
    if status == "dry-run":
        print(f"[dry-run] 将归档 {result['path']} ({result['version']}) → {result['dst']}")
        print(f"        加 --apply 执行")
    elif status == "archived":
        print(f"✅ 已归档 {result['path']} ({result['version']}) → {result['dst']}")
    elif status == "skip":
        print(f"⏭  跳过 {result['path']} ({result['version']}) — {result['reason']}")
    else:
        print(f"❌ {result['path']}: {result['reason']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

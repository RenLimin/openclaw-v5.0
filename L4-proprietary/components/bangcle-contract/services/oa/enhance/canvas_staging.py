"""OA 757 审批备注 → webchat canvas html_bundle 托管（纯函数、无网络、best-effort）。

背景：编排产物 ``data/reports/remark-<rid>.md`` 是主机绝对路径，webchat 的
「打开本地路径」不映射主机磁盘（托管根是 canvas），点击报 ERR_FILE_NOT_FOUND。
本模块在写出 remark 后自动 stage 一份 canvas html_bundle，webchat 用
``[embed ref=\"cv_oa_757_<rid>\"]`` 即可看。

约束：
- 只渲染 remark 实际使用的 Markdown 子集；全部 HTML 转义，防注入。
- doc id 稳定（cv_oa_757_<rid>），重跑幂等覆盖，embed ref 不变。
- canvas 根不存在/不可写 → 返回 None（sandbox 无此目录时静默跳过），
  调用方绝不可因此中断审批主链。
"""
from __future__ import annotations

import html
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

_DOC_PREFIX = "cv_oa_757_"


def canvas_docs_root() -> Path:
    """canvas documents 根：环境变量优先，否则 ~/.openclaw/canvas/documents。"""
    env = os.environ.get("OPENCLAW_CANVAS_DOCS")
    if env:
        return Path(env).expanduser()
    return Path.home() / ".openclaw" / "canvas" / "documents"


def doc_id_for(request_id: str) -> str:
    """稳定 doc id（同日/重跑幂等，embed ref 不变）。"""
    return "%s%s" % (_DOC_PREFIX, request_id)


def _inline(t: str) -> str:
    """先整体转义，再在安全文本上恢复 **bold**。"""
    t = html.escape(t, quote=False)
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)


def remark_to_html(md: str, *, title: str = "", banner: str = "") -> str:
    """渲染 remark 使用的 Markdown 子集为自包含 HTML。

    支持：【审批建议】横幅、有序列表（1. ）、``> `` 引用块、``---`` 分隔、
    ``**bold**``、缩进续行（3 空格 └/（…）并入上一段或引用）。
    """
    lines = md.splitlines()
    out = []
    i = 0
    n = len(lines)

    def flush_para(buf):
        if buf:
            out.append("<p>%s</p>" % _inline(" ".join(x.strip() for x in buf)))

    while i < n:
        raw = lines[i]
        s = raw.strip()

        if not s:
            i += 1
            continue

        # 审批建议横幅
        if s.startswith("【审批建议】"):
            verdict = s[len("【审批建议】"):].strip()
            if verdict.startswith("同意"):
                cls = "ok"
            elif "退回" in verdict:
                cls = "warn"
            else:
                cls = "neutral"
            out.append('<div class="verdict %s">%s</div>' % (cls, _inline(s)))
            i += 1
            continue

        # 分隔线（忽略，页面已有分隔）
        if s == "---":
            i += 1
            continue

        # 引用块（可多行 > 或紧随其后的非空溯源续行）
        if s.startswith("&gt;") or s.startswith(">"):
            q = []
            while i < n and lines[i].strip().startswith(">"):
                q.append(lines[i].strip().lstrip(">").strip())
                i += 1
            q = [x for x in q if x]
            out.append(
                "<blockquote>" + "".join("<p>%s</p>" % _inline(x) for x in q) + "</blockquote>"
            )
            continue

        # 有序列表（含可能的缩进续行）
        if re.match(r"^\d+\.\s", s):
            items = []
            while i < n and re.match(r"^\d+\.\s", lines[i].strip()):
                item = re.sub(r"^\d+\.\s", "", lines[i].strip())
                i += 1
                # 吸收紧随的缩进续行（如 "   └ 原因…" / "   （完整…）"）
                cont = []
                while i < n and lines[i].startswith("   ") and lines[i].strip():
                    cont.append(lines[i].strip())
                    i += 1
                if cont:
                    item = item + " " + " ".join(cont)
                items.append(item)
            out.append("<ol>" + "".join("<li>%s</li>" % _inline(x) for x in items) + "</ol>")
            continue

        # 普通段落（合并连续非空、非特殊行）
        para = [s]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (not nxt or nxt == "---" or nxt.startswith(">")
                    or nxt.startswith("【") or re.match(r"^\d+\.\s", nxt)):
                break
            para.append(nxt)
            i += 1
        flush_para(para)

    banner_html = ("<p class=\"banner\">%s</p>" % _inline(banner)) if banner else ""
    title_html = _inline(title) or "OA-757 审批建议"
    return """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title><style>
html,body{margin:0;padding:0;background:#fff;color:#172033;}
body{font:14px/1.7 -apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;}
.wrap{max-width:960px;margin:0 auto;padding:0 24px 44px;}
h1{font-size:21px;margin:18px 0 6px;color:#0f172a;}
.banner{font-size:12.5px;color:#64748b;margin:0 0 14px;}
.verdict{font-size:17px;font-weight:700;padding:13px 16px;border-radius:11px;margin:14px 0 16px;}
.verdict.ok{background:#ecfdf5;color:#065f46;border:1px solid #a7f3d0;}
.verdict.warn{background:#fffbeb;color:#92400e;border:1px solid #fde68a;}
.verdict.neutral{background:#eff6ff;color:#1e3a5f;border:1px solid #bfdbfe;}
p,li,td,th{color:#172033;}
ol{padding-left:22px;} li{margin:5px 0;}
blockquote{margin:14px 0;padding:11px 14px;border-left:4px solid #2563eb;background:#eff6ff;border-radius:8px;}
blockquote p{margin:4px 0;color:#1e3a5f;font-size:12.5px;line-height:1.6;}
strong{color:#0f172a;font-weight:700;}
code{padding:2px 5px;border-radius:5px;background:#f1f5f9;font-family:ui-monospace,Menlo,Consolas,monospace;font-size:.9em;word-break:break-all;}
</style></head><body><div class="wrap">
<h1>OA workflowid=757 销售合同审核 · 审批建议（只读）</h1>
%s
%s
</div></body></html>""" % (title_html, banner_html, "\n".join(out))


def stage_remark_canvas(
    *,
    request_id: str,
    remark_md: str,
    title: str,
    banner: str = "",
    root: Optional[Path] = None,
    preferred_height: int = 720,
) -> Optional[Dict[str, Any]]:
    """把 remark 写成 canvas html_bundle。best-effort，失败返回 None。

    返回 {"staged": True, "id", "title", "entryUrl", "path"}；
    canvas 根不存在/不可写/异常 → {"staged": False, "reason": ...}。
    """
    try:
        base = Path(root) if root is not None else canvas_docs_root()
        if not base.exists() or not base.is_dir():
            return {"staged": False, "reason": "canvas_root_missing: %s" % base}
        doc_id = doc_id_for(request_id)
        doc_dir = base / doc_id
        doc_dir.mkdir(parents=True, exist_ok=True)

        page = remark_to_html(remark_md, title=title, banner=banner)
        (doc_dir / "index.html").write_text(page, encoding="utf-8")
        entry_url = "/__openclaw__/canvas/documents/%s/index.html" % doc_id
        manifest = {
            "id": doc_id,
            "kind": "html_bundle",
            "title": title,
            "preferredHeight": preferred_height,
            "surface": "assistant_message",
            "retentionScope": "session",
            "cspSandbox": "scripts",
            "createdAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "entryUrl": entry_url,
            "localEntrypoint": "index.html",
            "assets": [],
        }
        (doc_dir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"staged": True, "id": doc_id, "title": title,
                "entryUrl": entry_url, "path": str(doc_dir)}
    except Exception as exc:  # noqa: BLE001 - 托管失败不得影响审批主链
        return {"staged": False, "reason": "%s: %s" % (type(exc).__name__, exc)}

"""OA 流程附件审计器 — 真实附件判定（DESIGN-INCREMENT-oa-workflow-attachment-audit-v1.13）。

背景：旧脚本「找第一个文件链接就点」会把页面残留元素当附件（4 流程全抓到同名
KJ190926043BC.zip 事故）。本模块用泛微附件组件 DOM 结构（wea-upload-list）判定
**真实已上传文件**，空列表显式返回 attachments: []（无附件 ≠ 抓取失败）。

红线：只读，不写 OA、不持久化凭据；浏览器 I/O 与纯逻辑解耦（黄金夹具可离线单测）。

用法（浏览器侧）：
    from playwright.sync_api import sync_playwright
    from services.oa.enhance.workflow_audit import audit_workflow_attachment, archive_workflow
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        ctx = b.new_context(storage_state=STATE)
        pg = ctx.new_page()
        result = audit_workflow_attachment(rid, pg)      # 判定附件
        archive_workflow(rid, pg, out_dir)               # 归档正文
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

# 泛微 e-cology 表单附件组件特征（2026-12-10 实测 282101/282109/320032）
# 上传区结构：<div class="wea-upload wea-field" id="fieldXXX">
#              <div class="wea-upload-list">  ← 已上传文件项在此；空 div = 无附件
#              <div class="wea-upload-container" style="display:none">  ← 上传控件（隐藏）
UPLOAD_LIST_CLASS = "wea-upload-list"
UPLOAD_FIELD_MARK = "wea-upload"
FILE_EXT_RE = re.compile(r"\.(zip|rar|pdf|doc|docx|xls|xlsx|wps|jpg|jpeg|png|gif|txt)$", re.I)

# 实测表单字段英文名 → 中文标签（外包采购流程；缺失时兜底用英文名）
FIELD_LABELS = {
    "jslzqkclsc": "外包技术论证情况材料上传",
    "gyfasc": "外包项目概要方案上传（文件）",
}


@dataclass
class WorkflowAttachmentResult:
    rid: str
    title: str
    attachments: List[Dict[str, str]] = field(default_factory=list)   # 表单已上传文件
    rel_resources: List[Dict[str, str]] = field(default_factory=list)  # 相关资源 tab 文件
    empty_upload_fields: List[str] = field(default_factory=list)       # 空附件字段名
    note: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def extract_wea_upload_items(upload_list_html: str) -> List[Dict[str, str]]:
    """从 wea-upload-list 的 HTML 提取已上传文件项（纯逻辑，可离线单测）。

    泛微附件项结构（实测）：
        <div class="wea-upload-list" style="padding: 0px;">
          <div class="wea-upload-item" ...> <span>文件名.pdf</span> <a href="...">下载</a> ...
    Args:
        upload_list_html: wea-upload-list 容器的 innerHTML（可为空串）
    Returns:
        [{name, href}]；空列表 = 该附件字段无文件
    """
    if not upload_list_html or not upload_list_html.strip():
        return []
    # 逐项提取：附件项通常有 wea-upload-item / e-upload-item 等 class，文件名在 span/a
    items: List[Dict[str, str]] = []
    # 用正则切出每个附件项块（保守：按 <div ...wea-upload-item...> 或 <li> 或含 fileid 的节点）
    blocks = re.split(r"(?=<(?:div|li)[^>]*?(?:wea-upload-item|e-upload-item|fileid|attachment)[^>]*>)",
                      upload_list_html, flags=re.I)
    for blk in blocks:
        # 文件名：优先 a 文本或 span 文本
        names = re.findall(r">([^<>]*?\.(?:zip|rar|pdf|docx?|xlsx?|wps|jpg|jpeg|png|gif|txt))<", blk, re.I)
        hrefs = re.findall(r'<a[^>]*href="([^"]+)"', blk, re.I)
        name = names[0].strip() if names else ""
        if not name and hrefs:
            # 无文件名时用 href 末段
            name = hrefs[0].rsplit("/", 1)[-1].split("?")[0]
        if name or hrefs:
            items.append({"name": name, "href": (hrefs[0] if hrefs else "")})
    return items


def audit_workflow_attachment(rid: str, page, timeout_ms: int = 6000) -> WorkflowAttachmentResult:
    """DOM 级审计一个 OA 流程页的附件（页面须已导航到 requestid 表单页）。

    - 所有 wea-upload-list 容器逐一判空/提取 → attachments 汇总；
    - 空附件字段名记入 empty_upload_fields；
    - 点「相关资源」tab 抓文件链接 → rel_resources。
    """
    page.wait_for_timeout(timeout_ms)
    title = page.title() or ""
    # 1) 表单附件字段
    dom = page.evaluate("""()=>{
      const res = {uploads:[], emptyFields:[]};
      const lists = document.querySelectorAll('div.wea-upload-list');
      for (const el of lists) {
        // 找字段名：向上找最近带 data-fieldname 或 label 的容器
        let holder = el.closest('[data-fieldmark]') || el.closest('td') || null;
        let fieldName = '';
        if (holder && holder.getAttribute('data-fieldmark')) {
          const fn = holder.getAttribute('data-fieldname') || '';
          // 字段中文名在同行/前一格的 label 文本
          const lab = holder.querySelector('td,span,label');
          fieldName = (lab && lab.innerText ? lab.innerText.trim() : fn);
        }
        if (!fieldName) {
          // 兜底：找页面文本里离该容器最近的「xxx上传」label
          const allTds = Array.from(document.querySelectorAll('td'));
          const idx = allTds.indexOf(holder);
          if (idx >= 0 && allTds[idx-1]) fieldName = (allTds[idx-1].innerText||'').trim();
        }
        const html = el.innerHTML || '';
        if (html.replace(/<[^>]+>/g,'').trim() === '') {
          res.emptyFields.push(fieldName || '(未命名附件字段)');
        } else {
          res.uploads.push({field: fieldName, html: html});
        }
      }
      return res;
    }""")
    attachments: List[Dict[str, str]] = []
    empty_fields: List[str] = [
        FIELD_LABELS.get(f, f) for f in dom.get("emptyFields", [])
    ]
    for u in dom.get("uploads", []):
        for item in extract_wea_upload_items(u["html"]):
            item["field"] = u.get("field", "")
            attachments.append(item)

    # 2) 相关资源 tab
    rel: List[Dict[str, str]] = []
    try:
        page.evaluate("""()=>{
          const els = Array.from(document.querySelectorAll('div,span,li,a'));
          const e = els.find(x => (x.innerText||'').trim() === '相关资源' && x.offsetParent !== null);
          if (e) { e.click(); return true; } return false;
        }""")
        page.wait_for_timeout(2500)
        rel = page.evaluate(r"""()=>Array.from(document.querySelectorAll('a,span'))
          .filter(e => /\.(zip|rar|pdf|docx?|xlsx?|wps|png|jpg|jpeg)$/i.test((e.innerText||'').trim())
                       && e.offsetParent !== null)
          .map(e => ({name:(e.innerText||'').trim().slice(0,120),
                      href:(e.getAttribute('href')||'').slice(0,200)}))""")
    except Exception:  # noqa: BLE001 — 相关资源 tab 缺失不影响附件判定
        rel = []

    note = ""
    if not attachments and not rel:
        note = "该流程表单附件字段与相关资源均无文件（wea-upload-list 为空）"
    elif not attachments:
        note = "表单附件为空；相关资源有文件"

    return WorkflowAttachmentResult(
        rid=rid, title=title,
        attachments=attachments, rel_resources=rel,
        empty_upload_fields=empty_fields, note=note,
    )


def archive_workflow(rid: str, page, out_dir: os.PathLike,
                     result: Optional[WorkflowAttachmentResult] = None) -> Path:
    """抓取流程页完整正文并落盘 Markdown 归档（含附件审计结论）。

    Returns: 归档文件路径。
    """
    page.wait_for_timeout(1500)
    body = page.evaluate("()=>document.body?document.body.innerText:''") or ""
    if result is None:
        result = audit_workflow_attachment(rid, page)
    # 压缩连续空行
    body = re.sub(r"\n{3,}", "\n\n", body)
    title_slug = re.sub(r"[^\w\u4e00-\u9fff-]+", "-", result.title)[:40] or rid
    p = Path(out_dir) / f"OA流程-{rid}-{title_slug}.md"
    p.parent.mkdir(parents=True, exist_ok=True)
    att_lines = "\n".join(f"- `{a.get('name','')}`（字段：{a.get('field','')}）" for a in result.attachments) or "- （无）"
    rel_lines = "\n".join(f"- `{r.get('name','')}`" for r in result.rel_resources) or "- （无）"
    md = (
        f"# OA 流程 {rid} — 附件审计归档\n\n"
        f"> 标题：{result.title}\n"
        f"> 采集时间：{__import__('datetime').datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n"
        f"## 附件判定\n\n{result.note or '见下'}\n\n"
        f"### 表单已上传附件（{len(result.attachments)}）\n\n{att_lines}\n\n"
        f"### 相关资源（{len(result.rel_resources)}）\n\n{rel_lines}\n\n"
        f"### 空附件字段（{len(result.empty_upload_fields)}）\n\n"
        + ("\n".join(f"- {f}" for f in result.empty_upload_fields) or "- （无）") + "\n\n"
        f"## 表单正文\n\n```\n{body.strip()}\n```\n"
    )
    p.write_text(md, encoding="utf-8")
    return p

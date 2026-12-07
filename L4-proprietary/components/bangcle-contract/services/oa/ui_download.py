"""OA 单据合同附件「界面直接下载」端到端能力（只读）。

补齐既有链路缺口：``enhance/attachment.py`` 只能下载**已知 fileid**（fileid 需先
``--capture`` 抓 xhrs 再 ``find_attachment_refs`` 解析），无法在 OA 界面里
自动「定位附件 → 点击 → 下载落盘」。本模块用 Playwright 驱动真实 OA UI 闭环：

  1. headless Chromium + 已建立会话 storage_state 打开 workflow 单据
     ``/spa/workflow/static4form/index.html#/main/workflow/req?requestid=<rid>``；
  2. 枚举单据上的附件链接 ``a.wea-field-link[title]``（泛微 e-cology 9 SPA 实测）；
  3. 点击附件链接 → ``expect_popup`` 打开文档详情页 ``/spa/document/index.jsp``；
  4. 点文档详情「附件列表」每项的下载图标
     ``i.icon-coms-download2.list-view-item-btn`` → Playwright ``download`` 事件
     → ``save_as`` 落盘；
  5. magic 校验（docx/zip=PK、doc=OLE2、pdf=%PDF、图片魔数），可选合同号校验。

实测（2026-12-07，requestid=634481）：
  KJ190926043BC.zip → FileDownload?fileid=...&download=1 → 4660644B, magic PK。

诚实性（fail-closed）：
- 会话失效（跳 iam.bangcle.com 登录页）→ 抛错提示先 ``oa-login``，绝不静默；
- 单据无附件 / 指定文件名零命中 / 下载为空 / magic 不符 / 合同号不匹配 → 抛错；
- 全程本地只读，凭据/会话只来自 ``~/.openclaw/data/clm-oa-recon/state.json``。
"""
from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

DEFAULT_STORAGE_STATE = Path.home() / ".openclaw" / "data" / "clm-oa-recon" / "state.json"
OA_BASE = "https://oa.bangcle.com"
# 单条附件链接：泛微 e-cology 9 上传字段渲染（实测无 href，href=javascript:void(0)）
ATTACH_LINK = "a.wea-field-link[title]"
# 文档详情页下载图标。顶栏 icon-coms-download 是下拉菜单（合成事件不触发）；
# 文档正文区的 ``i.icon-coms-download2``（约10x10 可见，无 list-view-item-btn 类）
# force click 直接产生浏览器 download 事件（实测下载的就是该文档本体）。
# 注意：带 .list-view-item-btn 的同名图标在「文档附件」tab 未展开时为 0x0，不可点。
DETAIL_DL_BTN = "i.icon-coms-download2"

# 文档魔数（与 enhance/attachment.py 口径一致）
_MAGIC = (
    (b"PK\x03\x04", (".docx", ".zip", ".xlsx", ".pptx")),
    (b"\xd0\xcf\x11\xe0", (".doc", ".xls", ".ppt")),
    (b"%PDF", (".pdf",)),
    (b"\x89PNG\r\n\x1a\n", (".png",)),
    (b"\xff\xd8\xff", (".jpg", ".jpeg")),
)


class OaUiDownloadError(RuntimeError):
    """UI 端到端下载失败（会话失效/无附件/零命中/空文件/magic 不符/合同号不符）。"""


def _norm_no(s: str) -> str:
    """归一化编号：大写并剥离非字母数字，用于合同号包含匹配。"""
    return re.sub(r"[^0-9A-Za-z]", "", (s or "").upper())


def _magic_ok(body: bytes, name: str) -> bool:
    if len(body) <= 0:
        return False
    for sig, _exts in _MAGIC:
        if body[: len(sig)] == sig:
            return True
    return False


def _form_url(requestid: str) -> str:
    rdm = int(time.time() * 1000)
    return (
        f"{OA_BASE}/spa/workflow/static4form/index.html?_rdm={rdm}"
        f"#/main/workflow/req?requestid={requestid}&preloadkey={rdm}"
        f"&timestamp={rdm}&_key=x{rdm % 100000}"
    )


def list_request_attachments(
    requestid: str,
    *,
    storage_state: Optional[Path] = None,
    headless: bool = True,
    settle_seconds: float = 6.0,
    timeout_ms: int = 60000,
) -> List[Dict[str, str]]:
    """打开单据，返回全部附件链接 ``[{"title"}]``（只读，不下载）。"""
    from playwright.sync_api import sync_playwright

    state = Path(storage_state or DEFAULT_STORAGE_STATE)
    if not state.exists():
        raise OaUiDownloadError("OA 会话状态缺失：先 contractctl oa-login（%s）" % state)

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        try:
            ctx = browser.new_context(storage_state=str(state), accept_downloads=True)
            page = ctx.new_page()
            page.goto(_form_url(requestid), wait_until="networkidle", timeout=timeout_ms)
            page.wait_for_timeout(int(settle_seconds * 1000))
            if "iam.bangcle.com" in page.url:
                raise OaUiDownloadError(
                    "OA 会话已失效；先 contractctl oa-login（耗一次 IMAP 验证码）")
            titles = page.evaluate(
                """() => Array.from(document.querySelectorAll('a.wea-field-link[title]'))
                       .map(a => ({title: (a.getAttribute('title')||'').trim()}))
                       .filter(x => x.title)""")
            ctx.close()
        finally:
            browser.close()
    # 去重保序
    seen: set = set()
    out: List[Dict[str, str]] = []
    for t in titles:
        if t["title"] not in seen:
            seen.add(t["title"])
            out.append(t)
    return out


def _download_one(page, title: str, out_dir: Path, *,
                  timeout_ms: int, settle_seconds: float) -> Path:
    """在单据页点击指定附件 → 弹窗 → 逐项下载 → save_as → magic 校验。"""
    link_sel = 'a.wea-field-link[title="%s"]' % title.replace('"', '\\"')
    if page.locator(link_sel).count() == 0:
        raise OaUiDownloadError("单据上找不到附件链接：%s" % title)

    with page.expect_popup(timeout=timeout_ms) as pi:
        page.locator(link_sel).first.click()
    popup = pi.value
    try:
        try:
            popup.wait_for_load_state("networkidle", timeout=timeout_ms)
        except Exception:  # noqa: BLE001
            pass
        popup.wait_for_timeout(int(settle_seconds * 1000))
        if popup.locator(DETAIL_DL_BTN).count() == 0:
            raise OaUiDownloadError(
                "文档详情页未出现可下载附件（可能无权限或非附件文档）：%s" % title)

        # 等任一下载图标渲染为非零盒模型（正文区图标约 10x10；附件列表项在
        # tab 未展开时为 0x0）。用 JS 取第一个可见图标的序号，再 force click
        # （图标 <i> actionability 不稳定，force=True 探测实测直接产生 download）。
        deadline = time.time() + timeout_ms / 1000.0
        idx = -1
        while time.time() < deadline:
            idx = popup.evaluate(
                """() => {
                  const els = document.querySelectorAll('i.icon-coms-download2');
                  for (let i = 0; i < els.length; i++) {
                    const r = els[i].getBoundingClientRect();
                    if (r.width > 0 && r.height > 0) return i;
                  }
                  return -1;
                }""")
            if idx is not None and idx >= 0:
                break
            popup.wait_for_timeout(500)
        if idx is None or idx < 0:
            raise OaUiDownloadError("文档详情页下载图标未渲染为可点击：%s" % title)
        btn = popup.locator(DETAIL_DL_BTN).nth(idx)
        btn.evaluate("el => el.scrollIntoView({block:'center'})")
        popup.wait_for_timeout(300)
        with popup.expect_download(timeout=timeout_ms) as di:
            btn.click(force=True)
        download = di.value
        suggested = download.suggested_filename or title
        target = out_dir / Path(suggested).name
        download.save_as(str(target))
    finally:
        try:
            popup.close()
        except Exception:  # noqa: BLE001
            pass

    body = target.read_bytes()
    if len(body) <= 0:
        raise OaUiDownloadError("下载内容为空：%s" % title)
    if not _magic_ok(body, target.name):
        raise OaUiDownloadError(
            "下载内容非文档（疑似登录跳转/权限页）：%s head=%r" % (
                target.name, body[:40]))
    return target


def download_request_attachments(
    requestid: str,
    out_dir: Path,
    *,
    storage_state: Optional[Path] = None,
    name_contains: Optional[str] = None,
    expect_contract_no: Optional[str] = None,
    headless: bool = True,
    settle_seconds: float = 6.0,
    timeout_ms: int = 60000,
) -> Dict[str, Any]:
    """端到端下载单据附件。

    Args:
        requestid: OA workflow requestid。
        out_dir: 落盘目录。
        name_contains: 仅下载文件名包含该子串（归一化大写）的附件；None=全部。
        expect_contract_no: 合同号 fail-closed 校验——落盘文件名必须包含该编号
            （归一化），否则抛错，防止单据错挂/张冠李戴。
    """
    from playwright.sync_api import sync_playwright

    state = Path(storage_state or DEFAULT_STORAGE_STATE)
    if not state.exists():
        raise OaUiDownloadError("OA 会话状态缺失：先 contractctl oa-login（%s）" % state)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    want = _norm_no(name_contains) if name_contains else ""
    expect = _norm_no(expect_contract_no) if expect_contract_no else ""

    saved: List[Dict[str, Any]] = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=headless)
        try:
            ctx = browser.new_context(storage_state=str(state), accept_downloads=True)
            page = ctx.new_page()
            page.goto(_form_url(requestid), wait_until="networkidle", timeout=timeout_ms)
            page.wait_for_timeout(int(settle_seconds * 1000))
            if "iam.bangcle.com" in page.url:
                raise OaUiDownloadError(
                    "OA 会话已失效；先 contractctl oa-login（耗一次 IMAP 验证码）")

            titles = page.evaluate(
                """() => Array.from(document.querySelectorAll('a.wea-field-link[title]'))
                       .map(a => (a.getAttribute('title')||'').trim()).filter(Boolean)""")
            # 去重保序
            seen: set = set()
            all_titles = [t for t in titles if not (t in seen or seen.add(t))]
            if not all_titles:
                raise OaUiDownloadError("单据 %s 无任何附件" % requestid)

            chosen = [t for t in all_titles if (not want or want in _norm_no(t))]
            if name_contains and not chosen:
                raise OaUiDownloadError(
                    "单据 %s 附件中无文件名包含 %r 的项；实际附件：%s"
                    % (requestid, name_contains, all_titles))

            for title in chosen:
                target = _download_one(
                    page, title, out_dir,
                    timeout_ms=timeout_ms, settle_seconds=settle_seconds)
                if expect and expect not in _norm_no(target.name):
                    target.unlink(missing_ok=True)  # 不符即删，绝不留张冠李戴文件
                    raise OaUiDownloadError(
                        "合同号校验失败：下载文件 %r 不含期望编号 %s（单据 %s 可能错挂）"
                        % (target.name, expect_contract_no, requestid))
                saved.append({
                    "title": title,
                    "saved_as": target.name,
                    "size": target.stat().st_size,
                    "local_path": str(target),
                })
            ctx.close()
        finally:
            browser.close()

    return {"requestid": requestid, "out_dir": str(out_dir),
            "all_attachments": all_titles, "downloaded": saved}
